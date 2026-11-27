"""在 Blender 中搭建厨房四壁、备料柜与庭院，摆入带 PBR 材质的 Tripo 部件。"""

import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "art"
sys.path.insert(0, str(ART))
import orchard
import stonework
import window_reveal
from surface_material import PLASTER_REPEAT_METERS, bind_surface
OUT = ROOT / "public" / "models"
rng = random.Random(9302)


def axes(point):
    """将灶台使用的右、上、前三个方向转换为 Blender 坐标。"""
    x, y, z = point
    return Vector((x, -z, y))


def material(name, hue, roughness=0.75, metal=0.0, surface=None):
    """创建房间结构的表面，木石纹样沿网格的 UV 展开。"""
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*hue, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*hue, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metal
    if surface or name == "woodend":
        bind_surface(mat, surface or "timber", dark=name == "woodend")
    return mat


def group(name):
    """在源场景中按建筑部位分组，导出的 GLB 保留同名节点。"""
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    return obj


def timber_block(parent, label, center, dimensions, mat, edge=0.015, rotation=0, uv_period=None):
    """建立有六个实体表面的板材，灰泥按给定的米数平铺。"""
    sx, sy, sz = dimensions
    points = [
        (-1, -1, -1),
        (1, -1, -1),
        (1, 1, -1),
        (-1, 1, -1),
        (-1, -1, 1),
        (1, -1, 1),
        (1, 1, 1),
        (-1, 1, 1),
    ]
    faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 4, 7, 3),
        (1, 2, 6, 5),
        (3, 7, 6, 2),
        (0, 1, 5, 4),
    ]
    vertices = [axes((x * sx / 2, y * sy / 2, z * sz / 2)) for x, y, z in points]
    mesh = bpy.data.meshes.new(label)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="表面纹理")
    phase = (rng.random(), rng.random())
    sizes = (sx, sz, sy)
    origin = axes(center)
    for face in mesh.polygons:
        normal_axis = max(range(3), key=lambda d: abs(face.normal[d]))
        if uv_period:
            a, b = ((1, 2), (0, 2), (0, 1))[normal_axis]
            for loop in face.loop_indices:
                v = origin + vertices[mesh.loops[loop].vertex_index]
                uv.data[loop].uv = (v[a] / uv_period, v[b] / uv_period)
            continue
        a, b = sorted(
            (d for d in range(3) if d != normal_axis),
            key=lambda d: sizes[d],
            reverse=True,
        )
        for loop in face.loop_indices:
            v = vertices[mesh.loops[loop].vertex_index]
            uv.data[loop].uv = (phase[0] + v[a] * 1.2, phase[1] + v[b] * 1.8)
    obj = bpy.data.objects.new(label, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = origin
    obj.rotation_euler.z = rotation
    obj.parent = parent
    mesh.materials.append(mat)
    if edge:
        bevel = obj.modifiers.new("手工磨过的边", "BEVEL")
        bevel.width = min(edge, min(dimensions) * 0.28)
        bevel.segments = 2
        bevel.harden_normals = True
        normal = obj.modifiers.new("平面法线", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def beam(parent, label, a, b, width, depth, mat):
    """把实木撑杆两端扣在指定的木柱和梁上。"""
    start, end = axes(a), axes(b)
    obj = timber_block(
        parent, label, (0, 0, 0), (width, (end - start).length, depth), mat
    )
    obj.location = (start + end) / 2
    obj.rotation_euler = (end - start).to_track_quat("Z", "Y").to_euler()
    return obj


def metal_ring(parent, name, center, radius, thickness, mat, normal):
    """沿柜门表面安装锻铁环。"""
    bpy.ops.mesh.primitive_torus_add(
        location=axes(center),
        major_radius=radius,
        minor_radius=thickness,
        major_segments=24,
        minor_segments=8,
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = axes(normal).to_track_quat("Z", "Y").to_euler()
    obj.data.materials.append(mat)
    obj.parent = parent
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


def vessel(parent, label, location, radius, height, profile, glaze, clay):
    """旋转内外壁剖面，做出带圈足与柔和拉坯纹的架上陶器。"""
    n = 36
    phase = rng.uniform(0, math.tau)
    verts = []
    rings = []
    for r, y in profile:
        rings.append(len(verts))
        for i in range(n if r else 1):
            angle = i * math.tau / n
            edge = radius * r * (1 + 0.015 * math.sin(3 * angle + phase))
            elevation = height * y + 0.0015 * y * y * r * math.sin(5 * angle + phase)
            verts.append(axes((edge * math.cos(angle), elevation, edge * math.sin(angle))))
    faces = []
    bands = []
    for row, (start, end) in enumerate(zip(rings, rings[1:])):
        for i in range(n):
            j = (i + 1) % n
            if profile[row][0] == 0:
                face = (start, end + i, end + j)
            elif profile[row + 1][0] == 0:
                face = (start + i, end, start + j)
            else:
                face = (start + i, end + i, end + j, start + j)
            faces.append(face)
            bands.append(row)
    data = bpy.data.meshes.new(label)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(label, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = axes(location)
    data.materials.append(glaze)
    data.materials.append(clay)
    for face, row in zip(data.polygons, bands):
        face.use_smooth = True
        face.material_index = int(row < 3)
    return obj


def door_pair(parent, materials, left, right, bottom, top, front):
    """安装有榫接门框、锻铁合页和对开拉环的木柜门。"""
    middle = (left + right) / 2
    for start, end, side in ((left, middle - 0.004, -1), (middle + 0.004, right, 1)):
        width, height = end - start, top - bottom
        x, y = (start + end) / 2, (bottom + top) / 2
        outer, inner = x + side * width / 2, x - side * width / 2
        strips = 5 if height > 0.35 else 4
        strip = width / strips
        for i in range(strips):
            timber_block(parent, "拼入门框的竖纹榆木板", (start + (i + 0.5) * strip, y, front - 0.029),
                         (strip - 0.0018, height, 0.036), materials["timber"], 0.003)
        rail = min(0.077, height * 0.23)
        for ry in (bottom + rail / 2, top - rail / 2):
            timber_block(parent, "对开柜门的横档", (x, ry, front - 0.009),
                         (width - 0.098, rail, 0.025), materials["timber"], 0.008)
        for cx in (start + 0.027, end - 0.027):
            timber_block(parent, "对开柜门的竖挺", (cx, y, front - 0.009),
                         (0.057, height, 0.026), materials["timber"], 0.008)
        hinge_x = outer - side * 0.018
        for ry in (bottom + height * 0.23, top - height * 0.23):
            timber_block(parent, "柜门锻铁铰链", (hinge_x, ry, front + 0.006),
                         (0.081, 0.026, 0.017), materials["iron"], 0.006)
            timber_block(parent, "柜门铰链销", (outer + side * 0.019, ry, front + 0.010),
                         (0.012, 0.043, 0.017), materials["iron"], 0.004)
        radius = min(0.027, height * 0.108)
        handle_x = inner + side * 0.070
        timber_block(parent, "柜门拉环的锻铁底座", (handle_x, y + radius, front + 0.004),
                     (0.033, 0.041, 0.015), materials["iron"], 0.006)
        metal_ring(parent, "柜门锻铁拉环", (handle_x, y, front + 0.014),
                   radius, 0.0043, materials["iron"], (0, 0, 1))


def front_cabinets(front, m):
    """左右备料柜的落地木框接住案台，并与中央炉座平齐。"""
    for side in (-1, 1):
        timber_block(front, "灶边柜的背板和柜身", (side * 1.959, 0.389, -0.003),
                     (1.824, 0.758, 1.10), m["woodend"], 0.019)
        timber_block(front, "贴住砖墩的柜侧封板", (side * 1.013, 0.193, 0.517),
                     (0.069, 0.394, 0.138), m["woodend"], 0.005)
        for offset in (1.049, 2.819):
            timber_block(front, "灶边柜落地柱", (side * offset, 0.400, 0.556),
                         (0.106, 0.800, 0.108), m["timber"], 0.013)
            timber_block(front, "木柱脚的榆木方座", (side * offset, 0.038, 0.562),
                         (0.127, 0.078, 0.122), m["timber"], 0.010)
        for y, height, name in ((0.109, 0.105, "灶边柜踢脚横木"), (0.744, 0.110, "灶边柜承台横木")):
            timber_block(front, name, (side * 1.934, y, 0.554),
                         (1.681, height, 0.098), m["timber"], 0.010)
        left, right = sorted((side * 1.107, side * 2.762))
        door_pair(front, m, left, right, 0.166, 0.681, 0.591)
        timber_block(front, "木案板贴合石炉的窄木边", (side * 1.002, 0.846, -0.03),
                     (0.117, 0.095, 1.225), m["timber"], 0.008)


def tint_surface(mat, tint=None, color_layer="炉座表面颜色"):
    """将底图乘以固定底色或网格颜色，供 Blender 与游戏共用。"""
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    base = nodes.get("Principled BSDF").inputs["Base Color"]
    image = base.links[0].from_socket
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    links.new(image, mix.inputs[6])
    if tint:
        mix.inputs[7].default_value = (*tint, 1)
    else:
        color = nodes.new("ShaderNodeVertexColor")
        color.layer_name = color_layer
        links.new(color.outputs["Color"], mix.inputs[7])
    links.new(mix.outputs[2], base)


def stone_sill(parent, mat, randomizer):
    """沿炉底铺一排低石槛，在靠近两处炉口的位置压深表面颜色。"""
    rim = ((0.489, 0.377), (0.619, 0.376), (0.633, 0.387), (0.632, 0.430),
           (0.622, 0.449), (0.587, 0.453), (0.537, 0.454), (0.483, 0.453))
    limits = (-0.995, -0.709, -0.212, 0.225, 0.712, 0.995)
    stride = len(rim)
    for left, right in zip(limits, limits[1:]):
        name = "双炉共用的低石槛"
        verts, faces, shades = [], [tuple(range(stride))], []
        for i in range(7):
            x = left + 0.003 + (right - left - 0.006) * i / 6
            for z, y in rim:
                px = x + randomizer.uniform(-0.0015, 0.0015)
                pz = z + randomizer.uniform(-0.0020, 0.0020)
                py = y + randomizer.uniform(-0.0019, 0.0019)
                verts.append(axes((px, py, pz)))
                mouth = max(math.exp(-((px - center) / 0.222) ** 4) for center in (-0.462, 0.461))
                smoke = mouth * max(0, min(1, (0.632 - pz) / 0.099))
                smoke *= randomizer.uniform(0.82, 1.0)
                shades.append((0.83 - smoke * 0.55, 0.74 - smoke * 0.52, 0.65 - smoke * 0.47, 1))
            if i:
                previous = (i - 1) * stride
                current = i * stride
                for j in range(stride):
                    following = (j + 1) % stride
                    faces.append((previous + j, current + j, current + following, previous + following))
        faces.append(tuple(reversed(range(6 * stride, 7 * stride))))
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], faces)
        data.update()
        color = data.color_attributes.new(name="炉座表面颜色", type="FLOAT_COLOR", domain="POINT")
        for target, shade in zip(color.data, shades):
            target.color = shade
        uv = data.uv_layers.new(name="表面纹理")
        for face in data.polygons:
            for i in face.loop_indices:
                x, depth, y = verts[data.loops[i].vertex_index]
                distance = 0.483 + depth - y + 0.376
                uv.data[i].uv = (-distance * 3.4, y * 3.4) if abs(face.normal.x) > 0.7 else (x * 3.4, -distance * 3.4)
        stone = bpy.data.objects.new(name, data)
        bpy.context.collection.objects.link(stone)
        stone.parent = parent
        data.materials.append(mat)


def hearth_base(parent, front, m):
    """砌起承托炉体的砖墩和砂浆，并在两墩之间嵌入矮柜。"""
    randomizer = random.Random(364)
    brick = material("炉座红陶烧砖", (0.30, 0.11, 0.052), 0.90, surface="brick")
    grout = m["plaster"].copy()
    grout.name = "炉座灰米色砂浆"
    lintel = m["stone"].copy()
    lintel.name = "炉口烟熏石槛"
    tint_surface(brick)
    tint_surface(lintel)
    tint_surface(grout, (0.65, 0.64, 0.60))

    timber_block(parent, "承住炉身底板的砌体", (0, 0.186, -0.004),
                 (1.952, 0.394, 1.068), grout, 0.005)
    timber_block(parent, "填满石槛接缝的砂浆床", (0, 0.409, 0.549),
                 (1.970, 0.077, 0.150), grout, 0.004)
    stone_sill(parent, lintel, randomizer)
    for side in (-1, 1):
        timber_block(parent, "塞实炉身与木柱之间的砂浆", (side * 0.972, 0.629, 0.509),
                     (0.072, 0.379, 0.106), grout, 0.007)
        for y, z in ((0.506, 0.504), (0.626, 0.501), (0.746, 0.503)):
            timber_block(parent, "炉身两侧的石块", (side * 0.970, y, z),
                         (0.066, 0.114, 0.139), m["stone"], 0.007)
        timber_block(parent, "砖墩内缩的连续灰浆", (side * 0.853, 0.183, 0.023),
                     (0.256, 0.394, 1.137), grout, 0.003)
        for row, division in enumerate((0.860, None, 0.890, 0.827, None)):
            # 每两层由长度不同的砖压住竖缝，靠边的砖绕到侧面。
            y = 0.036 + 0.076 * row
            cuts = (0.717, 0.987) if division is None else (0.717, division, 0.987)
            courses = []
            for start, end in zip(cuts, cuts[1:]):
                front_edge = 0.599 + randomizer.uniform(-0.002, 0.002)
                back_edge = 0.445 if row % 2 and end == cuts[-1] else 0.504
                courses.append(((start + end) / 2, (end - start) - 0.007, back_edge, front_edge))
            back = courses[-1][2]
            while back > -0.530:
                end = max(-0.546, back - randomizer.uniform(0.180, 0.253))
                courses.append((0.923, 0.124, end, back - 0.007))
                back = end
            for x, width, back, end in courses:
                mid_height = y + randomizer.uniform(-0.0014, 0.0014)
                obj = timber_block(parent, "错缝砌入的红陶砖", (x * side, mid_height, (back + end) / 2),
                                   (width, 0.068, end - back), brick, randomizer.uniform(0.0024, 0.0043))
                layer = obj.data.color_attributes.new(name="炉座表面颜色", type="FLOAT_COLOR", domain="POINT")
                warmth = randomizer.uniform(0.71, 0.95)
                for i, target in enumerate(layer.data):
                    shade = warmth * (1 - 0.045 * (i % 4 > 1))
                    target.color = (shade, shade * 0.91, shade * 0.89, 1)
    timber_block(front, "炉下矮柜内侧的榆木背板", (0, 0.188, 0.540),
                 (1.438, 0.356, 0.067), m["woodend"], 0.010)
    for y, height, name in ((0.044, 0.083, "炉下矮柜的踢脚木"), (0.357, 0.057, "石槛下的矮柜横档")):
        timber_block(front, name, (0, y, 0.565), (1.451, height, 0.077), m["timber"], 0.008)
    for side in (-1, 1):
        timber_block(front, "嵌入砖墩之间的矮柜门柱", (side * 0.691, 0.202, 0.570),
                     (0.072, 0.298, 0.064), m["timber"], 0.009)
    door_pair(front, m, -0.650, 0.650, 0.089, 0.325, 0.594)


def structure(m):
    """封闭地面、顶棚和四周墙面，前窗沿用主灶台中的透空窗框。"""
    shell = group("room_shell")
    framing = group("timber_framing")
    cupboards = group("side_cabinets")
    shelves = group("pantry_shelves")
    front = group("front_joinery")
    range_masonry = group("range_masonry")
    garden = group("courtyard")
    clay = material("未上釉的陶圈足", (0.30, 0.14, 0.07), 0.86)
    cream = material("燕麦色陶釉", (0.51, 0.37, 0.23), 0.42)

    def block(parent, name, pos, size, surface, edge=0.015):
        period = PLASTER_REPEAT_METERS if surface == "plaster" else None
        return timber_block(parent, name, pos, size, m[surface], edge, uv_period=period)

    block(shell, "地砖下的连续砂浆床", (0, -0.0775, 1.07), (6.53, 0.137, 4.74), "floor-joint", 0.003)
    stonework.lay_floor(shell, m["floor-flags"], axes)
    wall_rng = random.Random(715)
    for side in (-1, 1):
        block(
            shell, "侧墙下承重石芯", (3.225 * side, 0.47, 1.10),
            (0.362, 1.06, 4.64), "wall-joint",
        )
        block(
            shell, "厚灰泥侧墙", (3.22 * side, 2.03, 1.10),
            (0.24, 2.36, 4.64), "plaster",
        )
        # 石墙砌到搁板下方，朝屋内的一面压住灰泥收口。
        for band in ((-0.014, 0.217), (0.217, 0.461), (0.461, 0.684), (0.684, 0.987)):
            stonework.wall_course(shell, "凿边的侧墙基石", (-1.22, 3.43), band, -3.258,
                                  (-3.034, -3.019), lambda z, y, w: axes((-side * w, y, z)),
                                  m["wall-freestone"], wall_rng)
        for z in (-0.94, 0.58, 1.98, 3.20):
            block(
                framing,
                "墙内直立木柱",
                (side * 3.04, 1.57, z),
                (0.20, 3.14, 0.21),
                "timber",
                0.023,
            )
            beam(
                framing,
                "梁柱之间的斜撑",
                (side * 3.00, 2.43, z),
                (side * 2.55, 3.02, z),
                0.14,
                0.15,
                m["timber"],
            )
        block(
            framing,
            "墙顶通长承重木",
            (side * 3.05, 3.035, 1.10),
            (0.25, 0.25, 4.56),
            "timber",
            0.021,
        )
    for x, width in ((-1.36, 3.70), (2.38, 1.66)):
        block(shell, "后墙灰泥", (x, 1.55, 3.35), (width, 3.16, 0.20), "plaster")
    block(shell, "后门上楣", (1.02, 2.58, 3.35), (1.12, 1.06, 0.21), "plaster")
    block(shell, "后门板背面的遮光木板", (1.02, 1.035, 3.375),
          (1.11, 2.11, 0.08), "woodend")
    block(framing, "后墙压顶木", (0, 3.145, 3.33), (6.46, 0.18, 0.22), "woodend")
    for i in range(6):
        block(
            shell,
            "后门旧榆木竖板",
            (0.57 + i * 0.175, 1.03, 3.30),
            (0.17, 2.08, 0.10),
            "timber",
            0.009,
        )
    for y in (0.43, 1.59):
        block(
            shell, "后门锻铁合页", (0.92, y, 3.23), (0.86, 0.045, 0.02), "iron", 0.007
        )
    block(shell, "门锁横木", (1.12, 1.03, 3.21), (0.65, 0.075, 0.068), "woodend")
    # 顶板接缝背后有一整层厚木板，墙顶和四周木梁都伸入顶棚。
    block(shell, "连续遮光屋顶", (0, 3.265, 1.10),
          (6.70, 0.19, 4.66), "woodend", 0.012)
    cursor = -3.29
    while cursor < 3.29:
        stop = min(cursor + rng.uniform(0.26, 0.42), 3.29)
        block(
            shell,
            "顶棚实木衬板",
            ((cursor + stop) / 2, 3.16 + rng.uniform(-0.003, 0.003), 1.10),
            (stop - cursor, 0.066, 4.63),
            "timber",
            0.004,
        )
        cursor = stop
    for z in (-0.94, 0.58, 1.98, 3.20):
        block(
            framing, "横跨厨房的榫接大梁", (0, 3.045, z), (6.31, 0.24, 0.27),
            "timber", 0.022,
        )
        for side in (-1, 1):
            x = side * 2.955
            block(framing, "大梁压住柱头的榫肩", (x, 2.976, z),
                  (0.28, 0.13, 0.312), "timber", 0.014)
            for offset in (-0.058, 0.058):
                block(framing, "大梁榫头木销", (x + offset, 2.998, z + 0.161),
                      (0.027, 0.029, 0.019), "woodend", 0.008)

    # 仓柜沿两侧墙摆放，中央从炉前到后门留出通道。
    for side in (-1, 1):
        block(
            cupboards,
            "内缩的备料柜柜身",
            (side * 2.886, 0.477, 1.40),
            (0.55, 0.79, 1.55),
            "woodend",
            0.025,
        )
        for z in (0.67, 1.40, 2.13):
            block(cupboards, "侧柜落地和门铰共用的边柱", (side * 2.584, 0.461, z),
                  (0.13, 0.92, 0.10), "timber", 0.012)
        for z in (0.67, 2.13):
            block(cupboards, "侧柜靠墙柜脚", (side * 3.075, 0.067, z),
                  (0.12, 0.146, 0.102), "timber", 0.009)
        for n in range(4):
            block(
                cupboards,
                "备料柜厚板",
                (side * (2.59 + n * 0.16), 0.923, 1.40),
                (0.157, 0.083, 1.72),
                "timber",
            )
        block(cupboards, "侧柜顶板的封边", (side * 2.532, 0.918, 1.40),
              (0.046, 0.057, 1.72), "woodend", 0.012)
        # 横框缩进柜柱的内侧面，交接处只露出柜柱。
        block(cupboards, "侧柜底部横框", (side * 2.584, 0.102, 1.40),
              (0.12, 0.089, 1.55), "timber", 0.009)
        for j in range(3):
            z = 0.9 + j * 0.50
            block(
                cupboards,
                "嵌入木框的柜门心板",
                (side * 2.559, 0.462, z),
                (0.059, 0.608, 0.443),
                "timber",
                0.009,
            )
            for dz in (-0.207, 0.207):
                block(cupboards, "侧柜门框竖挺", (side * 2.535, 0.462, z + dz),
                      (0.066, 0.642, 0.058), "woodend", 0.009)
            for ry in (0.179, 0.745):
                block(
                    cupboards,
                    "侧柜门框横档",
                    (side * 2.535, ry, z),
                    (0.066, 0.074, 0.365),
                    "woodend",
                    0.007,
                )
            for ry in (0.22, 0.70):
                block(cupboards, "埋入柜门与柜柱的铁铰链", (side * 2.501, ry, z - 0.214),
                      (0.019, 0.039, 0.123), "iron", 0.006)
                for n in (-0.038, 0.035):
                    block(cupboards, "柜铰链细铆钉", (side * 2.489, ry, z - 0.214 + n),
                          (0.014, 0.014, 0.017), "iron", 0.005)
            block(
                cupboards,
                "侧柜拉环底座",
                (side * 2.527, 0.549, z + 0.135),
                (0.033, 0.044, 0.036),
                "iron",
                0.007,
            )
            block(cupboards, "连接门板和拉环的铁销", (side * 2.505, 0.552, z + 0.135),
                  (0.034, 0.016, 0.018), "iron", 0.006)
            metal_ring(cupboards, "侧柜锻铁拉环", (side * 2.492, 0.521, z + 0.135),
                       0.032, 0.0056, m["iron"], (1, 0, 0))
        for y in (1.50, 2.08):
            block(shelves, "架板贴墙木托", (side * 3.092, y - 0.02, 1.14),
                  (0.095, 0.095, 1.98), "woodend", 0.012)
            block(
                shelves,
                "侧墙储物层板",
                (side * 2.857, y, 1.14),
                (0.542, 0.060, 2.02),
                "timber",
            )
            for z in (0.37, 1.87):
                block(shelves, "壁架斜撑的钉墙背板", (side * 3.06, y - 0.16, z),
                      (0.151, 0.31, 0.106), "woodend", 0.012)
                beam(
                    shelves,
                    "入榫的壁架斜木托",
                    (side * 3.036, y - 0.275, z),
                    (side * 2.666, y - 0.045, z),
                    0.071,
                    0.073,
                    m["timber"],
                )
                block(shelves, "壁架斜托与架板之间的木肩", (side * 2.72, y - 0.042, z),
                      (0.194, 0.050, 0.099), "woodend", 0.007)
                for height in (y - 0.260, y - 0.086):
                    block(shelves, "壁架背板的锻铁钉", (side * 2.978, height, z),
                          (0.019, 0.021, 0.022), "iron", 0.006)
    bowls = [
        (0, 0), (0.48, 0), (0.52, 0.06), (0.53, 0.13), (0.71, 0.25),
        (0.84, 0.42), (0.93, 0.63), (0.98, 0.84), (1, 0.96), (0.98, 1),
        (0.93, 0.99), (0.91, 0.91), (0.86, 0.73), (0.72, 0.49), (0.50, 0.22),
        (0.37, 0.16), (0, 0.16),
    ]
    plates = [
        (0, 0), (0.52, 0), (0.58, 0.11), (0.58, 0.20),
        (0.74, 0.42), (0.89, 0.71), (0.99, 0.92), (1, 1), (0.96, 1),
        (0.85, 0.75), (0.70, 0.51), (0.54, 0.31), (0, 0.30),
    ]
    for name, position, radius, height, profile, glaze in [
        ("青釉粥碗", (-2.78, 1.53, 0.414), 0.139, 0.095, bowls, m["celadon"]),
        ("燕麦釉盛菜盆", (-2.80, 1.53, 0.955), 0.174, 0.067, bowls, cream),
        ("褐釉小碟", (-2.79, 2.11, 1.05), 0.142, 0.043, plates, m["ochre"]),
        ("施釉粗陶小盅", (-2.87, 2.11, 1.76), 0.092, 0.123, bowls, cream),
        ("浅釉餐碟", (2.82, 1.53, 0.463), 0.154, 0.034, plates, cream),
        ("青釉拌菜钵", (2.81, 1.53, 1.02), 0.158, 0.117, bowls, m["celadon"]),
        ("窑褐储物钵", (2.83, 2.11, 1.798), 0.128, 0.139, bowls, m["ochre"]),
    ]:
        vessel(shelves, name, position, radius, height, profile, glaze, clay)
    front_cabinets(front, m)
    hearth_base(range_masonry, front, m)
    orchard.terrain(garden, axes, material)
    # 墙脚沿草坡展开，石径两侧留出种花的位置。
    for col in range(17):
        for row in range(4):
            block(
                garden,
                "庭院矮墙石",
                (col * 0.53 - 4.2 + (row % 2) * 0.23, 0.35 + row * 0.18, -5.34),
                (0.515, 0.17, 0.19),
                "stone",
                0.014,
            )
    for j in range(8):
        x = -0.72 - math.sin(j * 0.37) * 0.85
        z = -2.2 - j * 0.43
        block(
            garden,
            "园中石径",
            (x, orchard.ground_height(x, z) + 0.012, z),
            (0.62 + 0.09 * math.sin(j * 2.11), 0.045, 0.36),
            "stone",
            0.025,
        )


def prototype(key):
    """导入一件 Tripo 原件，保留 UV 与材质并把底面居中到原点。"""
    name = key if key.startswith("orchard-") else f"room-{key}"
    path = ART / "tripo" / f"{name}.glb"
    previous = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = set(bpy.data.objects) - previous
    meshes = [obj for obj in imported if obj.type == "MESH"]
    containers = [obj.name for obj in imported if obj.type != "MESH"]
    if not meshes:
        raise ValueError(f"{path.name} 中缺少网格")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    world = obj.matrix_world.copy()
    obj.parent = None
    obj.data.transform(world)
    obj.matrix_world = Matrix.Identity(4)
    for name in containers:
        container = bpy.data.objects.get(name)
        if container:
            bpy.data.objects.remove(container, do_unlink=True)
    if key in ("masonry", "basin"):
        # 石槽长边沿案台摆放，两座柴洞的开口朝向灶前。
        obj.data.transform(Matrix.Rotation(-math.pi / 2, 4, "Z"))
    vertices = [v.co for v in obj.data.vertices]
    lo = Vector([min(v[i] for v in vertices) for i in range(3)])
    hi = Vector([max(v[i] for v in vertices) for i in range(3)])
    span = hi - lo
    if min(span) <= 1e-6:
        raise ValueError(f"{key} 缺少实体厚度")
    origin = Vector(((hi.x + lo.x) / 2, (hi.y + lo.y) / 2, lo.z))
    obj.data.transform(Matrix.Translation(-origin))
    obj.name = "原件_" + key
    for mat in obj.data.materials:
        if not mat or not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type != "TEX_IMAGE" or not node.image:
                continue
            image = node.image
            limit = (
                768
                if key in ("masonry", "tree", "basin", "cabinet", "orchard-dogwood", "orchard-daisies", "sill-marjoram")
                and not image.colorspace_settings.is_data
                else 512
            )
            if max(image.size) > limit:
                ratio = limit / max(image.size)
                image.scale(*(max(1, round(n * ratio)) for n in image.size))
                image.pack()
    return obj, span


def place(source, parent, name, position, length, angle=0, dimensions=None):
    """实例共享原件纹理，按最长边或指定三轴外形贴合家具位置。"""
    base, span = source
    obj = base.copy()
    bpy.context.collection.objects.link(obj)
    obj.name = name
    obj.parent = parent
    obj.location = axes(position)
    obj.rotation_euler.z = math.radians(angle)
    if dimensions:
        sx, sy, sz = dimensions
        obj.scale = (sx / span.x, sz / span.y, sy / span.z)
    else:
        obj.scale = (length / max(span),) * 3
    return obj


def settle_basket(basket, support_name):
    """沿篮底取样，让最低的接触面落在实际地砖或柜板上。"""
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    vertices = []
    faces = []
    for obj in bpy.context.scene.objects:
        if not obj.name.startswith(support_name):
            continue
        piece = obj.evaluated_get(graph)
        offset = len(vertices)
        vertices.extend(piece.matrix_world @ v.co for v in piece.data.vertices)
        faces.extend(tuple(offset + i for i in face.vertices) for face in piece.data.polygons)
    surface = BVHTree.FromPolygons(vertices, faces)
    foot = [basket.matrix_world @ v.co for v in basket.data.vertices]
    bottom = min(v.z for v in foot)
    rises = []
    for v in foot:
        if v.z > bottom + 0.012:
            continue
        hit = surface.ray_cast(v + Vector((0, 0, 0.12)), Vector((0, 0, -1)), 0.24)[0]
        if hit is not None:
            rises.append(hit.z - v.z)
    if not rises:
        raise ValueError(f"{basket.name} 的篮底下方没有支撑面")
    basket.location.z += max(rises) + 0.00025


def props(keys):
    """把实物摆在搁板、窗台和庭院中，同种植物共享原件材质。"""
    source = {key: prototype(key) for key in keys}
    group_props = group("tripo_furnishings")
    arrangements = {
        "basket": [
            ("左案旁的柳条篮", (-2.80, 0.9645, 1.46), 0.42, -12),
            ("待收的空筐", (-2.09, 0.0, 1.04), 0.48, 48),
        ],
        "storage-jar": [
            ("右柜腌菜坛", (2.81, 0.9645, 1.73), 0.39, 15),
            ("灶旁大陶坛", (2.57, 0.905, -0.70), 0.34, -32),
            ("灶旁豆豉罐", (1.96, 0.905, -0.73), 0.23, 78),
            ("石槽边储物瓮", (-2.64, 0.905, -0.72), 0.30, 23),
            ("墙架陶罐", (2.82, 2.11, 1.17), 0.31, -25),
            ("左架陶坛", (-2.85, 2.11, 0.46), 0.33, 18),
        ],
        "sconce": [
            ("右墙铁烛托", (2.34, 1.64, -0.7115), 0.48, 180),
            ("左墙铁烛托", (-2.74, 1.68, -0.727), 0.44, 180),
        ],
        "herbs": [
            ("晾晒香草甲", (1.716, 2.274, -0.822), 0.376, -14),
            ("晾晒香草乙", (1.901, 2.274, -0.822), 0.437, 37),
            ("晾晒香草丙", (2.087, 2.274, -0.822), 0.379, -26),
        ],
        "herb-pot": [("备料柜香草", (2.82, 1.53, 1.70), 0.31, 51)],
        "sill-marjoram": [("窗台垂叶香草", (-1.17, 1.3054, -0.759), 0.65, 0)],
        "mortar": [("右案石臼和杵", (2.83, 0.9645, 0.82), 0.33, 26)],
        "basin": [("左案手凿石槽", (-2.09, 0.902, -0.34), 0.95, -8)],
        "steamer": [
            ("备料用竹蒸笼", (2.82, 2.11, 0.54), 0.39, -12),
            ("左墙小蒸笼", (-2.79, 1.53, 1.81), 0.34, 57),
        ],
        "cabinet": [
            ("左后榆木菜柜", (-2.92, 0.007, 2.66), 0.92, 0),
            ("右后榆木菜柜", (2.91, 0.007, 2.67), 0.92, 180),
        ],
    }
    for key, entries in arrangements.items():
        if key not in source:
            continue
        for name, point, length, angle in entries:
            size = (0.94, 0.177, 0.59) if key == "basin" else None
            if key == "sill-marjoram":
                # 陶盆底落在窗台上，冠部的后沿也要避开木格条。
                size = (length, 0.515, 0.270)
            item = place(source[key], group_props, name, point, length, angle, size)
            item["tripo_asset"] = "room-" + key
            if key == "herbs":
                bpy.context.view_layer.update()
                samples = [item.matrix_world @ vertex.co for vertex in item.data.vertices]
                highest = max(sample.z for sample in samples)
                loop = [sample for sample in samples if sample.z > highest - 0.012]
                tip = sum(loop, Vector()) / len(loop)
                tip.z = highest
                item.location += axes(point) - tip
            if key == "sconce":
                item.rotation_mode = "XYZ"
                item.rotation_euler.z = math.radians(angle)
                wick = group("candle_wick_right" if point[0] > 0 else "candle_wick_left")
                wick.parent = item
                # 用网格上实测的灯芯尖端定位火焰，向上留 3 毫米。
                wick.location = axes((0, 0.9064 + 0.003 / length, -0.190)) * max(source[key][1])
            if key == "basket":
                support = "备料柜厚板" if point[1] > 0.9 else ("手凿石灰岩地砖", "地砖下的连续砂浆床")
                settle_basket(item, support)
    if "masonry" in source:
        block = place(
            source["masonry"],
            bpy.data.objects["range_masonry"],
            "石砌双灶主体",
            (0, 0.38, 0.024),
            1.93,
            dimensions=(1.95, 0.553, 1.13),
        )
        block["tripo_asset"] = "room-masonry"
    orchard.plants(bpy.data.objects["courtyard"], source, place)
    for obj, span in source.values():
        bpy.data.objects.remove(obj, do_unlink=True)


def export(source, dest):
    """保留分件源场景，浏览器文件按部位与材质合并固定结构。"""
    scene = bpy.context.scene
    bpy.ops.object.camera_add(location=axes((-0.1, 1.62, 1.73)))
    cam = bpy.context.object
    cam.name = "灶前检查相机"
    cam.rotation_euler = (
        (axes((0, 1.18, -0.2)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    )
    cam.data.lens = 22
    scene.camera = cam
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(source), compress=True)
    batches = {}
    for obj in list(scene.objects):
        if obj.type != "MESH" or obj.get("tripo_asset"):
            continue
        key = (obj.parent.name, tuple(mat.name for mat in obj.data.materials))
        batches.setdefault(key, []).append(obj)
    for (parent, mats), batch in batches.items():
        bpy.ops.object.select_all(action="DESELECT")
        for obj in batch:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = batch[0]
        bpy.ops.object.convert(target="MESH")
        if len(batch) > 1:
            bpy.ops.object.join()
        bpy.context.view_layer.objects.active.name = parent + "_" + mats[0]
    bpy.ops.export_scene.gltf(
        filepath=str(dest),
        export_format="GLB",
        export_apply=True,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_image_format="JPEG",
        export_jpeg_quality=85,
        export_extras=True,
    )
    print(f"厨房补充模型已导出，{dest.stat().st_size:,} 字节", flush=True)


def build():
    """创建完整的内装、窗石、实物摆件和庭院。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {
        k: material(k, c, r, metal, s)
        for k, c, r, metal, s in [
            ("timber", (0.36, 0.21, 0.09), 0.71, 0, "timber"),
            ("woodend", (0.19, 0.091, 0.043), 0.80, 0, None),
            ("stone", (0.41, 0.32, 0.23), 0.92, 0, "limestone"),
            ("plaster", (0.62, 0.50, 0.35), 0.96, 0, "plaster"),
            ("floor-flags", (0.38, 0.32, 0.26), 0.89, 0, "floor-flags"),
            ("wall-freestone", (0.41, 0.30, 0.20), 0.90, 0, "wall-freestone"),
            ("floor-joint", (0.205, 0.174, 0.141), 0.96, 0, None),
            ("wall-joint", (0.245, 0.200, 0.153), 0.97, 0, None),
            ("mortar", (0.12, 0.084, 0.055), 0.97, 0, None),
            ("iron", (0.047, 0.036, 0.026), 0.55, 0.54, None),
            ("celadon", (0.22, 0.35, 0.23), 0.30, 0.02, None),
            ("ochre", (0.43, 0.19, 0.06), 0.40, 0.04, None),
        ]
    }
    for name in ("floor-flags", "wall-freestone"):
        tint_surface(mats[name], color_layer=stonework.STONE_COLOR)
    structure(mats)
    window_reveal.build(mats, group, axes)
    keys = [
        "basket",
        "sconce",
        "herbs",
        "storage-jar",
        "mortar",
        "herb-pot",
        "sill-marjoram",
        "tree",
        "orchard-dogwood",
        "orchard-daisies",
        "basin",
        "steamer",
        "cabinet",
        "masonry",
    ]
    props(keys)


if __name__ == "__main__":
    build()
    export(ART / "hearth-interior.blend", OUT / "hearth-interior.glb")
