"""检查六个菜市 GLB、真实藕孔以及全部三十一张高分辨率食物图。"""
import io
import json
import math
import struct
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
IDS = ('potato', 'carrot', 'bell-pepper', 'eggplant', 'lotus-root', 'corn')
LEGACY_IDS = ('tomato', 'egg', 'greens', 'mushroom', 'tofu', 'garlic')
DISHES = ('pepper-potatoes', 'three-delights', 'garlic-eggplant', 'pepper-eggs', 'lotus-stir-fry', 'corn-lotus-soup', 'tomato-potato-soup', 'carrot-corn-soup', 'tomato-eggs', 'garlic-greens', 'pan-tofu', 'tomato-egg-soup', 'mushroom-tofu-soup', 'greens-tofu-soup')
IDENTITY = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


def multiply(a, b):
    """合成两个行优先四阶变换矩阵。"""
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def matrix(node):
    """把 glTF 节点的矩阵或平移旋转缩放转换为四阶矩阵。"""
    if 'matrix' in node:
        values = node['matrix']
        return [[values[c * 4 + r] for c in range(4)] for r in range(4)]
    x, y, z, w = node.get('rotation', [0, 0, 0, 1])
    sx, sy, sz = node.get('scale', [1, 1, 1])
    t = node.get('translation', [0, 0, 0])
    return [[(1-2*(y*y+z*z))*sx, 2*(x*y-z*w)*sy, 2*(x*z+y*w)*sz, t[0]], [2*(x*y+z*w)*sx, (1-2*(x*x+z*z))*sy, 2*(y*z-x*w)*sz, t[1]], [2*(x*z-y*w)*sx, 2*(y*z+x*w)*sy, (1-2*(x*x+y*y))*sz, t[2]], [0, 0, 0, 1]]


def point(transform, value):
    """把一个三维点转换到模型坐标。"""
    return tuple(sum(transform[r][k] * (*value, 1)[k] for k in range(4)) for r in range(3))


def accessor(asset, binary, index):
    """读取导出网格的浮点顶点或整型索引。"""
    item = asset['accessors'][index]
    view = asset['bufferViews'][item['bufferView']]
    formats = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
    code, size = formats[item['componentType']]
    count = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[item['type']]
    start = view.get('byteOffset', 0) + item.get('byteOffset', 0)
    stride = view.get('byteStride', count * size)
    return [struct.unpack_from('<' + code * count, binary, start + i * stride) for i in range(item['count'])]


def subtract(a, b):
    """返回三维向量之差。"""
    return tuple(a[i] - b[i] for i in range(3))


def dot(a, b):
    """返回三维向量点积。"""
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    """返回三维向量叉积。"""
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def ray_hits(origin, triangles):
    """检查沿负 Y 方向的射线是否命中任意双面三角形。"""
    direction = (0, -1, 0)
    for a, b, c in triangles:
        first, second = subtract(b, a), subtract(c, a)
        p = cross(direction, second)
        determinant = dot(first, p)
        if abs(determinant) < 1e-9:
            continue
        inverse = 1 / determinant
        relative = subtract(origin, a)
        u = dot(relative, p) * inverse
        if not 0 <= u <= 1:
            continue
        q = cross(relative, first)
        v = dot(direction, q) * inverse
        if v < 0 or u + v > 1:
            continue
        distance = dot(second, q) * inverse
        if 0 < distance < 2:
            return True
    return False


def check_model(ident):
    """检查文件体积、独立节点、UV、归一化尺寸和内嵌图片。"""
    path = ROOT / 'public' / 'models' / f'market-{ident}.glb'
    raw = path.read_bytes()
    assert len(raw) <= 450 * 1024, f'{path.name} 超过 450 KiB'
    magic, version, total = struct.unpack_from('<4sII', raw)
    assert magic == b'glTF' and version == 2 and total == len(raw)
    size = struct.unpack_from('<I', raw, 12)[0]
    asset = json.loads(raw[20:20+size])
    binary = raw[28+size:]
    names = {node.get('name'): index for index, node in enumerate(asset['nodes'])}
    expected = {'whole', 'cut', 'chunk'} if ident == 'potato' else {'whole', 'cut'}
    roots = asset['scenes'][asset.get('scene', 0)]['nodes']
    assert {asset['nodes'][index]['name'] for index in roots} == expected
    assert 'Tripo' in asset['nodes'][names['whole']]['extras']['source']
    assert all('uri' not in image for image in asset.get('images', []))
    image_sizes = []
    for image in asset.get('images', []):
        view = asset['bufferViews'][image['bufferView']]
        start = view.get('byteOffset', 0)
        picture = Image.open(io.BytesIO(binary[start:start+view['byteLength']]))
        image_sizes.append(list(picture.size))
        assert max(picture.size) <= 768
    parents = {child: index for index, node in enumerate(asset['nodes']) for child in node.get('children', [])}
    transforms = {}
    def world(index):
        """返回节点相对于整个文件的变换。"""
        if index not in transforms:
            transforms[index] = multiply(world(parents[index]) if index in parents else IDENTITY, matrix(asset['nodes'][index]))
        return transforms[index]
    def primitives(index):
        """遍历一个独立食材节点下的全部网格。"""
        node = asset['nodes'][index]
        if 'mesh' in node:
            for primitive in asset['meshes'][node['mesh']]['primitives']:
                yield primitive, world(index)
        for child in node.get('children', []):
            yield from primitives(child)
    groups = {}
    cut_triangles = []
    for name in sorted(expected):
        vertices = []
        triangle_count = 0
        draw_calls = 0
        for primitive, transform in primitives(names[name]):
            assert 'TEXCOORD_0' in primitive['attributes'], f'{ident}/{name} 缺少 UV'
            positions = [point(transform, value) for value in accessor(asset, binary, primitive['attributes']['POSITION'])]
            vertices.extend(positions)
            indices = [value[0] for value in accessor(asset, binary, primitive['indices'])]
            triangle_count += len(indices) // 3
            draw_calls += 1
            if ident == 'lotus-root' and name == 'cut':
                cut_triangles.extend(tuple(positions[indices[j+k]] for k in range(3)) for j in range(0, len(indices), 3))
        assert vertices
        low = [min(p[i] for p in vertices) for i in range(3)]
        high = [max(p[i] for p in vertices) for i in range(3)]
        span = [high[i] - low[i] for i in range(3)]
        assert abs(max(span) - 1) < .002
        if name == 'whole':
            assert abs(low[1]) < .002
        else:
            assert all(abs(high[i]+low[i]) < .002 for i in range(3))
        groups[name] = {'size': [round(value, 5) for value in span], 'triangles': triangle_count, 'drawCalls': draw_calls}
    result = {'path': str(path.relative_to(ROOT)), 'bytes': len(raw), 'nodes': groups, 'embeddedImageSizes': image_sizes}
    if ident == 'lotus-root':
        centers = [(0, 0)] + [(math.cos(i*math.tau/7)*.29, -math.sin(i*math.tau/7)*.29) for i in range(7)]
        passed = [not ray_hits((x, 1, z), cut_triangles) for x, z in centers]
        assert all(passed) and ray_hits((.45, 1, 0), cut_triangles)
        result['exportedRealThroughHoles'] = sum(passed)
    return result


def check_image(name):
    """检查原生像素、透明通道、可视宽度和未裁切的边缘留白。"""
    path = ROOT / 'public' / 'ui' / name
    image = Image.open(path).convert('RGBA')
    assert image.size == (768, 512), f'{name} 需要重新渲染到 768×512'
    alpha = image.getchannel('A')
    assert alpha.getextrema() == (0, 255)
    bounds = alpha.getbbox()
    assert bounds and bounds[0] >= 8 and bounds[1] >= 8 and bounds[2] <= 760 and bounds[3] <= 504, f'{name} 边缘留白不足：{bounds}'
    visible_width = bounds[2] - bounds[0]
    assert visible_width >= 512, f'{name} 可视宽度不足512像素：{visible_width}'
    return {'path': str(path.relative_to(ROOT)), 'size': list(image.size), 'visibleBounds': list(bounds), 'visibleWidth': visible_width, 'bytes': path.stat().st_size, 'transparent': True}


def check_seasoning(ident):
    """检查 HUD 实际读取的调味图路径、透明边界和原生可视宽度。"""
    path = ROOT / 'public' / 'pantry' / f'{ident}.webp'
    image = Image.open(path).convert('RGBA')
    alpha = image.getchannel('A')
    bounds = alpha.getbbox()
    assert image.width == 768 and image.height >= 640
    assert alpha.getextrema() == (0, 255)
    assert bounds and bounds[0] >= 8 and bounds[1] >= 8 and bounds[2] <= image.width - 8 and bounds[3] <= image.height - 8
    assert bounds[2] - bounds[0] >= 600
    return {'path': str(path.relative_to(ROOT)), 'size': list(image.size), 'visibleBounds': list(bounds), 'visibleWidth': bounds[2] - bounds[0], 'bytes': path.stat().st_size}


if __name__ == '__main__':
    results = {'models': {ident: check_model(ident) for ident in IDS}}
    files = [f'plated-{ident}.webp' for ident in (*IDS, *LEGACY_IDS)] + [f'dish-{ident}.webp' for ident in DISHES]
    results['images'] = {name: check_image(name) for name in files}
    results['seasonings'] = {ident: check_seasoning(ident) for ident in ('oil', 'salt', 'soy', 'pepper', 'water')}
    results['complete'] = len(results['models']) == 6 and len(results['images']) == 26 and len(results['seasonings']) == 5
    target = ROOT / 'art' / 'market-food-validation.json'
    target.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'complete': results['complete'], 'models': len(results['models']), 'images': len(results['images']), 'totalFoodImages': len(results['images']) + len(results['seasonings']), 'seasoningVisibleWidths': {name: item['visibleWidth'] for name, item in results['seasonings'].items()}, 'modelBytes': {name: item['bytes'] for name, item in results['models'].items()}, 'visibleWidths': {name: item['visibleWidth'] for name, item in results['images'].items()}}, ensure_ascii=False))
