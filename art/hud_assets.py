"""从定稿图提取不带文字的 HUD 饰件和陶碟。

运行：python3 art/hud_assets.py --source 定稿图路径
只输出局部装饰，完整定稿图不会复制到公开目录。
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]


def save(image, name):
    """保存带透明通道的高质量局部美术。"""
    target = ROOT / 'public' / 'ui' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    clean = Image.new('RGBA', image.size)
    clean.alpha_composite(image.convert('RGBA'))
    clean.save(target, 'WEBP', quality=97, method=6)


def frame(source, name, box, inset, radius=0):
    """只保留图框的无字边缘，中心由页面纹理填充。"""
    image = source.crop(box).convert('RGBA')
    mask = Image.new('L', image.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((1, 1, image.width - 2, image.height - 2), radius=radius, fill=255)
    left, top, right, bottom = inset
    draw.rectangle((left, top, image.width - right, image.height - bottom), fill=0)
    image.putalpha(mask)
    save(image, name)


def masked(source, name, box, polygon=None, ellipses=()):
    """沿食材和盘沿轮廓裁切，保留源图的真实光影。"""
    image = source.crop(box).convert('RGBA')
    mask = Image.new('L', (image.width * 4, image.height * 4), 0)
    draw = ImageDraw.Draw(mask)
    if polygon:
        draw.polygon([(x * 4, y * 4) for x, y in polygon], fill=255)
    for ellipse in ellipses:
        draw.ellipse(tuple(value * 4 for value in ellipse), fill=255)
    mask = mask.resize(image.size, Image.Resampling.LANCZOS)
    image.putalpha(mask)
    image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    save(image, name)


def main():
    """提取木纹、皮纹、羊皮纸和六份陶碟食材。"""
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True, help='1280×720 定稿图')
    args = parser.parse_args()
    source = Image.open(args.source).convert('RGBA')
    if source.size != (1280, 720):
        raise ValueError('请使用 1280×720 的定稿图。')
    frame(source, 'sign-frame.webp', (10, 8, 273, 91), (25, 14, 25, 14), 18)
    frame(source, 'wood-frame.webp', (286, 480, 599, 535), (14, 9, 14, 9), 15)
    frame(source, 'green-frame.webp', (1002, 468, 1201, 537), (20, 16, 20, 16), 24)
    frame(source, 'paper-button.webp', (874, 479, 998, 535), (13, 11, 13, 10), 13)
    frame(source, 'paper-frame.webp', (16, 106, 257, 235), (20, 16, 8, 12), 12)
    frame(source, 'label-frame.webp', (110, 663, 214, 699), (8, 7, 8, 7), 4)
    frame(source, 'shelf-frame.webp', (12, 549, 1270, 715), (26, 8, 26, 15), 17)
    frame(source, 'book-frame.webp', (959, 14, 1100, 81), (14, 13, 14, 13), 7)
    save(source.crop((454, 604, 480, 663)), 'dark-wood.webp')
    save(source.crop((1038, 25, 1074, 33)), 'green-leather.webp')
    save(source.crop((48, 204, 143, 224)), 'parchment.webp')
    save(source.crop((475, 496, 503, 503)), 'heat-rail.webp')
    save(source.crop((449, 595, 453, 681)), 'shelf-divider.webp')
    masked(source, 'heat-stud.webp', (394, 492, 411, 509), ellipses=((2, 2, 15, 15),))
    circle = source.crop((1158, 16, 1214, 74)).convert('RGBA')
    mask = Image.new('L', circle.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((2, 2, 54, 56), fill=255)
    draw.ellipse((10, 10, 46, 48), fill=0)
    circle.putalpha(mask)
    save(circle, 'round-frame.webp')
    masked(
        source,
        'brass-clip.webp',
        (111, 87, 156, 126),
        [
            (1, 22),
            (8, 22),
            (8, 10),
            (15, 10),
            (15, 6),
            (20, 1),
            (27, 2),
            (31, 7),
            (31, 20),
            (40, 20),
            (43, 35),
            (1, 35),
        ],
    )
    spatula = source.crop((891, 490, 928, 528)).convert('RGBA')
    mask = Image.new('L', spatula.size, 0)
    for y in range(3, spatula.height - 3):
        for x in range(2, spatula.width - 2):
            red, green, blue, _ = spatula.getpixel((x, y))
            if red < 140 and green < 105 and blue < 75:
                mask.putpixel((x, y), 255)
    spatula.putalpha(mask)
    save(spatula, 'spatula.webp')
    for name, box in [('chef-laurel.webp', (38, 24, 108, 77)), ('wok-emblem.webp', (30, 490, 87, 521))]:
        emblem = source.crop(box).convert('RGBA')
        mask = Image.new('L', emblem.size, 0)
        for y in range(emblem.height):
            for x in range(emblem.width):
                red, green, blue, _ = emblem.getpixel((x, y))
                luminance = red * 0.213 + green * 0.715 + blue * 0.072
                if green > 105 and blue > 55:
                    mask.putpixel((x, y), int(max(0, min(255, (luminance - 105) * 4))))
        emblem.putalpha(mask)
        save(emblem, name)
    masked(
        source,
        'plated-tomato.webp',
        (96, 589, 225, 666),
        [
            (36, 15),
            (46, 9),
            (56, 10),
            (60, 3),
            (65, 8),
            (74, 9),
            (87, 15),
            (96, 24),
            (98, 38),
            (92, 52),
            (81, 64),
            (50, 64),
            (36, 55),
            (29, 39),
            (30, 25),
        ],
        ((5, 40, 125, 76),),
    )
    masked(
        source,
        'plated-egg.webp',
        (291, 588, 418, 666),
        [
            (21, 49),
            (25, 28),
            (37, 14),
            (52, 9),
            (69, 14),
            (77, 26),
            (88, 25),
            (103, 32),
            (111, 43),
            (110, 57),
            (100, 68),
            (82, 73),
            (60, 65),
            (40, 64),
        ],
        ((3, 43, 125, 77),),
    )
    masked(
        source,
        'plated-greens.webp',
        (479, 579, 613, 667),
        [
            (34, 17),
            (43, 10),
            (51, 17),
            (60, 9),
            (70, 9),
            (80, 15),
            (89, 24),
            (104, 25),
            (116, 34),
            (113, 46),
            (98, 53),
            (89, 63),
            (77, 74),
            (59, 79),
            (43, 71),
            (36, 55),
            (29, 43),
            (27, 29),
        ],
        ((7, 53, 128, 87),),
    )
    masked(
        source,
        'plated-mushroom.webp',
        (676, 585, 804, 667),
        [
            (33, 20),
            (45, 11),
            (63, 8),
            (80, 11),
            (95, 22),
            (104, 35),
            (97, 49),
            (83, 57),
            (82, 67),
            (56, 69),
            (51, 56),
            (33, 49),
            (26, 35),
        ],
        ((5, 46, 126, 81),),
    )
    masked(
        source,
        'plated-tofu.webp',
        (869, 585, 996, 667),
        [(29, 27), (61, 6), (100, 20), (99, 60), (70, 76), (29, 59)],
        ((3, 45, 125, 81),),
    )
    masked(
        source,
        'plated-garlic.webp',
        (1065, 581, 1199, 667),
        [
            (42, 18),
            (57, 11),
            (64, 10),
            (65, 22),
            (78, 31),
            (87, 44),
            (85, 57),
            (94, 57),
            (111, 44),
            (115, 47),
            (112, 63),
            (105, 75),
            (87, 79),
            (75, 71),
            (56, 75),
            (39, 69),
            (30, 59),
            (28, 43),
            (32, 28),
        ],
        ((4, 53, 132, 85),),
    )
    masked(
        source,
        'dish-tomato-eggs.webp',
        (159, 160, 247, 214),
        [
            (27, 8),
            (43, 7),
            (56, 10),
            (68, 16),
            (77, 23),
            (79, 33),
            (68, 43),
            (24, 47),
            (9, 39),
            (5, 29),
            (12, 17),
        ],
        ((5, 14, 85, 51),),
    )


if __name__ == '__main__':
    main()
