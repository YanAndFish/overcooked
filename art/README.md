# 编辑厨房模型

游戏从 `public/models/kitchen.glb` 和 `public/models/hearth-interior.glb` 读取同一坐标系内的两个场景。打开 `art/window-wok-kitchen.blend` 可编辑锅具、厨具、案面、空窗框和火口。打开 `art/hearth-interior.blend` 可编辑石炉、墙体、横梁、柜架、陈设及庭院。二者使用 glTF Y 轴向上，窗户在 −Z 方向。

## 重建房间

安装 Blender 5.2，在项目根目录运行以下命令。`blender` 指向本机 Blender 可执行程序。

```sh
python3 art/build_sky.py
blender --background --factory-startup --python-exit-code 1 --python art/build_kitchen.py
blender --background --factory-startup --python-exit-code 1 --python art/build_hearth_interior.py
blender --background --factory-startup --python-exit-code 1 --python art/bake_daylight.py
python3 art/check_kitchen.py --check-blend
blender --background --factory-startup --python-exit-code 1 --python art/check_interior.py
```

地板使用含浅色矿粒的暖灰石灰岩，窗间墙和墙脚使用带凿痕的砂岩，柜架背后使用浅色石灰抹面。每块石头有独立的边缘和纹理坐标，石缝中有位置稍低的灰浆。三套底色原图保存在 `art/textures`。修改后运行 `python3 art/prepare_surfaces.py` 生成颜色、法线和粗糙度图，再重建房间。制图脚本使用 NumPy 和 Pillow。[厨房转角实拍](../docs/screenshots/kitchen-corner.webp)

移动墙体、窗格或大件家具后，重新导出受影响的场景，再运行窗光烘焙。烘焙器沿网格的 UV 读取材料颜色，计算四次漫反射，也会记录炉台位置的环境反光。运行时，窗外的日光穿过窗格投影。两口炉各自照亮锅底、炉门和前方地面。[房间几何与光照检查](interior-check.json)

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
