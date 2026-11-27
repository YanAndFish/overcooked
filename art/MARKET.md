# 菜市食材和食物图

`market_food.py` 使用 Blender 读取 `art/tripo/market-*.glb`，建立程序切料，压缩模型，并渲染食材与成菜。所有公开食物图来自真实 Blender 或 Tripo 模型。

## 一次重建

```sh
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/market_food.py -- --phase all --samples 40
python3 art/check_market_food.py
```

原始整料必须包含 potato、carrot、bell-pepper、eggplant、lotus-root、corn 六个文件。`--phase cuts` 可以先做切料和八道新菜。只更新模型可用 `--phase models --ids potato carrot`。`--phase legacy` 重绘旧六个食材及旧六道菜。

## 模型

`public/models/market-<食材ID>.glb` 的根节点为 `whole` 和 `cut`，土豆另有 `chunk`。`whole` 是对应 Tripo 完整食材。`cut` 是程序切料，`chunk` 是土豆滚刀块。两种状态可分别克隆。

每组最长边归一为一米，父对象位于原点。整料底面为零，切料以自身包围盒中心为零。glTF 使用 Y 轴向上，长食材横放。实际台面和锅内尺寸由运行时设置。

纹理最长边为512像素，体积超限时会缩到384像素并减少整料面数。每个 GLB 控制在450 KiB以内。切料按材质合并，保留皮、瓤、浅色芯和玉米粒的区别。

莲藕有七个周边孔和一个中心孔，都是有内壁的贯穿孔。构建时检查孔洞，`check_market_food.py` 还会直接读取最终 GLB 的三角形并再次投射射线。

## 食物图

食材图为 `public/ui/plated-<食材ID>.webp`，包含菜市六种与旧六种，共十二张。成菜图为 `public/ui/dish-<食谱ID>.webp`，包含全部十四道菜。

图片使用768×512原生渲染、透明背景、暖色浅陶皿与统一照明。镜头按真实网格轮廓取景，食物和陶皿可视宽度至少512像素。番茄炒蛋直接读取游戏使用的 `public/models/tomato-eggs.glb` 配盘。旧五道菜复用 `hud_dishes.py` 的 Blender 模型构造函数。

构建记录为 `market-food-check.json`。最终独立检查结果为 `market-food-validation.json`，记录每个模型的节点、尺寸、三角形、图片分辨率，以及每张食物图的透明边界和可视像素宽度。

## 调味容器

五种调味图使用 HUD 读取的 `public/pantry/{oil,salt,soy,pepper,water}.webp`。可运行 `--phase seasonings` 单独重绘。水壶与盐罐读取各自游戏精模，油、生抽和胡椒读取 `kitchen.glb` 的 `food_*`。图片按实际长宽使用768像素宽的透明画布，可视宽度约640像素，长瓶使用较高画布以保留完整轮廓。
