"""铺设有厚度的地砖，并砌筑粗凿面朝室内的砂岩墙。"""

import math
import random

import bmesh
import bpy


STONE_COLOR = "砌石颜色"


def spans(start, stop, widths, rng):
    """沿一排划分不等宽的石块，末端留够整块石料。"""
    while stop - start > widths[1]:
        end = min(start + rng.uniform(*widths), stop - widths[0] * 0.62)
        yield start, end
        start = end
    yield start, stop


def stone_outline(left, right, bottom, top, chip, rng):
    """返回四角缺口和长短边轻微弯曲的石料轮廓。"""
    cuts = [rng.uniform(chip * 0.26, chip) for _ in range(4)]
    low_left, low_right, high_right, high_left = cuts
    x, y = (left + right) / 2, (bottom + top) / 2
    drift = chip * 0.17
    return [
        (left + low_left, bottom), (x, bottom + rng.uniform(-drift, drift)),
        (right - low_right, bottom), (right, bottom + low_right),
        (right + rng.uniform(-drift, drift), y), (right, top - high_right),
        (right - high_right, top), (x, top + rng.uniform(-drift, drift)),
        (left + high_left, top), (left, top - high_left),
        (left + rng.uniform(-drift, drift), y), (left, bottom + low_left),
    ]


def solid_stone(parent, name, outline, back, face, period, place, material, rng):
    """建立石块主体、滚圆边和浅起伏正面，并按米展开贴图。"""
    cx = sum(x for x, _ in outline) / len(outline)
    cy = sum(y for _, y in outline) / len(outline)
    n = len(outline)
    rise = rng.uniform(0.0007, 0.0025)
    lean_x, lean_y = rng.uniform(-0.011, 0.011), rng.uniform(-0.011, 0.011)
    local = [(x, y, back) for x, y in outline]
    heights = [face + lean_x * (x - cx) + lean_y * (y - cy) + rng.uniform(-0.0015, 0.0015)
               for x, y in outline]
    for (x, y), height in zip(outline, heights):
        local.append((x, y, height - rng.uniform(0.004, 0.009)))
    for (x, y), height in zip(outline, heights):
        local.append((cx + 0.974 * (x - cx), cy + 0.959 * (y - cy), height))
    local.append((cx, cy, face + rise))
    faces = [tuple(reversed(range(n)))]
    for ring in (0, n):
        for i in range(n):
            j = (i + 1) % n
            faces.append((ring + i, ring + j, ring + j + n, ring + i + n))
    faces.extend((2 * n + i, 2 * n + (i + 1) % n, 3 * n) for i in range(n))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([place(*p) for p in local], [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    uv = mesh.uv_layers.new(name="米制石纹")
    angle = rng.uniform(-0.28, 0.28)
    if rng.random() < 0.5:
        angle += math.pi
    phase_u, phase_v = rng.random(), rng.random()
    cos, sin = math.cos(angle), math.sin(angle)
    for poly in mesh.polygons:
        for loop in poly.loop_indices:
            x, y, z = local[mesh.loops[loop].vertex_index]
            u, v = cos * x - sin * y, sin * x + cos * y
            if 0 < poly.index <= n:
                # 竖侧面用厚度方向展开，露出的石边也能看到纹理。
                i, j = poly.index - 1, poly.index % n
                dx = outline[j][0] - outline[i][0]
                dy = outline[j][1] - outline[i][1]
                u, v = (u if abs(dx) > abs(dy) else v), z
            uv.data[loop].uv = (u / period + phase_u, v / period + phase_v)

    colors = mesh.color_attributes.new(name=STONE_COLOR, type="BYTE_COLOR", domain="POINT")
    shade, warmth = rng.uniform(0.78, 0.98), rng.uniform(0.94, 1.04)
    for i, value in enumerate(colors.data):
        exposure = shade * (0.95 if i < n else 1)
        value.color = (min(1, exposure * warmth), exposure, min(1, exposure / warmth), 1)
    mesh.color_attributes.active_color = colors
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    mesh.materials.append(material)


def lay_floor(parent, material, axes):
    """按不等深的排铺地板，各排交错的石边落在连续砂浆床上方。"""
    rng = random.Random(5971)
    phase = [(rng.uniform(0.006, 0.014), rng.uniform(0, math.tau)) for _ in range(20)]
    for row, (near, far) in enumerate(spans(-1.29, 3.43, (0.385, 0.56), rng)):
        amplitude1, phase1 = phase[row]
        amplitude2, phase2 = phase[row + 1]
        for start, stop in spans(-3.252, 3.252, (0.62, 1.01), rng):
            side = rng.uniform(0.0040, 0.0070)
            lip = rng.uniform(0.0045, 0.0067)
            outline = stone_outline(start + side, stop - side, near + lip, far - lip, 0.018, rng)
            bent = []
            for x, depth in outline:
                along = (depth - near) / (far - near)
                shift = (1 - along) * amplitude1 * math.sin(2.3 * x + phase1)
                shift += along * amplitude2 * math.sin(2.3 * x + phase2)
                bent.append((x, depth + shift))
            face = rng.uniform(-0.0005, 0.0069)
            solid_stone(parent, "手凿石灰岩地砖", bent, -0.080, face, 0.78,
                        lambda x, z, y: axes((x, y, z)), material, rng)


def wall_course(parent, name, horizontal, vertical, back, front, place, material, rng):
    """砌出一排错缝砂岩，轮廓和凿面都带轻微变化。"""
    bottom, top = vertical
    for start, stop in spans(*horizontal, (0.32, 0.54), rng):
        joint = rng.uniform(0.0032, 0.0051)
        edge = stone_outline(start + joint, stop - joint, bottom + joint, top - joint, 0.014, rng)
        solid_stone(parent, name, edge, back, rng.uniform(*front), 0.58, place, material, rng)
