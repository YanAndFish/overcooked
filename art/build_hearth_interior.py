"""在 Blender 中搭建厨房四壁、备料柜与庭院，摆入带 PBR 材质的 Tripo 部件。"""

import math
import random
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "art"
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
    if surface:
        path = ART / "textures" / f"room-{surface}.jpg"
        image = bpy.data.images.load(str(path), check_existing=True)
        image.pack()
        image.filepath = "//textures/" + path.name
        tile = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tile.image = image
        mat.node_tree.links.new(tile.outputs["Color"], shader.inputs["Base Color"])
    return mat


def group(name):
    """在源场景中按建筑部位分组，导出的 GLB 保留同名节点。"""
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    return obj


def timber_block(parent, label, center, dimensions, mat, edge=0.015, rotation=0):
    """建立有六个实体表面的木板或石块，纹理沿较长的一边铺设。"""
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
    for face in mesh.polygons:
        normal_axis = max(range(3), key=lambda d: abs(face.normal[d]))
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
    obj.location = axes(center)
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


def vessel(parent, label, location, radius, height, glaze):
    """旋转厚壁剖面，做出壁架上带圈足、卷口和空腔的小陶碗。"""
    profile = [
        (0, 0.02),
        (0.39, 0.02),
        (0.42, 0.09),
        (0.45, 0.17),
        (0.73, 0.36),
        (0.94, 0.72),
        (1, 0.94),
        (0.99, 1),
        (0.91, 1),
        (0.88, 0.90),
        (0.72, 0.49),
        (0.39, 0.22),
        (0, 0.18),
    ]
    n = 36
    verts = [
        axes(
            (
                radius * r * math.cos(i * math.tau / n),
                height * y,
                radius * r * math.sin(i * math.tau / n),
            )
        )
        for r, y in profile
        for i in range(n)
    ]
    faces = [
        (
            row * n + i,
            (row + 1) * n + i,
            (row + 1) * n + (i + 1) % n,
            row * n + (i + 1) % n,
        )
        for row in range(len(profile) - 1)
        for i in range(n)
    ]
    data = bpy.data.meshes.new(label)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(label, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = axes(location)
    data.materials.append(glaze)
    for face in data.polygons:
        face.use_smooth = True
    return obj


def structure(m):
    """封闭地面、顶棚和四周墙面，前窗沿用主灶台中的透空窗框。"""
    shell = group("room_shell")
    framing = group("timber_framing")
    cupboards = group("side_cabinets")
    shelves = group("pantry_shelves")
    front = group("front_joinery")
    garden = group("courtyard")

    def block(parent, name, pos, size, surface, edge=0.015):
        return timber_block(parent, name, pos, size, m[surface], edge)

    block(shell, "地板下灰浆", (0, -0.095, 1.09), (6.52, 0.12, 4.34), "mortar")
    for row in range(10):
        for col in range(9):
            x = -3.7 + col * 0.90 + (row % 2) * 0.45
            if x < -3.5 or x > 3.5:
                continue
            block(
                shell,
                "起伏青砂地砖",
                (x, -0.033 + rng.uniform(-0.005, 0.004), -0.93 + row * 0.48),
                (0.886, 0.072, 0.472),
                "stone",
                0.013,
            )
    for side in (-1, 1):
        block(
            shell, "厚灰泥侧墙", (3.21 * side, 1.56, 1.1), (0.23, 3.22, 4.64), "plaster"
        )
        for row in range(6):
            for col in range(8):
                z = -1.25 + col * 0.65 + (row % 2) * 0.31
                if z > 3.32 or (row > 2 and rng.random() < 0.46):
                    continue
                block(
                    shell,
                    "灰泥下的侧墙石",
                    (side * (3.077 + rng.uniform(-0.012, 0.012)), 0.17 + row * 0.26, z),
                    (
                        0.12,
                        0.246 + rng.uniform(-0.02, 0.01),
                        0.627 + rng.uniform(-0.019, 0.01),
                    ),
                    "stone",
                    0.031,
                )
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
                (side * 2.55, 3.05, z),
                0.14,
                0.15,
                m["timber"],
            )
        block(
            framing,
            "屋檐横木",
            (side * 3.02, 2.95, 1.12),
            (0.20, 0.23, 4.52),
            "timber",
            0.021,
        )
    for x, width in ((-1.36, 3.70), (2.38, 1.66)):
        block(shell, "后墙灰泥", (x, 1.55, 3.35), (width, 3.16, 0.20), "plaster")
    block(shell, "后门上楣", (1.02, 2.58, 3.35), (1.12, 1.06, 0.21), "plaster")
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
    for i in range(20):
        block(
            shell,
            "顶棚实木板",
            (-3.1 + i * 0.325, 3.24, 1.12),
            (0.315, 0.08, 4.55),
            "timber",
            0.006,
        )
    for z in (-0.93, 0.33, 1.62, 3.11):
        block(
            framing, "横跨厨房的粗梁", (0, 3.08, z), (6.29, 0.23, 0.21), "timber", 0.024
        )

    # 仓柜沿两侧墙摆放，中央从炉前到后门留出通道。
    for side in (-1, 1):
        block(
            cupboards,
            "侧边备料柜身",
            (side * 2.87, 0.48, 1.40),
            (0.58, 0.82, 1.55),
            "woodend",
            0.025,
        )
        for n in range(4):
            block(
                cupboards,
                "备料柜厚板",
                (side * (2.59 + n * 0.16), 0.923, 1.40),
                (0.157, 0.083, 1.72),
                "timber",
            )
        for j in range(3):
            z = 0.9 + j * 0.50
            block(
                cupboards,
                "框式柜门",
                (side * 2.552, 0.47, z),
                (0.055, 0.69, 0.47),
                "timber",
            )
            for ry in (0.23, 0.70):
                block(
                    cupboards,
                    "柜门榫接横框",
                    (side * 2.51, ry, z),
                    (0.035, 0.051, 0.44),
                    "woodend",
                    0.007,
                )
            block(
                cupboards,
                "侧柜铁拉手",
                (side * 2.48, 0.52, z + 0.14),
                (0.040, 0.065, 0.045),
                "iron",
            )
        for y in (1.50, 2.08):
            block(
                shelves,
                "侧墙储物层板",
                (side * 2.87, y, 1.13),
                (0.50, 0.060, 2.0),
                "timber",
            )
            for z in (0.36, 1.80):
                beam(
                    shelves,
                    "壁架斜木托",
                    (side * 3.07, y - 0.32, z),
                    (side * 2.71, y - 0.046, z),
                    0.055,
                    0.06,
                    m["woodend"],
                )
        for k in range(3):
            for n in range(3):
                vessel(
                    shelves,
                    "手拉坯陶碗",
                    (side * 2.82, 1.54 + n * 0.039, 0.47 + k * 0.39),
                    0.120 + n * 0.003,
                    0.078,
                    m["celadon"] if k % 2 else m["ochre"],
                )
    for side in (-1, 1):
        block(
            front,
            "主台下避光柜腔",
            (side * 1.96, 0.39, -0.08),
            (1.82, 0.74, 1.15),
            "woodend",
            0.025,
        )
        for i in range(4):
            x = side * 1.96 - 0.675 + i * 0.45
            block(
                front,
                "灶边柜门心板",
                (x, 0.39, 0.536),
                (0.429, 0.65, 0.055),
                "timber",
                0.013,
            )
            for y in (0.13, 0.65):
                block(
                    front,
                    "榫接门框",
                    (x, y, 0.579),
                    (0.433, 0.065, 0.035),
                    "woodend",
                    0.006,
                )
            for dx in (-0.194, 0.194):
                block(
                    front,
                    "柜门边挺",
                    (x + dx, 0.39, 0.576),
                    (0.040, 0.58, 0.034),
                    "woodend",
                    0.005,
                )
            block(
                front,
                "锻铁门扣",
                (x + 0.112, 0.49, 0.607),
                (0.030, 0.073, 0.034),
                "iron",
                0.008,
            )
    block(front, "双炉砌台基座", (0, 0.255, 0.04), (1.96, 0.49, 1.14), "mortar", 0.02)
    for row in range(3):
        for col in range(6):
            x = -0.80 + col * 0.32 + (row % 2) * 0.041
            block(
                front,
                "炉底风化石块",
                (x, 0.093 + row * 0.155, 0.618),
                (0.307, 0.140, 0.096),
                "stone",
                0.020,
            )
    for side in (-1, 1):
        for k in range(2):
            block(
                front,
                "案台接缝贴边",
                (side * 1.007, 0.831, -0.38 + k * 0.54),
                (0.089, 0.12, 0.53),
                "timber",
                0.01,
            )
    # 果树后方的园墙和沿墙小径提供不同的实际远近层次。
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
    for j in range(5):
        block(
            garden,
            "园中石径",
            (-1.7 + j * 0.35, 0.457, -2.2 - j * 0.43),
            (0.48, 0.04, 0.27),
            "stone",
            0.025,
        )


def prototype(key):
    """导入一件 Tripo 原件，保留 UV 与材质并把底面居中到原点。"""
    path = ART / "tripo" / f"room-{key}.glb"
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
                if key in ("masonry", "tree", "basin", "cabinet")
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


def props(keys):
    """把实物放到搁板、窗台和庭院中，窗外果树使用同一网格的不同实例。"""
    source = {key: prototype(key) for key in keys}
    group_props = group("tripo_furnishings")
    arrangements = {
        "basket": [
            ("左案旁的柳条篮", (-2.80, 0.965, 1.40), 0.42, -12),
            ("待收的空筐", (-2.67, 0.02, 1.98), 0.53, 63),
        ],
        "storage-jar": [
            ("右柜腌菜坛", (2.81, 0.967, 1.73), 0.39, 15),
            ("灶旁大陶坛", (2.57, 0.905, -0.70), 0.34, -32),
            ("灶旁豆豉罐", (1.96, 0.905, -0.73), 0.23, 78),
            ("石槽边储物瓮", (-2.64, 0.905, -0.72), 0.30, 23),
            ("墙架陶罐", (2.82, 2.111, 1.17), 0.31, -25),
            ("左架陶坛", (-2.85, 2.111, 0.46), 0.33, 18),
        ],
        "sconce": [
            ("右墙铁烛托", (2.78, 1.64, -0.745), 0.48, 0),
            ("左墙铁烛托", (-2.74, 1.68, -0.745), 0.44, 0),
        ],
        "herbs": [
            ("晾晒香草甲", (1.81, 1.80, -0.754), 0.46, -14),
            ("晾晒香草乙", (2.13, 1.74, -0.75), 0.52, 37),
            ("晾晒香草丙", (2.49, 1.84, -0.75), 0.42, 8),
        ],
        "herb-pot": [
            ("窗台陶盆香草", (-1.40, 1.31, -0.85), 0.49, -14),
            ("备料柜香草", (2.82, 1.535, 1.70), 0.31, 51),
        ],
        "mortar": [("右案石臼和杵", (2.83, 0.967, 0.82), 0.33, 26)],
        "tree": [
            ("窗前梨树", (-2.2, 0.44, -3.8), 3.25, 24),
            ("东侧果树", (2.07, 0.44, -3.72), 3.04, -96),
            ("后院的果树", (0.50, 0.44, -5.15), 3.78, 128),
            ("矮墙边的小梨树", (-1.08, 0.44, -3.18), 1.24, 89),
            ("鹅卵石路旁小树", (0.68, 0.44, -3.33), 1.42, -50),
            ("后园西侧树冠", (-2.80, 0.44, -7.15), 3.78, -40),
        ],
        "basin": [("左案手凿石槽", (-2.09, 0.902, -0.34), 0.95, -8)],
        "steamer": [
            ("备料用竹蒸笼", (2.82, 2.11, 0.54), 0.39, -12),
            ("左墙小蒸笼", (-2.79, 1.54, 1.81), 0.34, 57),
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
            item = place(source[key], group_props, name, point, length, angle, size)
            item["tripo_asset"] = "room-" + key
    if "masonry" in source:
        block = place(
            source["masonry"],
            group("range_masonry"),
            "石砌双灶主体",
            (0, 0.38, 0.024),
            1.93,
            dimensions=(1.95, 0.553, 1.13),
        )
        block["tripo_asset"] = "room-masonry"
    for obj, span in source.values():
        bpy.data.objects.remove(obj, do_unlink=True)


def export():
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
    bpy.ops.wm.save_as_mainfile(
        filepath=str(ART / "hearth-interior.blend"), compress=True
    )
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
    dest = OUT / "hearth-interior.glb"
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


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = {
        k: material(k, c, r, metal, s)
        for k, c, r, metal, s in [
            ("timber", (0.36, 0.21, 0.09), 0.71, 0, "timber"),
            ("woodend", (0.19, 0.091, 0.043), 0.80, 0, None),
            ("stone", (0.41, 0.32, 0.23), 0.92, 0, "limestone"),
            ("plaster", (0.62, 0.50, 0.35), 0.96, 0, "plaster"),
            ("mortar", (0.12, 0.084, 0.055), 0.97, 0, None),
            ("iron", (0.047, 0.036, 0.026), 0.55, 0.54, None),
            ("celadon", (0.22, 0.35, 0.23), 0.30, 0.02, None),
            ("ochre", (0.43, 0.19, 0.06), 0.40, 0.04, None),
        ]
    }
    structure(mats)
    keys = [
        "basket",
        "sconce",
        "herbs",
        "storage-jar",
        "mortar",
        "herb-pot",
        "tree",
        "basin",
        "steamer",
        "cabinet",
        "masonry",
    ]
    props(keys)
    export()
