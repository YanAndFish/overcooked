"""追踪穿过格窗的天空光与木石间的漫反射，同时记录铁锅所在位置看到的环境。"""

import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT / "src/scene/daylight.json").read_text())
SUN = Vector(SETTINGS["sunDirection"]).normalized()
MINIMUM, MAXIMUM = np.array(SETTINGS["min"]), np.array(SETTINGS["max"])
NX, NY, NZ = SETTINGS["resolution"]
WINDOW = [Vector((x, y, -1.23)) for x in (-1.43, -0.13, 0.8) for y in (1.71, 2.35)]
SKY = (1.85, 2.00, 2.10)


def scene_tree():
    """把发布的静物变换到游戏坐标，记录每个三角形的漫反射底色。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for part in ("kitchen", "hearth-interior"):
        bpy.ops.import_scene.gltf(filepath=str(ROOT / f"public/models/{part}.glb"))
    vertices, triangles, surface_ids, colors = [], [], [], []
    mat_indices = {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        names = set()
        parent = obj
        while parent:
            names.add(parent.name)
            parent = parent.parent
        if any(n.startswith(("pick_", "tool_", "serve_", "food_")) for n in names):
            continue
        if "stove_hearth" in names and any(s in obj.name for s in ("风化砂岩", "受烟熏", "烧旧红砖", "深色石缝")):
            continue
        mesh = obj.data
        start = len(vertices)
        for vertex in mesh.vertices:
            v = obj.matrix_world @ vertex.co
            vertices.append((v.x, v.z, -v.y))
        slots = []
        for mat in mesh.materials:
            if mat not in mat_indices:
                color = (0.24, 0.18, 0.11)
                if mat and mat.use_nodes:
                    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                    if bsdf:
                        base = bsdf.inputs["Base Color"]
                        if base.is_linked:
                            # 用整张原色图的平均反射率计算反弹光，玻璃、铁面单独限制漫反射。
                            node = base.links[0].from_node
                            if node.type == "TEX_IMAGE" and node.image:
                                img = node.image
                                pixels = np.empty(len(img.pixels), dtype=np.float32)
                                img.pixels.foreach_get(pixels)
                                color = tuple(pixels.reshape(-1, 4)[::29, :3].mean(axis=0))
                        else:
                            color = tuple(base.default_value[:3])
                        metal = bsdf.inputs["Metallic"].default_value
                        if not bsdf.inputs["Metallic"].is_linked:
                            color = tuple(c * (1 - metal * 0.9) for c in color)
                mat_indices[mat] = len(colors)
                colors.append(tuple(float(np.clip(c, 0.012, 0.86)) for c in color))
            slots.append(mat_indices[mat])
        mesh.calc_loop_triangles()
        for tri in mesh.loop_triangles:
            triangles.append(tuple(start + i for i in tri.vertices))
            surface_ids.append(slots[tri.material_index] if slots else 0)
    return BVHTree.FromPolygons(vertices, triangles, all_triangles=True), surface_ids, colors


def sample_directions(count):
    """均匀采样球面，返回每条入射方向和对应的二阶球谐基函数。"""
    directions, weights = [], []
    for i in range(count):
        y = (i + 0.5) * 2 / count - 1
        radius = math.sqrt(1 - y * y)
        angle = i * 2.399963229728653
        x, z = radius * math.cos(angle), radius * math.sin(angle)
        directions.append(Vector((x, y, z)))
        weights.append((0.282095, 0.488603*y, 0.488603*z, 0.488603*x,
                        1.092548*x*y, 1.092548*y*z, 0.315392*(3*z*z-1),
                        1.092548*x*z, 0.546274*(x*x-y*y)))
    return directions, np.array(weights).T * (math.tau * 2 / count)


def bake():
    """在房间内记录可见天空与被照亮的物体，将照明写成可离线复用的半精度纹理。"""
    tree, surface_ids, colors = scene_tree()
    directions, weights = sample_directions(144)
    sunlight = tuple(((int(SETTINGS["sunColor"][s:s+2], 16) / 255 + 0.055) / 1.055) ** 2.4
                     * SETTINGS["sunIntensity"] / math.pi for s in (1, 3, 5))
    # 记录每条射线命中的面片。计算第二次反弹时可以复用这些交点。
    cache, patches = {}, []
    palette = [(0.007,) * 3]
    for direction in directions:
        brightness = 0.68 + 0.32 * max(0, direction.y)
        palette.append(tuple(c * brightness for c in SKY))
    hit_cells = np.empty((NZ, NY, NX, len(directions)), dtype=np.int32)

    def outgoing(point, normal, surface):
        key = (*[round(v * 8) for v in point], *[round(n * 5) for n in normal], surface)
        if key in cache:
            return cache[key]
        origin = point + normal * 0.004
        sun_cos = max(0.0, normal.dot(SUN))
        if sun_cos and tree.ray_cast(origin, SUN, 25)[0] is not None:
            sun_cos = 0
        if point.z < -1.18:
            sky = 0.27 + 0.29 * max(0, normal.y)
        else:
            sky = 0.025
            for target in WINDOW:
                delta = target - origin
                distance = delta.length
                delta.normalize()
                cosine = normal.dot(delta)
                if cosine <= 0 or delta.z >= 0:
                    continue
                if tree.ray_cast(origin, delta, distance)[0] is None:
                    sky += 4.25 / len(WINDOW) * cosine * -delta.z / (math.pi * distance * distance + 1.2)
        index = len(palette)
        direct = tuple(s * sun_cos for s in sunlight)
        color = colors[surface]
        palette.append(tuple(c * (light + ambient * sky) for c, light, ambient in zip(color, direct, SKY)))
        patches.append((tuple(point), tuple(normal), color, direct))
        cache[key] = index
        return index

    atlas = np.zeros((NZ, NY, NX, 28), dtype=np.float32)
    size = (MAXIMUM - MINIMUM) / (NX, NY, NZ)
    for z in range(NZ):
        for y in range(NY):
            for x in range(NX):
                origin = Vector(MINIMUM + (np.array((x, y, z)) + 0.5) * size)
                for i, direction in enumerate(directions):
                    hit, normal, face, _ = tree.ray_cast(origin, direction, 26)
                    if face is None:
                        index = i + 1
                    elif normal.dot(direction) < 0:
                        index = outgoing(hit, normal, surface_ids[face])
                    else:
                        index = 0
                    hit_cells[z, y, x, i] = index

    radiance = np.array(palette, dtype=np.float32)
    basis = weights.astype(np.float32)

    def project():
        """将入射光投影到九个球谐系数，供任意朝向的物体取样。"""
        for z in range(NZ):
            values = np.einsum("kn,yxnc->yxkc", basis, radiance[hit_cells[z]], optimize=True)
            atlas[z, :, :, :27] = values.reshape(NY, NX, 27)

    project()
    points, normals, albedos, direct = np.array(patches, dtype=np.float32).transpose(1, 0, 2)
    coords = np.clip((points - MINIMUM) / size + normals * 0.55 - 0.5, 0, np.array((NX, NY, NZ)) - 1.001)
    lower = coords.astype(np.int32)
    offset = coords - lower
    sh = np.zeros((len(points), 27), dtype=np.float32)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                x, y, z = (lower + (dx, dy, dz)).T
                weight = np.where((dx, dy, dz), offset, 1.0 - offset).prod(axis=1)
                sh += atlas[z, y, x, :27] * weight[:, None]
    x, y, z = normals.T
    lobes = np.stack((np.full_like(x, 0.886227), 1.023328*y, 1.023328*z, 1.023328*x,
                      0.858086*x*y, 0.858086*y*z, 0.743125*z*z-0.247708,
                      0.858086*x*z, 0.429043*(x*x-y*y)), axis=1)
    incoming = np.einsum("ik,ikc->ic", lobes, sh.reshape(-1, 9, 3)) / math.pi
    inside = ((points >= MINIMUM) & (points <= MAXIMUM)).all(axis=1)
    surface_radiance = radiance[len(directions)+1:]
    surface_radiance[inside] = (albedos * (direct + np.maximum(incoming, 0.015)))[inside]
    project()
    packed = np.moveaxis(atlas.reshape(NZ, NY, NX, 7, 4), 3, 0)
    packed = np.pad(packed, ((0, 0), (1, 1), (0, 0), (0, 0), (0, 0)), mode="edge")
    # 从两锅之间采样反射环境。图片只参与材质反光，玩家能看到的景物来自网格。
    height, width = 128, 256
    reflection = np.ones((height, width, 4), dtype=np.float32)
    eye = Vector((0, 1.125, 0.11))
    for row in range(height):
        latitude = ((row + 0.5) / height - 0.5) * math.pi
        for col in range(width):
            azimuth = ((col + 0.5) / width - 0.5) * math.tau
            direction = Vector((math.cos(latitude) * math.cos(azimuth), math.sin(latitude),
                                math.cos(latitude) * math.sin(azimuth)))
            hit, normal, face, _ = tree.ray_cast(eye, direction, 26)
            if face is None:
                reflection[row, col, :3] = np.asarray(SKY) * (0.68 + 0.32 * max(0, direction.y))
            elif normal.dot(direction) < 0:
                index = outgoing(hit, normal, surface_ids[face])
                reflection[row, col, :3] = radiance[index] if index < len(radiance) else palette[index]
            else:
                reflection[row, col, :3] = 0.007
    with (ROOT / "src/scene/daylight.bin").open("wb") as file:
        packed.astype("<f2").tofile(file)
        reflection.astype("<f2").tofile(file)
    print(f"已烘焙 {NX * NY * NZ:,} 个探针，采样 {len(directions)} 个方向。", flush=True)


if __name__ == "__main__":
    bake()
