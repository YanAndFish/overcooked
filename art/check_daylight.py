"""比较同一组室内位置在两份光照探针中的间接照度。"""

import argparse
import json
import math
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POINTS = {
    "window": [(0, 2, -0.72)],
    # 沿表面法线移到木门和两炉之间石面的前方，取到室内空气中的探针。
    "shadedWood": [(sign * x, y, 0.75) for sign in (-1, 1) for x in (1.25, 1.88, 2.47) for y in (0.49, 0.73)],
    "shadedStone": [(x, y, 0.78) for x in (-0.165, 0, 0.165) for y in (0.59, 0.68, 0.76)],
    "rangeFront": [(x, y, 0.81) for x in (-0.79, -0.23, 0.22, 0.78) for y in (1.01, 1.14, 1.27)],
    "rightCabinet": [(2.42, y, z) for y in (0.69, 0.73, 0.77) for z in (1.48, 1.72, 1.96)],
    "rightFloor": [(x, 0.12, z) for x in (1.82, 2.10, 2.35) for z in (1.05, 1.30, 1.52)],
    "underRoof": [(2.91, 2.95, 2.6)],
    "unlitFirebox": [(0.48, 0.58, 0.37)],
}


def light_samples(path, settings):
    """读取同一区域的零阶球谐系数，求不依赖表面朝向的平均照度。"""
    data = path.read_bytes()
    nx, ny, nz = settings["resolution"]
    assert len(data) == (nx * ny * (nz + 2) * 7 + 256 * 128) * 8

    def read(point):
        """返回与运行时线性插值一致的平均间接照度。"""
        coords = [(p - lo) * n / (hi - lo) - 0.5 for p, lo, hi, n in
                  zip(point, settings["min"], settings["max"], settings["resolution"])]
        indices = [math.floor(value) for value in coords]
        fractions = [value - i for value, i in zip(coords, indices)]
        total = 0.0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    x, y, z = (max(0, min(base + step, n - 1)) for base, step, n in
                               zip(indices, (dx, dy, dz), settings["resolution"]))
                    weight = math.prod(t if delta else 1 - t for t, delta in zip(fractions, (dx, dy, dz)))
                    offset = (((z + 1) * ny + y) * nx + x) * 8
                    total += sum(struct.unpack_from("<3e", data, offset)) * weight
        return total * 0.886227 / 3

    return {name: round(sum(map(read, points)) / len(points), 5) for name, points in POINTS.items()}


def compare(baseline, baseline_config):
    """把两份数据的实测值加入室内检查报告。"""
    current = json.loads((ROOT / "src/scene/daylight.json").read_text())
    old = json.loads(baseline_config.read_text()) if baseline_config else current
    before = light_samples(baseline, old)
    after = light_samples(ROOT / "src/scene/daylight.bin", current)
    assert after["window"] > 3 * max(after["underRoof"], after["unlitFirebox"]), after
    metrics = {
        name: {
            "samples": len(points),
            "before": before[name],
            "after": after[name],
            "changePercent": round((after[name] / before[name] - 1) * 100, 1) if before[name] else None,
        }
        for name, points in POINTS.items()
    }
    path = ROOT / "art/interior-check.json"
    report = json.loads(path.read_text())
    report["indirectIrradianceComparison"] = metrics
    report["meanIndirectIrradiance"] = after
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="比较两份离线窗光数据的间接照度")
    parser.add_argument("baseline", type=Path, help="比较用的旧光照数据")
    parser.add_argument("--baseline-config", type=Path, help="旧光照数据对应的配置")
    args = parser.parse_args()
    compare(args.baseline, args.baseline_config)
