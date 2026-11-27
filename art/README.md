# 编辑厨房模型

游戏从 `public/models/kitchen.glb` 和 `public/models/hearth-interior.glb` 读取同一坐标系内的两个场景。打开 `art/window-wok-kitchen.blend` 可编辑锅具、厨具、案面、空窗框和火口。打开 `art/hearth-interior.blend` 可编辑石炉、墙体、横梁、柜架、陈设及庭院。二者使用 glTF Y 轴向上，窗户在 −Z 方向。

## 重建房间

安装 Blender 5.2，在项目根目录运行以下命令。`blender` 指向本机 Blender 可执行程序。

```sh
blender --background --factory-startup --python-exit-code 1 --python art/build_kitchen.py
blender --background --factory-startup --python-exit-code 1 --python art/build_hearth_interior.py
blender --background --factory-startup --python-exit-code 1 --python art/bake_daylight.py
python3 art/check_kitchen.py --check-blend
blender --background --factory-startup --python-exit-code 1 --python art/check_interior.py
```

木梁、地砖和灰泥的颜色、法线、粗糙度沿模型 UV 铺设。修改这些材质时，可用装有 NumPy 和 Pillow 的 Python 运行 `python3 art/prepare_surfaces.py`。柳条篮、炉身、山茱萸、雏菊等精细部件的原件保存在 `art/tripo`。

移动墙体、窗格或大件家具后，重新导出两个场景，再运行窗光烘焙。烘焙器根据实际网格计算室内外的漫反射，并记录炉台位置的环境反光。实时阴影由格窗外的太阳投射。[房间几何检查](interior-check.json)

## 放置锅具与食材

- 炒锅中心为 `(-0.462, 0.890, 0.031)`，锅沿高 1.112 米。汤锅中心为 `(0.461, 0.890, 0.031)`，锅沿高 1.153 米。锅具建模、投料位置和翻炒动作共用同一份尺寸。[锅具尺寸](../src/scene/cookware-layout.json)
- `stove_fire_wok` 与 `stove_fire_stockpot` 包含各自的柴木。运行时按各口锅的火力绘制火苗、火星和暖光。
- `tool_spatula` 的铲面宽约 0.144 米，`tool_ladle` 的勺口直径约 0.154 米。精细版两把工具均来自 Tripo，原点在握柄末端。
- 整料在料碟上呈现。下锅后会换成相应的刀工，例如土豆丝、滚刀块、藕片和玉米段。中心放在案面的食材、工具与锅口坐标可查阅布局文件。[布局](asset-layout.json) · [料碟与菜图](MARKET.md)

## 更新厨具和精细食材

```sh
blender --background --factory-startup --python-exit-code 1 --python art/prepare_ingredients.py -- mushroom tomato greens
blender --background --factory-startup --python-exit-code 1 --python art/prepare_hearth_props.py
blender --background --factory-startup --python-exit-code 1 --python art/check_hearth_props.py
```

[独立参考图与工具实拍](references/README.md) · [厨具形状测量](tripo/hearth-check.json) · [主厨房节点检查](kitchen-check.json)
