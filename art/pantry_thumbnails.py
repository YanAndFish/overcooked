"""用 Blender 渲染食材篮的透明缩略图。

运行：Blender --background --factory-startup --python art/pantry_thumbnails.py
只重绘部分食材：在命令末尾加 -- --ids tomato greens
番茄、青菜和香菇优先使用 art/tripo 或 public/models 下同名的 GLB。
调味品使用厨房的真实道具，水壶与盐罐优先读取各自的精细模型。
"""

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
IDS = ("tomato", "egg", "greens", "mushroom", "tofu", "garlic", "oil", "salt", "soy", "pepper", "water")
MATERIALS = {}


def material(name, color, roughness=0.45, metallic=0.0, transmission=0.0):
    """创建便于识别食材颜色的柔和材质。"""
    if name in MATERIALS:
        return MATERIALS[name]
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Transmission Weight"].default_value = transmission
    shader.inputs["IOR"].default_value = 1.45
    MATERIALS[name] = mat
    return mat


def textured_material(name, dark, light, scale=8, roughness=0.6):
    """为菌盖、木头和豆腐添加细微自然纹理。"""
    mat = material(name, light, roughness)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 3
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (*light, 1)
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.025
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], nodes.get("Principled BSDF").inputs["Normal"])
    return mat


def finish(obj, name, mat, smooth=True):
    """命名模型并设置材质与表面平滑。"""
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    if smooth and obj.type == "MESH":
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
    return obj


def ellipsoid(name, position, scale, mat, rotation=(0, 0, 0)):
    """创建圆润主体，可用于鸡蛋、蒜瓣和陶勺。"""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, location=position, rotation=rotation)
    obj = bpy.context.object
    obj.scale = scale
    return finish(obj, name, mat)


def cylinder(name, position, radius, depth, mat, vertices=64):
    """创建有柔和边缘的圆柱。"""
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=position)
    obj = finish(bpy.context.object, name, mat)
    bevel = obj.modifiers.new("柔和边缘", "BEVEL")
    bevel.width = min(0.025, depth * 0.15)
    bevel.segments = 3
    obj.modifiers.new("平滑法线", "WEIGHTED_NORMAL")
    return obj


def cube(name, position, scale, mat, bevel=0.05):
    """创建带圆角的豆腐块或瓶身标签。"""
    bpy.ops.mesh.primitive_cube_add(size=1, location=position)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    finish(obj, name, mat, smooth=False)
    modifier = obj.modifiers.new("圆角", "BEVEL")
    modifier.width = bevel
    modifier.segments = 4
    obj.modifiers.new("平滑法线", "WEIGHTED_NORMAL")
    return obj


def curve(name, points, radius, mat):
    """用连续曲线绘制菜梗、叶脉和瓶把手。"""
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 16
    data.bevel_depth = radius
    data.bevel_resolution = 3
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, coordinate in zip(spline.bezier_points, points):
        point.co = coordinate
        point.handle_left_type = "AUTO"
        point.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    data.materials.append(mat)
    return obj


def lathe(name, profile, mat, segments=96):
    """按半径和高度旋转轮廓，生成陶皿、瓶子和菌盖。"""
    vertices = []
    faces = []
    for radius, height in profile:
        for index in range(segments):
            angle = 2 * math.pi * index / segments
            vertices.append((radius * math.cos(angle), radius * math.sin(angle), height))
    for ring in range(len(profile) - 1):
        for index in range(segments):
            next_index = (index + 1) % segments
            faces.append(
                (
                    ring * segments + index,
                    ring * segments + next_index,
                    (ring + 1) * segments + next_index,
                    (ring + 1) * segments + index,
                )
            )
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return finish(obj, name, mat)


def bowl(radius=0.95, depth=0.28, color=(0.68, 0.75, 0.66)):
    """创建开口可见的北欧陶碟，食材放在碟心上方。"""
    ceramic = material("哑光陶器", color, 0.35)
    return lathe(
        "手作陶皿",
        [
            (0, 0.02),
            (radius * 0.55, 0.02),
            (radius * 0.79, 0.06),
            (radius, depth),
            (radius * 0.98, depth + 0.035),
            (radius * 0.94, depth + 0.035),
            (radius * 0.74, 0.105),
            (0, 0.105),
        ],
        ceramic,
    )


def leaf(name, origin, length, width, angle, mat, bend=0.5, vein=True):
    """创建弯曲的薄叶片，宽度由叶根向叶尖自然收拢。"""
    vertices = []
    faces = []
    rows, columns = 16, 10
    ca, sa = math.cos(angle), math.sin(angle)
    for row in range(rows + 1):
        t = row / rows
        half_width = width * math.sin(math.pi * t) ** 0.7
        for column in range(columns + 1):
            u = 2 * column / columns - 1
            x = u * half_width
            y = bend * t * t + 0.055 * math.sin(t * math.pi * 5) * abs(u)
            z = length * t - abs(u) ** 1.5 * 0.12 + 0.03 * math.sin(t * 17 + column)
            vertices.append((origin[0] + x * ca - y * sa, origin[1] + x * sa + y * ca, origin[2] + z))
    for row in range(rows):
        for column in range(columns):
            a = row * (columns + 1) + column
            faces.append((a, a + 1, a + columns + 2, a + columns + 1))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    finish(obj, name, mat)
    solidify = obj.modifiers.new("叶片厚度", "SOLIDIFY")
    solidify.thickness = 0.015
    subdivision = obj.modifiers.new("叶片柔化", "SUBSURF")
    subdivision.levels = 1
    if vein:
        rib = material("浅色叶脉", (0.45, 0.66, 0.2), 0.55)
        points = [
            (
                origin[0] - bend * t * t * sa,
                origin[1] + bend * t * t * ca - 0.012,
                origin[2] + length * t + 0.008,
            )
            for t in (0, 0.25, 0.5, 0.75, 0.94)
        ]
        curve("清晰叶脉", points, 0.015, rib)
    return obj


def tomato():
    """创建有五瓣肩部和完整萼片的红番茄。"""
    skin = material("番茄红", (0.68, 0.035, 0.018), 0.26)
    green = material("番茄萼片绿", (0.1, 0.26, 0.025), 0.5)
    obj = ellipsoid("饱满番茄", (0, 0, 0.67), (0.77, 0.74, 0.64), skin)
    for vertex in obj.data.vertices:
        phi = math.atan2(vertex.co.y, vertex.co.x)
        shoulder = 1 + 0.055 * math.cos(phi * 5) * max(0, vertex.co.z)
        vertex.co.x *= shoulder
        vertex.co.y *= shoulder
    for index in range(5):
        angle = index * math.tau / 5
        leaf("番茄星形萼片", (0, 0, 1.2), 0.11, 0.105, angle, green, bend=0.42, vein=False)
    curve("番茄果柄", [(0, 0, 1.25), (0.03, 0, 1.43), (0.16, 0.02, 1.47)], 0.045, green)


def egg():
    """用两枚暖色鸡蛋组成易辨认的备料份量。"""
    bowl(1.0, 0.28, (0.57, 0.67, 0.62))
    shell = textured_material("温润蛋壳", (0.68, 0.51, 0.33), (0.96, 0.82, 0.6), scale=95, roughness=0.5)
    for position, angle in [((-0.31, 0, 0.53), -0.4), ((0.36, 0.12, 0.53), 0.34)]:
        obj = ellipsoid("新鲜鸡蛋", position, (0.35, 0.39, 0.54), shell, (0.52, angle, 0))
        for vertex in obj.data.vertices:
            narrowing = 1 - vertex.co.z * 0.16
            vertex.co.x *= narrowing
            vertex.co.y *= narrowing


def greens():
    """创建白梗绿叶、叶脉可见的小青菜。"""
    white = material("青菜白梗", (0.79, 0.86, 0.56), 0.4)
    for index, angle in enumerate((-1.1, -0.45, 0.25, 0.95, 1.8, 2.8)):
        x = math.cos(angle) * 0.16
        y = math.sin(angle) * 0.16
        length = (1.33, 1.55, 1.38, 1.48, 1.22, 1.28)[index]
        curve("肥嫩菜梗", [(0, 0, 0.05), (x, y, 0.36), (x * 2, y * 2, 0.75)], 0.1, white)
        green = material(f"青菜叶色{index}", (0.045 + index * 0.008, 0.25 + index * 0.018, 0.035), 0.4)
        leaf("舒展青菜叶", (x * 1.5, y * 1.5, 0.32), length, 0.34, angle, green, bend=0.58)
    ellipsoid("浅色菜根", (0, 0, 0.16), (0.25, 0.24, 0.2), white)


def mushroom():
    """创建棕色菌盖、米白菌褶和花纹明显的香菇。"""
    cap = textured_material("香菇菌盖", (0.085, 0.034, 0.014), (0.29, 0.14, 0.055), scale=12)
    flesh = material("菌肉米白", (0.79, 0.7, 0.49), 0.65)
    score = material("香菇浅色花纹", (0.69, 0.51, 0.27), 0.7)
    for index, (x, y, scale) in enumerate(((-0.28, 0.12, 1), (0.57, -0.2, 0.71))):
        stem = cylinder("香菇短柄", (x, y, 0.33 * scale), 0.16 * scale, 0.54 * scale, flesh)
        stem.rotation_euler[1] = -0.13
        cap_obj = lathe(
            "伞形香菇",
            [(0, 0.92), (0.22, 0.92), (0.43, 0.85), (0.6, 0.69), (0.66, 0.55), (0.62, 0.51), (0, 0.57)],
            cap,
        )
        cap_obj.scale = (scale, scale, scale)
        cap_obj.location = (x, y, 0)
        for ray in range(26):
            angle = ray * math.tau / 26
            curve(
                "细细菌褶",
                [
                    (x + math.cos(angle) * radius * scale, y + math.sin(angle) * radius * scale, z * scale)
                    for radius, z in ((0.19, 0.57), (0.4, 0.545), (0.58, 0.53))
                ],
                0.008 * scale,
                flesh,
            )
        for angle in (0.3, 1.88, 3.45, 5.02):
            curve(
                "菌盖浅色裂纹",
                [
                    (
                        x + math.cos(angle) * radius * scale,
                        y + math.sin(angle) * radius * scale,
                        z * scale + 0.006,
                    )
                    for radius, z in ((0.08, 0.925), (0.3, 0.9), (0.46, 0.83))
                ],
                0.017 * scale,
                score,
            )


def tofu():
    """将带细孔的白豆腐放在一只浅陶碟中。"""
    bowl(1.04, 0.21, (0.63, 0.7, 0.66))
    bean = textured_material("豆腐细孔", (0.75, 0.72, 0.55), (0.98, 0.96, 0.79), scale=100, roughness=0.63)
    for index, (x, y, z) in enumerate(((-0.35, -0.25, 0.34), (0.35, -0.25, 0.34), (0.03, 0.38, 0.38))):
        obj = cube("鲜豆腐块", (x, y, z), (0.61, 0.61, 0.42), bean, 0.035)
        obj.rotation_euler[2] = (index - 1) * 0.1


def garlic():
    """创建有薄皮纹理的整头蒜和一枚剥好的蒜瓣。"""
    skin = textured_material("蒜皮", (0.64, 0.56, 0.44), (0.94, 0.89, 0.73), scale=20, roughness=0.55)
    purple = material("浅紫蒜衣", (0.53, 0.38, 0.37), 0.6)
    flesh = material("蒜瓣乳白", (0.94, 0.88, 0.65), 0.3)
    for index in range(8):
        angle = index * math.tau / 8
        obj = ellipsoid(
            "蒜瓣薄皮", (math.cos(angle) * 0.32 - 0.2, math.sin(angle) * 0.32, 0.48), (0.27, 0.28, 0.44), skin
        )
        obj.rotation_euler[1] = math.cos(angle) * 0.19
        curve(
            "蒜皮淡纹",
            [
                (-0.2 + math.cos(angle) * 0.49, math.sin(angle) * 0.49, 0.27),
                (-0.2 + math.cos(angle) * 0.48, math.sin(angle) * 0.48, 0.59),
                (-0.2 + math.cos(angle) * 0.25, math.sin(angle) * 0.25, 0.85),
            ],
            0.007,
            purple,
        )
    lathe(
        "收紧蒜梗", [(0.22, 0.72), (0.14, 0.95), (0.065, 1.14), (0.075, 1.2), (0, 1.2)], skin
    ).location.x = -0.2
    cylinder("蒜头根部", (-0.2, 0, 0.08), 0.25, 0.06, material("蒜根", (0.43, 0.32, 0.16)))
    clove = ellipsoid("剥好的蒜瓣", (0.67, -0.38, 0.19), (0.22, 0.38, 0.19), flesh, (0.2, 0, -0.6))
    for vertex in clove.data.vertices:
        vertex.co.x *= 1 - 0.35 * vertex.co.y


def bottle(kind):
    """用不同瓶形、液体颜色和瓶盖区分食用油与生抽。"""
    oil = kind == "oil"
    glass = material(
        "暖透明瓶壁" if oil else "酱色瓶壁",
        (0.75, 0.66, 0.3) if oil else (0.2, 0.12, 0.06),
        0.12,
        transmission=0.75,
    )
    liquid = material(
        "金黄食用油" if oil else "浓色生抽",
        (0.82, 0.44, 0.025) if oil else (0.035, 0.009, 0.003),
        0.2,
        transmission=0.18 if oil else 0.02,
    )
    profile = [
        (0, 0.04),
        (0.41, 0.04),
        (0.46, 0.11),
        (0.46, 1.1),
        (0.42, 1.22),
        (0.21, 1.4),
        (0.18, 1.52),
        (0.18, 1.85),
        (0.14, 1.85),
        (0.14, 1.5),
        (0.18, 1.43),
        (0.38, 1.2),
        (0.41, 1.05),
        (0.41, 0.1),
        (0, 0.1),
    ]
    obj = lathe("圆肩油瓶" if oil else "细长生抽瓶", profile, glass)
    if not oil:
        obj.scale = (0.8, 0.8, 1.1)
    fill = cylinder(
        "瓶内调味料", (0, 0, 0.61 if oil else 0.71), 0.407 if oil else 0.323, 1.04 if oil else 1.2, liquid
    )
    fill.scale.z = 0.95
    cap_mat = (
        textured_material("木塞", (0.29, 0.15, 0.055), (0.65, 0.43, 0.21), scale=14)
        if oil
        else material("生抽朱红瓶盖", (0.4, 0.06, 0.025), 0.3)
    )
    cylinder(
        "木质油瓶塞" if oil else "生抽瓶盖",
        (0, 0, 1.88 if oil else 2.09),
        0.215 if oil else 0.18,
        0.18 if oil else 0.22,
        cap_mat,
    )
    paper = material("温暖米色标签", (0.92, 0.85, 0.64), 0.62)
    label = cube(
        "纸标签",
        (0, -0.439 if oil else -0.356, 0.7 if oil else 0.86),
        (0.5 if oil else 0.44, 0.017, 0.48),
        paper,
        0.04,
    )
    if oil:
        green = material("油瓶叶形标记", (0.25, 0.32, 0.08), 0.5)
        ellipsoid("叶形瓶标", (-0.06, -0.456, 0.72), (0.065, 0.01, 0.14), green, (0, -0.45, 0))
        ellipsoid("叶形瓶标", (0.07, -0.456, 0.64), (0.055, 0.01, 0.12), green, (0, 0.5, 0))
    else:
        red = material("生抽红印", (0.43, 0.05, 0.025), 0.4)
        cube("方形红印", (0, -0.37, 0.93), (0.18, 0.012, 0.17), red, 0.01)
        for height in (0.72, 0.78):
            cube("标签墨线", (0, -0.37, height), (0.25, 0.012, 0.017), red, 0.005)


def salt():
    """呈现白色盐粒、小陶碗和木勺，便于与胡椒区分。"""
    bowl(0.8, 0.48, (0.52, 0.65, 0.62))
    salt_mat = textured_material("洁白盐粒", (0.8, 0.82, 0.73), (1, 0.99, 0.91), scale=120, roughness=0.7)
    ellipsoid("盐堆", (0, 0, 0.28), (0.66, 0.66, 0.27), salt_mat)
    random.seed(21)
    for _ in range(90):
        radius = math.sqrt(random.random()) * 0.58
        angle = random.random() * math.tau
        height = 0.29 + 0.26 * math.sqrt(max(0, 1 - (radius / 0.66) ** 2))
        cube(
            "细盐晶体",
            (math.cos(angle) * radius, math.sin(angle) * radius, height),
            (0.028, 0.022, 0.018),
            salt_mat,
            0.003,
        )
    wood = textured_material("小勺原木", (0.25, 0.12, 0.04), (0.64, 0.42, 0.18), scale=10)
    curve("木勺细柄", [(0.19, 0.1, 0.55), (0.57, 0.45, 0.64), (1.05, 0.86, 0.74)], 0.055, wood)
    ellipsoid("木勺匙头", (0.12, 0.05, 0.53), (0.2, 0.27, 0.055), wood, (0, 0, -0.8))


def pepper():
    """创建有旋钮和木质上盖的白胡椒研磨瓶。"""
    ceramic = material("胡椒瓶陶白", (0.82, 0.79, 0.66), 0.4)
    wood = textured_material("胡椒磨木头", (0.16, 0.075, 0.025), (0.43, 0.24, 0.09), scale=8)
    lathe(
        "陶制胡椒研磨瓶",
        [
            (0, 0.04),
            (0.4, 0.04),
            (0.43, 0.1),
            (0.4, 0.27),
            (0.28, 0.62),
            (0.26, 1.02),
            (0.31, 1.18),
            (0.36, 1.26),
            (0.34, 1.31),
            (0, 1.31),
        ],
        ceramic,
    )
    lathe(
        "木质研磨上盖",
        [(0, 1.3), (0.34, 1.3), (0.44, 1.43), (0.45, 1.62), (0.36, 1.79), (0.16, 1.86), (0, 1.87)],
        wood,
    )
    cylinder(
        "金属调节旋钮", (0, 0, 1.92), 0.08, 0.1, material("哑光黄铜", (0.55, 0.4, 0.18), 0.25, metallic=0.7)
    )
    powder = material("白胡椒粉", (0.61, 0.53, 0.35), 0.8)
    random.seed(4)
    for _ in range(32):
        angle = random.random() * math.tau
        radius = random.uniform(0.35, 0.7)
        ellipsoid(
            "散落胡椒粒",
            (radius * math.cos(angle), radius * math.sin(angle), 0.045),
            (0.034, 0.034, 0.032),
            powder,
        )


def water():
    """创建有把手、倒水嘴和清晰水面的玻璃水壶。"""
    glass = material("清透蓝玻璃", (0.64, 0.84, 0.87), 0.1, transmission=0.85)
    clear_water = material("清水淡蓝", (0.5, 0.77, 0.83), 0.1, transmission=0.75)
    lathe(
        "透明水壶",
        [
            (0, 0.03),
            (0.52, 0.03),
            (0.58, 0.12),
            (0.55, 1.2),
            (0.5, 1.48),
            (0.53, 1.55),
            (0.49, 1.57),
            (0.46, 1.47),
            (0.51, 1.2),
            (0.54, 0.13),
            (0, 0.1),
        ],
        glass,
    )
    cylinder("壶内清水", (0, 0, 0.61), 0.514, 1.01, clear_water)
    curve(
        "圆润玻璃把手",
        [(0.48, 0, 1.28), (0.93, 0, 1.24), (1.05, 0, 0.88), (0.93, 0, 0.46), (0.55, 0, 0.38)],
        0.085,
        glass,
    )
    # 小而清晰的出水嘴使水壶与普通饮料瓶的轮廓不同。
    mesh = bpy.data.meshes.new("壶嘴")
    mesh.from_pydata(
        [(-0.4, -0.29, 1.49), (-0.4, 0.29, 1.49), (-0.79, 0, 1.57), (-0.68, 0, 1.45)],
        [],
        [(0, 1, 2), (0, 2, 3), (1, 3, 2)],
    )
    obj = bpy.data.objects.new("玻璃倒水嘴", mesh)
    bpy.context.collection.objects.link(obj)
    finish(obj, "玻璃倒水嘴", glass)
    solid = obj.modifiers.new("壶嘴厚度", "SOLIDIFY")
    solid.thickness = 0.035


def import_food(ingredient):
    """导入食材或厨房同款调味容器，缺少模型时交给程序建模。"""
    selected_name = None
    if ingredient in ("oil", "soy", "pepper"):
        source = ROOT / "public" / "models" / "kitchen.glb"
        selected_name = f"food_{ingredient}"
    elif ingredient in ("water", "salt"):
        filename = "water-jug.glb" if ingredient == "water" else "salt-crock.glb"
        source = ROOT / "public" / "models" / filename
    elif ingredient in ("tomato", "greens", "mushroom"):
        source = next(
            (
                path
                for path in (
                    ROOT / "art" / "tripo" / f"{ingredient}.glb",
                    ROOT / "public" / "models" / f"{ingredient}.glb",
                )
                if path.is_file()
            ),
            None,
        )
    else:
        return False
    if source is None or not source.is_file():
        return False
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(source))
    imported = set(bpy.data.objects) - before
    if selected_name:
        selected = next((obj for obj in imported if obj.name == selected_name), None)
        if selected is None:
            raise RuntimeError(f"厨房模型缺少调味容器：{selected_name}")
        kept = {selected, *selected.children_recursive}
        # 从整间厨房取出容器时，先保留世界位置，再删除房间和父对象。
        world = selected.matrix_world.copy()
        selected.parent = None
        selected.matrix_world = world
        for obj in imported - kept:
            bpy.data.objects.remove(obj, do_unlink=True)
        imported = kept
    meshes = [obj for obj in imported if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"食材模型没有可渲染网格：{source}")
    corners = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    low = Vector([min(point[axis] for point in corners) for axis in range(3)])
    high = Vector([max(point[axis] for point in corners) for axis in range(3)])
    factor = 1.8 / max(high - low)
    anchor = bpy.data.objects.new(f"{ingredient}缩略图主体", None)
    bpy.context.collection.objects.link(anchor)
    for obj in imported:
        if obj.parent not in imported:
            obj.parent = anchor
    anchor.scale = (factor, factor, factor)
    anchor.location = (-(low.x + high.x) * factor / 2, -(low.y + high.y) * factor / 2, -low.z * factor)
    print(f"PANTRY_SOURCE {ingredient}: {source}{' / ' + selected_name if selected_name else ''}", flush=True)
    return True


def area_light(name, location, power, color, size, target):
    """用大片柔光模拟窗外日光和木色室内反射。"""
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def render(ingredient, size, samples):
    """将单个食材置于三分之四俯视柔光中，输出透明 WebP。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATERIALS.clear()
    if not import_food(ingredient):
        builders = {
            "tomato": tomato,
            "egg": egg,
            "greens": greens,
            "mushroom": mushroom,
            "tofu": tofu,
            "garlic": garlic,
            "oil": lambda: bottle("oil"),
            "soy": lambda: bottle("soy"),
            "salt": salt,
            "pepper": pepper,
            "water": water,
        }
        builders[ingredient]()
        print(f"PANTRY_SOURCE {ingredient}: 程序建模", flush=True)

    bpy.context.view_layer.update()
    subject = [obj for obj in bpy.context.scene.objects if obj.type in ("MESH", "CURVE")]
    corners = [obj.matrix_world @ Vector(corner) for obj in subject for corner in obj.bound_box]
    low = Vector([min(point[axis] for point in corners) for axis in range(3)])
    high = Vector([max(point[axis] for point in corners) for axis in range(3)])
    center = (low + high) / 2
    data = bpy.data.cameras.new("食材篮镜头")
    camera = bpy.data.objects.new("食材篮镜头", data)
    bpy.context.collection.objects.link(camera)
    camera.location = center + Vector((4.8, -7, 6.1))
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
    data.type = "ORTHO"
    rotation = camera.rotation_euler.to_quaternion().inverted()
    projected = [rotation @ (point - center) for point in corners]
    width = max(point.x for point in projected) - min(point.x for point in projected)
    height = max(point.y for point in projected) - min(point.y for point in projected)
    data.ortho_scale = max(width, height) * 1.2

    scene = bpy.context.scene
    scene.camera = camera
    scene.world = bpy.data.worlds.new("温暖窗光")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.76, 0.84, 0.9, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    area_light("左侧大窗", (-3.5, -4, 6), 460, (1, 0.91, 0.76), 4.5, center)
    area_light("室内柔光", (4, -0.5, 3), 180, (0.78, 0.88, 1), 3.5, center)
    area_light("窗沿轮廓光", (-1, 3, 4), 300, (1, 0.91, 0.73), 3, center)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.quality = 94
    scene.view_settings.view_transform = "AgX"
    scene.render.filepath = str(ROOT / "public" / "pantry" / f"{ingredient}.webp")
    bpy.ops.render.render(write_still=True)
    print(f"PANTRY_DONE {ingredient}: {scene.render.filepath}", flush=True)


def main():
    """读取待重绘食材和分辨率，依次渲染到公开资源目录。"""
    parser = argparse.ArgumentParser(description="渲染《窗边小灶》的食材缩略图")
    parser.add_argument("--ids", nargs="+", choices=IDS, default=IDS, help="只渲染指定食材，默认绘制全部")
    parser.add_argument("--size", type=int, default=256, help="正方形图片的边长，默认 256 像素")
    parser.add_argument("--samples", type=int, default=48, help="Cycles 采样次数，默认 48")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    (ROOT / "public" / "pantry").mkdir(parents=True, exist_ok=True)
    for ingredient in args.ids:
        render(ingredient, args.size, args.samples)


if __name__ == "__main__":
    main()
