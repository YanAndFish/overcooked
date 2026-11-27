"""给向阳的格窗砌上石窗间墙，安装承托窗楣的曲木。"""

import math
import random

import bmesh
import bpy
import stonework


def panel(parent, name, boundary, back, front, mat, axes, bevel, grain=0.0):
    """将正面的轮廓挤出成实物，按木纹方向或石材尺度展开纹理。"""
    size = len(boundary)
    vertices = [axes((x, y, depth)) for depth in (back, front) for x, y in boundary]
    faces = [tuple(range(size)), tuple(range(size, size * 2))]
    faces.extend((i, (i + 1) % size, (i + 1) % size + size, i + size) for i in range(size))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    uv = mesh.uv_layers.new(name="木石表面")
    cs, sn = math.cos(grain), math.sin(grain)
    for poly in mesh.polygons:
        for loop in poly.loop_indices:
            x, depth, y = mesh.vertices[mesh.loops[loop].vertex_index].co
            if abs(poly.normal.y) > 0.6:
                u, v = x * cs + y * sn, -x * sn + y * cs
            else:
                u, v = x * cs + y * sn, depth
            uv.data[loop].uv = (u * 1.3, v * 1.6)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    mesh.materials.append(mat)
    chamfer = obj.modifiers.new("磨圆的外沿", "BEVEL")
    chamfer.width = bevel
    chamfer.segments = 2
    chamfer.harden_normals = True
    obj.modifiers.new("大面的平整反光", "WEIGHTED_NORMAL")


def build(mats, group, axes):
    """在灶后墙铺设错缝石块，并在窗顶两端安装实木拱肩。"""
    rng = random.Random(859)
    masonry = group("window_dressed_stone")

    sections = (
        ((-3.14, 3.13), (0.899, 1.083, 1.245)),
        ((-3.14, -1.86), (1.245, 1.468, 1.656, 1.897, 2.126, 2.342, 2.562, 2.77)),
        ((1.49, 3.13), (1.245, 1.452, 1.676, 1.919, 2.115, 2.346, 2.548, 2.77)),
    )
    for horizontal, levels in sections:
        left, right = horizontal
        bottom, top = levels[0], levels[-1]
        panel(masonry, "填满窗间石缝的砂浆", [(left, bottom), (right, bottom), (right, top), (left, top)],
              -0.977, -0.903, mats["wall-joint"], axes, 0.0013)
        for band in zip(levels, levels[1:]):
            stonework.wall_course(masonry, "凿面的蜂蜜色窗石", horizontal, band, -0.972,
                                  (-0.8945, -0.885), lambda x, y, z: axes((x, y, z)),
                                  mats["wall-freestone"], rng)

    framing = group("window_oak_brackets")
    for direction, jamb in [(1, -1.82), (-1, 1.45)]:
        # 榫头埋入窗柱和上楣。曲线内缘留出透光的窗洞。
        profile = [(-0.046, 2.181), (0.045, 2.194), (0.085, 2.304),
                   (0.157, 2.413), (0.263, 2.527), (0.421, 2.630),
                   (0.522, 2.653), (0.524, 2.704), (-0.046, 2.704)]
        outline = [(jamb + direction * x, y) for x, y in profile]
        panel(framing, "窗楣曲木拱肩", outline, -0.999, -0.854,
              mats["timber"], axes, 0.009, direction * math.radians(45))
