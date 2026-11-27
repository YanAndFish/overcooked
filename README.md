# 窗边小灶

站在中世纪厨房的石砌柴火灶前，亲手炒一盘菜，或煮一碗汤。游戏支持桌面鼠标和手机横屏触控。

[打开游戏](https://cook.yafh.dev)

## 在灶前做菜

- 开场的炒锅里是番茄炒蛋，汤锅里是香菇豆腐汤，两道菜都用小火保温。可以直接翻炒、舀汤或盛出，也可以清空其中一口锅，从头做自己的菜。
- 点击台面上的食材或下方食材篮，拿起一份。点击炒锅、汤锅或「放入」按钮下锅。再次点选手中的食材可以放回。
- 两口锅分别调火。看炉膛里的火和锅内食材的变化，听木柴声与油声，用「翻炒」或「搅汤」掌握火候。
- 点「盛出」查看菜品和点评。食谱会记住在当前浏览器中做成功的菜。
- 食谱可以钉在灶边。打开食谱、暂停游戏或切到后台时，两口锅都会暂停加热。

## 在本机运行

使用 Node.js 26 和 pnpm 12。首次运行时安装依赖。

```sh
pnpm install --frozen-lockfile
pnpm dev
```

在本机预览生产构建时，运行以下命令。

```sh
pnpm build
pnpm preview
```

## 测试与发布

```sh
pnpm lint
pnpm typecheck
pnpm test
```

上线时的实玩结果和截图见[测试记录](测试记录.md)。

游戏在浏览器中运行。发布前在本机 Cloudflare CLI 中登录有权管理目标域名和 Worker 的账号，运行 `pnpm deploy` 构建并上传静态目录。Worker 名为 `window-wok`，自定义域名配置在 `cloudflare.config.ts`。

## 维护厨房

- `src/game` 管理锅的温度、水量、食材熟度和食谱。Vitest 用实际操作顺序验证成菜和失败原因。
- `src/scene` 绘制厨房和锅中食物，处理台面拾取、投料、翻炒和盛盘。
- `art/window-wok-kitchen.blend` 可直接在 Blender 中编辑。窗景和石炉使用定稿衍生的环境图，锅具、菜肴、料碟和工具在 Three.js 中独立绘制。
- `art/tripo` 保存原始模型及生成任务编号，`public/models` 存放游戏加载的 GLB。锅铲、汤勺和两份成菜的建模参考图保存在 `art/references`。

在项目根目录运行以下命令，可重新导出精细食材和柴火灶道具。最后一条用游戏实际加载的器具模型生成检查图。

```sh
blender --background --factory-startup --python-exit-code 1 --python art/prepare_ingredients.py -- mushroom tomato greens
blender --background --factory-startup --python-exit-code 1 --python art/prepare_hearth_props.py
blender --background --factory-startup --python-exit-code 1 --python art/check_hearth_props.py
```

[厨房建模说明](art/README.md) · [美术来源与工具检查图](art/references/README.md)
