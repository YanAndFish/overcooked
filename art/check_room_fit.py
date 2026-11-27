"""用已导入的发布网格检查柳条篮、垂布和屋顶。坐标与距离均以米计。"""

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def surfaces(names, keep=lambda p: True):
    """返回指定前缀下的世界坐标三角面与顶点，可以按部位筛选合并过的网格。"""
    vertices, faces = [], []
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or not obj.name.startswith(names):
            continue
        points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        offset = len(vertices)
        vertices.extend(points)
        for face in obj.data.polygons:
            if all(keep(points[v]) for v in face.vertices):
                faces.append(tuple(v + offset for v in face.vertices))
    assert faces, names
    used = {v for face in faces for v in face}
    return BVHTree.FromPolygons(vertices, faces), [vertices[i] for i in used]


def check_fit():
    """返回篮子的净空、布边间距及屋顶厚度。相交或悬空时会直接报错。"""
    up = Vector((0, 0, 1))
    ground = surfaces(("room_shell_floor-flags", "room_shell_floor-joint"), lambda v: v.z < 0.015)
    side = surfaces("side_cabinets_", lambda v: v.x < 0)
    front = surfaces(("front_joinery_timber", "front_joinery_woodend", "front_joinery_iron"), lambda v: v.x < 0)
    basket = surfaces("待收的空筐")
    upper = surfaces("左案旁的柳条篮")
    distances = {}
    for name, obstacle in (("sideCabinet", side), ("frontCabinet", front), ("rearCabinet", surfaces("左后榆木菜柜")), ("upperBasket", upper)):
        assert not basket[0].overlap(obstacle[0]), name
        nearest = min(min(obstacle[0].find_nearest(v)[3] for v in basket[1]),
                      min(basket[0].find_nearest(v)[3] for v in obstacle[1]))
        assert nearest > 0.10, (name, nearest)
        distances[name] = round(nearest, 4)

    def base_gap(item, support):
        assert not item[0].overlap(support[0])
        base = min(v.z for v in item[1])
        gaps = []
        for v in item[1]:
            if v.z < base + 0.016:
                hit = support[0].ray_cast(v + up * 0.023, -up, 0.078)[0]
                if hit:
                    gaps.append(v.z - hit.z)
        assert len(gaps) >= 3 and 0 <= min(gaps) < 0.0005, gaps[:3]
        return round(min(gaps), 6)

    cloth, points = surfaces("垂在台边的亚麻布")
    counter = surfaces("scene_worktop_旧橡木")[0]
    assert not any(cloth.overlap(obj) for obj in (counter, side[0], front[0])), "毛巾与木柜或案台相交"
    edge = counter.ray_cast(Vector((-1.44, -0.8, 0.858)), Vector((0, 1, 0)), 0.4)[0]
    flat = [v for v in points if v.z >= 0.899 and 0.22 < -v.y < 0.586]
    top = min(v.z - hit.z for v in flat if (hit := counter.ray_cast(v + up * 0.02, -up, 0.04)[0]))
    lip = min(edge.y - v.y for v in points if 0.80 < v.z < 0.87)
    assert 0 < top < 0.002 and 0 < lip < 0.01, (top, lip)

    ceiling = surfaces("room_shell_woodend", lambda v: v.z > 3.15)[0]
    thickness = []
    for ix in range(-65, 66):
        for iz in range(-24, 69):
            x, y = ix / 20, -iz / 20
            hi = ceiling.ray_cast(Vector((x, y, 3.61)), -up, 0.6)[0]
            lo = ceiling.ray_cast(Vector((x, y, 3.10)), up, 0.6)[0]
            assert hi and lo, ("屋顶存在通缝", x, y)
            thickness.append(hi.z - lo.z)
    assert min(thickness) > 0.18
    return {"basketClearanceMeters": distances, "basketSupportGapMeters": [base_gap(basket, ground), base_gap(upper, side)],
            "towelGapsMeters": {"top": round(top, 6), "lip": round(lip, 6)}, "roofSamples": len(thickness),
            "roofThicknessMeters": round(min(thickness), 3)}
