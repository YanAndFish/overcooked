"""搭建格窗外的缓坡，并摆放按距离分层的庭院植物。"""

import math

import bpy


def ground_height(x, z):
    """查询草地高度，供石径和植物根部贴地。"""
    depth = -z
    west_rise = 1.94 * math.exp(-((x + 6.1) / 6.9) ** 2 - ((depth - 15.4) / 5.7) ** 2)
    east_rise = 2.36 * math.exp(-((x - 5.2) / 7.5) ** 2 - ((depth - 18.5) / 6.7) ** 2)
    hill_weight = min(1, max(0, (depth - 5) / 6))
    small_rises = 0.028 * (1 + math.sin(x * 1.24) * math.cos(depth * 1.41))
    flower_bank = 0.30 * math.exp(-((x - 1.61) / 1.27) ** 2 - ((depth - 2.96) / 0.66) ** 2)
    return 0.446 + small_rises + flower_bank + hill_weight * (west_rise + east_rise)


def terrain(parent, axes, material):
    """生成带草色变化的连贯地面，远处的缓坡提供树丛之间的可见背景。"""
    width, depth = 63, 70
    vertices = []
    colors = []
    for row in range(depth):
        z = -1.34 - row * 0.43
        for col in range(width):
            x = (col - (width - 1) / 2) * 0.48
            vertices.append(axes((x, ground_height(x, z), z)))
            color_mix = (
                0.5
                + 0.18 * math.sin(x * 1.1 - z * 0.24)
                + 0.17 * math.sin(x * 1.64 + z * 1.16)
                + 0.14 * math.sin(x * 5.2 - z * 4.2)
            )
            colors.append(
                (0.064 + 0.11 * color_mix, 0.128 + 0.19 * color_mix, 0.022 + 0.045 * color_mix, 1)
            )
    faces = []
    for row in range(depth - 1):
        for col in range(width - 1):
            i = row * width + col
            faces.append((i, i + 1, i + width + 1, i + width))
    mesh = bpy.data.meshes.new("庭院草坡")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    color_layer = mesh.color_attributes.new(name="草地颜色", type="FLOAT_COLOR", domain="POINT")
    color_layer.data.foreach_set("color", [channel for color in colors for channel in color])
    mesh.color_attributes.active_color = color_layer
    for face in mesh.polygons:
        face.use_smooth = True

    grass = material("微微起伏的草地", (0.13, 0.20, 0.055), 0.96)
    nodes = grass.node_tree.nodes
    color_node = nodes.new("ShaderNodeVertexColor")
    color_node.layer_name = color_layer.name
    grass.node_tree.links.new(color_node.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
    mesh.materials.append(grass)
    patch = bpy.data.objects.new("庭院草坡", mesh)
    bpy.context.collection.objects.link(patch)
    patch.parent = parent


def distant_mesh(source, max_faces):
    """简化远处同一种植物的网格，同时保留它的 UV 和 PBR 材质。"""
    original, span = source
    reduced = original.copy()
    reduced.data = original.data.copy()
    reduced.name = "远处山茱萸原件"
    bpy.context.collection.objects.link(reduced)
    modifier = reduced.modifiers.new("远景减面", "DECIMATE")
    modifier.ratio = min(1, max_faces / len(reduced.data.polygons))
    bpy.context.view_layer.objects.active = reduced
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    return reduced, span


def plants(garden, sources, place):
    """把雏菊留在低处，并将树冠布置在光线斜穿格窗的范围之外。"""
    trees = [
        ("西侧伸到窗角的梨树", -3.54, -4.40, (2.75, 3.25, 2.43), 24),
        ("篱笆外右侧梨树", 3.84, -5.72, (2.77, 3.28, 2.22), -78),
        ("坡边的远梨树", -5.36, -10.7, (3.42, 3.28, 2.77), 125),
    ]
    flowers = [
        ("右侧迎光的雏菊", 1.67, -2.85, (1.24, 1.09, 0.94), -10),
        ("近窗偏右的雏菊", 0.84, -3.03, (0.95, 0.98, 0.76), 28),
        ("石径外侧的雏菊", 2.40, -3.44, (1.39, 1.10, 1.06), 127),
        ("窗台下方左侧雏菊", -2.23, -3.14, (0.94, 0.73, 0.72), -35),
    ]
    shrubs = [
        ("窗前右侧低矮山茱萸", 2.50, -4.05, (2.35, 1.66, 1.62), -34),
        ("远侧低墙外的山茱萸", -1.05, -5.90, (2.79, 2.27, 2.15), 143),
        ("石径尽头的山茱萸", 2.28, -6.65, (3.30, 2.74, 2.72), 96),
    ]
    distant_shrubs = [
        ("坡下左侧灌木", -4.05, -7.87, (3.34, 3.10, 2.96), 38),
        ("坡下右侧灌木", 4.64, -8.20, (3.33, 3.16, 2.86), -108),
        ("坡上中左灌木", -1.40, -9.51, (3.85, 3.21, 3.47), 82),
        ("坡上中右灌木", 1.24, -10.85, (4.22, 3.36, 3.65), -20),
        ("坡上右侧灌木", 4.30, -12.00, (4.55, 3.74, 3.80), 56),
        ("西坡远处的山茱萸", -3.14, -12.26, (5.18, 4.88, 4.57), 133),
        ("坡顶的山茱萸", 0.44, -14.92, (5.61, 5.47, 4.92), -14),
    ]
    dogwood = sources.get("orchard-dogwood")
    distant = distant_mesh(dogwood, 2200) if dogwood else None
    for asset, source, placements in (
        ("room-tree", sources.get("tree"), trees),
        ("orchard-daisies", sources.get("orchard-daisies"), flowers),
        ("orchard-dogwood", dogwood, shrubs),
        ("orchard-dogwood", distant, distant_shrubs),
    ):
        if source is None:
            continue
        for name, x, z, dimensions, angle in placements:
            root = ground_height(x, z) - 0.008
            item = place(source, garden, name, (x, root, z), max(dimensions), angle, dimensions)
            item["tripo_asset"] = asset
    if distant:
        bpy.data.objects.remove(distant[0], do_unlink=True)
