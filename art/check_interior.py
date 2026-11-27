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


stone = mesh_tree([obj for obj in bpy.context.scene.objects if obj.get("tripo_asset") == "room-masonry"])
front = surface_at(stone, (0, 0.64, 1.0), (0, 0, -1), 2)
top = surface_at(stone, (0, 1.4, -0.02), (0, -1, 0), 1)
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
report = {
    "glbBytes": len(raw),
    "triangles": triangles,
    "embeddedImages": len(document["images"]),
    "editableMeshes": editable,
    "tripoInstances": dict(sorted(materials.items())),
    "openings": depths,
    "roomFit": fit,
    "meanIndirectIrradiance": light_samples,
}
(ROOT / "art/interior-check.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n"
)
print(json.dumps(report, ensure_ascii=False))
