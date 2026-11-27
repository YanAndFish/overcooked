# 灶前画面与操作

游戏中左右转头能看到案台侧面、石槽、备料柜与墙架。窗、木梁、两座炉膛和梨树都是可从侧面观察的模型。[桌面开场](docs/screenshots/desktop-hearth.png) · [向左环顾](docs/screenshots/kitchen-left.png) · [向右环顾](docs/screenshots/kitchen-right.png)

关火时能看到开裂的炭块和劈柴。调高火力，锅底、炉口石槛和前方地砖会映出火光。只开一侧，能看见对应炉门前的光斑。[四档柴火](docs/screenshots/fire-levels.webp) · [同机位地板对照](docs/screenshots/hearth-floor.webp)

靠窗的砂岩能看到凿痕，侧墙灰泥保留了抹刀纹。晴天下午的硬光穿过木格窗落在木案、柜门和地板上。向右转可以同时看到窗光、烛光和炉火。[厨房转角](docs/screenshots/kitchen-corner.webp)

向左看可以检查地篮与柜门之间的空隙。抬头可以看见屋顶和横梁交接处的阴影。[篮子与布巾](docs/screenshots/basket-and-linen.webp) · [屋顶与窗光](docs/screenshots/roof.webp)

## 手机

817×298 横屏使用收起的食材抽屉。底部两锅、四档火候、搅拌、盛出与选料占 56 CSS 像素。选料抽屉打开后可浏览全部食材，点好一份会回到灶前。竖屏使用上下两行操作按钮。菜品结果单独弹出，点「回到灶前」恢复操作。[横屏开场](docs/screenshots/touch-hearth.png) · [选料抽屉](docs/screenshots/touch-drawer.png) · [竖屏开场](docs/screenshots/portrait-hearth.png)

## 大屏

桌面底部操作区最大宽度为 1340 CSS 像素。3840×2160 原生视口下高约 209 像素，1920×1080 的双倍像素视口使用同样大小的控件。[4K 开场实拍](docs/screenshots/desktop-4k.webp)

## 指针与食物图

鼠标指向食材和按钮时显示系统点击手，拖动画面时显示抓手。拿起食材后，指向锅会显示「放入炒锅」或「放入汤锅」。手机在拿料栏显示下锅提示。[指向炒锅](docs/screenshots/pour-hint.webp)

厨具可以在操作时检查形状。锅铲有宽铲面，汤勺有圆形深勺碗。料碟、成菜与调味容器从游戏模型分别渲染。[翻炒](docs/screenshots/wok-spatula.png) · [搅汤](docs/screenshots/soup-ladle.png) · [食物图尺寸和透明边界](art/market-food-validation.json)
