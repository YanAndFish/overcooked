# 灶前画面与操作

游戏中左右转头能看到案台侧面、石槽、备料柜与墙架。窗、木梁、两座炉膛和梨树都是可从侧面观察的模型。[桌面开场](docs/screenshots/desktop-hearth.png) · [向左环顾](docs/screenshots/kitchen-left.png) · [向右环顾](docs/screenshots/kitchen-right.png)

## 手机

817×298 横屏使用收起的食材抽屉。底部两锅、四档火候、搅拌、盛出与选料占 64 CSS 像素。选料抽屉打开后可浏览全部食材，点好一份会回到灶前。竖屏使用上下两行操作按钮。菜品结果单独弹出，点「回到灶前」恢复操作。[横屏开场](docs/screenshots/touch-hearth.png) · [选料抽屉](docs/screenshots/touch-drawer.png) · [竖屏开场](docs/screenshots/portrait-hearth.png)

## 指针与食物图

鼠标点按钮、环顾、按住拖动、拈取食材和往锅里投料时，有各自的 32×32 SVG 指针。普通箭头、铜色轮廓和浅色手势能在深浅两种底色上辨认。触屏直接跟随手指。[六种指针](docs/screenshots/cursors.png)

厨具可以在操作时检查形状。锅铲有宽铲面，汤勺有圆形深勺碗。料碟、成菜与调味容器从游戏模型分别渲染。[翻炒](docs/screenshots/wok-spatula.png) · [搅汤](docs/screenshots/soup-ladle.png) · [食物图尺寸和透明边界](art/market-food-validation.json)
