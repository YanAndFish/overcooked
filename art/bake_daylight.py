"""将窗外天空、直射阳光和多次漫反射烘焙成室内探针和锅具反射环境。"""

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "art"))
from daylight_surfaces import diffuse_colors, image_pixels, linear_srgb, sample_image

SETTINGS = json.loads((ROOT / "src/scene/daylight.json").read_text())
SUN = Vector(SETTINGS["sunDirection"]).normalized()
MINIMUM, MAXIMUM = np.array(SETTINGS["min"]), np.array(SETTINGS["max"])
NX, NY, NZ = SETTINGS["resolution"]
SKY_RADIANCE = 5.3
SKY_CHROMA = 0.34
SKY_WHITE = np.array((1.07, 1.0, 0.88), dtype=np.float32)
BOUNCES = 4
WINDOW_WIDTH, WINDOW_HEIGHT = 3.15, 1.30
WINDOW = [
    Vector((-0.185 + (x - 2.5 + 0.25 * (y % 2 - 0.5)) * WINDOW_WIDTH / 6,
            1.98 + (y - 1.5) * WINDOW_HEIGHT / 4, -1.14))
    for y in range(4) for x in range(6)
]


def scene_tree():
    """把静态表面变换到游戏坐标，并为射线交点准备量化后的漫反射色。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for part in ("kitchen", "hearth-interior"):
        bpy.ops.import_scene.gltf(filepath=str(ROOT / f"public/models/{part}.glb"))
    vertices, triangles, colors = [], [], []
    images, mesh_colors = {}, {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        names = set()
        parent = obj
        while parent:
            names.add(parent.name)
            parent = parent.parent
        if any(n.startswith(("pick_", "tool_", "serve_", "food_", "pot_")) for n in names):
            continue
        if "stove_hearth" in names and any(s in obj.name for s in ("风化砂岩", "受烟熏", "烧旧红砖", "深色石缝")):
            continue
        mesh = obj.data
        start = len(vertices)
        for vertex in mesh.vertices:
            v = obj.matrix_world @ vertex.co
            vertices.append((v.x, v.z, -v.y))
        mesh.calc_loop_triangles()
        triangles.extend(tuple(start + i for i in tri.vertices) for tri in mesh.loop_triangles)
        if mesh not in mesh_colors:
            mesh_colors[mesh] = diffuse_colors(mesh, images)
        colors.append(mesh_colors[mesh])
    # 每个通道保留 64 个反射率档位，邻近位置和颜色的交点可以共用采光结果。
    channels = np.round(np.concatenate(colors) * 63).astype(np.int32)
    keys = channels @ (4096, 64, 1)
    palette, face_colors = np.unique(keys, return_inverse=True)
    rgb = np.stack((palette // 4096, palette // 64 % 64, palette % 64), axis=1) / 63.0
    print(f"静态表面共 {len(triangles):,} 个三角形、{len(rgb):,} 种采样底色。", flush=True)
    return BVHTree.FromPolygons(vertices, triangles, all_triangles=True), face_colors.tolist(), rgb


def sky_radiance(image, directions):
    """按 Three.js 的等距柱状坐标取样，用较中性的白点校准室内天光。"""
    x, y, z = np.asarray(directions).T
    uv = np.column_stack((0.5 + np.arctan2(z, x) / math.tau, 0.5 + np.arcsin(y.clip(-1, 1)) / math.pi))
    rgb = sample_image(image, uv, wrap_y="EXTEND")
    # 保留天空和云之间的亮度变化，蓝色天空在窗户与粗糙石材上有不同的饱和程度。
    luminance = rgb @ np.array((0.2126, 0.7152, 0.0722), dtype=np.float32)
    return SKY_RADIANCE * (rgb * SKY_CHROMA + luminance[:, None] * SKY_WHITE * (1 - SKY_CHROMA))


def sample_directions(count):
    """用等面积分布采样球面，并返回相应的球谐投影权重。"""
    directions, weights = [], []
    for i in range(count):
        y = (i + 0.5) * 2 / count - 1
        radius = math.sqrt(1 - y * y)
        angle = i * 2.399963229728653
        x, z = radius * math.cos(angle), radius * math.sin(angle)
        directions.append(Vector((x, y, z)))
        weights.append((0.282095, 0.488603*y, 0.488603*z, 0.488603*x,
                        1.092548*x*y, 1.092548*y*z, 0.315392*(3*z*z-1), 1.092548*x*z, 0.546274*(x*x-y*y)))
    return directions, np.asarray(weights, dtype=np.float32).T * (4 * math.pi / count)


def first_bounce(tree, points, normals, albedos, sky):
    """计算太阳和可见天空在各个木石表面产生的第一轮漫反射。"""
    channels = np.array([int(SETTINGS["sunColor"][i:i + 2], 16) / 255 for i in (1, 3, 5)])
    sunlight = linear_srgb(channels) * (SETTINGS["sunIntensity"] / math.pi)
    outdoor_directions, _ = sample_directions(32)
    outdoor_colors = sky_radiance(sky, outdoor_directions) * (4 / len(outdoor_directions))
    window_area = WINDOW_WIDTH * WINDOW_HEIGHT / (math.pi * len(WINDOW))
    result = np.empty_like(albedos)
    for i, (point, normal) in enumerate(zip(points, normals)):
        point, normal = Vector(point), Vector(normal)
        origin = point + normal * 0.004
        sun_cos = normal.dot(SUN)
        power = sunlight * sun_cos if sun_cos > 0 and tree.ray_cast(origin, SUN, 30)[0] is None else np.zeros(3)
        if point.z < -1.12:
            for direction, radiance in zip(outdoor_directions, outdoor_colors):
                cosine = normal.dot(direction)
                if cosine > 0 and tree.ray_cast(origin, direction, 30)[0] is None:
                    power += radiance * cosine
        else:
            visible, weights = [], []
            for target in WINDOW:
                direction = target - origin
                distance = direction.length
                if distance <= 0.02 or direction.z >= 0:
                    continue
                direction /= distance
                cosine = normal.dot(direction)
                if cosine > 0 and tree.ray_cast(origin, direction, 30)[0] is None:
                    visible.append(direction)
                    weights.append(cosine * -direction.z * window_area / distance ** 2)
            if visible:
                # 近处的窗格至多覆盖表面对着窗户的半球。
                power += np.asarray(weights) @ sky_radiance(sky, visible) / max(1, sum(weights))
        result[i] = power * albedos[i]
    return result


def reflection_rays(tree, lookup, sky):
    """从两口锅之间记录实际室内表面和穿过窗格的晴空。"""
    width, height = 256, 128
    eye = Vector((0, 1.125, 0.11))
    hits = np.zeros((height, width), dtype=np.int32)
    reflection = np.ones((height, width, 4), dtype=np.float32)
    for row in range(height):
        latitude = ((row + 0.5) / height - 0.5) * math.pi
        directions = [
            Vector((math.cos(latitude) * math.cos(azimuth), math.sin(latitude), math.cos(latitude) * math.sin(azimuth)))
            for azimuth in ((col + 0.5) / width * math.tau - math.pi for col in range(width))
        ]
        reflection[row, :, :3] = sky_radiance(sky, directions)
        for col, direction in enumerate(directions):
            hit, normal, face, _ = tree.ray_cast(eye, direction, 30)
            if face is not None:
                hits[row, col] = lookup(hit, normal, face) if normal.dot(direction) < 0 else 0
            else:
                hits[row, col] = -1
    return reflection, hits


def room_transport(tree, patches, lookup):
    """从室内表面沿余弦分布取样，记录真实可见的间接反射路径。"""
    indices = [
        i for i, (p, _, _) in enumerate(patches)
        if -3.21 < p[0] < 3.21 and 0 < p[1] < 3.37 and -1.105 < p[2] < 3.39
    ]
    count = 12
    hemisphere = []
    for i in range(count):
        t = (i + 0.5) / count
        azimuth = i * 2.399963229728653
        hemisphere.append((math.sqrt(t) * math.cos(azimuth), math.sqrt(t) * math.sin(azimuth), math.sqrt(1 - t)))
    hits = np.zeros((len(indices), count), dtype=np.int32)
    for row, index in enumerate(indices):
        point, normal, _ = patches[index]
        normal = Vector(normal)
        tangent = normal.cross(Vector((0, 1, 0)) if abs(normal.y) < 0.85 else Vector((1, 0, 0))).normalized()
        bitangent = normal.cross(tangent)
        origin = Vector(point) + normal * 0.008
        for col, (x, y, z) in enumerate(hemisphere):
            direction = tangent * x + bitangent * y + normal * z
            hit, facing, face, _ = tree.ray_cast(origin, direction, 30)
            if face is not None and facing.dot(direction) < 0:
                hits[row, col] = lookup(hit, facing, face)
    return indices, hits


def expose_room_bounce(atlas, reflected, size):
    """轻抬木石的中间阴影，保留格窗高光与炉膛深处的黑位。"""
    axes = [
        lo + (np.arange(count, dtype=np.float32) + 0.5) * step
        for lo, count, step in zip(MINIMUM, (NX, NY, NZ), size)
    ]
    x = axes[0][None, None, :]
    y = axes[1][None, :, None]
    z = axes[2][:, None, None]

    def feather(value):
        """在房间边缘平滑回到实测曝光，避免窗内外相接时出现色带。"""
        value = np.clip(value, 0, 1)
        return value * value * (3 - 2 * value)

    inside = (feather((z + 1.10) / 0.33) * feather((3.28 - np.abs(x)) / 0.28)
              * feather((y + 0.04) / 0.25) * feather((3.37 - y) / 0.28))
    level = np.maximum(0, atlas[..., :3].mean(axis=-1) * 0.886227)
    toe = (1 - np.exp(-np.maximum(level - 0.006, 0) / 0.023)) ** 1.25
    shoulder = np.exp(-(level / 0.122) ** 1.34)
    correction = (6.5 * inside * toe * shoulder)[..., None, None]
    # 只调整由木石反射的光。直接从窗外进入的天光保留自身的颜色。
    reflected_rgb = reflected[..., :27].reshape(NZ, NY, NX, 9, 3)
    added = reflected_rgb * correction * np.array((1.09, 1.0, 0.86), dtype=np.float32)
    atlas[..., :27] += added.reshape(NZ, NY, NX, 27)


def bake():
    """计算四轮表面反弹，并输出运行时直接读取的半精度光照数据。"""
    tree, face_colors, colors = scene_tree()
    sky = image_pixels(bpy.data.images.load(str(ROOT / "src/scene/courtyard-sky.jpg")))
    directions, basis = sample_directions(144)
    first_surface = len(directions) + 1
    cache, patches = {}, []

    def lookup(point, normal, face):
        """把位置、朝向和底色相近的射线交点指向同一份表面采光数据。"""
        color = face_colors[face]
        key = (round(point.x * 8), round(point.y * 8), round(point.z * 8),
               round(normal.x * 5), round(normal.y * 5), round(normal.z * 5), color)
        index = cache.get(key, 0)
        if not index:
            index = first_surface + len(patches)
            patches.append((tuple(point), tuple(normal), colors[color]))
            cache[key] = index
        return index

    size = (MAXIMUM - MINIMUM) / (NX, NY, NZ)
    cells = np.empty((NZ, NY, NX, len(directions)), dtype=np.int32)
    for z in range(NZ):
        for y in range(NY):
            for x in range(NX):
                origin = Vector(MINIMUM + (np.array((x, y, z)) + 0.5) * size)
                for i, direction in enumerate(directions):
                    hit, normal, face, _ = tree.ray_cast(origin, direction, 30)
                    if face is None:
                        cells[z, y, x, i] = i + 1
                    else:
                        cells[z, y, x, i] = lookup(hit, normal, face) if normal.dot(direction) < 0 else 0

    reflection, reflection_hits = reflection_rays(tree, lookup, sky)
    print(f"已追踪 {len(patches):,} 处表面交点和锅具反射射线。", flush=True)
    room_indices, room_hits = room_transport(tree, patches, lookup)
    print(f"已记录 {len(room_indices):,} 处室内表面间的反射路径。", flush=True)
    points, normals, albedos = np.asarray(patches, dtype=np.float32).transpose(1, 0, 2)
    first = first_bounce(tree, points, normals, albedos, sky)
    radiance = np.zeros((first_surface + len(patches), 3), dtype=np.float32)
    atlas = np.zeros((NZ, NY, NX, 28), dtype=np.float32)

    def project():
        """把每个探针收到的入射光投影到九个球谐系数。"""
        for z in range(NZ):
            values = np.einsum("kn,yxnc->yxkc", basis, radiance[cells[z]], optimize=True)
            atlas[z, :, :, :27] = values.reshape(NY, NX, 27)

    coords = np.clip((points - MINIMUM) / size + normals * 0.52 - 0.5, 0, np.array((NX, NY, NZ)) - 1.001)
    lower = coords.astype(np.int32)
    offset = (coords - lower).astype(np.float32)
    x, y, z = normals.T
    lobes = np.stack((np.full_like(x, 0.886227), 1.023328*y, 1.023328*z, 1.023328*x,
                      0.858086*x*y, 0.858086*y*z, 0.743125*z*z-0.247708,
                      0.858086*x*z, 0.429043*(x*x-y*y)), axis=1)
    inside = ((points >= MINIMUM) & (points <= MAXIMUM)).all(axis=1)
    surface_total, bounce = first.copy(), first
    print(f"第一次反弹平均辐亮度 {first.mean():.5f}。", flush=True)
    for number in range(2, BOUNCES + 1):
        # 分轮投影表面光，直接可见的天空只在第一轮和最终探针中计入。
        radiance[first_surface:] = bounce
        project()
        sh = np.zeros((len(points), 27), dtype=np.float32)
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    x, y, z = (lower + (dx, dy, dz)).T
                    weight = np.where((dx, dy, dz), offset, 1 - offset).prod(axis=1)
                    sh += atlas[z, y, x, :27] * weight[:, None]
        incoming = np.einsum("ik,ikc->ic", lobes, sh.reshape(-1, 9, 3)) / math.pi
        incoming[room_indices] = radiance[room_hits].mean(axis=1)
        bounce = albedos * np.maximum(incoming, 0)
        bounce[~inside] = 0
        surface_total += bounce
        print(f"第 {number} 次反弹平均辐亮度 {bounce.mean():.5f}。", flush=True)

    radiance[first_surface:] = surface_total
    project()
    reflected = atlas.copy()
    radiance[1:first_surface] = sky_radiance(sky, directions)
    project()
    expose_room_bounce(atlas, reflected, size)
    packed = np.moveaxis(atlas.reshape(NZ, NY, NX, 7, 4), 3, 0)
    packed = np.pad(packed, ((0, 0), (1, 1), (0, 0), (0, 0), (0, 0)), mode="edge")
    surface = reflection_hits >= 0
    reflection[surface, :3] = radiance[reflection_hits[surface]]
    output = ROOT / "src/scene/daylight.bin"
    temp = output.with_suffix(".bin.tmp")
    with temp.open("wb") as file:
        packed.astype("<f2").tofile(file)
        reflection.astype("<f2").tofile(file)
    temp.replace(output)
    print(f"已烘焙 {NX * NY * NZ:,} 个探针，采样 {len(directions)} 个方向。", flush=True)


if __name__ == "__main__":
    bake()
