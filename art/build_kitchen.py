"""创建《窗边小灶》的中世纪柴火厨房、可操作锅具与厨具。"""

import bpy
import math
import random
import json
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / 'art'
OUT = ROOT / 'public' / 'models'
TEX = ART / 'textures'
for folder in (ART, OUT, TEX):
    folder.mkdir(parents=True, exist_ok=True)
random.seed(127)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)


def co(v):
    """把游戏的 Y 轴向上坐标转换为 Blender 坐标。"""
    return (v[0], -v[2], v[1])


def mat(name, color, rough=0.65, metal=0, emission=0):
    """创建可随 GLB 导出的标准表面材质。"""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Metallic'].default_value = metal
    if emission:
        shader.inputs['Emission Color'].default_value = (*color, 1)
        shader.inputs['Emission Strength'].default_value = emission
    return material


M = {
    'wall': mat('烟熏暖灰灰泥', (0.36, 0.25, 0.15), 0.98),
    'stone': mat('风化砂岩', (0.40, 0.33, 0.24), 0.94),
    'stone_dark': mat('炉膛受烟熏的石块', (0.16, 0.115, 0.075), 0.98),
    'mortar': mat('深色石缝', (0.17, 0.135, 0.095), 1),
    'brick': mat('烧旧红砖', (0.29, 0.115, 0.055), 0.96),
    'wood': mat('旧橡木', (0.30, 0.16, 0.065), 0.79),
    'woodedge': mat('木材切面', (0.32, 0.18, 0.08), 0.83),
    'bark': mat('柴木树皮', (0.095, 0.052, 0.025), 1),
    'iron': mat('黑铁锅外壁', (0.030, 0.023, 0.016), 0.57, 0.42),
    'inside': mat('养护黑铁锅内壁', (0.045, 0.034, 0.021), 0.50, 0.36),
    'rim': mat('铁锅磨亮的边缘', (0.105, 0.092, 0.067), 0.31, 0.64),
    'castiron': mat('锻铁锅架与灯架', (0.028, 0.021, 0.014), 0.78, 0.32),
    'brass': mat('旧黄铜', (0.25, 0.145, 0.045), 0.54, 0.58),
    'dark': mat('炉内暗部', (0.012, 0.007, 0.003), 1),
    'white': mat('米白粗陶', (0.69, 0.54, 0.33), 0.65),
    'blue': mat('古绿釉陶', (0.22, 0.28, 0.15), 0.48),
    'terracotta': mat('红棕陶罐', (0.34, 0.125, 0.052), 0.84),
    'linen': mat('洗旧亚麻', (0.56, 0.47, 0.31), 0.98),
    'red': mat('番茄红', (0.57, 0.028, 0.010), 0.39),
    'green': mat('青菜深绿', (0.10, 0.28, 0.028), 0.62),
    'leaflight': mat('嫩叶黄绿', (0.30, 0.42, 0.055), 0.66),
    'stem': mat('青菜茎', (0.49, 0.60, 0.23), 0.73),
    'mushroom': mat('香菇菌盖', (0.22, 0.105, 0.045), 0.85),
    'cream': mat('蒜瓣与菌柄', (0.75, 0.63, 0.39), 0.84),
    'egg': mat('浅褐鸡蛋', (0.66, 0.46, 0.23), 0.79),
    'tofu': mat('手工豆腐', (0.80, 0.69, 0.44), 0.88),
    'olive': mat('深橄榄色旧玻璃', (0.11, 0.16, 0.025), 0.26, 0.08),
    'soy': mat('酱汁陶瓶', (0.19, 0.065, 0.022), 0.46),
    'water': mat('盛水陶罐', (0.28, 0.17, 0.065), 0.64),
    'cork': mat('天然软木塞', (0.32, 0.205, 0.09), 0.98),
    'wax': mat('蜂蜡蜡烛', (0.72, 0.47, 0.15), 0.86),
    'dryherb': mat('晾干草药', (0.21, 0.24, 0.065), 0.98),
    'coal': mat('暗红炭火', (0.38, 0.025, 0.002), 0.88, 0, 0.7),
    'fire': mat('炉火外焰', (0.95, 0.17, 0.008), 0.5, 0, 2.8),
    'flameheart': mat('金色火心', (1, 0.55, 0.045), 0.5, 0, 4),
    'sky': mat('傍晚金灰天空', (0.42, 0.43, 0.29), 1, 0, 0.25),
    'distant': mat('庭院远树', (0.10, 0.19, 0.07), 0.98),
    'outside1': mat('夕照树叶', (0.28, 0.37, 0.055), 0.93),
    'outside2': mat('阴影树叶', (0.07, 0.16, 0.024), 0.96),
    'outside3': mat('金色树叶', (0.46, 0.39, 0.075), 0.93),
    'tree': mat('庭院树枝', (0.09, 0.075, 0.035), 1),
    'flower': mat('庭院白花', (0.66, 0.57, 0.33), 0.9),
}

# 旧木与砂岩使用打包图片，在浏览器中也能显示纹理。
images = []
for texture in ('aged-oak', 'sandstone'):
    w, h = (256, 768) if texture == 'aged-oak' else (384, 384)
    image = bpy.data.images.new(texture, width=w, height=h)
    pixels = []
    for j in range(h):
        v = j / h
        for i in range(w):
            u = i / w
            n = random.random() - 0.5
            if texture == 'aged-oak':
                bend = 0.018 * math.sin(v * 9) + 0.013 * math.sin(v * 22)
                grain = math.sin((u + bend) * 220) * 0.026 + math.sin((u + bend) * 610) * 0.014
                grain += math.sin(u * 32 + math.sin(v * 6)) * 0.034 + n * 0.024
                for ku, kv in ((0.28, 0.24), (0.76, 0.74)):
                    radius = math.sqrt(((u - ku) * 1.5) ** 2 + ((v - kv) * 0.30) ** 2)
                    grain += math.sin(radius * 300) * 0.032 * math.exp(-radius * 13)
                pixels.extend((0.43 + grain, 0.28 + grain * 0.68, 0.14 + grain * 0.35, 1))
            else:
                d = n * 0.065 + 0.029 * math.sin(u * 35 + math.sin(v * 27)) + 0.024 * math.sin(v * 57 + u * 18)
                fleck = -0.075 if random.random() < 0.025 else 0
                pixels.extend((0.57 + d + fleck, 0.51 + d * 0.85 + fleck, 0.42 + d * 0.65 + fleck, 1))
    image.pixels = pixels
    image.filepath_raw = str(TEX / (texture + '.png'))
    image.file_format = 'PNG'
    image.save()
    target = M['wood' if texture == 'aged-oak' else 'stone']
    shader = target.node_tree.nodes.get('Principled BSDF')
    node = target.node_tree.nodes.new('ShaderNodeTexImage')
    node.image = image
    target.node_tree.links.new(node.outputs['Color'], shader.inputs['Base Color'])
    image.pack()
    image.filepath_raw = '//textures/' + texture + '.png'
    images.append(image)


# 以错开的浅凹点生成铁面锤痕，并单独保存粗糙度和法线。
size = 256
height_field = []
for j in range(size):
    row = []
    v = j / size
    for i in range(size):
        u = i / size
        gx = u * 36
        gy = v * 7
        ix = int(gx)
        iy = int(gy)
        seed = math.sin(ix * 127.1 + iy * 311.7) * 43758.5453
        offset = seed - math.floor(seed)
        dx = gx - ix - 0.5 + (offset - 0.5) * 0.30
        dy = gy - iy - 0.5 + (offset - 0.5) * 0.21
        row.append(-0.022 * math.exp(-(dx * dx + dy * dy) * 19) + 0.003 * math.sin(u * 360 + v * 170))
    height_field.append(row)
texture_pixels = {'iron-patina': [], 'iron-roughness': [], 'iron-hammer-normal': []}
for j in range(size):
    for i in range(size):
        u = i / size
        v = j / size
        h = height_field[j][i]
        patch = 0.016 * math.sin(u * 19 + math.sin(v * 12)) + 0.013 * math.sin(v * 23 + u * 8)
        fine = (random.random() - 0.5) * 0.012
        color = 0.205 + patch + h * 0.40 + fine
        texture_pixels['iron-patina'].extend((color, color * 0.92, color * 0.78, 1))
        rough = 0.57 + patch * 3.5 - h * 2 + fine
        texture_pixels['iron-roughness'].extend((rough, rough, rough, 1))
        dx = (height_field[j][(i - 1) % size] - height_field[j][(i + 1) % size]) * 9
        dy = (height_field[(j - 1) % size][i] - height_field[(j + 1) % size][i]) * 15
        normal = Vector((dx, dy, 1)).normalized()
        texture_pixels['iron-hammer-normal'].extend(
            (normal.x * 0.5 + 0.5, normal.y * 0.5 + 0.5, normal.z * 0.5 + 0.5, 1)
        )
texture_images = {}
for name, pixels in texture_pixels.items():
    image = bpy.data.images.new(name, width=size, height=size)
    if name != 'iron-patina':
        image.colorspace_settings.name = 'Non-Color'
    image.pixels = pixels
    image.filepath_raw = str(TEX / (name + '.png'))
    image.file_format = 'PNG'
    image.save()
    image.pack()
    image.filepath_raw = '//textures/' + name + '.png'
    texture_images[name] = image
    images.append(image)
for key in ('iron', 'inside'):
    material = M[key]
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get('Principled BSDF')
    rough = nodes.new('ShaderNodeTexImage')
    rough.image = texture_images['iron-roughness']
    links.new(rough.outputs['Color'], shader.inputs['Roughness'])
    normal = nodes.new('ShaderNodeTexImage')
    normal.image = texture_images['iron-hammer-normal']
    mapping = nodes.new('ShaderNodeNormalMap')
    mapping.inputs['Strength'].default_value = 0.62 if key == 'iron' else 0.42
    links.new(normal.outputs['Color'], mapping.inputs['Color'])
    links.new(mapping.outputs['Normal'], shader.inputs['Normal'])
    if key == 'iron':
        color = nodes.new('ShaderNodeTexImage')
        color.image = texture_images['iron-patina']
        links.new(color.outputs['Color'], shader.inputs['Base Color'])

M['handle'] = mat('红棕旧木锅柄', (0.30, 0.11, 0.045), 0.64)
image = bpy.data.images.new('reddish-worn-handle', width=128, height=512)
pixels = []
for j in range(512):
    v = j / 512
    for i in range(128):
        u = i / 128
        bend = 0.10 * math.sin(v * 7) + 0.035 * math.sin(v * 19)
        d = (
            0.018 * math.sin((u + bend) * 85)
            + 0.014 * math.sin(u * 28 + v * 5)
            + (random.random() - 0.5) * 0.012
        )
        wear = max(0, (v - 0.85) / 0.15) * 0.040
        pixels.extend((0.43 + d + wear, 0.215 + d * 0.72 + wear * 0.65, 0.12 + d * 0.5 + wear * 0.35, 1))
image.pixels = pixels
image.filepath_raw = str(TEX / 'reddish-worn-handle.png')
image.file_format = 'PNG'
image.save()
image.pack()
image.filepath_raw = '//textures/reddish-worn-handle.png'
images.append(image)
node = M['handle'].node_tree.nodes.new('ShaderNodeTexImage')
node.image = image
M['handle'].node_tree.links.new(
    node.outputs['Color'], M['handle'].node_tree.nodes.get('Principled BSDF').inputs['Base Color']
)


def finish(o, name, material=None, parent=None, smooth=False):
    """命名并设置材质，可把对象接入指定交互组。"""
    o.name = name
    if material:
        o.data.materials.append(M.get(material, material))
    if smooth and o.type == 'MESH':
        for p in o.data.polygons:
            p.use_smooth = True
    if parent:
        bpy.context.view_layer.update()
        world = o.matrix_world.copy()
        o.parent = parent
        o.matrix_world = world
    return o


def group(name, location=(0, 0, 0), parent=None):
    """创建以游戏坐标定位的空对象，供运行时查找和替换。"""
    o = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(o)
    o.location = co(location)
    bpy.context.view_layer.update()
    if parent:
        bpy.context.view_layer.update()
        world = o.matrix_world.copy()
        o.parent = parent
        o.matrix_world = world
    return o


def box(name, location, size, material, bevel=0.01, parent=None):
    """创建带圆角的长方体。"""
    bpy.ops.mesh.primitive_cube_add(size=1, location=co(location))
    o = bpy.context.object
    o.scale = (size[0], size[2], size[1])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new('柔和边缘', 'BEVEL')
        b.width = bevel
        b.segments = 3
        n = o.modifiers.new('平整面法线', 'WEIGHTED_NORMAL')
    return finish(o, name, material, parent)


def sphere(name, location, scale, material, parent=None, segments=24):
    """创建缩放后的球面，用于食材和圆润陶器。"""
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments, ring_count=max(8, segments // 2), radius=1, location=co(location)
    )
    o = bpy.context.object
    o.scale = (scale[0], scale[2], scale[1])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, material, parent, True)


def cyl(name, location, radius, depth, material, parent=None, vertices=32):
    """创建竖直圆柱。"""
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=co(location))
    return finish(bpy.context.object, name, material, parent, True)


def rod(name, a, b, radius, material, parent=None, vertices=16):
    """在两个游戏坐标之间创建圆杆。"""
    av, bv = Vector(co(a)), Vector(co(b))
    d = bv - av
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=d.length, location=(av + bv) * 0.5
    )
    o = bpy.context.object
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    return finish(o, name, material, parent, True)


def torus(name, location, radius, thickness, material, parent=None):
    """创建水平圆环。"""
    bpy.ops.mesh.primitive_torus_add(
        major_radius=radius, minor_radius=thickness, major_segments=48, minor_segments=10, location=co(location)
    )
    return finish(bpy.context.object, name, material, parent, True)


def lathe(name, center, profile, material, parent=None, segments=64):
    """把半径和高度组成的剖面旋转为中空器皿。"""
    vertices = []
    faces = []
    for r, y in profile:
        for s in range(segments):
            a = s / segments * math.tau
            vertices.append(co((center[0] + r * math.cos(a), center[1] + y, center[2] + r * math.sin(a))))
    for j in range(len(profile) - 1):
        for s in range(segments):
            a = j * segments + s
            b = j * segments + (s + 1) % segments
            faces.append((a, b, b + segments, a + segments))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name='环绕纹理')
    low = min(y for _, y in profile)
    high = max(y for _, y in profile)
    for polygon in mesh.polygons:
        row = polygon.index // segments
        column = polygon.index % segments
        coordinates = [
            (column / segments, (profile[row][1] - low) / max(high - low, 0.001)),
            ((column + 1) / segments, (profile[row][1] - low) / max(high - low, 0.001)),
            ((column + 1) / segments, (profile[row + 1][1] - low) / max(high - low, 0.001)),
            (column / segments, (profile[row + 1][1] - low) / max(high - low, 0.001)),
        ]
        for loop, value in zip(polygon.loop_indices, coordinates):
            uv.data[loop].uv = value
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    return finish(o, name, material, parent, True)


def curve(name, points, radius, material, parent=None):
    """以柔和曲线创建把手、枝条或茎。"""
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.bevel_depth = radius
    data.bevel_resolution = 3
    s = data.splines.new('BEZIER')
    s.bezier_points.add(len(points) - 1)
    for p, v in zip(s.bezier_points, points):
        p.co = co(v)
        p.handle_left_type = 'AUTO'
        p.handle_right_type = 'AUTO'
    o = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(o)
    return finish(o, name, material, parent)


def leaf_mesh(name, center, length, width, angle, material, parent=None):
    """创建有尖端、弯曲边缘和中脊的薄叶片。"""
    vertices = []
    faces = []
    ca, sa = math.cos(angle), math.sin(angle)
    for i in range(9):
        f = i / 8
        u = (f - 0.5) * length
        half = math.sin(math.pi * f) ** 0.8 * width * 0.5
        for lateral in (-1, 0, 1):
            v = half * lateral
            x = center[0] + u * ca - v * sa
            y = center[1] + u * sa + v * ca
            z = center[2] + (0.014 * math.sin(math.pi * f) if lateral == 0 else 0.002 * math.sin(f * 12))
            vertices.append(co((x, y, z)))
    for i in range(8):
        for j in range(2):
            a = i * 3 + j
            faces.append((a, a + 3, a + 4, a + 1))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    finish(o, name, material, parent, True)
    o.data.materials[0].use_backface_culling = False
    return o


def mesh_object(name, vertices, faces, material, parent=None, bevel=0):
    """创建带有平面 UV 的网格，用于石块、拱门和工具。"""
    data = bpy.data.meshes.new(name)
    data.from_pydata([co(v) for v in vertices], [], faces)
    data.update()
    uv = data.uv_layers.new(name='表面纹理')
    for polygon in data.polygons:
        normal = polygon.normal
        axes = (0, 1) if abs(normal.z) > 0.6 else ((0, 2) if abs(normal.y) > 0.6 else (1, 2))
        for loop in polygon.loop_indices:
            vertex = data.vertices[data.loops[loop].vertex_index].co
            uv.data[loop].uv = (vertex[axes[0]] * 2, vertex[axes[1]] * 2)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    if bevel:
        mod = obj.modifiers.new('石头与铁器圆角', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new('平整法线', 'WEIGHTED_NORMAL')
    return finish(obj, name, material, parent)


def arch_block(name, cx, cy, front, back, inner, outer, start, end, material, parent):
    """创建一块有厚度的拱门石楔。"""
    vertices = []
    for z in (front, back):
        for radius in (inner, outer):
            for angle in (start, end):
                vertices.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius, z))
    return mesh_object(
        name,
        vertices,
        [(0, 2, 3, 1), (4, 5, 7, 6), (0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3)],
        material,
        parent,
        0.005,
    )


def perforated_cap(name, cx, cz, left, right, back, front, radius, parent):
    """创建中间开圆孔的石炉顶板。"""
    vertices = []
    segments = 64
    for y in (0.872, 0.933):
        for layer in (0, 1):
            for i in range(segments):
                a = i / segments * math.tau
                dx, dz = math.cos(a), math.sin(a)
                if layer == 0:
                    r = radius
                else:
                    r = min(
                        (right - cx) / dx if dx > 1e-8 else ((left - cx) / dx if dx < -1e-8 else 999),
                        (front - cz) / dz if dz > 1e-8 else ((back - cz) / dz if dz < -1e-8 else 999),
                    )
                vertices.append((cx + dx * r, y, cz + dz * r))
    faces = []
    for i in range(segments):
        j = (i + 1) % segments
        faces.extend(
            [
                (i, j, segments + j, segments + i),
                (2 * segments + i, 3 * segments + i, 3 * segments + j, 2 * segments + j),
                (i, 2 * segments + i, 2 * segments + j, j),
                (segments + i, segments + j, 3 * segments + j, 3 * segments + i),
            ]
        )
    return mesh_object(name, vertices, faces, 'stone', parent, 0.004)


# 三组背景可分别隐藏，锅具和料碟独立保留。
environment = group('scene_environment')
worktop = group('scene_worktop')
hearth = group('stove_hearth')
environment['description'] = '灰泥、石墙、格窗、庭院、陶罐、草药与烛台'
worktop['description'] = '旧木案台、亚麻布和石槽'
hearth['description'] = '石砌双炉膛、敞开拱门和锻铁锅架'

# 用粗木板、榫接横梁和铁钉构成案台。
for side in (-1, 1):
    box('粗木案台底梁', (side * 1.97, 0.69, -0.12), (1.86, 0.23, 1.42), 'wood', 0.025, worktop)
for j in range(6):
    for side in (-1, 1):
        box(
            '有接缝的旧木案板',
            (side * 1.97, 0.858, -0.79 + j * 0.255),
            (1.86, 0.084, 0.247),
            'wood',
            0.015,
            worktop,
        )
for x in (-2.60, 2.60):
    box('案台实木脚柱', (x, 0.39, 0.36), (0.15, 0.78, 0.16), 'wood', 0.018, worktop)
    for y in (0.67, 0.80):
        sphere('案台锻铁钉', (x, y, 0.62), (0.012, 0.012, 0.004), 'castiron', worktop, 12)
box('案台前横梁', (0, 0.46, 0.60), (5.8, 0.10, 0.10), 'wood', 0.018, worktop)
box('后墙灰泥', (0, 1.07, -1.06), (6.3, 0.36, 0.18), 'wall', 0.02, environment)
box('窗上灰泥', (0, 2.95, -1.06), (6.3, 0.54, 0.18), 'wall', 0.02, environment)
box('左侧石墙', (-2.6, 1.99, -1.06), (1.25, 1.55, 0.18), 'wall', 0.02, environment)
box('右侧石墙', (2.35, 1.99, -1.06), (1.85, 1.55, 0.18), 'wall', 0.02, environment)
for side in (-1, 1):
    for row in range(7):
        for col in range(3):
            x = side * (1.86 + col * 0.35) + random.uniform(-0.025, 0.025)
            box(
                '露出的旧墙石',
                (x, 1.18 + row * 0.205, -0.948),
                (0.32 + random.random() * 0.03, 0.18, 0.065),
                'stone',
                0.022,
                environment,
            )
# 粗横梁和斜撑包住木格窗。
for x in (-1.82, 1.45):
    box('格窗木边框', (x, 1.98, -0.97), (0.12, 1.47, 0.18), 'wood', 0.018, environment)
for y in (1.27, 2.68):
    box('格窗横梁', (-0.185, y, -0.97), (3.40, 0.12, 0.18), 'wood', 0.018, environment)
for x in (-0.77, 0.36):
    box('主窗框立柱', (x, 1.98, -0.948), (0.082, 1.35, 0.15), 'wood', 0.012, environment)
for x in (-1.54, -1.26, -0.98, -0.50, -0.22, 0.06, 0.62, 0.90, 1.18):
    box('细木格竖条', (x, 1.98, -0.94), (0.028, 1.32, 0.075), 'wood', 0.006, environment)
for y in (1.57, 1.89, 2.21, 2.48):
    box('细木格横条', (-0.185, y, -0.938), (3.22, 0.028, 0.075), 'wood', 0.005, environment)
for x in (-1.61, -1.20, -0.35, 0.06, 0.87, 1.25):
    rod('上窗菱形格', (x - 0.16, 2.50, -0.92), (x, 2.66, -0.92), 0.012, 'wood', environment)
    rod('上窗菱形格', (x, 2.66, -0.92), (x + 0.16, 2.50, -0.92), 0.012, 'wood', environment)
box('宽旧木窗台', (-0.185, 1.245, -0.87), (3.64, 0.12, 0.39), 'wood', 0.022, environment)
box('屋顶大横梁', (0, 2.86, -0.84), (6.2, 0.21, 0.23), 'wood', 0.025, environment)
for side in (-1, 1):
    brace = box('斜木梁', (side * 1.95, 2.57, -0.84), (0.19, 1.05, 0.20), 'wood', 0.018, environment)
    brace.rotation_euler[1] = side * math.radians(37)
# 夕照庭院以多层树叶、篱笆和石径构成。
box('傍晚天色', (0, 2.6, -5.2), (12, 6, 0.1), 'sky', 0, environment)
box('庭院草地', (0, 0.40, -3.2), (10, 0.08, 4), 'distant', 0.01, environment)
for x in (-3, -2.5, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, 2.5, 3):
    box('庭院木篱笆', (x, 1.10, -4.4), (0.045, 0.70, 0.04), 'wood', 0.008, environment)
for y in (0.94, 1.20):
    box('篱笆横木', (0, y, -4.39), (6.3, 0.04, 0.04), 'wood', 0.006, environment)
for tx, tz, top in [(-2.0, -3.6, 3.6), (1.7, -3.9, 3.4), (0.4, -4.7, 3.2)]:
    branch = curve(
        '庭院弯树干',
        [(tx - 0.1, 0.4, tz), (tx, 1.6, tz), (tx + 0.16, 2.7, tz), (tx - 0.1, top, tz)],
        0.052,
        'tree',
        environment,
    )
    for i, p in enumerate(branch.data.splines[0].bezier_points):
        p.radius = 1 - i * 0.23
    for j in range(10):
        angle = j * 2.4
        by = 1.35 + j * 0.22
        ex = tx + math.cos(angle) * random.uniform(0.45, 1.1)
        twig = curve(
            '庭院分枝',
            [(tx, by, tz), (tx + math.cos(angle) * 0.35, by + 0.17, tz), (ex, by + 0.35, tz - 0.1)],
            0.009,
            'tree',
            environment,
        )
        for i, p in enumerate(twig.data.splines[0].bezier_points):
            p.radius = 1 - i * 0.35
        for k in range(17):
            f = random.random()
            x = tx + (ex - tx) * f + random.uniform(-0.15, 0.15)
            y = by + 0.3 + random.uniform(-0.2, 0.25)
            leaf_mesh(
                '庭院错落树叶',
                (x, y, tz + random.uniform(-0.18, 0.18)),
                random.uniform(0.10, 0.22),
                random.uniform(0.05, 0.10),
                random.uniform(-3, 3),
                random.choice(['outside1', 'outside2', 'outside3']),
                environment,
            )
for i in range(150):
    x = random.uniform(-3.7, 3.7)
    y = random.uniform(0.8, 1.5)
    leaf_mesh(
        '庭院低灌木',
        (x, y, random.uniform(-3.6, -3.0)),
        0.18,
        0.09,
        random.uniform(-3, 3),
        random.choice(['outside1', 'outside2', 'outside3']),
        environment,
    )
for i in range(14):
    x = random.uniform(-1.5, 1.5)
    y = random.uniform(1.05, 1.5)
    rod('庭院花茎', (x, 0.75, -3.0), (x, y, -3.0), 0.004, 'green', environment)
    for k in range(5):
        a = k * math.tau / 5
        sphere(
            '庭院小白花',
            (x + math.cos(a) * 0.025, y + math.sin(a) * 0.025, -2.99),
            (0.023, 0.023, 0.01),
            'flower',
            environment,
            12,
        )


# 陶罐、草药束、窗台植物和蜂蜡烛台。
def crock(name, pos, r=0.10, height=0.22, material='terracotta', parent=environment):
    """创建开口粗陶罐。"""
    x, y, z = pos
    return lathe(
        name,
        pos,
        [
            (0, 0),
            (r * 0.76, 0),
            (r, 0.07),
            (r * 0.96, height * 0.70),
            (r * 0.65, height * 0.88),
            (r * 0.70, height),
            (r * 0.58, height),
            (r * 0.56, height * 0.85),
            (r * 0.82, 0.07),
            (0, 0.025),
        ],
        material,
        parent,
        40,
    )


for pos, r, h, ma in [
    ((-1.59, 1.31, -0.89), 0.14, 0.24, 'terracotta'),
    ((1.98, 0.9, -0.78), 0.14, 0.28, 'white'),
    ((2.61, 0.9, -0.70), 0.15, 0.29, 'terracotta'),
    ((-2.34, 0.9, -0.78), 0.16, 0.31, 'terracotta'),
]:
    crock('粗陶储物罐', pos, r, h, ma)
    if pos[0] > 1.9:
        cyl('木罐盖', (pos[0], pos[1] + h + 0.012, pos[2]), r * 0.72, 0.024, 'wood', environment, 32)
        sphere('罐盖钮', (pos[0], pos[1] + h + 0.042, pos[2]), (0.024, 0.022, 0.024), 'wood', environment, 12)
for i in range(15):
    a = i * 2.4
    x = -1.59 + math.cos(a) * 0.15
    z = -0.89 + math.sin(a) * 0.09
    y = 1.73 + random.uniform(-0.05, 0.15)
    rod('窗台香草茎', (-1.59, 1.54, -0.89), (x, y, z), 0.004, 'green', environment)
    for f in (0.6, 0.85, 1):
        leaf_mesh(
            '窗台香草叶',
            (-1.59 + (x + 1.59) * f, 1.54 + (y - 1.54) * f, z),
            0.10,
            0.044,
            a,
            'outside1',
            environment,
        )
rod('干草药挂杆', (1.67, 2.28, -0.83), (2.75, 2.28, -0.83), 0.018, 'castiron', environment)
for x in (1.87, 2.20, 2.54):
    torus('草药麻绳结', (x, 2.19, -0.81), 0.020, 0.003, 'linen', environment)
    for i in range(7):
        bx = x + random.uniform(-0.075, 0.075)
        by = 1.76 + random.uniform(-0.1, 0.1)
        rod('干草药茎', (x, 2.18, -0.81), (bx, by, -0.79), 0.003, 'dryherb', environment)
        for k in range(4):
            leaf_mesh(
                '垂挂草药叶',
                (bx, by + k * 0.07, -0.78),
                0.11,
                0.045,
                random.uniform(-2, 0),
                'dryherb',
                environment,
            )
for x, y in ((2.82, 1.83), (-2.65, 1.90)):
    box('烛台墙面铁座', (x, y, -0.91), (0.075, 0.19, 0.04), 'castiron', 0.014, environment)
    curve(
        '烛台弯臂',
        [(x, y - 0.04, -0.89), (x, y - 0.04, -0.63), (x, y + 0.03, -0.59)],
        0.014,
        'castiron',
        environment,
    )
    cyl('烛台接蜡盘', (x, y + 0.04, -0.59), 0.065, 0.012, 'castiron', environment)
    cyl('蜂蜡蜡烛', (x, y + 0.12, -0.59), 0.025, 0.16, 'wax', environment)
    flame = sphere('蜡烛火焰', (x, y + 0.228, -0.59), (0.015, 0.037, 0.014), 'flameheart', environment, 16)
# 左侧粗石槽没有现代水管。
box('石槽槽底', (-2.09, 0.924, -0.34), (0.89, 0.045, 0.59), 'stone', 0.035, worktop)
box('石槽暗色槽内', (-2.09, 0.952, -0.34), (0.71, 0.018, 0.42), 'dark', 0.035, worktop)
for x in (-2.53, -1.65):
    box('石槽侧壁', (x, 1.003, -0.34), (0.095, 0.18, 0.67), 'stone', 0.035, worktop)
for z in (-0.64, -0.04):
    box('石槽前后壁', (-2.09, 1.003, z), (0.92, 0.18, 0.095), 'stone', 0.035, worktop)

# 石炉由独立石块和拱门构成，门洞直接通向有柴火的炉膛。
box('石炉后墙', (0, 0.70, -0.49), (1.83, 0.40, 0.14), 'stone_dark', 0.018, hearth)
box('炉膛暗底', (0, 0.54, 0.03), (1.83, 0.075, 1.04), 'stone_dark', 0.018, hearth)
for x in (-0.88, -0.08, 0.88):
    for row in range(3):
        box(
            '炉门间石柱',
            (x, 0.60 + row * 0.103, 0.51),
            (0.17 if x else 0.15, 0.096, 0.17),
            'stone',
            0.012,
            hearth,
        )
for x in (-0.42, 0.43):
    for row in range(2):
        for side in (-1, 1):
            box(
                '拱门侧石',
                (x + side * 0.215, 0.595 + row * 0.075, 0.515),
                (0.085, 0.068, 0.16),
                'stone',
                0.009,
                hearth,
            )
    for i in range(9):
        arch_block(
            '楔形拱门石',
            x,
            0.685,
            0.585,
            0.40,
            0.17,
            0.247,
            i * math.pi / 9 + 0.014,
            (i + 1) * math.pi / 9 - 0.014,
            'stone',
            hearth,
        )
    for side in (-1, 1):
        box('拱上烧旧砖', (x + side * 0.13, 0.876, 0.52), (0.24, 0.076, 0.15), 'brick', 0.012, hearth)
perforated_cap('左侧开孔炉顶', -0.42, 0.02, -0.935, 0.005, -0.55, 0.57, 0.183, hearth)
perforated_cap('右侧开孔炉顶', 0.43, -0.13, 0.005, 0.935, -0.55, 0.57, 0.158, hearth)
for x in (-0.94, 0.94):
    box('石炉侧壁', (x, 0.71, 0.01), (0.10, 0.40, 1.12), 'stone', 0.022, hearth)
for x, z, ident in [(-0.42, 0.02, 'wok'), (0.43, -0.13, 'stockpot')]:
    # 锅架用三只短脚承托锅底，中央留出柴火热气通道。
    for i in range(3):
        angle = i * math.tau / 3 + 0.45
        ca, sa = math.cos(angle), math.sin(angle)
        r = 0.20 if ident == 'wok' else 0.22
        top = 1.003 if ident == 'wok' else 0.960
        curve(
            '柴火炉锻铁承托脚',
            [
                (x + ca * 0.275, 0.936, z + sa * 0.275),
                (x + ca * 0.245, 0.951, z + sa * 0.245),
                (x + ca * r, top - 0.007, z + sa * r),
            ],
            0.012,
            'castiron',
            hearth,
        )
    fire = group('stove_fire_' + ident, (x, 0.685, 0.565), hearth)
    fire['opening_width'] = 0.34
    fire['opening_height'] = 0.31
    for j in range(6):
        dx = random.uniform(-0.12, 0.12)
        dz = random.uniform(0.26, 0.46)
        sphere('红炭', (x + dx, 0.575, dz), (0.045, 0.018, 0.033), 'coal', fire, 12)
    for j in range(3):
        rod(
            '炉膛交错柴木',
            (x - 0.115, 0.59 + j * 0.025, 0.29 + j * 0.02),
            (x + 0.115, 0.60 + j * 0.025, 0.43 - j * 0.035),
            0.025,
            'bark',
            fire,
            12,
        )
    for j in range(7):
        flame = sphere(
            '炉内橙黄火舌',
            (
                x + random.uniform(-0.11, 0.11),
                0.65 + random.uniform(0, 0.07),
                0.34 + random.uniform(-0.04, 0.08),
            ),
            (0.017, 0.055 + random.random() * 0.03, 0.018),
            'fire' if j % 2 else 'flameheart',
            fire,
            12,
        )

# 两口锅均为厚壁黑铁，锅内留空供运行时烹饪。
wok = group('pot_wok', (-0.42, 0.90, 0.02))
wok['rim_y'] = 1.122
wok['bottom_y'] = 0.970
outer = lathe(
    '宽浅黑铁炒锅',
    (-0.42, 0.90, 0.02),
    [
        (0, 0.055),
        (0.115, 0.055),
        (0.17, 0.078),
        (0.23, 0.125),
        (0.282, 0.18),
        (0.307, 0.219),
        (0.300, 0.227),
        (0.278, 0.191),
        (0.225, 0.14),
        (0.165, 0.095),
        (0.11, 0.070),
        (0, 0.070),
    ],
    'iron',
    wok,
)
outer.data.materials.append(M['inside'])
for polygon in outer.data.polygons:
    if polygon.index // 64 >= 6:
        polygon.material_index = 1
        # 锅底使用平面 UV，中心不会出现放射状的法线接缝。
        for loop in polygon.loop_indices:
            vertex = outer.data.vertices[outer.data.loops[loop].vertex_index].co
            outer.data.uv_layers.active.data[loop].uv = (
                (vertex.x + 0.42) / 0.62 + 0.5,
                (-vertex.y - 0.02) / 0.62 + 0.5,
            )
torus('炒锅厚铁口沿', (-0.42, 1.122, 0.02), 0.303, 0.008, 'rim', wok)
rod('炒锅锻铁柄颈', (-0.64, 1.075, 0.19), (-0.7632, 1.09579, 0.2978), 0.0231, 'rim', wok)
handle_profile = [
    (0, 0),
    (0.027, 0),
    (0.037, 0.015),
    (0.040, 0.045),
    (0.036, 0.12),
    (0.032, 0.24),
    (0.035, 0.32),
    (0.040, 0.38),
    (0.038, 0.404),
    (0.028, 0.419),
    (0.013, 0.427),
    (0, 0.430),
]
handle = lathe(
    '收腰红棕旧木炒锅柄',
    (0, 0, 0),
    [(radius * 0.77, height * 0.77) for radius, height in handle_profile],
    'handle',
    segments=48,
)
a = Vector(co((-0.7555, 1.09425, 0.2901)))
b = Vector(co((-0.9942, 1.11735, 0.5057)))
handle.location = a
handle.rotation_euler = (b - a).to_track_quat('Z', 'Y').to_euler()
finish(handle, handle.name, parent=wok)
for x, z in [(-0.7016, 0.2516), (-0.7555, 0.2978)]:
    sphere('铁柄铆钉', (x, 1.11581, z), (0.00693, 0.00308, 0.00693), 'rim', wok, 12)
curve(
    '炒锅辅助小耳',
    [(-0.20, 1.08, -0.14), (-0.12, 1.11, -0.22), (-0.18, 1.12, -0.29), (-0.28, 1.09, -0.25)],
    0.013,
    'rim',
    wok,
)
stock = group('pot_stockpot', (0.43, 0.90, -0.13))
stock['rim_y'] = 1.163
stock['bottom_y'] = 0.963
pot = lathe(
    '双耳厚壁黑铁汤锅',
    (0.43, 0.90, -0.13),
    [
        (0, 0.05),
        (0.20, 0.05),
        (0.231, 0.066),
        (0.236, 0.25),
        (0.232, 0.264),
        (0.223, 0.264),
        (0.223, 0.075),
        (0.195, 0.063),
        (0, 0.063),
    ],
    'iron',
    stock,
)
pot.data.materials.append(M['inside'])
for polygon in pot.data.polygons:
    if polygon.index // 64 >= 5:
        polygon.material_index = 1
        for loop in polygon.loop_indices:
            vertex = pot.data.vertices[pot.data.loops[loop].vertex_index].co
            pot.data.uv_layers.active.data[loop].uv = (
                (vertex.x - 0.43) / 0.48 + 0.5,
                (-vertex.y + 0.13) / 0.48 + 0.5,
            )
torus('汤锅厚铁口沿', (0.43, 1.163, -0.13), 0.231, 0.008, 'rim', stock)
torus('汤锅下缘', (0.43, 0.964, -0.13), 0.222, 0.005, 'rim', stock)
for side in (-1, 1):
    x = 0.43 + side * 0.225
    curve(
        '汤锅锻铁双耳',
        [(x, 1.105, -0.22), (x + side * 0.105, 1.12, -0.22), (x + side * 0.12, 1.12, -0.04), (x, 1.105, -0.04)],
        0.017,
        'rim',
        stock,
    )
    for z in (-0.21, -0.05):
        sphere('汤锅耳柄铆钉', (x, 1.12, z), (0.010, 0.010, 0.010), 'rim', stock, 12)

# 亚麻布由起伏网格形成，在案台前侧自然下垂。
vertices = []
faces = []
for i in range(20):
    for j in range(18):
        x = -1.40 + i * 0.018
        z = 0.11 + j * 0.033
        y = 0.905 + 0.005 * math.sin(i * 0.7 + j * 0.4) - max(0, z - 0.47) * 0.8
        vertices.append((x, y, z))
for i in range(19):
    for j in range(17):
        a = i * 18 + j
        faces.append((a, a + 18, a + 19, a + 1))
mesh_object('垂在台边的亚麻布', vertices, faces, 'linen', worktop)
for i in (2, 3, 16, 17):
    pts = []
    for j in range(18):
        z = 0.11 + j * 0.033
        y = 0.910 + 0.005 * math.sin(i * 0.7 + j * 0.4) - max(0, z - 0.47) * 0.8
        pts.append((-1.40 + i * 0.018, y, z))
    curve('亚麻布深色织条', pts, 0.0017, 'blue', worktop)

# 备料区：交互组与食物几何分离，替换精模时保留容器。
layout = {}


def prep(ident, pos, r=0.14, ma='white'):
    """建立备料容器和可替换的食物组，并记录位置。"""
    parent = group('pick_' + ident, pos)
    tray = lathe(
        'tray_' + ident,
        pos,
        [
            (0, 0.003),
            (r * 0.72, 0.003),
            (r, 0.019),
            (r, 0.027),
            (r * 0.91, 0.031),
            (r * 0.74, 0.017),
            (0, 0.017),
        ],
        ma,
        parent,
        48,
    )
    food = group('food_' + ident, pos, parent)
    layout[ident] = {
        'position': list(pos),
        'foodBaseY': pos[1] + 0.025,
        'maxSize': r * 1.65,
        'replaceNode': 'food_' + ident,
        'containerNode': 'tray_' + ident,
    }
    return parent, food


# 番茄放在右后方的带柄木砧板上。
box('备料橡木砧板', (1.40, 0.918, -0.45), (0.66, 0.032, 0.52), 'wood', 0.05)
rod('砧板圆柄', (1.40, 0.92, -0.22), (1.40, 0.92, -0.10), 0.055, 'wood')
tom, tf = prep('tomato', (1.40, 0.944, -0.45), 0.19, 'white')
for dx, dz, s in [(-0.075, -0.02, 0.078), (0.075, 0.025, 0.083), (0, 0.075, 0.069)]:
    x = 1.40 + dx
    z = -0.45 + dz
    sphere('番茄果实', (x, 0.985 + s * 0.47, z), (s, s * 0.86, s), 'red', tf)
    for k in range(5):
        a = k * math.tau / 5
        o = sphere(
            '番茄星形萼片',
            (x + math.cos(a) * s * 0.25, 1.00 + s * 0.9, z + math.sin(a) * s * 0.25),
            (s * 0.28, 0.006, s * 0.10),
            'green',
            tf,
            12,
        )
        o.rotation_euler[2] = -a
# 绿叶与香菇摆在左右两只浅碟中。
gr, gf = prep('greens', (1.99, 0.903, -0.48), 0.23, 'blue')
for i in range(7):
    a = i * 0.8
    x = 1.99 + math.cos(a) * 0.09
    z = -0.48 + math.sin(a) * 0.075
    rod('青菜白梗', (1.94, 0.935, -0.40), (x, 0.969, z), 0.012, 'stem', gf)
    leaf = sphere(
        '青菜叶片', (x, 0.97, z - 0.04), (0.052, 0.022, 0.104), 'green' if i % 2 else 'leaflight', gf, 16
    )
    leaf.rotation_euler[2] = a * 0.2
    curve('叶脉', [(x, 0.986, z + 0.03), (x, 0.994, z - 0.03), (x, 0.985, z - 0.12)], 0.002, 'stem', gf)
mu, mf = prep('mushroom', (-1.27, 0.904, -0.62), 0.18, 'white')
for dx, dz in [(-0.07, -0.01), (0.055, -0.04), (0.02, 0.08)]:
    x = -1.27 + dx
    z = -0.62 + dz
    cyl('香菇菌柄', (x, 0.957, z), 0.021, 0.066, 'cream', mf, 20)
    lathe(
        '香菇菌盖',
        (x, 0.977, z),
        [(0, 0), (0.04, 0), (0.067, 0.015), (0.060, 0.036), (0.035, 0.052), (0, 0.056)],
        'mushroom',
        mf,
        36,
    )
    for a in (0.6, 2.1):
        rod(
            '香菇花刀',
            (x - math.cos(a) * 0.031, 1.027, z - math.sin(a) * 0.031),
            (x + math.cos(a) * 0.031, 1.027, z + math.sin(a) * 0.031),
            0.003,
            'cream',
            mf,
            8,
        )
eg, ef = prep('egg', (-1.46, 0.904, -0.60), 0.14, 'blue')
for x, z in [(-1.50, -0.62), (-1.40, -0.57)]:
    sphere('带壳鸡蛋', (x, 0.972, z), (0.044, 0.060, 0.044), 'egg', ef)
to, ff = prep('tofu', (2.50, 0.904, -0.40), 0.17, 'white')
for i in range(2):
    for j in range(3):
        box('豆腐块', (2.45 + i * 0.075, 0.952, -0.48 + j * 0.071), (0.067, 0.060, 0.065), 'tofu', 0.007, ff)
ga, gg = prep('garlic', (1.64, 0.904, 0.18), 0.115, 'terracotta')
for dx, dz in [(-0.04, -0.01), (0.04, 0.02), (0, 0.05)]:
    sphere('蒜瓣', (1.64 + dx, 0.955, 0.18 + dz), (0.025, 0.039, 0.022), 'cream', gg, 20)


# 调味容器以圆腹、壶把、塞子和木盖区分，各组原点供运行时拾取。
def condiment(ident, pos, height):
    """创建调味容器父对象，并记录精模替换的位置。"""
    parent = group('pick_' + ident, pos)
    food = group('food_' + ident, pos, parent)
    layout[ident] = {
        'position': list(pos),
        'foodBaseY': pos[1],
        'maxSize': height,
        'replaceNode': 'food_' + ident,
    }
    return food


pos = (2.52, 0.904, -0.82)
x, y, z = pos
oil = condiment('oil', pos, 0.36)
lathe(
    '圆腹旧玻璃油瓶',
    pos,
    [
        (0, 0),
        (0.045, 0),
        (0.078, 0.025),
        (0.091, 0.09),
        (0.087, 0.17),
        (0.060, 0.235),
        (0.030, 0.267),
        (0.027, 0.309),
        (0.031, 0.316),
        (0.026, 0.322),
        (0.021, 0.316),
        (0.022, 0.275),
        (0.048, 0.237),
        (0.072, 0.17),
        (0.075, 0.07),
        (0, 0.02),
    ],
    'olive',
    oil,
    48,
)
lathe(
    '油瓶天然软木塞',
    (x, y + 0.307, z),
    [(0, 0), (0.022, 0), (0.024, 0.022), (0.029, 0.025), (0.028, 0.042), (0.021, 0.046), (0, 0.046)],
    'cork',
    oil,
    32,
)
curve(
    '油瓶手工小环把',
    [(x - 0.065, y + 0.22, z), (x - 0.126, y + 0.22, z), (x - 0.13, y + 0.12, z), (x - 0.085, y + 0.10, z)],
    0.009,
    'olive',
    oil,
)
torus('油瓶颈麻绳', (x, y + 0.285, z), 0.029, 0.003, 'linen', oil)

pos = (2.22, 0.904, -0.83)
x, y, z = pos
soy = condiment('soy', pos, 0.29)
lathe(
    '圆腹生抽陶壶',
    pos,
    [
        (0, 0),
        (0.052, 0),
        (0.087, 0.033),
        (0.093, 0.10),
        (0.075, 0.17),
        (0.043, 0.215),
        (0.039, 0.244),
        (0.031, 0.25),
        (0.027, 0.244),
        (0.030, 0.217),
        (0.063, 0.17),
        (0.078, 0.08),
        (0, 0.025),
    ],
    'soy',
    soy,
    48,
)
lathe(
    '生抽壶木塞',
    (x, y + 0.237, z),
    [(0, 0), (0.027, 0), (0.031, 0.024), (0.029, 0.032), (0, 0.034)],
    'wood',
    soy,
    32,
)
curve(
    '生抽壶弯把',
    [(x + 0.069, y + 0.19, z), (x + 0.139, y + 0.19, z), (x + 0.141, y + 0.081, z), (x + 0.085, y + 0.056, z)],
    0.012,
    'soy',
    soy,
)
curve(
    '生抽壶短流口',
    [(x - 0.061, y + 0.15, z + 0.012), (x - 0.099, y + 0.194, z + 0.018), (x - 0.115, y + 0.222, z + 0.022)],
    0.019,
    'soy',
    soy,
)

pos = (1.92, 0.904, -0.83)
x, y, z = pos
salt = condiment('salt', pos, 0.20)
lathe(
    '粗陶盐罐',
    pos,
    [
        (0, 0),
        (0.059, 0),
        (0.079, 0.025),
        (0.081, 0.10),
        (0.071, 0.153),
        (0.071, 0.168),
        (0.062, 0.171),
        (0.059, 0.154),
        (0.069, 0.10),
        (0.066, 0.04),
        (0, 0.02),
    ],
    'white',
    salt,
    48,
)
lathe(
    '盐罐旧木盖',
    (x, y + 0.167, z),
    [(0, 0), (0.073, 0), (0.080, 0.007), (0.076, 0.019), (0.021, 0.025), (0.018, 0.043), (0, 0.047)],
    'wood',
    salt,
    40,
)

pos = (2.72, 0.904, 0.13)
x, y, z = pos
pepper = condiment('pepper', pos, 0.25)
lathe(
    '胡椒矮木罐',
    pos,
    [
        (0, 0),
        (0.060, 0),
        (0.075, 0.022),
        (0.082, 0.075),
        (0.080, 0.145),
        (0.071, 0.197),
        (0.065, 0.207),
        (0.056, 0.204),
        (0.064, 0.17),
        (0.066, 0.07),
        (0, 0.022),
    ],
    'wood',
    pepper,
    48,
)
for level, radius in ((0.037, 0.078), (0.171, 0.078)):
    torus('木罐束圈', (x, y + level, z), radius, 0.004, 'castiron', pepper)
lathe(
    '胡椒木罐盖',
    (x, y + 0.203, z),
    [(0, 0), (0.065, 0), (0.075, 0.007), (0.073, 0.019), (0.028, 0.025), (0.023, 0.041), (0, 0.044)],
    'wood',
    pepper,
    40,
)
for i in range(10):
    angle = i * math.tau / 10
    curve(
        '木罐拼板细缝',
        [
            (x + math.cos(angle) * 0.075, y + 0.025, z + math.sin(angle) * 0.075),
            (x + math.cos(angle) * 0.083, y + 0.10, z + math.sin(angle) * 0.083),
            (x + math.cos(angle) * 0.075, y + 0.19, z + math.sin(angle) * 0.075),
        ],
        0.0011,
        'bark',
        pepper,
    )
wa = group('pick_water', (-2.65, 0.904, -0.76))
wf = group('food_water', (-2.65, 0.904, -0.76), wa)
lathe(
    '陶制注水壶',
    (-2.65, 0.904, -0.76),
    [
        (0, 0),
        (0.09, 0),
        (0.11, 0.04),
        (0.105, 0.23),
        (0.09, 0.25),
        (0.083, 0.25),
        (0.095, 0.05),
        (0.078, 0.02),
        (0, 0.02),
    ],
    'water',
    wf,
    48,
)
curve(
    '陶壶把手',
    [(-2.74, 1.11, -0.76), (-2.85, 1.12, -0.76), (-2.85, 0.98, -0.76), (-2.75, 0.95, -0.76)],
    0.018,
    'water',
    wf,
)
layout['water'] = {
    'position': [-2.65, 0.904, -0.76],
    'foodBaseY': 0.904,
    'maxSize': 0.30,
    'replaceNode': 'food_water',
}
# 无交互的砧板属于案台组，隐藏背景时可以统一移除。
for obj in list(bpy.context.scene.objects):
    if obj.type in {'MESH', 'CURVE'} and obj.parent is None:
        world = obj.matrix_world.copy()
        obj.parent = worktop
        obj.matrix_world = world

serve = group('serve_plate', (1.24, 0.90, 0.30))
lathe(
    '盛菜粗陶盘',
    (1.24, 0.90, 0.30),
    [(0, 0.003), (0.19, 0.003), (0.263, 0.035), (0.271, 0.043), (0.255, 0.050), (0.18, 0.022), (0, 0.022)],
    'white',
    serve,
    64,
)
torus('陶盘褐色细边', (1.24, 0.945, 0.30), 0.259, 0.003, 'terracotta', serve)

# 厨具各有独立父对象。工具盘给形状和实际尺寸提供参照。
tray = group('tool_tray', (1.96, 0.90, 0.22))
box('厨具旧木托盘底', (1.96, 0.914, 0.22), (0.48, 0.025, 0.65), 'wood', 0.024, tray)
for x in (1.72, 2.20):
    box('工具盘侧边', (x, 0.932, 0.22), (0.016, 0.035, 0.65), 'wood', 0.007, tray)
for z in (-0.10, 0.54):
    box('工具盘端边', (1.96, 0.932, z), (0.48, 0.035, 0.016), 'wood', 0.007, tray)
spatula = group('tool_spatula', (1.83, 0.93, 0.20))
# 铲面前宽后窄，前缘抬起，轮廓不会与棍棒混淆。
vertices = [
    (1.758, 0.936, -0.064),
    (1.902, 0.936, -0.064),
    (1.89, 0.941, 0.055),
    (1.852, 0.946, 0.10),
    (1.808, 0.946, 0.10),
    (1.770, 0.941, 0.055),
    (1.758, 0.943, -0.064),
    (1.902, 0.943, -0.064),
    (1.89, 0.947, 0.055),
    (1.852, 0.951, 0.10),
    (1.808, 0.951, 0.10),
    (1.770, 0.947, 0.055),
]
faces = [(0, 1, 2, 3, 4, 5), (6, 11, 10, 9, 8, 7)] + [
    (i, (i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)
]
mesh_object('宽面锻铁锅铲', vertices, faces, 'rim', spatula, 0.002)
rod('铁铲细柄', (1.83, 0.947, 0.09), (1.83, 0.950, 0.29), 0.010, 'rim', spatula)
rod('铁铲旧木握柄', (1.83, 0.950, 0.27), (1.83, 0.950, 0.48), 0.017, 'wood', spatula, 20)
for z in (0.31, 0.43):
    sphere('铲柄黄铜铆钉', (1.83, 0.968, z), (0.005, 0.003, 0.005), 'brass', spatula, 12)
ladle = group('tool_ladle', (2.08, 0.925, 0.20))
lathe(
    '凹面大汤勺勺碗',
    (2.08, 0.925, -0.015),
    [
        (0, 0.002),
        (0.028, 0.002),
        (0.057, 0.017),
        (0.077, 0.044),
        (0.074, 0.049),
        (0.068, 0.044),
        (0.050, 0.022),
        (0.025, 0.011),
        (0, 0.010),
    ],
    'rim',
    ladle,
    48,
)
torus('汤勺薄口沿', (2.08, 0.972, -0.015), 0.074, 0.003, 'rim', ladle)
curve('汤勺弯铁柄', [(2.08, 0.966, 0.05), (2.08, 0.975, 0.14), (2.08, 0.95, 0.29)], 0.009, 'rim', ladle)
rod('汤勺旧木握柄', (2.08, 0.950, 0.28), (2.08, 0.950, 0.48), 0.017, 'wood', ladle, 20)
for tool in (spatula, ladle):
    tool['source'] = '本项目 Blender 原创基础模型，可在精模载入后单独隐藏'


def optimize_for_export():
    """按父对象和全部材质合并几何，保留可分别隐藏的组。"""
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.context.scene.objects:
        if obj.type in {'MESH', 'CURVE'}:
            obj.select_set(True)
    bpy.context.view_layer.objects.active = next(
        obj for obj in bpy.context.selected_objects if obj.type == 'MESH'
    )
    bpy.ops.object.convert(target='MESH')
    batches = {}
    for obj in list(bpy.context.scene.objects):
        if obj.type != 'MESH':
            continue
        key = (obj.parent.name if obj.parent else '', tuple(material.name for material in obj.data.materials))
        batches.setdefault(key, []).append(obj)
    for (parent_name, materials), objects in batches.items():
        if len(objects) < 2:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for obj in objects:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objects[0]
        bpy.ops.object.join()
        bpy.context.object.name = (parent_name or '静态') + '_' + materials[0]
    bpy.ops.object.select_all(action='DESELECT')


# 相机供源场景检查。实时页面可独立使用底图和锅具。
scene = bpy.context.scene
scene.world.color = (0.075, 0.055, 0.030)
bpy.ops.object.camera_add(location=co((0, 1.58, 1.45)))
camera = bpy.context.object
camera.name = '第一人称预览相机'
target = Vector(co((0, 0.99, -0.10)))
camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
camera.data.lens = 24
scene.camera = camera
for name, position, target, energy, color, size in [
    ('窗外金色暮光', (-1.6, 3.2, -3.1), (0, 0.85, 0.2), 480, (1, 0.77, 0.48), 2.7),
    ('室内柔和补光', (0, 2.5, 2.4), (0, 0.85, -0.2), 210, (1, 0.85, 0.65), 4.0),
]:
    bpy.ops.object.light_add(type='AREA', location=co(position))
    light = bpy.context.object
    light.name = name
    light.data.energy = energy
    light.data.color = color
    light.data.size = size
    light.rotation_euler = (Vector(co(target)) - light.location).to_track_quat('-Z', 'Y').to_euler()
bpy.ops.object.light_add(type='SUN', location=co((-2, 4, -4)))
sun = bpy.context.object
sun.name = '穿过格窗的夕阳'
sun.data.energy = 2.1
sun.data.angle = 0.07
sun.data.color = (1, 0.73, 0.40)
sun.rotation_euler = (Vector(co((0.7, 0.7, 0.6))) - sun.location).to_track_quat('-Z', 'Y').to_euler()
for x in (-0.42, 0.43):
    bpy.ops.object.light_add(type='POINT', location=co((x, 0.68, 0.46)))
    light = bpy.context.object
    light.name = '炉膛暖光'
    light.data.energy = 8
    light.data.color = (1, 0.20, 0.015)
    light.data.shadow_soft_size = 0.09
scene.render.engine = 'CYCLES'
scene.cycles.samples = 40
scene.render.resolution_x = 1440
scene.render.resolution_y = 1000
scene.render.resolution_percentage = 80
scene.view_settings.view_transform = 'AgX'
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = str(ART / 'kitchen-preview.png')
bpy.ops.object.camera_add(location=co((1.96, 1.55, 0.93)))
tool_camera = bpy.context.object
tool_camera.name = '厨具比例检查相机'
tool_camera.data.lens = 39
tool_camera.rotation_euler = (
    (Vector(co((1.96, 0.94, 0.20))) - tool_camera.location).to_track_quat('-Z', 'Y').to_euler()
)
bpy.ops.wm.save_as_mainfile(filepath=str(ART / 'window-wok-kitchen.blend'))
optimize_for_export()
bpy.ops.export_scene.gltf(
    filepath=str(OUT / 'kitchen.glb'),
    export_format='GLB',
    export_yup=True,
    export_apply=True,
    export_cameras=False,
    export_lights=False,
    export_extras=True,
)
layout_document = {
    'coordinateSystem': 'glTF Y-up',
    'counterY': 0.90,
    'style': '温暖中世纪柴火厨房',
    'groups': {
        'environment': 'scene_environment',
        'worktop': 'scene_worktop',
        'hearth': 'stove_hearth',
        'spatula': 'tool_spatula',
        'ladle': 'tool_ladle',
        'toolTray': 'tool_tray',
    },
    'wok': {
        'node': 'pot_wok',
        'origin': [-0.42, 0.90, 0.02],
        'rimY': 1.122,
        'insideBottomY': 0.970,
        'insideRadius': 0.282,
        'woodGripLength': 0.3311,
    },
    'stockpot': {
        'node': 'pot_stockpot',
        'origin': [0.43, 0.90, -0.13],
        'rimY': 1.163,
        'insideBottomY': 0.963,
        'insideRadius': 0.223,
    },
    'fireboxes': {
        'wok': {
            'node': 'stove_fire_wok',
            'center': [-0.42, 0.685, 0.565],
            'openingWidth': 0.34,
            'openingHeight': 0.31,
            'clearOpeningCenterY': 0.71625,
            'clearOpeningHeight': 0.2775,
            'openingFloorY': 0.5775,
            'openingTopY': 0.855,
            'firePosition': [-0.42, 0.66, 0.43],
        },
        'stockpot': {
            'node': 'stove_fire_stockpot',
            'center': [0.43, 0.685, 0.565],
            'openingWidth': 0.34,
            'openingHeight': 0.31,
            'clearOpeningCenterY': 0.71625,
            'clearOpeningHeight': 0.2775,
            'openingFloorY': 0.5775,
            'openingTopY': 0.855,
            'firePosition': [0.43, 0.66, 0.43],
        },
    },
    'servePlate': {'node': 'serve_plate', 'origin': [1.24, 0.90, 0.30], 'foodY': 0.965},
    'tools': {
        'spatula': {
            'node': 'tool_spatula',
            'headWidth': 0.144,
            'length': 0.544,
            'headCenter': [1.83, 0.943, 0.01],
        },
        'ladle': {
            'node': 'tool_ladle',
            'bowlDiameter': 0.154,
            'length': 0.572,
            'bowlCenter': [2.08, 0.95, -0.015],
        },
        'tray': {'node': 'tool_tray', 'size': [0.48, 0.05, 0.65], 'origin': [1.96, 0.90, 0.22]},
    },
    'ingredients': layout,
}
(ART / 'asset-layout.json').write_text(
    json.dumps(layout_document, ensure_ascii=False, indent=2), encoding='utf-8'
)
print('MEDIEVAL_KITCHEN_EXPORT_READY', flush=True)
bpy.ops.render.render(write_still=True)
print('MEDIEVAL_KITCHEN_PREVIEW_READY', flush=True)
