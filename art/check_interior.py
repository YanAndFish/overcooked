"""在 Blender 中读取游戏导出的网格和材质，检查实际炉膛及锅口深度。"""

import json
import struct
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "public/models/hearth-interior.glb"
raw = path.read_bytes()
length = struct.unpack_from("<I", raw, 12)[0]
document = json.loads(raw[20 : 20 + length])
assert all("bufferView" in image for image in document["images"])
expected = {p.stem for p in (ROOT / "art/tripo").glob("room-*.glb")}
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
assert set(materials) == expected and len(materials) == 11, materials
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
mesh = next(
    obj for obj in bpy.context.scene.objects if obj.get("tripo_asset") == "room-masonry"
)
vertices = [mesh.matrix_world @ p.co for p in mesh.data.vertices]
tree = BVHTree.FromPolygons(vertices, [tuple(p.vertices) for p in mesh.data.polygons])


def surface_at(point, direction, axis):
    """返回与炉体第一次相交的游戏坐标。"""

    def axes(v):
        return Vector((v[0], -v[2], v[1]))

    point, _, _, _ = tree.ray_cast(axes(point), axes(direction))
    assert point is not None, "射线没有击中石灶"
    return (point.x, point.z, -point.y)[axis]


front = surface_at((0, 0.64, 1.0), (0, 0, -1), 2)
top = surface_at((0, 1.4, -0.02), (0, -1, 0), 1)
depths = {}
for pot, x, z in [("wok", -0.42, 0.02), ("stockpot", 0.43, -0.13)]:
    fire = front - surface_at((x, 0.64, 1.0), (0, 0, -1), 2)
    opening = top - surface_at((x, 1.4, z), (0, -1, 0), 1)
    assert fire > 0.25 and opening > 0.06, (pot, fire, opening)
    depths[pot] = {
        "fireboxDepthMeters": round(fire, 3),
        "hobDepthMeters": round(opening, 3),
    }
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
}
(ROOT / "art/interior-check.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n"
)
print(json.dumps(report, ensure_ascii=False))
