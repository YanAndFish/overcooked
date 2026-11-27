"""检查厨房 GLB 的节点、三角形数量、内嵌资源和游戏坐标范围。"""

import json
import math
import os
import shutil
import struct
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COOKWARE = json.loads((ROOT / 'src/scene/cookware-layout.json').read_text(encoding='utf-8'))
path = ROOT / 'public/models/kitchen.glb'
raw = path.read_bytes()
magic, version, total = struct.unpack_from('<4sII', raw)
assert magic == b'glTF' and version == 2 and total == len(raw)
length, kind = struct.unpack_from('<II', raw, 12)
assert kind == 0x4E4F534A
asset = json.loads(raw[20 : 20 + length])
nodes = asset['nodes']
names = {n.get('name'): i for i, n in enumerate(nodes)}
required = ['pot_wok', 'pot_stockpot', 'serve_plate'] + [
    'pick_' + x
    for x in ['tomato', 'egg', 'greens', 'mushroom', 'tofu', 'garlic', 'oil', 'salt', 'soy', 'pepper', 'water']
]
assert all(x in names for x in required)
food_nodes = [
    'food_' + x
    for x in ['tomato', 'egg', 'greens', 'mushroom', 'tofu', 'garlic', 'oil', 'salt', 'soy', 'pepper', 'water']
]
assert all(x in names for x in food_nodes)
required += [
    'scene_environment',
    'scene_worktop',
    'stove_hearth',
    'stove_support_wok',
    'stove_support_stockpot',
    'stove_fire_wok',
    'stove_fire_stockpot',
    'tool_spatula',
    'tool_ladle',
    'tool_tray',
]
assert all(x in names for x in required)
assert all('uri' not in x for x in asset.get('buffers', []))
assert all('uri' not in x for x in asset.get('images', []))


def multiply(a, b):
    """返回两个行优先四阶矩阵的乘积。"""
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def transform(n):
    """把节点的 glTF 变换转换为行优先四阶矩阵。"""
    if 'matrix' in n:
        m = n['matrix']
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    x, y, z, w = n.get('rotation', [0, 0, 0, 1])
    sx, sy, sz = n.get('scale', [1, 1, 1])
    t = n.get('translation', [0, 0, 0])
    return [
        [(1 - 2 * (y * y + z * z)) * sx, 2 * (x * y - z * w) * sy, 2 * (x * z + y * w) * sz, t[0]],
        [2 * (x * y + z * w) * sx, (1 - 2 * (x * x + z * z)) * sy, 2 * (y * z - x * w) * sz, t[1]],
        [2 * (x * z - y * w) * sx, 2 * (y * z + x * w) * sy, (1 - 2 * (x * x + y * y)) * sz, t[2]],
        [0, 0, 0, 1],
    ]


identity = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
parents = {child: i for i, n in enumerate(nodes) for child in n.get('children', [])}
worlds = {}


def world(i):
    """返回节点相对整个场景的变换。"""
    if i not in worlds:
        worlds[i] = multiply(world(parents[i]) if i in parents else identity, transform(nodes[i]))
    return worlds[i]


def bounds(i):
    """计算节点及其后代的包围盒。"""
    result = []
    n = nodes[i]
    if 'mesh' in n:
        m = world(i)
        for p in asset['meshes'][n['mesh']]['primitives']:
            accessor = asset['accessors'][p['attributes']['POSITION']]
            lo, hi = accessor['min'], accessor['max']
            for x in (lo[0], hi[0]):
                for y in (lo[1], hi[1]):
                    for z in (lo[2], hi[2]):
                        result.append([sum(m[r][k] * [x, y, z, 1][k] for k in range(4)) for r in range(3)])
    for child in n.get('children', []):
        result += bounds(child)
    return result


triangles = sum(
    asset['accessors'][p['indices']]['count'] // 3
    for m in asset['meshes']
    for p in m['primitives']
    if 'indices' in p
)
report = {
    'glbBytes': len(raw),
    'nodes': len(nodes),
    'meshes': len(asset['meshes']),
    'triangles': triangles,
    'embeddedImages': len(asset.get('images', [])),
    'requiredNodesPresent': required,
    'replaceableFoodNodes': food_nodes,
    'anchors': {},
}
for name in required:
    i = names[name]
    m = world(i)
    vertices = bounds(i)
    report['anchors'][name] = {
        'origin': [round(m[k][3], 5) for k in range(3)],
        'boundsMin': [round(min(v[k] for v in vertices), 5) for k in range(3)],
        'boundsMax': [round(max(v[k] for v in vertices), 5) for k in range(3)],
    }
for ident, shape in COOKWARE.items():
    name = 'pot_' + ident
    assert report['anchors'][name]['origin'] == shape['origin']
    rim_y = shape['origin'][1] + shape['rim'][1]
    assert math.isclose(nodes[names[name]]['extras']['rim_y'], rim_y, abs_tol=0.00001)
    assert report['anchors'][name]['boundsMax'][1] > rim_y
assert report['anchors']['serve_plate']['origin'] == [1.24, 0.9, 0.3]
assert report['anchors']['stove_fire_wok']['origin'] == [-0.42, 0.685, 0.565]
assert report['anchors']['stove_fire_stockpot']['origin'] == [0.43, 0.685, 0.565]
assert report['anchors']['stove_fire_wok']['boundsMax'][1] < 0.86
assert report['anchors']['stove_fire_stockpot']['boundsMax'][1] < 0.86
assert (
    report['anchors']['tool_spatula']['boundsMax'][0] - report['anchors']['tool_spatula']['boundsMin'][0] > 0.14
)
assert report['anchors']['tool_ladle']['boundsMax'][0] - report['anchors']['tool_ladle']['boundsMin'][0] > 0.15
assert report['anchors']['tool_ladle']['boundsMax'][2] - report['anchors']['tool_ladle']['boundsMin'][2] > 0.55
assert all(
    not any(
        term in name
        for term in ['燃气', '旋钮', '龙头', '不锈钢', '搪瓷灶', 'stove_burner', '标签', '瓶盖', '研磨器']
    )
    for name in names
    if name
)
for group_name in [
    'scene_environment',
    'scene_worktop',
    'stove_hearth',
    'pot_wok',
    'pot_stockpot',
    'tool_spatula',
    'tool_ladle',
    'tool_tray',
]:
    assert names[group_name] not in parents
report['hideableGroups'] = [
    'scene_environment',
    'scene_worktop',
    'stove_hearth',
    'pot_wok',
    'pot_stockpot',
    'tool_spatula',
    'tool_ladle',
    'tool_tray',
]
report['modernFixturesAbsent'] = True
material_by_name = {material['name']: material for material in asset['materials']}
report['cookwareSurface'] = {}
for material_name in ['黑铁锅外壁', '养护黑铁锅内壁']:
    material = material_by_name[material_name]
    assert 'normalTexture' in material
    assert 'metallicRoughnessTexture' in material['pbrMetallicRoughness']
    report['cookwareSurface'][material_name] = {'hammerNormalTexture': True, 'roughnessTexture': True}
assert '铁锅磨亮的边缘' in material_by_name
assert '红棕旧木锅柄' in material_by_name
report['printedLabelsAbsent'] = True

report['sourceBlend'] = {
    'path': 'art/window-wok-kitchen.blend',
    'bytes': (ROOT / 'art/window-wok-kitchen.blend').stat().st_size,
    'actualOpen': '未检查',
}
if '--check-blend' in sys.argv:
    # 直接打开源场景，检查对象层级和可单独编辑的锅具。
    code = f"""import bpy,json
expected_pots={COOKWARE!r}
""" + """\
required=['scene_environment','scene_worktop','stove_hearth','pot_wok','pot_stockpot','tool_spatula','tool_ladle','tool_tray']
assert all(name in bpy.data.objects for name in required)
assert all(bpy.data.objects[name].parent is None for name in required)
assert all(not any(term in obj.name for term in ['正面标签','标签横线','瓶盖','胡椒研磨器']) for obj in bpy.data.objects)
assert all(len(bpy.data.objects[name].children)>4 for name in ['pot_wok','pot_stockpot'])
for ident, shape in expected_pots.items():
    pot = bpy.data.objects['pot_' + ident]
    x, y, z = pot.matrix_world.translation
    assert [round(value, 5) for value in (x, z, -y)] == shape['origin']
    assert len(bpy.data.objects['stove_support_' + ident].children) == 3
result={'actualOpen':'已通过','blender':bpy.app.version_string,'objects':len(bpy.context.scene.objects),'packedImages':sum(bool(image.packed_file) for image in bpy.data.images),'editablePotChildren':{name:len(bpy.data.objects[name].children) for name in ['pot_wok','pot_stockpot']},'toolCameraPresent':'厨具比例检查相机' in bpy.data.objects}
print('KITCHEN_SOURCE_CHECK '+json.dumps(result,ensure_ascii=False),flush=True)
"""
    result = subprocess.run(
        [
            os.environ.get('BLENDER') or shutil.which('blender') or '/Applications/Blender.app/Contents/MacOS/Blender',
            '--background',
            '--factory-startup',
            str(ROOT / 'art/window-wok-kitchen.blend'),
            '--python-expr',
            code,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    line = next(line for line in result.stdout.splitlines() if line.startswith('KITCHEN_SOURCE_CHECK '))
    report['sourceBlend'].update(json.loads(line.split(' ', 1)[1]))


(ROOT / 'art/kitchen-check.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({k: v for k, v in report.items() if k != 'anchors'}, ensure_ascii=False))
for n in [
    'pot_wok',
    'pot_stockpot',
    'stove_support_wok',
    'stove_support_stockpot',
    'serve_plate',
    'stove_fire_wok',
    'stove_fire_stockpot',
    'tool_spatula',
    'tool_ladle',
]:
    print(n, report['anchors'][n])
