"""将 Tripo 食材放在局部原点上，缩小贴图后导出浏览器使用的 GLB。"""
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]


def prepare(name):
    """导出底面位于原点、最长边一米的食材，方便厨房按菜品调整大小。"""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    source = ROOT / 'art' / 'tripo' / f'{name}.glb'
    bpy.ops.import_scene.gltf(filepath=str(source))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    if not meshes:
        raise ValueError(f'{name} 模型没有网格')
    points = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    low = Vector([min(p[i] for p in points) for i in range(3)])
    high = Vector([max(p[i] for p in points) for i in range(3)])
    center = (high + low) / 2
    center.z = low.z
    longest = max(high - low)
    if longest <= 0:
        raise ValueError(f'{name} 模型尺寸为零')
    transform = Matrix.Scale(1 / longest, 4) @ Matrix.Translation(-center)
    for obj in list(bpy.context.scene.objects):
        if obj.parent is None:
            obj.matrix_world = transform @ obj.matrix_world
    for image in bpy.data.images:
        width, height = image.size
        if max(width, height) > 768:
            ratio = 768 / max(width, height)
            image.scale(max(1, round(width * ratio)), max(1, round(height * ratio)))
            image.pack()
    out = ROOT / 'public' / 'models' / f'{name}.glb'
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format='GLB', export_cameras=False,
                              export_lights=False, export_animations=False)
    print(f'{name} 导出 {len(meshes)} 个网格，{out.stat().st_size:,} 字节', flush=True)


if __name__ == '__main__':
    names = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['mushroom', 'tomato', 'greens']
    for ingredient in names:
        prepare(ingredient)
