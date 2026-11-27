"""在 Blender 中读取游戏导出的网格和材质，检查实际炉膛及锅口深度。"""

import json
import math
import struct
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "art"))
from check_room_fit import check_fit
COOKWARE = json.loads((ROOT / "src/scene/cookware-layout.json").read_text(encoding="utf-8"))
path = ROOT / "public/models/hearth-interior.glb"
raw = path.read_bytes()
length = struct.unpack_from("<I", raw, 12)[0]
document = json.loads(raw[20 : 20 + length])
assert all("bufferView" in image for image in document["images"])
expected = {p.stem for p in (ROOT / "art/tripo").glob("*.glb") if p.stem.startswith(("room-", "orchard-"))}
materials = {}
for node in document["nodes"]:
    identity = node.get("extras", {}).get("tripo_asset")
    if not identity:
        continue
    model = document["meshes"][node["mesh"]]
    for part in model["primitives"]:
        assert "TEXCOORD_0" in part["attributes"], identity
        mat = document["materials"][part["material"]]
        surface = mat["pbrMetallicRoughness"]
        assert (
            "baseColorTexture" in surface
            and "metallicRoughnessTexture" in surface
            and "normalTexture" in mat
        ), identity
    materials[identity] = materials.get(identity, 0) + 1
assert set(materials) == expected, (set(materials), expected)
for name in ("timber", "woodend", "stone", "plaster"):
    surface = next(m for m in document["materials"] if m["name"] == name)
    assert "normalTexture" in surface and "metallicRoughnessTexture" in surface["pbrMetallicRoughness"], name
for name in ("炉座红陶烧砖", "炉座灰米色砂浆", "炉口烟熏石槛", "floor-flags", "wall-freestone"):
    material_index, surface = next((i, m) for i, m in enumerate(document["materials"]) if m["name"] == name)
    pbr = surface["pbrMetallicRoughness"]
    assert "normalTexture" in surface and "metallicRoughnessTexture" in pbr and "baseColorTexture" in pbr, name
    if name != "炉座灰米色砂浆":
        primitives = [p for mesh in document["meshes"] for p in mesh["primitives"] if p["material"] == material_index]
        assert primitives and all("COLOR_0" in p["attributes"] for p in primitives), name
assert {"candle_wick_right", "candle_wick_left"} <= {n["name"] for n in document["nodes"]}
triangles = sum(
    document["accessors"][p["indices"]]["count"] // 3
    for m in document["meshes"]
    for p in m["primitives"]
)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(path))
assert all(
    name in bpy.data.objects
    for name in [
        "room_shell",
        "timber_framing",
        "pantry_shelves",
        "range_masonry",
        "courtyard",
    ]
)
def mesh_tree(objects):
    """合并要测量的模型表面，保留其世界坐标。"""
    vertices, triangles = [], []
    for obj in objects:
        if obj.type != "MESH":
            continue
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        triangles.extend(tuple(offset + v for v in face.vertices) for face in obj.data.polygons)
    return BVHTree.FromPolygons(vertices, triangles)


def surface_at(tree, point, direction, axis):
    """返回沿指定方向碰到的第一个表面坐标。"""

    def axes(v):
        return Vector((v[0], -v[2], v[1]))

    point, _, _, _ = tree.ray_cast(axes(point), axes(direction))
    return None if point is None else (point.x, point.z, -point.y)[axis]


def check_stonework():
    """在炉前、柜前和窗墙采样，核对石面凹凸和连续砂浆。"""
    def check_field(stone_name, joint_name, samples, direction, axis):
        stone = mesh_tree([bpy.data.objects[stone_name]])
        joint = mesh_tree([bpy.data.objects[joint_name]])
        stone_faces, mortar = [], []
        recess = []
        for point in samples:
            outer = surface_at(stone, point, direction, axis)
            bed = surface_at(joint, point, direction, axis)
            assert bed is not None, (joint_name, point)
            if outer is None or (outer - bed) * direction[axis] >= 0:
                mortar.append(bed)
                continue
            stone_faces.append(outer)
            recess.append((bed - outer) * direction[axis])
        assert len(stone_faces) > len(mortar) * 5 and len(mortar) > 4, (stone_name, len(stone_faces), len(mortar))
        assert 0.003 < sum(recess) / len(recess) < 0.022, stone_name
        return {
            "stoneSamples": len(stone_faces),
            "visibleMortarSamples": len(mortar),
            "meanJointRecessMillimeters": round(1000 * sum(recess) / len(recess), 1),
            "stoneSurfaceSpanMillimeters": round(1000 * (max(stone_faces) - min(stone_faces)), 1),
        }

    floor = check_field(
        "room_shell_floor-flags", "room_shell_floor-joint",
        ((x / 37, 0.08, z / 37) for x in range(-104, 104, 2) for z in range(25, 122, 2)),
        (0, -1, 0), 1,
    )
    window = check_field(
        "window_dressed_stone_wall-freestone", "window_dressed_stone_wall-joint",
        ((x / 37, y / 37, -0.76) for x in range(57, 112) for y in range(48, 101)),
        (0, 0, -1), 2,
    )
    side = check_field(
        "room_shell_wall-freestone", "room_shell_wall-joint",
        ((2.83, y / 37, z / 37) for y in range(2, 35) for z in range(27, 118, 2)),
        (1, 0, 0), 0,
    )
    assert 5 < floor["stoneSurfaceSpanMillimeters"] < 22
    return {"flagstones": floor, "windowMasonry": window, "sideWallMasonry": side}


def check_hearth_base(body):
    """测量炉口净空、石槛厚度和砖缝内的实体砂浆。"""
    parent = bpy.data.objects["range_masonry"]
    range_tree = mesh_tree(parent.children_recursive)
    sill = mesh_tree([bpy.data.objects["range_masonry_炉口烟熏石槛"]])
    mortar = mesh_tree([bpy.data.objects["range_masonry_炉座灰米色砂浆"]])
    brick = mesh_tree([bpy.data.objects["range_masonry_炉座红陶烧砖"]])
    recesses, sill_heights, sill_thicknesses, clearances = [], [], [], []
    for sign in (-1, 1):
        for i in range(4):
            for x in (0.790, 0.942):
                y = 0.074 + i * 0.076
                front = (0, 0, -1)
                joint = surface_at(mortar, (x * sign, y, 0.8), front, 2)
                face = surface_at(brick, (x * sign, y - 0.038, 0.8), front, 2)
                assert joint and face and 0.003 < face - joint < 0.012, (sign, y, face, joint)
                assert surface_at(brick, (x * sign, y, 0.8), front, 2) is None, (sign, y)
                recesses.append(face - joint)
        for row, x in ((0, 0.860), (2, 0.890), (3, 0.827)):
            y = 0.036 + row * 0.076
            joint = surface_at(mortar, (x * sign, y, 0.8), (0, 0, -1), 2)
            rear = surface_at(brick, (x * sign, y, 0.8), (0, 0, -1), 2)
            assert joint and joint > 0.587 and (rear is None or rear < joint - 0.03), (sign, y, joint, rear)
        x = sign * 0.995
        for y in (0.510, 0.628, 0.745):
            closure = surface_at(range_tree, (x, y, 0.8), (0, 0, -1), 2)
            assert closure and closure > 0.556, (x, y, closure)
    for x in (-0.89, -0.462, 0, 0.461, 0.89):
        top = surface_at(sill, (x, 0.495, 0.608), (0, -1, 0), 1)
        bottom = surface_at(sill, (x, 0.370, 0.608), (0, 1, 0), 1)
        assert top and bottom and 0.065 < top - bottom < 0.083 and top < 0.457, (x, top, bottom)
        sill_heights.append(top)
        sill_thicknesses.append(top - bottom)
    for x in (-0.709, -0.212, 0.225, 0.712):
        assert surface_at(sill, (x, 0.487, 0.606), (0, -1, 0), 1) is None, x
        bed = surface_at(mortar, (x, 0.487, 0.606), (0, -1, 0), 1)
        assert bed and 0.440 < bed < 0.452, (x, bed)
    for x, bottom in ((-0.462, 0.466), (0.461, 0.469)):
        top = surface_at(sill, (x, 0.50, 0.587), (0, -1, 0), 1)
        assert top and top < bottom - 0.009, (x, top)
        clearances.append(bottom - top)
        for offset in (-0.10, 0, 0.10):
            for y in (0.51, 0.59, 0.67):
                ray = (x + offset, y, 0.71)
                old = surface_at(body, ray, (0, 0, -1), 2)
                new = surface_at(range_tree, ray, (0, 0, -1), 2)
                assert old and new and new < 0.25 and abs(new - old) < 0.001, (ray, old, new)
    front = surface_at(sill, (0, 0.406, 0.8), (0, 0, -1), 2)
    assert front and 0.625 < front < 0.639
    return {
        "brickMortarRecessMillimeters": [round(min(recesses) * 1000, 1), round(max(recesses) * 1000, 1)],
        "sillTopMillimeters": [round(min(sill_heights) * 1000, 1), round(max(sill_heights) * 1000, 1)],
        "sillThicknessMillimeters": [round(min(sill_thicknesses) * 1000, 1), round(max(sill_thicknesses) * 1000, 1)],
        "sillBelowOpeningsMillimeters": [round(value * 1000, 1) for value in clearances],
        "sillFrontMeters": round(front, 3),
        "clearOpeningSamples": 18,
    }


def check_worktop_props():
    """核对窗台盆栽、烛台灯芯与右案砧板的位置。"""
    plant = bpy.data.objects["窗台垂叶香草"]
    points = [plant.matrix_world @ v.co for v in plant.data.vertices]
    scene_wood = mesh_tree([bpy.data.objects["scene_environment_旧橡木"]])
    assert not mesh_tree([plant]).overlap(scene_wood), "窗台香草与窗框相交"
    bottom, top = min(v.z for v in points), max(v.z for v in points)
    assert 0.62 < max(v.x for v in points) - min(v.x for v in points) < 0.68
    assert 1.805 < top < 1.845 and 1.305 < bottom < 1.306
    for point in points:
        if point.z < bottom + 0.008:
            sill = surface_at(scene_wood, (point.x, point.z + 0.004, -point.y), (0, -1, 0), 1)
            assert sill and 0 < point.z - sill < 0.010, (point, sill)
    wall = mesh_tree([bpy.data.objects["window_dressed_stone_" + n] for n in ("wall-freestone", "wall-joint")])
    wicks = {}
    contacts = {}
    for side, name in (("left", "左墙铁烛托"), ("right", "右墙铁烛托")):
        wick = bpy.data.objects["candle_wick_" + side].matrix_world.translation
        holder = bpy.data.objects[name]
        lamp = mesh_tree([holder])
        flame = (wick.x, wick.z, -wick.y)
        tip = surface_at(lamp, flame, (0, -1, 0), 1)
        assert -0.65 < flame[2] < -0.61 and tip and 0.002 < wick.z - tip < 0.004, (side, wick, tip)
        wicks[side] = [round(v, 4) for v in flame]
        fastenings = []
        for vertex in holder.data.vertices:
            point = holder.matrix_world @ vertex.co
            if -point.y < -0.882:
                stone = surface_at(wall, (point.x, point.z, -0.84), (0, 0, -1), 2)
                if stone:
                    fastenings.append(stone + point.y)
        assert fastenings and 0.001 < max(fastenings) < 0.022, (side, fastenings[:3])
        contacts[side] = round(max(fastenings) * 1000, 1)
    oak = mesh_tree([bpy.data.objects["scene_worktop_旧橡木"]])
    for name in ("pick_tomato", "pick_greens"):
        tray = bpy.data.objects[name].matrix_world.translation
        top = surface_at(oak, (tray.x, 0.98, -tray.y), (0, -1, 0), 1)
        assert top and abs(top - 0.944) < 0.0005 and abs(top - tray.z) < 0.0005, (name, tray, top)
    assert surface_at(oak, (1.78, 0.921, 0.15), (0, 0, -1), 2) < -0.045
    return {
        "herbTopMeters": round(max(v.z for v in points), 3),
        "candleWicks": wicks,
        "sconceBackingContactMillimeters": contacts,
        "boardTopMeters": 0.944,
    }


def check_side_cabinet_posts():
    """测量两侧木柜的踢脚横框缩进柜柱的距离。"""
    cabinet = mesh_tree([bpy.data.objects["side_cabinets_timber"]])
    gaps = {}
    for side, sign in (("left", -1), ("right", 1)):
        direction = (sign, 0, 0)
        faces = [surface_at(cabinet, (sign * 2.30, 0.102, depth), direction, 0)
                 for depth in (0.67, 1.40, 2.13)]
        rail = surface_at(cabinet, (sign * 2.30, 0.102, 1.03), direction, 0)
        assert rail is not None and all(face is not None for face in faces), side
        recesses = [(rail - face) * sign for face in faces]
        assert all(0.004 < depth < 0.006 for depth in recesses), (side, recesses)
        gaps[side] = [round(depth * 1000, 1) for depth in recesses]
    return gaps


stone = mesh_tree([obj for obj in bpy.context.scene.objects if obj.get("tripo_asset") == "room-masonry"])
front = surface_at(stone, (0, 0.64, 1.0), (0, 0, -1), 2)
top = surface_at(stone, (0, 1.4, -0.02), (0, -1, 0), 1)
hearth_base = check_hearth_base(stone)
stonework = check_stonework()
bpy.ops.import_scene.gltf(filepath=str(ROOT / "public/models/kitchen.glb"))
bpy.context.view_layer.update()
iron = mesh_tree([
    obj for obj in bpy.data.objects["stove_hearth"].children_recursive
    if obj.type == "MESH" and any(mat.name.startswith("黑铁锅外壁") for mat in obj.data.materials)
])
depths = {}
for pot, shape in COOKWARE.items():
    x, _, z = shape["origin"]
    fire = front - surface_at(stone, (x, 0.64, 1.0), (0, 0, -1), 2)
    opening = top - surface_at(stone, (x, 1.4, z), (0, -1, 0), 1)
    assert fire > 0.25 and opening > 0.06, (pot, fire, opening)
    legs = mesh_tree(bpy.data.objects["stove_support_" + pot].children_recursive)
    vessel = mesh_tree(bpy.data.objects["pot_" + pot].children_recursive)
    overlaps = []
    for i in range(3):
        angle = math.pi / 6 + i * math.tau / 3
        ca, sa = math.cos(angle), math.sin(angle)
        mount_x, mount_z = x + ca * 0.308, z + sa * 0.308
        stone_y = surface_at(stone, (mount_x, 1.3, mount_z), (0, -1, 0), 1)
        outer_bottom = surface_at(legs, (mount_x, 0.88, mount_z), (0, 1, 0), 1)
        outer_top = surface_at(legs, (mount_x, 1.3, mount_z), (0, -1, 0), 1)
        assert outer_bottom < stone_y < outer_top, (pot, i, outer_bottom, stone_y, outer_top)

        contact_x, contact_z = x + ca * 0.182, z + sa * 0.182
        pot_bottom = surface_at(vessel, (contact_x, 0.88, contact_z), (0, 1, 0), 1)
        pot_inside = surface_at(vessel, (contact_x, 1.3, contact_z), (0, -1, 0), 1)
        inner_top = surface_at(legs, (contact_x, 1.3, contact_z), (0, -1, 0), 1)
        overlap = inner_top - pot_bottom
        assert 0.001 < overlap < 0.012 and inner_top < pot_inside, (pot, i, overlap, pot_inside)
        overlaps.append(round(overlap * 1000, 1))

        between = angle + math.pi / 3
        ring_x, ring_z = x + math.cos(between) * 0.274, z + math.sin(between) * 0.274
        assert surface_at(iron, (ring_x, 1.3, ring_z), (0, -1, 0), 1) is None, (pot, i)
    depths[pot] = {
        "fireboxDepthMeters": round(fire, 3),
        "hobDepthMeters": round(opening, 3),
        "supportsTouchStone": 3,
        "supportOverlapMillimeters": overlaps,
    }
fit = check_fit()
cabinet_post_recesses = check_side_cabinet_posts()
props = check_worktop_props()
lighting = json.loads((ROOT / "src/scene/daylight.json").read_text())
light_data = (ROOT / "src/scene/daylight.bin").read_bytes()
nx, ny, nz = lighting["resolution"]
assert len(light_data) == (nx * ny * (nz + 2) * 7 + 256 * 128) * 8


def indirect_light(point):
    """从最近探针的零阶系数读出平均间接照度，用来对照窗边与遮蔽处的明暗。"""
    x, y, z = [int((p - lo) / (hi - lo) * n) for p, lo, hi, n in
               zip(point, lighting["min"], lighting["max"], lighting["resolution"])]
    index = ((z + 1) * ny + y) * nx + x
    rgb = struct.unpack_from("<3e", light_data, index * 8)
    return round(sum(rgb) * 0.886227 / 3, 4)


light_samples = {"window": indirect_light((0, 2, -0.72)), "underRoof": indirect_light((2.91, 2.95, 2.6)),
                 "unlitFirebox": indirect_light((0.48, 0.58, 0.37))}
assert light_samples["window"] > 3 * max(light_samples["underRoof"], light_samples["unlitFirebox"]), light_samples
source = ROOT / "art/hearth-interior.blend"
bpy.ops.wm.open_mainfile(filepath=str(source))
editable = sum(obj.type == "MESH" for obj in bpy.context.scene.objects)
assert editable > 180 and bpy.data.objects.get("range_masonry")
blender = "blender --background --factory-startup --python-exit-code 1 --python"
baseline = "45d167d8b4c92eec89e0c4ce8e8f5532fee3c057"
baseline_path = "/tmp/window-wok-baseline-45d167d8"
report = {
    "glbBytes": len(raw),
    "mainKitchenGlbBytes": (ROOT / "public/models/kitchen.glb").stat().st_size,
    "triangles": triangles,
    "embeddedImages": len(document["images"]),
    "editableMeshes": editable,
    "tripoInstances": dict(sorted(materials.items())),
    "openings": depths,
    "hearthBase": hearth_base,
    "stonework": stonework,
    "worktopProps": props,
    "roomFit": fit,
    "sideCabinetRailRecessMillimeters": cabinet_post_recesses,
    "meanIndirectIrradiance": light_samples,
    "rebuild": {
        "blender": bpy.app.version_string,
        "daylightBaselineCommit": baseline,
        "commands": [
            "python3 art/prepare_surfaces.py",
            f"{blender} art/build_kitchen.py",
            f"{blender} art/build_hearth_interior.py",
            f"{blender} art/bake_daylight.py",
            f"{blender} art/check_interior.py",
            f"git show {baseline}:src/scene/daylight.bin > {baseline_path}.bin",
            f"git show {baseline}:src/scene/daylight.json > {baseline_path}.json",
            f"python3 art/check_daylight.py {baseline_path}.bin --baseline-config {baseline_path}.json",
        ],
    },
}
(ROOT / "art/interior-check.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n"
)
print(json.dumps(report, ensure_ascii=False))
