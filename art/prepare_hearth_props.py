"""用 Blender 对齐柴火灶道具，导出游戏模型并记录工具的实测尺寸。"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("wok-spatula", "soup-ladle")
CERAMICS = ("water-jug", "salt-crock")
FOOD = ("tomato-eggs", "mushroom-tofu")
ASSETS = (*TOOLS, *CERAMICS, *FOOD)


def vertices_in_scene(meshes):
    """取网格顶点的世界坐标，用实际轮廓确定手柄、铲头和勺碗的位置。"""
    parts = []
    for obj in meshes:
        positions = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
        obj.data.vertices.foreach_get("co", positions)
        world = np.asarray(obj.matrix_world, dtype=float)
        parts.append(positions.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3])
    return np.concatenate(parts)


def span(values):
    """测量一段轮廓的宽度，忽略极少数孤立顶点。"""
    low, high = np.percentile(values, [2, 98])
    return float(high - low)


def head_span(projected):
    """返回一段工具沿最宽横截面方向的宽度。"""
    _, vectors = np.linalg.eigh(np.cov(projected.T))
    return span(projected @ vectors[:, -1])


def tool_transform(points, name):
    """让柄底落在原点。导出 glTF 后，柄到头沿 +Y，铲面或勺碗朝 +Z。"""
    center = points.mean(axis=0)
    centered = points - center
    _, vectors = np.linalg.eigh(np.cov(centered.T))
    axis = vectors[:, -1]
    heights = centered @ axis
    height_range = np.ptp(heights)
    phase = (heights - heights.min()) / height_range
    projected = centered @ vectors[:, :2]
    bottom = (phase > 0.07) & (phase < 0.25)
    top = (phase > 0.74) & (phase < 0.93)
    if head_span(projected[bottom]) > head_span(projected[top]):
        axis = -axis
        heights = -heights
        phase = 1 - phase
    head = phase > 0.63
    handle = (phase > 0.12) & (phase < 0.31)
    _, across = np.linalg.eigh(np.cov(projected[head].T))
    side = vectors[:, :2] @ across[:, -1]
    normal = np.cross(side, axis)
    across_head = centered @ side
    depths = centered @ normal

    # 在多个横截面比较两侧唇沿和碗底。这样导出的每把勺都把开口朝向玩家。
    scoop = []
    for height in (0.67, 0.73, 0.79, 0.85, 0.9):
        rows = np.abs(phase - height) < 0.025
        x = across_head[rows]
        z = depths[rows]
        if len(x) < 16:
            continue
        left, right = np.percentile(x, [2, 98])
        offset = np.abs((x - (left + right) / 2) / ((right - left) / 2))
        edges = z[(offset > 0.72) & (offset < 1.04)]
        middle = z[offset < 0.28]
        if len(edges) and len(middle):
            scoop.append(float(np.median(edges) - np.median(middle)))
    if not scoop:
        raise ValueError(f"{name} 没有可测的工具轮廓")
    recess = float(np.median(scoop))
    if recess < 0:
        side = -side
        normal = -normal
    basis = np.stack([side, -normal, axis])
    grip = np.median(points[phase < 0.035], axis=0)
    offset = basis @ grip
    offset[2] = (points @ axis).min()
    matrix = np.eye(4)
    matrix[:3, :3] = basis / height_range
    matrix[:3, 3] = -offset / height_range
    head_width = span(across_head[head]) / height_range
    handle_width = span(across_head[handle]) / height_range
    stats = {
        "headWidth": round(head_width, 3),
        "handleWidth": round(handle_width, 3),
        "headToHandleWidth": round(head_width / handle_width, 2),
        "scoopDepth": round(abs(recess) / height_range, 3),
    }
    if head_width < 0.20 or head_width < 2.5 * handle_width:
        raise ValueError(f"{name} 的头部过窄，请检查原模型。实测 {stats}")
    if name == "soup-ladle" and abs(recess) / height_range < 0.06:
        raise ValueError(f"汤勺的碗口过浅，请检查凹面。实测 {stats}")
    return Matrix(matrix.tolist()), stats


def upright_transform(points):
    """将陶器或成菜的底面放在原点，并把最长边缩放到一米。"""
    low, high = np.min(points, axis=0), np.max(points, axis=0)
    pivot = (low + high) / 2
    pivot[2] = low[2]
    scale = 1 / max(high - low)
    matrix = np.diag([scale, scale, scale, 1.0])
    matrix[:3, 3] = -pivot * scale
    return Matrix(matrix.tolist())


def prepare(name):
    """导出一件道具，在模型旁的检查记录中写入真实网格和尺寸信息。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(ROOT / "art" / "tripo" / f"{name}.glb"))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    points = vertices_in_scene(meshes)
    if name in TOOLS:
        matrix, measurements = tool_transform(points, name)
    else:
        matrix = upright_transform(points)
        size = np.max(points, axis=0) - np.min(points, axis=0)
        measurements = {"heightToWidth": round(float(size[2] / max(size[:2])), 3)}
    for obj in bpy.context.scene.objects:
        if obj.parent is None:
            obj.matrix_world = matrix @ obj.matrix_world
    for image in bpy.data.images:
        width, height = image.size
        limit = 768 if image.colorspace_settings.is_data else 1024
        if max(width, height) > limit:
            ratio = limit / max(width, height)
            image.scale(max(1, round(width * ratio)), max(1, round(height * ratio)))
            image.pack()
    out = ROOT / "public" / "models" / f"{name}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        export_image_format="JPEG",
        export_jpeg_quality=88,
        export_cameras=False,
        export_lights=False,
        export_animations=False,
        export_extras=False,
    )
    measurements["triangles"] = sum(
        sum(max(0, len(face.vertices) - 2) for face in obj.data.polygons) for obj in meshes
    )
    measurements["bytes"] = out.stat().st_size
    print(name, json.dumps(measurements), flush=True)
    return measurements


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else ASSETS
    report_path = ROOT / "art" / "tripo" / "hearth-check.json"
    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    for item in args:
        if item not in ASSETS:
            raise ValueError(f"没有名为 {item} 的柴火灶道具")
        report[item] = prepare(item)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
