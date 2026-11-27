"""从木石原色制作可平铺的颜色、切线法线和粗糙度图。"""

from pathlib import Path

import numpy as np
from PIL import Image

TEXTURES = Path(__file__).resolve().parent / "textures"
OUTPUT = TEXTURES / "surfaces"


def periodic(image):
    """分离照片边界上的亮度跳变，使材质跨过 UV 边界时连续。"""
    height, width = image.shape[:2]
    edges = np.zeros_like(image)
    edges[0] = image[-1] - image[0]
    edges[-1] = -edges[0]
    edges[:, 0] += image[:, -1] - image[:, 0]
    edges[:, -1] -= image[:, -1] - image[:, 0]
    denominator = 2 * (np.cos(2 * np.pi * np.fft.fftfreq(height))[:, None]
                       + np.cos(2 * np.pi * np.fft.fftfreq(width))[None, :] - 2)
    denominator[0, 0] = 1
    smooth = np.fft.fft2(edges, axes=(0, 1)) / denominator[:, :, None]
    smooth[0, 0] = 0
    return image - np.fft.ifft2(smooth, axes=(0, 1)).real


def blur(tile, sigma):
    """用周期边界滤波，保留跨边界的木纹和砂粒。"""
    h, w = tile.shape
    squared = np.fft.fftfreq(h)[:, None] ** 2 + np.fft.fftfreq(w)[None, :] ** 2
    return np.fft.ifft2(np.fft.fft2(tile) * np.exp(-2 * np.pi ** 2 * sigma ** 2 * squared)).real


def save(name, rgb):
    """以全色度采样写出小尺寸材质，细法线的方向不会被色度压缩抹掉。"""
    pixels = np.uint8(np.clip(rgb * 255 + 0.5, 0, 255))
    Image.fromarray(pixels).save(OUTPUT / (name + ".jpg"), quality=94, subsampling=0)


def prepare(surface, saturation, tint, roughness, relief):
    """用局部明暗生成表面细节，分开控制大块底色与微小凹凸。"""
    src = np.asarray(Image.open(TEXTURES / f"room-{surface}.jpg").convert("RGB")) / 255.0
    tile = periodic(src)
    luma = tile @ (0.2126, 0.7152, 0.0722)
    color = (luma[:, :, None] + saturation * (tile - luma[:, :, None])) * tint
    save(surface, color)
    if surface == "timber":
        save("dark-timber", color * (0.76, 0.80, 0.84))
    ridges = 0.65 * (blur(luma, 1.0) - blur(luma, 9.0)) + 0.35 * (luma - blur(luma, 2.0))
    dx = (np.roll(ridges, 1, axis=1) - np.roll(ridges, -1, axis=1)) * relief
    dy = (np.roll(ridges, -1, axis=0) - np.roll(ridges, 1, axis=0)) * relief
    normal = np.stack((dx, dy, np.ones_like(dx)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    save(surface + "-normal", normal * 0.5 + 0.5)
    rough = np.clip(roughness - ridges * 0.7, 0.48, 0.98)
    save(surface + "-orm", np.stack((np.ones_like(rough), rough, np.zeros_like(rough)), axis=-1))


def prepare_mineral(surface, saturation, tint, relief, rough_range):
    """从矿物纹理中提取石孔和抹痕，让侧光显出起伏。"""
    src = np.asarray(Image.open(TEXTURES / f"room-{surface}.jpg").convert("RGB")) / 255.0
    tile = periodic(src)
    luma = tile @ (0.2126, 0.7152, 0.0722)
    save(surface, (luma[:, :, None] + saturation * (tile - luma[:, :, None])) * tint)

    # 低频色带主要来自石材成分。取局部明暗来估计表面高度，避免整条色带看似凸起。
    fine = blur(luma, 0.85)
    middle = blur(luma, 5.0)
    broad = blur(luma, 26.0)
    height = relief * (0.74 * (fine - middle) + 1.18 * (middle - broad))
    dx = np.roll(height, 1, axis=1) - np.roll(height, -1, axis=1)
    dy = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    normal = np.stack((dx, dy, np.ones_like(dx)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    save(surface + "-normal", normal * 0.5 + 0.5)

    # 地面的磨亮处反光更集中。石坑与粗糙砂粒会把光散开。
    grit = blur(np.abs(luma - middle), 3)
    wear = np.clip(0.40 + 1.65 * (middle - broad) - 3.7 * grit, 0, 1)
    smooth, coarse = rough_range
    rough = coarse - (coarse - smooth) * wear
    save(surface + "-orm", np.stack((np.ones_like(rough), rough, np.zeros_like(rough)), axis=-1))


def prepare_masonry_surfaces():
    """分别生成旧石地板、窗边砂岩和石灰抹墙的三套贴图。"""
    prepare_mineral("floor-flags", 0.90, (1.07, 1.05, 1.04), 3.7, (0.45, 0.88))
    prepare_mineral("wall-freestone", 0.57, (0.99, 1.00, 1.04), 4.7, (0.69, 0.96))
    prepare_mineral("plaster", 0.50, (1.00, 0.985, 0.98), 3.1, (0.74, 0.96))


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=True)
    prepare("timber", 0.80, (0.98, 1.02, 1.05), 0.70, 3.8)
    prepare("limestone", 0.57, (0.98, 1.0, 1.05), 0.88, 4.3)
    prepare_masonry_surfaces()
    prepare("brick", 0.76, (0.94, 0.96, 1.0), 0.86, 4.0)
