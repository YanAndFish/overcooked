# 美术来源

定稿图用来核对灶台布局、木格窗、暖色材料和纸墨气质。运行中的墙、窗、石灶及窗外梨树各有空间位置。转头时会看到物体侧面和彼此的遮挡。[定稿图](approved-kitchen.png)

| 对象 | 来源与用法 |
| --- | --- |
| 双眼柴灶、石槽、木柜、竹蒸笼、梨树 | 每件有独立参考图。Tripo 从图片生成带 UV、基本色、法线和金属粗糙度纹理的网格。Blender 调整位置和大小。 |
| 烛托、香草、陶坛、石臼、藤篮 | 每件分别提交给 Tripo。原件与任务编号在 `art/tripo`，生成时使用的图片名和摘要记在对应 JSON。 |
| 窗台陶盆马郁兰 | 整株带垂叶单独生成参考图后交给 Tripo，模型含颜色、法线和金属粗糙度纹理。[参考图](room-sill-marjoram.png) · [生成记录](../tripo/room-sill-marjoram.json) |
| 石板、砂岩与石灰抹面 | 三种表面分别生成独立的原色纹理，供 Blender 石块与墙面取样。[地板](../textures/room-floor-flags.jpg) · [窗石](../textures/room-wall-freestone.jpg) · [灰泥](../textures/room-plaster.jpg) |
| 墙体、格窗、柜门和梁柱 | 在 Blender 建模。表面材质图保存在 `art/textures`。 |
| 炒锅铲、汤勺、番茄炒蛋、香菇豆腐汤料 | 分别生成参考图，再交给 Tripo。铲面和勺口的尺寸从成品网格测量。 |
| 菜市的六种整料与刀工 | 六个 Tripo 整料与 Blender 切片配套。十二张料碟、十四张成菜和五种调料单独从模型渲染。 |

[石灶参考](room-masonry.png) · [梨树参考](room-tree.png) · [锅铲参考](wok-spatula.png) · [独立食材与刀工](../MARKET.md) · [制图提示词](prompts.json)

## 器具实拍

从游戏发布用 GLB 导入两把器具和两件陶器后，在 Blender 中渲染此图。锅铲头宽是握柄的 4.11 倍，汤勺口宽是握柄的 3.59 倍。[尺寸记录](../tripo/hearth-check.json)

![厨房使用的锅铲、汤勺、水罐和盐罐](hearth-props-check.png)

## 界面与字体

木牌和食谱纸边使用独立 SVG。按钮铜钉、皮面缝线和按压反馈使用 CSS。文字由浏览器排版，鼠标点选和拖动使用系统指针。自托管字体采用 Noto Serif SC，子集包含游戏中文字和标点。[字体来源](https://github.com/google/fonts/tree/main/ofl/notoserifsc) · [SIL Open Font License](../../public/fonts/OFL.txt)
