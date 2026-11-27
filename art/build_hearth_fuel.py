"""生成石炉的拱形内衬、灰炭床和劈柴。游戏坐标以米为单位。"""

import math
import random

import bpy
from mathutils import Vector


FIREBOXES = {
    'wok': (-0.462, 0.505, 0.440),
    'stockpot': (0.461, 0.511, 0.440),
}


def surface_material(name, color=(0.8, 0.8, 0.8), emission=False):
    """创建炉内粗糙材质。炭缝材质的亮度由游戏里的火力控制。"""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = 0.96
    if emission:
        shader.inputs['Emission Color'].default_value = (0.79, 0.095, 0.006, 1)
        shader.inputs['Emission Strength'].default_value = 1
    else:
        attribute = material.node_tree.nodes.new('ShaderNodeVertexColor')
        attribute.layer_name = '表面颜色'
        material.node_tree.links.new(attribute.outputs['Color'], shader.inputs['Base Color'])
    return material


def mesh(parent, name, vertices, faces, material, colors=None):
    """把炉内的世界坐标网格接入灶身，并写入可导出的表面颜色。"""
    bpy.context.view_layer.update()
    inverse = parent.matrix_world.inverted()
    data = bpy.data.meshes.new(name)
    data.from_pydata([inverse @ Vector((x, -z, y)) for x, y, z in vertices], [], faces)
    data.update()
    if colors:
        layer = data.color_attributes.new(name='表面颜色', type='FLOAT_COLOR', domain='POINT')
        for target, color in zip(layer.data, colors):
            target.color = (*color, 1)
    data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    return obj


def grain(x, y):
    """叠加粗颗粒和细颗粒，用于炉灰和粗石的颜色变化。"""
    return (
        math.sin(x * 53 + math.sin(y * 37))
        + 0.53 * math.sin(y * 101 + x * 47)
        + 0.31 * math.sin(x * 271 - y * 139)
    ) / 1.84


def floor_height(z, right):
    """沿石炉底板拟合高度，靠里略高。"""
    return (0.469 if right else 0.465) + (0.56 - z) * (0.044 if right else 0.031)


def soot_lining(parent, x, material, rng):
    """顺着炉拱做一圈有进深的砖面，并在最里面封上错缝的矮砖墙。"""
    vertices, faces, colors = [], [], []
    depths = (0.545, 0.473, 0.374, 0.269, 0.172, 0.093)
    # 每道横缝向里凹一点，外沿保留可见的圆拱厚度。
    for ring, (front, back) in enumerate(zip(depths, depths[1:])):
        angles = [i * math.pi / 13 for i in range(14)]
        for segment, (start, end) in enumerate(zip(angles, angles[1:])):
            center = (start + end) / 2
            offset = rng.uniform(-0.0015, 0.0015)
            first = len(vertices)
            for row, z in enumerate((front - 0.0015, (front + back) / 2, back + 0.0015)):
                for col, a in enumerate((start + 0.009, center, end - 0.009)):
                    lip = 0.212 + offset - (0.0023 if row == 1 and col == 1 else 0)
                    dx = math.cos(a) * lip
                    y = 0.657 + math.sin(a) * (0.108 + 0.013 * z)
                    vertices.append((x + dx, y, z))
                    light = (0.017 + (z - 0.09) * 0.072) * (1 - 0.63 * math.sin(a))
                    light *= 0.82 + 0.27 * rng.random() + 0.17 * grain(dx, z)
                    colors.append((light * 1.12, light * 0.93, light * 0.79))
            for i in (0, 1, 3, 4):
                a = first + i
                faces.append((a, a + 1, a + 4, a + 3))
        for side in (-1, 1):
            for course in range(3):
                y = 0.470 + 0.063 * course
                inset = side * (0.209 + rng.uniform(-0.003, 0.003))
                first = len(vertices)
                for i, (py, pz) in enumerate((
                    (y + 0.0012, front - 0.0012),
                    (y + 0.0617, front - 0.0012),
                    (y + 0.0617, back + 0.0012),
                    (y + 0.0012, back + 0.0012),
                    (y + 0.031, (front + back) / 2),
                )):
                    vertices.append((x + inset - (side * 0.003 if i == 4 else 0), py, pz))
                    light = (0.012 + (pz - 0.09) * 0.10) * (1 - course * 0.20)
                    light *= 0.84 + rng.random() * 0.25
                    colors.append((light * 1.08, light * 0.91, light * 0.77))
                for i in range(4):
                    face = (first + i, first + (i + 1) % 4, first + 4)
                    faces.append(face if side > 0 else face[::-1])
    for course in range(6):
        y = 0.476 + 0.048 * course
        left = -0.219
        for col in range(6):
            width = 0.075 if col else 0.036 + 0.036 * (course % 2)
            right = min(0.219, left + width + rng.uniform(-0.008, 0.008))
            first = len(vertices)
            for dx, py, z in (
                (left, y, 0.088), (right - 0.002, y, 0.088),
                (right - 0.002, y + 0.046, 0.088), (left, y + 0.046, 0.088),
                ((left + right) / 2, y + 0.023, 0.091 + rng.random() * 0.007),
            ):
                vertices.append((x + dx, py, z))
                light = (0.011 + rng.random() * 0.007) * (1 - 0.08 * course)
                colors.append((light * 1.25, light, light * 0.85))
            for i in range(4):
                faces.append((first + i, first + (i + 1) % 4, first + 4))
            left = right
    mesh(parent, '烟熏砖拱和炉壁', vertices, faces, material, colors)

    # 深色灰浆填在砖面后面，露在砖缝里的表面低于砖面。
    vertices, faces, colors = [], [], []
    rim = [(-0.219, 0.468)]
    rim += [(math.cos(math.pi * i / 26) * 0.219, 0.657 + math.sin(math.pi * i / 26) * 0.121)
            for i in range(26, -1, -1)]
    rim += [(0.219, 0.468)]
    for z in (0.537, 0.083):
        for dx, y in rim:
            vertices.append((x + dx, y, z))
            value = 0.014 if z > 0.5 else 0.006
            colors.append((value, value * 0.82, value * 0.71))
    count = len(rim)
    for i in range(count - 1):
        faces.append((i, i + count, i + count + 1, i + 1))
    faces.append(tuple(range(count * 2 - 1, count - 1, -1)))
    mesh(parent, '拱顶灰浆', vertices, faces, material, colors)


def ash_floor(parent, x, right, material, rng):
    """铺一层贴着石底的灰烬。炉口是灰白薄灰，柴下堆着深色细炭。"""
    vertices, faces, colors = [], [], []
    columns, rows = 24, 30
    for row in range(rows + 1):
        for col in range(columns + 1):
            z = 0.085 + row / rows * 0.473
            dx = (col / columns * 2 - 1) * 0.222
            dx += rng.uniform(-0.004, 0.004)
            z += rng.uniform(-0.004, 0.004)
            fleck = grain(dx, z)
            mound = math.exp(-((dx / 0.15) ** 2 + ((z - 0.416) / 0.105) ** 2))
            y = floor_height(z, right) + 0.004 + 0.008 * mound + 0.0024 * fleck
            vertices.append((x + dx, y, z))
            gray = 0.042 + 0.044 * (z / 0.56) + 0.056 * fleck
            gray = max(0.014, gray - 0.038 * mound)
            colors.append((gray * 1.09, gray * 1.02, gray * 0.93))
    for row in range(rows):
        for col in range(columns):
            a = row * (columns + 1) + col
            b = a + columns + 1
            faces.extend(((a, b, a + 1), (a + 1, b, b + 1)))
    mesh(parent, '炉底灰烬和细炭', vertices, faces, material, colors)


def char_fragments(parent, x, right, surface, hot, rng):
    """用不规则细块堆出炭床，在少数炭块的裂口露出火红的内层。"""
    vertices, faces, colors = [], [], []
    embers, ember_faces = [], []
    for i in range(115):
        z = rng.uniform(0.302, 0.548)
        dx = rng.uniform(-0.179, 0.179)
        height = floor_height(z, right) + 0.006
        in_bed = abs(dx) < 0.133 and z < 0.496
        r = rng.uniform(0.005, 0.020 if in_bed else 0.012)
        stretch = rng.uniform(0.64, 1.37)
        h = r * rng.uniform(0.54, 0.97)
        theta = rng.uniform(0, math.tau)
        first = len(vertices)
        level = rng.uniform(0.009, 0.033) if in_bed else rng.uniform(0.068, 0.19)
        top = (x + dx + r * 0.12, height + h, z - r * 0.14)
        vertices.append(top)
        colors.append((level * 1.13, level, level * 0.88))
        for ring in range(2):
            for side in range(6):
                a = theta + side * math.tau / 6
                spread = r * rng.uniform(0.71, 1.26) * (0.59 if ring else 1)
                y = height + (rng.uniform(0.44, 0.8) * h if ring else -0.002)
                vertices.append((x + dx + math.cos(a) * spread, y, z + math.sin(a) * spread * stretch))
                light = level * rng.uniform(0.54, 1.64)
                colors.append((light * 1.10, light, light * 0.89))
        for side in range(6):
            a = first + 1 + side
            b = first + 1 + (side + 1) % 6
            faces.extend(((a, a + 6, b + 6, b), (a + 6, first, b + 6)))
        if in_bed and i % 3 != 0:
            for side in (1, 4):
                a = Vector(vertices[first + 7 + side])
                b = Vector(top)
                c = Vector(vertices[first + 7 + (side + 1) % 6])
                start = len(embers)
                # 只盖住三角形中央的一道裂口，周围留着黑炭边。
                lifted = Vector((0, 0.001, 0))
                embers.extend((
                    a.lerp(b, 0.14) + lifted,
                    a.lerp(c, 0.19).lerp(b, 0.13) + lifted,
                    a.lerp(b, 0.76) + lifted,
                ))
                ember_faces.append((start, start + 1, start + 2))
    mesh(parent, '炉底碎炭和灰块', vertices, faces, surface, colors)
    mesh(parent, '炭块裂口的红芯', embers, ember_faces, hot)


def split_log(parent, name, x, a, b, width, height, surface, hot, rng):
    """雕出带剖面、木纹和炭缝的劈柴。两端坐标沿着木柴中心。"""
    outline = (
        (-0.48, -0.24), (-0.36, -0.48), (-0.11, -0.53), (0.21, -0.50),
        (0.47, -0.31), (0.52, -0.09), (0.40, 0.11), (0.23, 0.25),
        (0.08, 0.48), (-0.09, 0.38), (-0.26, 0.22), (-0.36, 0.07),
        (-0.50, -0.03),
    )
    side_count = len(outline)
    sections = 14
    line = Vector(b) - Vector(a)
    across = Vector((line.z, 0, -line.x)).normalized()
    up = Vector((0, 1, 0))
    start = Vector((x + a[0], a[1], a[2]))
    ridge = [rng.uniform(0.87, 1.17) for _ in outline]
    vertices, faces, colors = [], [], []
    for row in range(sections + 1):
        t = row / sections
        for side, (u, v) in enumerate(outline):
            end = 0.09 * math.sin(side * 1.7) if row in (0, sections) else 0
            rough = ridge[side] + rng.uniform(-0.075, 0.075)
            taper = 1 - 0.13 * t
            pos = start + line * (t + end * (0.25 if row == sections else 0.32))
            pos += across * (u * width * rough * taper + 0.004 * math.sin(t * 3.4))
            pos += up * (v * height * rough * taper)
            vertices.append(pos)
            burn = math.sin(t * 3.35 + side * 0.59) + rng.uniform(-0.28, 0.28)
            face = (0.223, 0.106, 0.044) if 6 <= side <= 11 else (0.041, 0.020, 0.011)
            soot = 0.20 if t > 0.22 and burn > 0.45 else 0.70 + 0.20 * rng.random()
            stripe = 0.68 + 0.38 * math.sin(side * 2.17 + t * 0.5)
            colors.append(tuple(max(0.004, channel * soot * stripe) for channel in face))
    for row in range(sections):
        for side in range(side_count):
            a0 = row * side_count + side
            a1 = row * side_count + (side + 1) % side_count
            faces.append((a0, a1, a1 + side_count, a0 + side_count))

    for row, sign in ((0, -1), (sections, 1)):
        rim = vertices[row * side_count : (row + 1) * side_count]
        center = sum(rim, Vector()) / side_count - across * width * 0.08
        first = len(vertices)
        for band, scale in enumerate((0.055, 0.18, 0.205, 0.33, 0.36, 0.5, 0.53, 0.71, 0.76, 0.90, 1)):
            for side, position in enumerate(rim):
                jagged = math.sin(side * 2.1 + band * 0.24) * 0.04
                point = center.lerp(position, min(1, scale + jagged * (1 - scale)))
                point += line.normalized() * sign * (0.00024 + 0.0017 * (1 - scale) * math.sin(side * 1.18))
                vertices.append(point)
                earlywood = 0.53 if band in (2, 4, 6, 8, 10) else 0.92
                if side in (1, 4, 10) and band > 3 and abs(jagged) > 0.027:
                    earlywood *= 0.41
                tone = earlywood * rng.uniform(0.79, 1.2) * (1 if row == 0 else 0.62)
                face = (0.290, 0.144, 0.063) if band < 10 else (0.083, 0.035, 0.016)
                colors.append(tuple(channel * tone for channel in face))
        for band in range(10):
            for side in range(side_count):
                a0 = first + band * side_count + side
                a1 = first + band * side_count + (side + 1) % side_count
                face = (a0, a1, a1 + side_count, a0 + side_count)
                faces.append(face if row == 0 else face[::-1])
        core = tuple(range(first, first + side_count))
        faces.append(core[::-1] if row == 0 else core)
    mesh(parent, name, vertices, faces, surface, colors)

    grooves, groove_faces = [], []
    for side, lower, upper in ((6, 5, 11), (8, 5, 10), (9, 7, 12), (11, 4, 8)):
        first = len(grooves)
        for row in range(lower, upper):
            a0 = row * side_count + side
            a1 = row * side_count + (side + 1) % side_count
            left, right = vertices[a0], vertices[a1]
            shift = rng.uniform(0.15, 0.65)
            thickness = rng.uniform(0.028, 0.089)
            lift = up * 0.00085
            grooves.extend((left.lerp(right, shift) + lift, left.lerp(right, shift + thickness) + lift))
        for i in range(first, len(grooves) - 2, 2):
            groove_faces.append((i, i + 1, i + 3, i + 2))
    mesh(parent, '木柴炭化处的细缝', grooves, groove_faces, hot)


def build_firebox(parent, ident):
    """按石炉实测尺寸生成一座炉膛，返回火焰在柴堆中的起点。"""
    x, y, z = FIREBOXES[ident]
    right = ident == 'stockpot'
    rng = random.Random(523 if right else 491)
    stone = surface_material('炉膛熏黑的砖石')
    ash = surface_material('炉灰和木炭')
    wood = surface_material('炭化木皮和劈柴切面')
    hot = surface_material(f'炉内炭缝 {ident}', (0.035, 0.007, 0.003), emission=True)
    soot_lining(parent, x, stone, rng)
    ash_floor(parent, x, right, ash, rng)
    char_fragments(parent, x, right, ash, hot, rng)

    sign = -1 if right else 1
    f0, f1, f2, f3 = (floor_height(depth, right) for depth in (0.522, 0.335, 0.464, 0.384))
    split_log(parent, '炉口露出木纹的劈柴', x,
              (sign * -0.086, f0 + 0.026, 0.522), (sign * 0.104, f1 + 0.027, 0.335),
              0.076, 0.064, wood, hot, rng)
    split_log(parent, '沿炉底搭放的炭化劈柴', x,
              (sign * 0.135, f2 + 0.029, 0.464), (sign * -0.133, f3 + 0.049, 0.384),
              0.073, 0.063, wood, hot, rng)
    split_log(parent, '柴堆旁半烧断的小劈柴', x,
              (sign * -0.139, f2 + 0.019, 0.452), (sign * -0.056, f1 + 0.029, 0.348),
              0.041, 0.043, wood, hot, rng)
    return x, y, z
