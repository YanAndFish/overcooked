"""生成搭在备料台前沿的手织亚麻巾。"""

import math
import random
from array import array

import bpy


def linen_material():
    """把经纬纱和染色条纹烘进一张可导出的亚麻色彩图。"""
    width, height = 384, 640
    rng = random.Random(3902)
    warp = [rng.uniform(-0.032, 0.032) for _ in range(80)]
    weft = [rng.uniform(-0.028, 0.028) for _ in range(152)]
    pixels = array("f")
    for y in range(height):
        v = (y + 0.5) / height
        weft_position = v * len(weft)
        pick = int(weft_position)
        weft_light = math.sin(math.pi * (weft_position - pick))
        for x in range(width):
            u = (x + 0.5) / width
            distance = min(u, 1 - u)
            stripe = 0.095 < distance < 0.127 or 0.144 < distance < 0.152
            warp_position = u * len(warp)
            end = int(warp_position)
            warp_light = math.sin(math.pi * (warp_position - end))
            thread = warp_light + warp[end] if (end + pick) % 2 else weft_light + weft[pick]
            shade = 0.87 + 0.18 * thread + 0.022 * math.sin(39 * u + 22 * v)
            if min(distance, v, 1 - v) < 0.012:
                shade *= 0.88 + 0.10 * warp_light
            dye = (0.44, 0.24, 0.18) if stripe else (0.77, 0.70, 0.56)
            pixels.extend((*[min(1, component * shade) for component in dye], 1))
    image = bpy.data.images.new("亚麻经纬与染色条纹", width, height, alpha=False)
    image.pixels.foreach_set(pixels)
    image.update()
    image.pack()

    material = bpy.data.materials.new("红褐条纹亚麻")
    material.diffuse_color = (0.53, 0.44, 0.31, 1)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.91
    shader.inputs["Specular IOR Level"].default_value = 0.26
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    material.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    return material


def add_counter_linen(parent, edge_board):
    """沿实测木板圆角搭一整块布，并给经纬纹理展开独立的 UV。"""
    bpy.context.view_layer.update()
    corners = [edge_board.matrix_world @ vertex.co for vertex in edge_board.data.vertices]
    top = max(v.z for v in corners)
    edge = -min(v.y for v in corners)
    bevel = edge_board.modifiers["柔和边缘"].width
    turn = edge - bevel
    linen_center = max(v.x for v in corners) - 0.40
    back = turn - 0.418
    thickness = 0.0015
    clearance = 0.00115
    radius = bevel + clearance
    arc = radius * math.pi / 2
    drop = 0.259
    cloth_length = turn - back + arc + drop
    columns = 55
    rows = (
        [("top", i / 62) for i in range(62)]
        + [("round", i / 20) for i in range(21)]
        + [("drop", i / 54) for i in range(1, 55)]
    )
    vertices = []
    coords = []
    for section, v in rows:
        fold_phase = {"top": v, "round": 1, "drop": 1 + v}[section]
        for col in range(columns):
            u = col / (columns - 1)
            near_side = min(u, 1 - u)
            hem = 0.0024 * math.exp(-((near_side - 0.024) / 0.019) ** 2)
            fold = 0.5 + 0.5 * math.cos(18.0 * u + 1.18 * math.sin(5.4 * u + fold_phase))
            x = linen_center + (u - 0.5) * 0.338
            if section == "top":
                distance = (turn - back) * v
                x += 0.013 * (1 - v) * (u - 0.18)
                undulation = 0.008 * fold * math.sin(math.pi * v) ** 2
                z = back + distance + 0.014 * math.sin(5 * u + 0.30) * (1 - v) ** 3
                y = top + clearance + undulation + hem
            elif section == "round":
                angle = math.pi * v / 2
                distance = turn - back + arc * v
                local_radius = radius + hem + 0.005 * fold * v * v
                y = top - bevel + local_radius * math.cos(angle)
                z = turn + local_radius * math.sin(angle)
            else:
                distance = turn - back + arc + drop * v
                frill = 0.010 * math.sin(6.4 * u + 0.38) + 0.006 * math.sin(13.2 * u + 1.1)
                x += v * ((u - 0.50) * -0.016 + 0.016 * math.sin(4.1 * u))
                y = top - bevel - (drop + frill) * v
                z = edge + clearance + hem + 0.005 * fold + 0.025 * fold * v + 0.015 * v * v
            vertices.append((x, -z, y))
            coords.append((u, distance / cloth_length))

    faces = []
    for row in range(len(rows) - 1):
        for col in range(columns - 1):
            start = row * columns + col
            faces.append((start, start + columns, start + columns + 1, start + 1))
    name = "垂在台边的亚麻布"
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="亚麻经纬")
    for loop in mesh.loops:
        uv.data[loop.index].uv = coords[loop.vertex_index]
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.materials.append(linen_material())
    cloth = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(cloth)
    cloth.parent = parent
    solid = cloth.modifiers.new("布料厚度与包边", "SOLIDIFY")
    solid.thickness = thickness
    solid.offset = 0
    return cloth
