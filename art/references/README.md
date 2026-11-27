# 灶台美术与模型

[玩家提供的界面定稿](approved-kitchen.png)是灶台构图、控件位置和材质的参照。游戏使用单独的控件响应操作，未将这张完整图片打入发布包。

| 资源 | 游戏中的用途 |
| --- | --- |
| [厨房环境](hearth-room.png) | ImageGen 根据定稿移除锅具、菜品和操作界面，留下格窗、石灶、炭块和案台。Three.js 将可交互物体放到炉孔与案板对应的位置。 |
| [柴火](hearth-flame.png) | 透明纹理叠在炉膛内，配合各自的火力和动态照明。 |
| [锅铲](wok-spatula.png)与[汤勺](soup-ladle.png) | 先检查宽铲面和深勺碗的形状，再把这两张图交给 Tripo 生成模型。 |
| [番茄炒蛋](tomato-eggs.png)与[香菇豆腐浮料](mushroom-tofu.png) | 两张无餐具的菜品图用来生成 Tripo 模型。食材搭配和熟度决定游戏里实际显示的菜品。 |

制图使用内置 ImageGen。[原始提示词](prompts.json)

界面优先使用设备上的宋体。缺少中文字形时，浏览器从本站加载 Noto Serif SC 的可变字体子集。子集覆盖游戏中的中文与标点，文件约 191 KiB。[字体来源](https://github.com/google/fonts/tree/main/ofl/notoserifsc) · [SIL Open Font License](../../public/fonts/OFL.txt)

## 检查器具

下图从 `public/models` 导入两把器具和两件陶器后在 Blender 中渲染。可以看到锅铲的宽头、汤勺的凹面、陶水罐的把手和盐罐的盖子。

![游戏实际使用的锅铲、汤勺、水罐和盐罐](hearth-props-check.png)

工具导出后以柄端为原点，柄底到工具头沿 glTF 的 +Y，铲面和勺口朝 +Z。锅铲头宽约等于握柄宽度的 4.11 倍，勺口宽度约为握柄的 3.59 倍。这些数值取自 Tripo 网格的横截面。[尺寸和三角面记录](../tripo/hearth-check.json)
