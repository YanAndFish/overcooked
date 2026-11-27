"""用 Tripo 整料和 Blender 切料重建菜市模型、十二张料碟图、十四张成菜图与五张调料图。

先完成切料和菜品：Blender -b --factory-startup --python art/market_food.py -- --phase cuts
原始整料下载后：Blender -b --factory-startup --python art/market_food.py -- --phase all
只处理指定整料：在参数中加入 --ids potato carrot。
"""
import argparse
import ast
import importlib.util
import json
import math
import random
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / 'public' / 'models'
UI = ROOT / 'public' / 'ui'
IDS = ('potato', 'carrot', 'bell-pepper', 'eggplant', 'lotus-root', 'corn')
SEASONINGS = ('oil', 'salt', 'soy', 'pepper', 'water')
LEGACY_IDS = ('tomato', 'egg', 'greens', 'mushroom', 'tofu', 'garlic')
LEGACY_DISHES = ('tomato-eggs', 'garlic-greens', 'pan-tofu', 'tomato-egg-soup', 'mushroom-tofu-soup', 'greens-tofu-soup')
DISHES = ('pepper-potatoes', 'three-delights', 'garlic-eggplant', 'pepper-eggs', 'lotus-stir-fry', 'corn-lotus-soup', 'tomato-potato-soup', 'carrot-corn-soup')
MATERIALS = {}
PROTOTYPES = {}
COOKED_MATERIALS = {}
CURRENT_DISH = ''
CHECKS = {'models': {}, 'images': {}, 'seasonings': {}, 'lotusHoles': {}}
spec = importlib.util.spec_from_file_location('pantry_helpers', ROOT / 'art' / 'pantry_thumbnails.py')
pantry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pantry)


def reset():
    """清空 Blender 场景和本次材质缓存。"""
    global CURRENT_DISH
    CURRENT_DISH = ''
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATERIALS.clear()
    PROTOTYPES.clear()
    COOKED_MATERIALS.clear()
    pantry.MATERIALS.clear()


def material(name, color, rough=.48, metal=0):
    """创建能随 GLB 导出的食材材质。"""
    if name in MATERIALS:
        return MATERIALS[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Metallic'].default_value = metal
    MATERIALS[name] = mat
    return mat


def palette():
    """返回切面、表皮和玉米芯的颜色，避免用同一种颜色代替整块食材。"""
    return {
        'potato': material('土豆淡黄切面', (.83, .67, .32), .64),
        'potato-edge': material('土豆切边', (.70, .51, .20), .67),
        'carrot': material('胡萝卜橙色切面', (.72, .13, .008), .54),
        'carrot-heart': material('胡萝卜浅色心', (.95, .34, .045), .56),
        'carrot-vein': material('胡萝卜细纹', (.82, .21, .016), .6),
        'pepper-skin': material('青椒深绿外皮', (.055, .21, .022), .30),
        'pepper-flesh': material('青椒浅绿切面', (.38, .56, .10), .54),
        'eggplant-skin': material('茄子紫皮', (.12, .020, .15), .32),
        'eggplant-flesh': material('茄子乳白瓤', (.78, .73, .50), .66),
        'seed': material('茄子浅褐种子', (.39, .29, .14), .8),
        'lotus': material('莲藕米白切面', (.83, .76, .54), .62),
        'lotus-skin': material('莲藕薄褐皮', (.48, .32, .16), .77),
        'corn': material('饱满金黄玉米粒', (.97, .43, .012), .36),
        'corn-light': material('浅黄玉米粒', (1, .59, .045), .40),
        'corn-core': material('玉米浅色芯', (.82, .76, .52), .76),
        'garlic': material('切碎蒜片', (.85, .76, .50), .65),
        'egg': material('嫩黄炒蛋', (.96, .57, .055), .47),
        'tomato': material('煮熟番茄块', (.69, .055, .017), .36),
    }


def root(name):
    """创建原点位于零点的独立导出节点。"""
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    return obj


def finish(obj, name, mat=None, parent=None, smooth=True):
    """设置名称、材质和父对象，并为网格补齐 UV。"""
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    if obj.type == 'MESH':
        if smooth:
            for face in obj.data.polygons:
                face.use_smooth = True
        if not obj.data.uv_layers:
            uv = obj.data.uv_layers.new(name='食材表面')
            for face in obj.data.polygons:
                axes = (0, 1) if abs(face.normal.z) > .6 else ((0, 2) if abs(face.normal.y) > .6 else (1, 2))
                for loop in face.loop_indices:
                    point = obj.data.vertices[obj.data.loops[loop].vertex_index].co
                    uv.data[loop].uv = (point[axes[0]], point[axes[1]])
    if parent:
        bpy.context.view_layer.update()
        world = obj.matrix_world.copy()
        obj.parent = parent
        obj.matrix_world = world
    return obj


def mesh(name, vertices, faces, mats, parent, assignments=None, bevel=0):
    """创建可按面区分表皮与瓤的切料。"""
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    for mat in mats:
        data.materials.append(mat)
    if assignments:
        for face, index in zip(data.polygons, assignments):
            face.material_index = index
    if bevel:
        mod = obj.modifiers.new('切边轻微圆角', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        obj.modifiers.new('平整切面法线', 'WEIGHTED_NORMAL')
    return finish(obj, name, parent=parent, smooth=False)


def ellipsoid(name, position, scale, mat, parent=None, segments=12, rings=8):
    """创建低面数的种子或玉米粒。"""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=position)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, mat, parent)


def cylinder(name, position, radius, depth, mat, parent=None, vertices=40):
    """创建圆片或芯部，侧壁与切面可另行分配材质。"""
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=position)
    return finish(bpy.context.object, name, mat, parent, smooth=False)


def rounded_box(name, location, size, mat, parent, bevel=.015):
    """创建带切边的小块食材。"""
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = obj.modifiers.new('切边圆角', 'BEVEL')
    mod.width = bevel
    mod.segments = 2
    obj.modifiers.new('平整切面法线', 'WEIGHTED_NORMAL')
    return finish(obj, name, mat, parent, smooth=False)


def join_group(group):
    """把一组食材合成一个多材质网格，保留独立父节点。"""
    objects = [obj for obj in group.children_recursive if obj.type in {'MESH', 'CURVE'}]
    if not objects:
        return
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.convert(target='MESH')
    if len(objects) > 1:
        bpy.ops.object.join()
    bpy.context.object.name = group.name + '_geometry'


def group_bounds(group):
    """返回一组可见网格的世界坐标包围盒。"""
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ vertex.co for obj in group.children_recursive if obj.type == 'MESH' for vertex in obj.data.vertices]
    if not points:
        raise RuntimeError(group.name + ' 没有网格')
    return Vector([min(p[i] for p in points) for i in range(3)]), Vector([max(p[i] for p in points) for i in range(3)])


def normalize(group, on_floor=False, horizontal=False):
    """把最长边归一为一米；整料底面归零，切料以自身中心为原点。"""
    objects = [obj for obj in group.children_recursive if obj.type == 'MESH']
    if horizontal:
        points = np.array([tuple(obj.matrix_world @ vertex.co) for obj in objects for vertex in obj.data.vertices][::3])
        center = points.mean(axis=0)
        values, vectors = np.linalg.eigh(np.cov((points - center).T))
        axis = Vector(vectors[:, np.argmax(values)])
        if axis.z < 0:
            axis = -axis
        rotation = axis.rotation_difference(Vector((1, 0, 0))).to_matrix().to_4x4()
        for obj in objects:
            obj.matrix_world = rotation @ obj.matrix_world
    low, high = group_bounds(group)
    center = (low + high) * .5
    if on_floor:
        center.z = low.z
    scale = 1 / max(high - low)
    transform = Matrix.Scale(scale, 4) @ Matrix.Translation(-center)
    for obj in objects:
        matrix = transform @ obj.matrix_world
        obj.data.transform(matrix)
        obj.data.update()
        obj.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()


def potato(group, chunky=False):
    """创建细土豆丝或独立滚刀块，两种切法分别导出。"""
    p = palette()
    if not chunky:
        vertices = []
        for i in range(7):
            x = -.5 + i / 6
            bend = .016 * math.sin(i * .7)
            vertices.extend([(x, -.020, bend - .022), (x, .020, bend - .022), (x, .020, bend + .022), (x, -.020, bend + .022)])
        faces = [(3, 2, 1, 0), (24, 25, 26, 27)]
        for i in range(6):
            for j in range(4):
                a = i * 4 + j
                b = i * 4 + (j + 1) % 4
                faces.append((a, b, b + 4, a + 4))
        mesh('细土豆丝', vertices, faces, [p['potato'], p['potato-edge']], group, [1, 1] + [0] * 24, .004)
    else:
        vertices = [(-.42, -.28, -.22), (.32, -.32, -.19), (.40, .25, -.17), (-.26, .31, -.20), (-.25, -.18, .30), (.26, -.18, .23), (.19, .23, .26), (-.20, .20, .35)]
        mesh('独立土豆滚刀块', vertices, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], [p['potato'], p['potato-edge']], group, [1, 0, 0, 1, 0, 0], .035)


def carrot(group):
    """创建有浅色心和放射细纹的胡萝卜薄片。"""
    p = palette()
    body = cylinder('胡萝卜薄片', (0, 0, 0), .5, .08, p['carrot'], group, 48)
    mod = body.modifiers.new('薄片柔边', 'BEVEL')
    mod.width = .008
    mod.segments = 2
    cylinder('胡萝卜浅色心', (0, 0, 0), .205, .084, p['carrot-heart'], group, 36)
    for side in (-1, 1):
        for i in range(12):
            a = i * math.tau / 12
            obj = rounded_box('胡萝卜切面细纹', (math.cos(a) * .30, math.sin(a) * .30, side * .043), (.16, .009, .003), p['carrot-vein'], group, .002)
            obj.rotation_euler.z = a


def pepper(group):
    """创建带深绿外皮和浅绿内侧的弯曲青椒条。"""
    p = palette()
    vertices = []
    steps = 20
    for i in range(steps + 1):
        a = -.30 + i / steps * 2.48
        lift = .025 * math.sin(a * 2)
        for radius, z in ((.47, -.055), (.47, .055), (.35, .055), (.35, -.055)):
            vertices.append((radius * math.cos(a), radius * math.sin(a), z + lift))
    faces = [(0, 1, 2, 3), (steps * 4 + 3, steps * 4 + 2, steps * 4 + 1, steps * 4)]
    assignments = [1, 1]
    for i in range(steps):
        for j in range(4):
            a = i * 4 + j
            b = i * 4 + (j + 1) % 4
            faces.append((a, b, b + 4, a + 4))
            assignments.append(0 if j == 0 else 1)
    mesh('弯曲青椒条', vertices, faces, [p['pepper-skin'], p['pepper-flesh']], group, assignments, .008)


def eggplant(group):
    """创建斜切茄块，紫皮包住两端可见的乳白瓤。"""
    p = palette()
    segments = 28
    vertices = []
    for side in (-1, 1):
        for i in range(segments):
            a = i * math.tau / segments
            y, z = math.cos(a) * .39, math.sin(a) * .39
            x = side * .34 + (.14 if side < 0 else -.10) * y
            vertices.append((x, y, z))
    faces = [tuple(range(segments - 1, -1, -1)), tuple(range(segments, segments * 2))]
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((i, j, j + segments, i + segments))
    mesh('紫皮乳白茄块', vertices, faces, [p['eggplant-flesh'], p['eggplant-skin']], group, [0, 0] + [1] * segments, .012)
    for side in (-1, 1):
        for i in range(7):
            a = i * 2.4
            y, z = math.cos(a) * .18, math.sin(a) * .18
            x = side * .34 + (.14 if side < 0 else -.10) * y + side * .003
            ellipsoid('茄瓤细种子', (x, y, z), (.004, .018, .009), p['seed'], group, 8, 6)


def lotus(group):
    """用布尔切除八个贯穿孔，藕孔有内壁而非贴在表面的黑点。"""
    p = palette()
    obj = cylinder('八孔莲藕片', (0, 0, 0), .5, .12, p['lotus'], group, 64)
    obj.data.materials.append(p['lotus-skin'])
    for face in obj.data.polygons:
        if abs(face.normal.z) < .5:
            face.material_index = 1
    holes = [(0, 0, .048)] + [(math.cos(i * math.tau / 7) * .29, math.sin(i * math.tau / 7) * .29, .082) for i in range(7)]
    for x, y, radius in holes:
        cutter = cylinder('藕孔切除工具', (x, y, 0), radius, .5, None, vertices=24)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new('切出贯穿藕孔', 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.solver = 'EXACT'
        mod.object = cutter
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)
    bevel = obj.modifiers.new('藕孔边缘柔化', 'BEVEL')
    bevel.width = .005
    bevel.segments = 1
    obj['through_holes'] = 8


def corn(group):
    """创建能看到四排玉米粒和两端浅色芯的玉米段。"""
    p = palette()
    core = cylinder('玉米浅色芯', (0, 0, 0), .35, .52, p['corn-core'], group, 36)
    core.rotation_euler.y = math.pi / 2
    for row in range(4):
        x = -.18 + row * .12
        for i in range(12):
            a = i * math.tau / 12 + (row % 2) * .02
            obj = ellipsoid('饱满玉米粒', (x, math.cos(a) * .36, math.sin(a) * .36), (.067, .092, .091), p['corn' if (row + i) % 4 else 'corn-light'], group, 10, 6)
            obj.rotation_euler.x = a


BUILDERS = {'potato': potato, 'carrot': carrot, 'bell-pepper': pepper, 'eggplant': eggplant, 'lotus-root': lotus, 'corn': corn}


def build_cut(ident, name='cut', chunky=False):
    """建立独立切料节点，最长边一米，几何中心归零。"""
    group = root(name)
    if ident == 'potato':
        potato(group, chunky)
    else:
        BUILDERS[ident](group)
    join_group(group)
    normalize(group)
    return group


def verify_lotus(group):
    """从每个孔的正上方投射射线，检查八孔都真正贯穿。"""
    vertices, faces = [], []
    for obj in group.children_recursive:
        if obj.type != 'MESH':
            continue
        offset = len(vertices)
        vertices.extend([obj.matrix_world @ vertex.co for vertex in obj.data.vertices])
        faces.extend([tuple(index + offset for index in face.vertices) for face in obj.data.polygons])
    tree = BVHTree.FromPolygons(vertices, faces)
    centers = [(0, 0)] + [(math.cos(i * math.tau / 7) * .29, math.sin(i * math.tau / 7) * .29) for i in range(7)]
    hits = [tree.ray_cast(Vector((x, y, 1)), Vector((0, 0, -1)), 2)[0] is None for x, y in centers]
    solid = tree.ray_cast(Vector((.45, 0, 1)), Vector((0, 0, -1)), 2)[0] is not None
    assert all(hits) and solid, '藕孔未全部贯穿或切片主体缺失'
    CHECKS['lotusHoles'] = {'realThroughHoles': sum(hits), 'solidSliceConfirmed': solid}


def import_whole(ident, target_triangles=3000, texture_size=512):
    """导入 Tripo 整料，减少面数、缩小图片并把长食材自然横放。"""
    path = ROOT / 'art' / 'tripo' / f'market-{ident}.glb'
    if not path.is_file():
        return None
    group = root('whole')
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    imported = set(bpy.data.objects) - before
    meshes = [obj for obj in imported if obj.type == 'MESH']
    if not meshes:
        raise RuntimeError(str(path) + ' 没有网格')
    for obj in meshes:
        bpy.context.view_layer.update()
        matrix = obj.matrix_world.copy()
        obj.parent = group
        obj.matrix_world = matrix
    for obj in imported:
        if obj.type != 'MESH':
            bpy.data.objects.remove(obj, do_unlink=True)
    total = sum(sum(max(1, len(face.vertices) - 2) for face in obj.data.polygons) for obj in meshes)
    for obj in meshes:
        if total > target_triangles:
            bpy.context.view_layer.objects.active = obj
            decimate = obj.modifiers.new('整料轻量化', 'DECIMATE')
            decimate.ratio = max(.025, target_triangles / total)
            decimate.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=decimate.name)
        for mat in obj.data.materials:
            if mat and mat.use_nodes:
                for node in mat.node_tree.nodes:
                    if node.type == 'TEX_IMAGE' and node.image:
                        image = node.image
                        width, height = image.size
                        if max(width, height) > texture_size:
                            scale = texture_size / max(width, height)
                            image.scale(max(1, round(width * scale)), max(1, round(height * scale)))
                            image.pack()
    normalize(group, on_floor=True, horizontal=ident != 'bell-pepper')
    # 把藕的切口和玉米露粒的一侧转向玩家，长轴依然横向。
    if ident in {'lotus-root', 'corn'}:
        rotation = Matrix.Rotation(math.pi, 4, 'Z' if ident == 'lotus-root' else 'X')
        for obj in group.children_recursive:
            if obj.type == 'MESH':
                obj.matrix_world = rotation @ obj.matrix_world
        normalize(group, on_floor=True)
    join_group(group)
    group['source'] = 'Tripo 原始完整食材：' + path.name
    return group


def export_model(ident, include_raw=True):
    """导出切料和可用的 Tripo 整料；缺少原始整料时明确记录。"""
    reset()
    cut = build_cut(ident)
    if ident == 'lotus-root':
        verify_lotus(cut)
    if ident == 'potato':
        build_cut(ident, 'chunk', True)
    whole = import_whole(ident) if include_raw else None
    if include_raw and whole is None:
        raise FileNotFoundError('整料尚未下载：market-' + ident + '.glb。可以先运行 --phase cuts 制作切料与新菜图。')
    target = MODELS / f'market-{ident}.glb'
    options = dict(filepath=str(target), export_format='GLB', export_yup=True, export_apply=True, export_cameras=False, export_lights=False, export_animations=False, export_extras=True, export_image_format='JPEG', export_image_quality=65)
    bpy.ops.export_scene.gltf(**options)
    if target.stat().st_size > 450 * 1024 and whole:
        for obj in whole.children_recursive:
            if obj.type != 'MESH':
                continue
            bpy.context.view_layer.objects.active = obj
            decimate = obj.modifiers.new('进一步缩小整料', 'DECIMATE')
            decimate.ratio = .60
            decimate.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=decimate.name)
        for image in bpy.data.images:
            if max(image.size) > 384:
                ratio = 384 / max(image.size)
                image.scale(max(1, round(image.size[0] * ratio)), max(1, round(image.size[1] * ratio)))
                image.pack()
        options['export_image_quality'] = 57
        bpy.ops.export_scene.gltf(**options)
    required = ['whole', 'cut'] if whole else ['cut']
    if ident == 'potato':
        required.append('chunk')
    nodes = {obj.name: obj for obj in bpy.context.scene.objects}
    assert all(name in nodes for name in required)
    for name in required:
        low, high = group_bounds(nodes[name])
        assert abs(max(high - low) - 1) < .002, f'{ident}/{name} 归一化后最长边不是一米：{list(high - low)}'
    assert target.stat().st_size <= 450 * 1024, ident + ' 模型超过 450 KiB'
    CHECKS['models'][ident] = {'path': str(target.relative_to(ROOT)), 'bytes': target.stat().st_size, 'wholeFromTripo': bool(whole), 'nodes': required, 'textureMax': max((max(image.size) for image in bpy.data.images), default=0)}
    print('MARKET_MODEL_READY', ident, CHECKS['models'][ident], flush=True)


def prepare_render(width=768, height=512, samples=32):
    """设置透明横图和与旧食材图相近的温暖陶皿光线。"""
    scene = bpy.context.scene
    meshes = [obj for obj in scene.objects if obj.type in {'MESH', 'CURVE'} and not obj.hide_render]
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ vertex.co for obj in meshes if obj.type == 'MESH' for vertex in obj.data.vertices]
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    center = (low + high) * .5
    data = bpy.data.cameras.new('暖陶料碟镜头')
    camera = bpy.data.objects.new('暖陶料碟镜头', data)
    scene.collection.objects.link(camera)
    camera.location = center + Vector((2.4, -6.5, 5.6))
    camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
    data.type = 'ORTHO'
    inverse = camera.rotation_euler.to_quaternion().inverted()
    projected = [inverse @ (p - center) for p in points]
    projected_width = max(p.x for p in projected) - min(p.x for p in projected)
    projected_height = max(p.y for p in projected) - min(p.y for p in projected)
    data.ortho_scale = max(projected_width * 1.20, projected_height * width / height * 1.08)
    offset = Vector(((max(p.x for p in projected) + min(p.x for p in projected)) * .5, (max(p.y for p in projected) + min(p.y for p in projected)) * .5, 0))
    camera.location += camera.rotation_euler.to_quaternion() @ offset
    scene.camera = camera
    scene.world = bpy.data.worlds.new('温暖柔光')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.75, .80, .84, 1)
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = .35
    pantry.area_light('左侧柔窗光', (-3.5, -4, 6), 460, (1, .90, .73), 4.5, center)
    pantry.area_light('室内补光', (4, -.5, 3), 160, (.88, .91, 1), 3.5, center)
    pantry.area_light('陶碟轮廓光', (-1, 3, 4), 250, (1, .87, .65), 3, center)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'WEBP'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.quality = 92
    scene.view_settings.view_transform = 'AgX'


def tableware(soup=False):
    """创建浅陶炒盘或有明显深度的汤碗。"""
    mat = material('暖色浅陶', (.73, .59, .39), .36)
    if soup:
        profile = [(0, .015), (.46, .015), (.68, .12), (.88, .43), (.90, .46), (.87, .48), (.83, .45), (.63, .16), (0, .10)]
    else:
        profile = [(0, .015), (.54, .015), (.78, .055), (1, .16), (1.005, .18), (.97, .19), (.75, .105), (0, .08)]
    pantry.lathe('暖色手作汤碗' if soup else '暖色浅陶盘', profile, mat, 80)
    bpy.ops.mesh.primitive_torus_add(major_radius=.875 if soup else .984, minor_radius=.008, major_segments=80, minor_segments=8, location=(0, 0, .468 if soup else .182))
    finish(bpy.context.object, '陶器浅褐细边', material('陶器褐边', (.44, .28, .12), .43))


def render_file(path, samples=32, soup=False):
    """真实渲染透明横图，并记录图片尺寸。"""
    prepare_render(768, 512, samples)
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    CHECKS['images'][path.name] = {'path': str(path.relative_to(ROOT)), 'width': 768, 'height': 512, 'bytes': path.stat().st_size, 'transparent': True}
    print('MARKET_IMAGE_READY', path.name, flush=True)


def render_plated(ident, samples=32):
    """在暖色浅陶碟上摆放横向整料，输出食材篮横图。"""
    reset()
    whole = import_whole(ident)
    if not whole:
        print('MARKET_PLATED_PENDING', ident, flush=True)
        return False
    whole.scale = (1.32, 1.32, 1.32)
    whole.rotation_euler.z = -.13 if ident in {'carrot', 'eggplant', 'corn', 'lotus-root'} else .07
    whole.location.z = .10
    tableware()
    render_file(UI / f'plated-{ident}.webp', samples)
    return True


def adopt_scene_food(name, horizontal=False):
    """把场景已有食材归入一个独立组，保留导入模型的真实世界位置。"""
    group = root(name)
    parts = [obj for obj in bpy.context.scene.objects if obj.type in {'MESH', 'CURVE'}]
    bpy.context.view_layer.update()
    for obj in parts:
        world = obj.matrix_world.copy()
        obj.parent = group
        obj.matrix_world = world
    for obj in list(bpy.context.scene.objects):
        if obj.type == 'EMPTY' and obj != group:
            bpy.data.objects.remove(obj, do_unlink=True)
    join_group(group)
    normalize(group, on_floor=True, horizontal=horizontal)
    return group


def render_legacy_plated(ident, samples=32):
    """从真实 Tripo 或现有 Blender 备料模型重绘旧食材，不使用定稿裁图。"""
    reset()
    source = 'Blender 详细模型'
    if ident in {'tomato', 'greens', 'mushroom'}:
        if not pantry.import_food(ident):
            raise FileNotFoundError('缺少旧食材的真实模型：' + ident)
        source = 'Tripo 食材模型'
    else:
        getattr(pantry, ident)()
        # 鸡蛋和豆腐构造函数带有自己的陶皿，统一替换为本批浅陶碟。
        for obj in list(bpy.context.scene.objects):
            if obj.name.startswith('手作陶皿'):
                bpy.data.objects.remove(obj, do_unlink=True)
    group = adopt_scene_food('旧食材_' + ident, horizontal=ident == 'greens')
    group.scale = (1.32, 1.32, 1.32)
    group.location.z = .10
    tableware()
    target = UI / f'plated-{ident}.webp'
    render_file(target, samples)
    CHECKS['images'][target.name]['source'] = source


def render_legacy_dish(ident, samples=32):
    """用游戏番茄炒蛋模型或既有 Blender 菜品重绘旧六道菜。"""
    reset()
    if ident == 'tomato-eggs':
        source = MODELS / 'tomato-eggs.glb'
        if not source.is_file():
            raise FileNotFoundError('缺少游戏中使用的番茄炒蛋模型：' + str(source))
        bpy.ops.import_scene.gltf(filepath=str(source))
        group = adopt_scene_food('游戏番茄炒蛋')
        group.scale = (1.56, 1.56, 1.56)
        group.location.z = .085
        tableware()
    else:
        path = ROOT / 'art' / 'hud_dishes.py'
        source = path.read_text()
        function = next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == 'cooked_dish')
        scope = {'art': pantry, 'random': random, 'math': math}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), scope)
        scope['cooked_dish'](ident)
    target = UI / f'dish-{ident}.webp'
    render_file(target, samples)
    CHECKS['images'][target.name]['source'] = 'public/models/tomato-eggs.glb' if ident == 'tomato-eggs' else 'Blender 既有菜品模型'


def render_seasoning(ident, samples=40):
    """按调味容器的实际长宽渲染原生清晰图，保留至少六百像素可视宽度。"""
    reset()
    if not pantry.import_food(ident):
        raise FileNotFoundError('缺少厨房使用的调味容器：' + ident)
    adopt_scene_food('真实调味容器_' + ident)
    prepare_render(768, 768, samples)
    scene = bpy.context.scene
    camera = scene.camera
    inverse = camera.rotation_euler.to_quaternion().inverted()
    points = [inverse @ (obj.matrix_world @ vertex.co - camera.location) for obj in scene.objects if obj.type == 'MESH' for vertex in obj.data.vertices]
    width = max(p.x for p in points) - min(p.x for p in points)
    height = max(p.y for p in points) - min(p.y for p in points)
    output_height = max(640, math.ceil((height / width * 640 + 128) / 64) * 64)
    camera.data.ortho_scale = width * max(768, output_height) / 640
    scene.render.resolution_x = 768
    scene.render.resolution_y = output_height
    target = ROOT / 'public' / 'pantry' / f'{ident}.webp'
    target.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(target)
    bpy.ops.render.render(write_still=True)
    CHECKS['seasonings'][ident] = {'path': str(target.relative_to(ROOT)), 'width': 768, 'height': output_height, 'bytes': target.stat().st_size, 'source': 'public/models/' + ('water-jug.glb' if ident == 'water' else 'salt-crock.glb' if ident == 'salt' else 'kitchen.glb / food_' + ident)}
    print('MARKET_SEASONING_READY', ident, CHECKS['seasonings'][ident], flush=True)


def prototype(ident, chunky=False):
    """缓存一块真实切料，成菜图重复摆放同一加工结果。"""
    key = (ident, chunky)
    if key not in PROTOTYPES:
        if ident in IDS:
            obj = build_cut(ident, '菜品切料_' + ident + ('_块' if chunky else ''), chunky)
        else:
            obj = root('菜品切料_' + ident)
            p = palette()
            if ident == 'garlic':
                ellipsoid('蒜片', (0, 0, 0), (.48, .27, .08), p['garlic'], obj, 12, 8)
            elif ident == 'egg':
                part = ellipsoid('松软炒蛋', (0, 0, 0), (.50, .34, .15), p['egg'], obj, 16, 10)
                for vertex in part.data.vertices:
                    vertex.co.z += .06 * math.sin(vertex.co.x * 17 + vertex.co.y * 11)
                    vertex.co.x *= 1 + .08 * math.sin(vertex.co.y * 25)
            elif ident == 'tomato':
                part = rounded_box('番茄软块', (0, 0, 0), (.8, .65, .40), p['tomato'], obj, .12)
            join_group(obj)
            normalize(obj)
        for child in obj.children_recursive:
            child.hide_render = True
            child.hide_viewport = True
        PROTOTYPES[key] = obj
    return PROTOTYPES[key]


def cooked_material(original, ident):
    """给成菜副本添加熟食的油润与煎色，保留导出切料的生料颜色。"""
    key = (original.name, ident, CURRENT_DISH)
    if key in COOKED_MATERIALS:
        return COOKED_MATERIALS[key]
    result = original.copy()
    shader = result.node_tree.nodes.get('Principled BSDF')
    if ident == 'potato':
        color = (.65, .38, .075) if CURRENT_DISH == 'three-delights' else (.80, .61, .29)
        if '切边' in original.name and CURRENT_DISH == 'three-delights':
            color = (.43, .21, .035)
        shader.inputs['Base Color'].default_value = (*color, 1)
    elif ident == 'eggplant':
        color = (.080, .015, .095) if '紫皮' in original.name else ((.30, .18, .075) if '种子' in original.name else (.57, .39, .18))
        shader.inputs['Base Color'].default_value = (*color, 1)
    elif ident == 'bell-pepper':
        color = (.042, .16, .014) if '外皮' in original.name else (.24, .38, .052)
        shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = .42 if ident != 'corn' else .36
    COOKED_MATERIALS[key] = result
    return result


def piece(ident, position, size, rotation=(0, 0, 0), chunky=False):
    """把切料的副本摆入成菜陶皿，不改变导出模板。"""
    original = prototype(ident, chunky)
    group = root('盘中_' + ident)
    group.location = position
    group.scale = (size, size, size)
    group.rotation_euler = rotation
    for child in original.children_recursive:
        if child.type != 'MESH':
            continue
        obj = child.copy()
        bpy.context.collection.objects.link(obj)
        obj.parent = group
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = child.matrix_basis.copy()
        obj.hide_render = False
        obj.hide_viewport = False
        if CURRENT_DISH in DISHES:
            for slot in obj.material_slots:
                original_material = slot.material
                if original_material is None:
                    continue
                slot.link = 'OBJECT'
                slot.material = cooked_material(original_material, ident)
    return group


def scatter(ident, count, size, z, radius=.64, chunky=False, tilt=.12):
    """把切料错落叠放，让菜品包含可辨认的真实切面。"""
    for i in range(count):
        a = random.random() * math.tau
        r = radius * math.sqrt(random.random())
        x, y = math.cos(a) * r, math.sin(a) * r
        height = z + (1 - r / max(radius, .001)) * .12 + random.uniform(0, .035)
        piece(ident, (x, y, height), size * random.uniform(.84, 1.12), (random.uniform(-tilt, tilt), random.uniform(-tilt, tilt), random.random() * math.tau), chunky)


def render_dish(ident, samples=32):
    """按八道配方的实际切料组成炒盘或汤碗。"""
    global CURRENT_DISH
    reset()
    CURRENT_DISH = ident
    random.seed(IDS.index('potato') + sum(ord(char) for char in ident))
    soup = ident.endswith('soup')
    tableware(soup)
    if soup:
        color = (.62, .27, .065) if ident == 'tomato-potato-soup' else (.62, .42, .12)
        cylinder('清甜汤面', (0, 0, .31), .77, .026, material('清甜汤汁', color, .19), vertices=80)
        if ident == 'corn-lotus-soup':
            scatter('corn', 4, .36, .35, .47, tilt=.25)
            for x, y, angle in [(-.30, -.23, .15), (.22, .27, -.10), (.31, -.21, .1)]:
                piece('lotus-root', (x, y, .385), .43, (.05, .08, angle))
        elif ident == 'tomato-potato-soup':
            scatter('potato', 8, .29, .33, .49, chunky=True, tilt=.25)
            scatter('tomato', 8, .31, .35, .49, tilt=.25)
        else:
            scatter('corn', 4, .36, .35, .47, tilt=.25)
            scatter('carrot', 9, .28, .37, .49, tilt=.24)
    elif ident == 'pepper-potatoes':
        scatter('potato', 72, .48, .14, .65, tilt=.08)
        scatter('bell-pepper', 13, .36, .23, .61, tilt=.12)
        scatter('garlic', 8, .055, .29, .64)
    elif ident == 'three-delights':
        scatter('potato', 10, .31, .20, .63, chunky=True, tilt=.28)
        scatter('eggplant', 11, .32, .23, .61, tilt=.32)
        scatter('bell-pepper', 13, .35, .27, .63, tilt=.20)
        scatter('garlic', 5, .06, .32, .55)
    elif ident == 'garlic-eggplant':
        scatter('eggplant', 20, .35, .21, .65, tilt=.30)
        scatter('garlic', 13, .07, .36, .65)
    elif ident == 'pepper-eggs':
        scatter('egg', 17, .37, .20, .64, tilt=.18)
        scatter('bell-pepper', 17, .33, .27, .63, tilt=.20)
    else:
        for i in range(11):
            a = i * 2.4
            r = .48 * math.sqrt((i + .5) / 11)
            piece('lotus-root', (math.cos(a) * r, math.sin(a) * r, .18 + (i % 3) * .032), .48, (.03, -.04, a))
        scatter('garlic', 9, .06, .30, .60)
    render_file(UI / f'dish-{ident}.webp', samples, soup)


def inspect_cuts(samples=24):
    """把六种切料与土豆块同场渲染，便于实际检查颜色和轮廓。"""
    reset()
    layout = [('potato', False), ('potato', True), ('carrot', False), ('bell-pepper', False), ('eggplant', False), ('lotus-root', False), ('corn', False)]
    for index, (ident, chunky) in enumerate(layout):
        x = (index % 4 - 1.5) * 1.25
        y = (index // 4) * 1.25
        piece(ident, (x, y, .20), .95, (0, 0, .08), chunky)
    prepare_render(1280, 700, samples)
    preview = ROOT / 'output' / 'market-cuts-check.png'
    preview.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(preview)
    bpy.context.scene.render.image_settings.file_format = 'PNG'
    bpy.ops.render.render(write_still=True)


def write_report():
    """保存真实导出与渲染记录，未到齐的整料会列为待下载。"""
    path = ROOT / 'art' / 'market-food-check.json'
    previous = json.loads(path.read_text()) if path.is_file() else {'models': {}, 'images': {}, 'lotusHoles': {}}
    for key in ('models', 'images', 'seasonings'):
        previous.setdefault(key, {}).update(CHECKS[key])
    if CHECKS['lotusHoles']:
        previous['lotusHoles'] = CHECKS['lotusHoles']
    previous['pendingRaw'] = [ident for ident in IDS if not (ROOT / 'art' / 'tripo' / f'market-{ident}.glb').is_file()]
    previous['expectedModels'] = [f'public/models/market-{ident}.glb' for ident in IDS]
    previous['expectedImages'] = [f'public/ui/plated-{ident}.webp' for ident in (*IDS, *LEGACY_IDS)] + [f'public/ui/dish-{ident}.webp' for ident in (*DISHES, *LEGACY_DISHES)]
    previous['allImagesPresent'] = all((ROOT / path).is_file() for path in previous['expectedImages'])
    previous['expectedSeasonings'] = [f'public/pantry/{ident}.webp' for ident in SEASONINGS]
    previous['allSeasoningsPresent'] = all((ROOT / path).is_file() for path in previous['expectedSeasonings'])
    previous['allWholeModelsReady'] = all(previous.get('models', {}).get(ident, {}).get('wholeFromTripo', False) for ident in IDS)
    path.write_text(json.dumps(previous, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    """选择切料、整料、成菜图或全量构建，所有输出都留在暂存工程。"""
    parser = argparse.ArgumentParser(description='制作菜市食材的整料、切料与陶皿缩略图')
    parser.add_argument('--phase', choices=('cuts', 'models', 'plated', 'dishes', 'legacy', 'seasonings', 'check', 'all'), default='all')
    parser.add_argument('--ids', nargs='+', choices=IDS, default=IDS)
    parser.add_argument('--samples', type=int, default=32)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    MODELS.mkdir(parents=True, exist_ok=True)
    UI.mkdir(parents=True, exist_ok=True)
    if args.phase in ('cuts', 'models', 'all'):
        for ident in args.ids:
            export_model(ident, include_raw=args.phase != 'cuts')
        write_report()
    if args.phase in ('plated', 'all'):
        for ident in args.ids:
            render_plated(ident, args.samples)
        for ident in LEGACY_IDS:
            render_legacy_plated(ident, args.samples)
        write_report()
    if args.phase in ('cuts', 'dishes', 'all'):
        for ident in DISHES:
            render_dish(ident, args.samples)
        if args.phase != 'cuts':
            for ident in LEGACY_DISHES:
                render_legacy_dish(ident, args.samples)
        inspect_cuts(min(24, args.samples))
        write_report()
    if args.phase == 'legacy':
        for ident in LEGACY_IDS:
            render_legacy_plated(ident, args.samples)
        for ident in LEGACY_DISHES:
            render_legacy_dish(ident, args.samples)
        write_report()
    if args.phase in ('seasonings', 'all'):
        for ident in SEASONINGS:
            render_seasoning(ident, args.samples)
        write_report()
    if args.phase == 'check':
        inspect_cuts(min(24, args.samples))
        write_report()
    print('MARKET_BATCH_DONE', args.phase, flush=True)


if __name__ == '__main__':
    main()
