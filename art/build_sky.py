"""为厨房窗外生成晴天天空。云由同一高度带内的积云团块组成。"""

from pathlib import Path

import numpy as np
from PIL import Image


def clouds(east, up, south):
    """沿每条天空射线与云团的交段求透光率，并用朝阳面的法线给云着色。"""
    rng = np.random.default_rng(41)
    backdrop = np.stack([
        np.interp(up, [-1, 0, 0.17, 0.55, 1], values)
        for values in ([154, 184, 103, 58, 39], [176, 215, 178, 144, 114], [191, 239, 235, 218, 194])
    ], axis=-1)
    # 向窗外看是正北。不同距离和仰角的云堆给上层窗格留下宽阔的蓝天。
    clusters = [(-40, 13, 1.2), (-19, 3, 0.66), (7, 8.2, 0.94), (34, 20, 1.02),
                (67, 26, 0.9), (101, 13, 1.05), (138, 23, 1.15), (179, 9, 0.95),
                (218, 17, 0.85), (253, 10, 1.2), (284, 24, 1.0)]
    puffs = []
    for az, el, scale in clusters:
        az, el = np.radians([az, el])
        distance = rng.uniform(17, 25)
        center = np.array([np.sin(az) * np.cos(el), np.sin(el), -np.cos(az) * np.cos(el)]) * distance
        tangent = np.array([np.cos(az), 0., np.sin(az)])
        for i in range(17):
            t = (i / 16 - 0.5) * 2
            mound = 1 - t * t
            p = center + tangent * (4.2 * t * scale)
            p += [rng.uniform(-0.55, 0.55), (0.62 * mound + rng.uniform(-0.38, 0.42)) * scale, rng.uniform(-0.72, 0.72)]
            r = (0.64 + 0.70 * mound + rng.uniform(-0.23, 0.23)) * scale
            puffs.append((np.linalg.norm(p), p, np.array([r * 1.33, r * 0.84, r * 1.08])))
    sun = np.array([-0.62, 0.82, -1.0])
    sun /= np.linalg.norm(sun)
    for _, center, radius in sorted(puffs, key=lambda puff: -puff[0]):
        direction = center / np.linalg.norm(center)
        dot = east * direction[0] + up * direction[1] + south * direction[2]
        mask = (dot > 1 - 0.80 * (max(radius) / np.linalg.norm(center)) ** 2) & (up > 0)
        if not mask.any():
            continue
        rays = np.stack((east[mask], up[mask], south[mask]), axis=-1)
        rel = -center / radius
        scaled = rays / radius
        a = (scaled ** 2).sum(axis=1)
        b = (scaled * rel).sum(axis=1)
        depth = -b / a
        closest = depth[:, None] * scaled + rel
        # 三种尺度的云絮让云顶有小鼓包，仍保留大片平坦的云底。
        x, y, z = (rays * depth[:, None]).T
        wisps = (0.083 * np.sin(4.3*x + 2.2*np.sin(3.1*y)) * np.sin(3.8*y + 2.1*z)
                 + 0.035 * np.sin(10.1*x - 3.0*z) * np.sin(9.3*y + 2.0*np.sin(5.2*x))
                 + 0.014 * np.sin(21*x + 7*z) * np.sin(19*y + 9*z))
        chord = np.maximum(0, 1 - (closest ** 2).sum(axis=1) + wisps)
        enter = depth - np.sqrt(chord / a)
        normal = (rel + scaled * enter[:, None]) / radius
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-6)
        facing = np.clip(normal @ sun, 0, 1)
        top = np.clip(normal[:, 1] * 0.37 + 0.57, 0.15, 1)
        light = np.clip(0.35 + 0.43 * top + 0.24 * facing + wisps * 0.24, 0, 1)
        shade = np.array([154, 172, 196])
        color = shade + light[:, None] * (np.array([255, 251, 239]) - shade)
        opacity = 1 - np.exp(-np.power(chord, 0.86) * 5.6)
        backdrop[mask] += opacity[:, None] * (color - backdrop[mask])
    return np.uint8(np.clip(backdrop, 0, 255))


def build():
    """输出只含天空与云的全向图，供窗外背景、漫反射和金属反光共同取样。"""
    width, height = 2048, 1024
    az = ((np.arange(width) + 0.5) / width - 0.5) * np.pi * 2
    el = (0.5 - (np.arange(height) + 0.5) / height) * np.pi
    up = np.broadcast_to(np.sin(el)[:, None], (height, width))
    east = np.cos(el)[:, None] * np.cos(az)
    south = np.cos(el)[:, None] * np.sin(az)
    sky = Image.fromarray(clouds(east, up, south))
    sky.save(Path(__file__).resolve().parents[1] / "src/scene/courtyard-sky.jpg",
             quality=95, subsampling=0, optimize=True)


if __name__ == "__main__":
    build()
