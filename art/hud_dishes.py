"""用 Blender 为食谱生成透明成菜插图。

运行：Blender --background --factory-startup --python art/hud_dishes.py
番茄炒蛋使用定稿图内的盘中插图，由 hud_assets.py 提取。
"""

import importlib.util
import math
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pantry_art', ROOT / 'art' / 'pantry_thumbnails.py')
art = importlib.util.module_from_spec(spec)
spec.loader.exec_module(art)


def cooked_dish(recipe):
    """把熟食放入陶盘或汤碗，供纸条和食谱书使用。"""
    random.seed(24)
    cream = art.material('米色成菜陶器', (0.76, 0.67, 0.47), 0.3)
    green = art.material('炒熟青菜', (0.055, 0.19, 0.018), 0.32)
    white = art.material('嫩豆腐', (0.88, 0.84, 0.62), 0.45)
    garlic = art.material('蒜粒', (0.77, 0.67, 0.36), 0.4)
    if recipe in ('garlic-greens', 'pan-tofu'):
        art.lathe(
            '浅陶盘',
            [(0, 0.02), (0.72, 0.02), (1, 0.15), (1.02, 0.2), (0.96, 0.24), (0.72, 0.12), (0, 0.12)],
            cream,
        )
        if recipe == 'garlic-greens':
            for i in range(27):
                angle = random.random() * math.tau
                r = random.uniform(0.05, 0.63)
                leaf = art.ellipsoid(
                    '油润青菜叶',
                    (math.cos(angle) * r, math.sin(angle) * r, 0.17 + (1 - r) * 0.13),
                    (0.23, 0.1, 0.045),
                    green,
                    (0.1, 0.1, angle),
                )
                for vertex in leaf.data.vertices:
                    vertex.co.z += 0.12 * math.sin(vertex.co.x * 5)
            for i in range(14):
                art.cube(
                    '蒜蓉',
                    (random.uniform(-0.55, 0.55), random.uniform(-0.55, 0.55), 0.36),
                    (0.045, 0.06, 0.025),
                    garlic,
                    0.01,
                )
        else:
            browned = art.textured_material('豆腐金黄煎面', (0.33, 0.15, 0.025), (0.77, 0.49, 0.14), 23, 0.4)
            for x, y in (
                (-0.35, -0.3),
                (0.08, -0.37),
                (0.43, -0.12),
                (-0.45, 0.13),
                (-0.06, 0.1),
                (0.26, 0.32),
                (-0.18, 0.46),
            ):
                cube = art.cube('香煎豆腐', (x, y, 0.26), (0.36, 0.32, 0.23), white, 0.025)
                cube.rotation_euler.z = random.uniform(-0.4, 0.4)
                top = art.cube('金黄色煎面', (x, y, 0.38), (0.31, 0.27, 0.018), browned, 0.012)
                top.rotation_euler.z = cube.rotation_euler.z
                cube.data.materials.append(browned)
                for face in cube.data.polygons:
                    if face.normal.z > 0.5:
                        face.material_index = 1
    else:
        art.lathe(
            '圆润汤碗',
            [
                (0, 0.02),
                (0.45, 0.02),
                (0.72, 0.12),
                (0.9, 0.48),
                (0.91, 0.54),
                (0.87, 0.57),
                (0.84, 0.5),
                (0.67, 0.18),
                (0, 0.13),
            ],
            cream,
        )
        broth = art.material('清汤', (0.59, 0.4, 0.15), 0.15, transmission=0.22)
        art.cylinder('鲜汤水面', (0, 0, 0.39), 0.79, 0.12, broth)
        tofu_positions = (
            ()
            if recipe == 'tomato-egg-soup'
            else ((-0.4, -0.2), (0, -0.4), (0.37, -0.2), (-0.27, 0.21), (0.13, 0.15), (0.42, 0.27))
        )
        for i, (x, y) in enumerate(tofu_positions):
            cube = art.cube('汤中豆腐', (x, y, 0.45), (0.25, 0.23, 0.16), white, 0.02)
            cube.rotation_euler.z = i * 0.38
        if recipe == 'mushroom-tofu-soup':
            brown = art.textured_material('煮熟香菇', (0.08, 0.035, 0.008), (0.25, 0.12, 0.025), 18)
            for x, y in ((-0.4, 0.11), (0.18, -0.1), (0.02, 0.4)):
                art.ellipsoid('汤中菇片', (x, y, 0.48), (0.22, 0.14, 0.06), brown, (0, 0.15, x * 3))
        elif recipe == 'greens-tofu-soup':
            for i in range(12):
                angle = i * 2.4
                art.ellipsoid(
                    '汤中青菜',
                    (math.cos(angle) * 0.47, math.sin(angle) * 0.45, 0.46),
                    (0.2, 0.08, 0.025),
                    green,
                    (0, 0, angle),
                )
        else:
            red = art.material('煮软番茄', (0.65, 0.055, 0.01), 0.35)
            egg = art.material('轻柔蛋花', (0.94, 0.77, 0.28), 0.5)
            for i in range(7):
                angle = i * 2.4
                art.ellipsoid(
                    '汤中番茄',
                    (math.cos(angle) * 0.48, math.sin(angle) * 0.48, 0.46),
                    (0.24, 0.12, 0.055),
                    red,
                    (0, 0, angle),
                )
            for i in range(17):
                x, y = random.uniform(-0.55, 0.55), random.uniform(-0.45, 0.45)
                art.curve(
                    '细蛋花',
                    [(x - 0.09, y - 0.03, 0.48), (x, y + 0.03, 0.49), (x + 0.08, y - 0.01, 0.48)],
                    0.025,
                    egg,
                )
    return True


art.import_food = cooked_dish
for recipe_id in ('garlic-greens', 'pan-tofu', 'tomato-egg-soup', 'mushroom-tofu-soup', 'greens-tofu-soup'):
    art.render(recipe_id, 256, 64)
    target = ROOT / 'public' / 'ui' / f'dish-{recipe_id}.webp'
    (ROOT / 'public' / 'pantry' / f'{recipe_id}.webp').replace(target)
    # 缩小透明留白，让不同盘形在纸条上使用相近的可见宽度。
    subprocess.run(
        [
            'python3',
            '-c',
            '''
from PIL import Image
import sys
image = Image.open(sys.argv[1]).convert('RGBA')
image = image.crop(image.getchannel('A').getbbox())
image.thumbnail((234, 234), Image.Resampling.LANCZOS)
canvas = Image.new('RGBA', (256, 256))
canvas.alpha_composite(image, ((256-image.width)//2, (256-image.height)//2))
canvas.save(sys.argv[1], 'WEBP', quality=97, method=6)
''',
            str(target),
        ],
        check=True,
    )
