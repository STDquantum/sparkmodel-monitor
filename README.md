# Formula 1 车模目录与商品监控

汇总 2025、2026 赛季的 F1 车模，追踪商品上架、属性变化和图片替换。按批次查变化用[差异记录](docs/updates.html)，按货号追溯历次版本用[商品历史浏览器](history/README.md)。

## 本地使用

直接打开 [docs/index.html](docs/index.html) 即可浏览目录。编辑商品和日期时启动本地服务。以下命令都在仓库根目录执行，推荐使用与 GitHub Actions 一致的 Python 3.12。商品历史和差异报告需要 Git 及仓库提交记录。

| 任务 | Windows 双击运行 | 终端命令 |
| --- | --- | --- |
| 浏览目录 | `浏览目录.bat` | `python scripts/serve_local.py --page index.html` |
| 同时打开日期标注和商品管理 | `管理商品与时间.bat` | `python scripts/serve_local.py` |
| 查看商品历史 | `浏览商品历史.bat` | `python history/server.py` |
| 更新比美高 | `更新比美高.bat` | `python scripts/refresh_carmodel.py --build` |

Windows 脚本依次查找 `PYTHON_HOME` 目录中的 `python.exe`、`D:\conda\env3.10\python.exe` 和 `py -3`。

目录和管理页面共用一个服务。启动一次即可访问[商品目录](http://127.0.0.1:410/)、[日期标注](http://127.0.0.1:410/annotate.html)、[商品管理](http://127.0.0.1:410/product-editor.html)和[差异记录](http://127.0.0.1:410/updates.html)。给 `serve_local.py` 加 `--port 8000` 可更换端口，`--no-browser` 可关闭自动打开页面的功能。使用期间保持终端开启，按 `Ctrl+C` 停止服务。

## 浏览目录

- 输入商品名、车型、年份或车手搜索。先选年份，再选大奖赛。还可按车队、厂商、比例、样品和出货状态筛选。
- `Availability` 取自商品来源，出货状态取自手动标注的 `shipped`。页面根据图片数量和来源类型判断有无样品。
- 默认按更新时间降序排列。选择“同款车型排序”可集中查看相近商品。浏览器会记住查询条件，点击“×”重置。
- 目录和差异记录按需加载，搜索和筛选覆盖全部记录。差异记录可从批次目录跳到指定日期。
- 点击缩略图查看大图。用滚轮或双指缩放，放大后拖动，双击放大或复原。手机上可在原始大小左右滑动切图。

## 编辑商品与日期

### 商品资料

在商品管理页搜索并选中商品，或点击“添加商品”。填写以下必填项，点击“保存商品”，看到“已保存”后刷新目录。

| 字段 | 填写规则 |
| --- | --- |
| Manufacturer | 厂商名称 |
| Product number | 唯一货号，已有货号可直接搜索编辑 |
| Year | 1900 至 2100 的四位年份 |
| Scale | `1/` 后接 1 至 4 位数字，例如 `1/43` |
| Availability | `Available`、`Pre-order` 或 `Catalogue` |

商品名称留空时，系统按厂商、货号和年份生成名称。可另填 HTTP 或 HTTPS 链接、描述，并通过“添加详情项”补充车手等信息。每个详情项使用唯一的字段名。

图片支持 PNG、JPEG、GIF 和 WebP，每次最多添加 30 张，单张上限 15 MiB，整次请求上限 64 MiB。上传图片优先展示，系统在同一商品内按 SHA-256 指纹去重，并用指纹记录隐藏的采集图片。手动修改保存在 `docs/manual-products.js`，上传图片保存在 `docs/manual-images/`。图片按“品牌或来源-货号-序号”命名，例如 `burago-18-38292L-1.jpg`。不同商品各自保存独立文件。修改货号会同步重命名手动图，删除手动图并保存后会删除对应文件。删除采集图片只会在当前商品中隐藏它，保留原文件。

### 发布与出货日期

在日期标注页按 `YYYY-MM-DD` 填写发布日期 `published` 和出货日期 `shipped`。本地服务按货号自动保存到 `docs/product-times.js`。按出货日期排序时，空值排在末尾，同组按发布日期同向排序。

也可用 Chrome 或 Edge 直接打开 [docs/annotate.html](docs/annotate.html)，点击“选择时间 JS，启用自动保存”，选择 `docs/product-times.js` 并授权写入。

## 运行一次监控

在 PowerShell 中将示例地址换成钉钉机器人的完整 Webhook，关键词填机器人配置的值。HTTP 采集和本地服务使用 Python 标准库。

```powershell
$env:DINGTALK_WEBHOOK = 'https://oapi.dingtalk.com/robot/send?access_token=替换为实际令牌'
$env:DINGTALK_KEYWORD = '成绩'
python scripts/run_monitor.py
```

1. [monitor.py](scripts/monitor.py) 检索商品并比较快照。首次运行或发现新增、更新、下架时，先发送钉钉通知，再写入 `data/state.json`。每类最多列出 20 件商品。
2. 快照更新后，[catalog.py](scripts/catalog.py) 复用本轮已获取的详情，更新 `data/catalog.json` 和 `docs/images/`。来源配置变化或有待补充的法拉利图库时也会触发构建。
3. [updates.py](scripts/updates.py) 默认与 Git 的 `HEAD` 比较，把差异按批次写入 `data/updates.json`，按货号更新 `docs/product-updated.js`，再生成网页数据。

| 环境变量 | 默认值 | 用途 |
| --- | --- | --- |
| `DINGTALK_WEBHOOK` | 空 | 钉钉通知地址 |
| `DINGTALK_KEYWORD` | `成绩` | 通知关键词 |
| `MINICHAMPS_ENABLED` | `true` | 设为 `false` 时沿用 Minichamps 快照 |
| `CARMODEL_ENABLED` | 本地 `true`，Actions `false` | 设为 `false` 时沿用仓库中的比美高数据 |
| `CATALOG_WORKERS` | `6` | 详情采集并发数，取正整数 |

### 单独更新比美高

`更新比美高.bat` 基于已有的 `data/state.json` 刷新 Carmodel 商品，保留其他来源的数据，跳过钉钉通知。使用浏览器验证时，在运行脚本的 Python 环境中安装 Playwright，并使用本机 Chrome 或 Edge。

```powershell
python -m pip install playwright
python scripts/refresh_carmodel.py --build
```

脚本默认用 HTTP 采集。遇到 Cloudflare 验证时会打开独立的 Chrome 窗口，在窗口中完成验证后保持窗口开启，脚本会继续采集。浏览器会话保存在 `.carmodel-browser/`。

| 参数 | 作用 |
| --- | --- |
| `--build` | 在更新快照后按需生成详情、图片、目录和差异记录。省略时只更新快照 |
| `--browser` | 从第一条请求开始使用可见浏览器 |
| `--http-only` | 全程使用 HTTP，与 `--browser` 二选一 |
| `--browser-channel msedge` | 使用 Edge |
| `--verification-timeout 120` | 设置每次等待验证的秒数，默认 120 秒 |

## 采集范围

检索条件见 [monitor.py](scripts/monitor.py) 和 [carmodel.py](scripts/carmodel.py)。

| 来源 | 2025 赛季 | 2026 赛季 |
| --- | --- | --- |
| Spark | C45、A525、FW47、MCL39、W16、RB21、VF-25、VCARB 02、AMR25 | VF26、MAC26、FW48、AMR26、A526、W17、R26、MCL40、VCARB03、RB22 |
| Sparkmodelshop | VCARB 02、RB21、Looksmart SF-25 | Looksmart SF-26 |
| Looksmart | SF-25 | SF-26 |
| Minichamps | Formula 1 年度分类 | W17、VF-26、AMR26、VCARB 03、MAC-26、A526、Audi R26、RB22、FW48、MCL40、SF-26 |
| BBR | — | SF-26、标题含 Mercedes 和 2026 的商品 |
| Carmodel（Burago） | AMR25、A525、RB21、SF-25、MCL39、W16 | AMR26、A526、SF-26、RB22、MCL40、W17、VCARB-03、VF-26、FW48、MAC-26、R26 |

- **Spark** 按货号合并两站商品，官网优先，Sparkmodelshop 补充 2025 赛季商品。
- **Looksmart** 的 SF-25 和 SF-26 按货号合并并沿用原商品 ID。两站均收录时采用 Sparkmodelshop 的资料和首图，Looksmart 图库有多张图片时按原顺序追加并去重。单站收录时保留该站图库。
- **BBR** 保留本轮列表中缺席的历史商品。仅在新增商品或列表字段变化时刷新详情和整套图片。
- **Carmodel** 通过 Encyclopedia 检索，按 Carmodel ID 去重。`Catalogue` 表示目录收录状态，`Expected release` 记录预计发布季度。

## 维护网页数据

| 任务 | 在仓库根目录运行 |
| --- | --- |
| 根据现有快照更新目录和图片 | `python scripts/catalog.py` |
| 与指定提交或分支比较并写入差异报告 | `python scripts/updates.py --base HEAD` |
| 手改目录、手动商品或更新记录后重新生成网页数据 | `python scripts/shards.py` |
| 重算 `tmp/image-hashes.json` 中的图片指纹并启动服务 | `python scripts/serve_local.py --rehash` |
| 运行 SF-25 和 SF-26 合并规则的回归测试 | `python scripts/test_ferrari.py` |

采集构建和商品管理页保存时会自动生成网页数据。[shards.py](scripts/shards.py) 合并采集目录与手动资料，将商品和差异记录分别写入 `docs/data/catalog/` 和 `docs/data/updates/`。`docs/toc.js` 保存分片位置、顺序、筛选项和版本号。每片默认上限为 512 KiB，由 `SHARD_BYTES` 控制。

## GitHub Actions 与 Pages

1. 在 **Settings → Secrets and variables → Actions** 添加 Secret `DINGTALK_WEBHOOK`。使用自定义关键词时，添加 Variable `DINGTALK_KEYWORD`。
2. 在 **Actions → Monitor Spark Models** 点击 **Run workflow** 手动运行。[工作流](.github/workflows/monitor.yml) 每 10 分钟调度一次，单次任务上限 30 分钟，使用 `contents: write` 权限提交并推送 `data/` 和 `docs/` 的变动。
3. 在 **Settings → Pages** 选择 **Deploy from a branch**，指定发布分支和 `/docs`。本地更新比美高后提交并推送 `data/` 和 `docs/` 的变化。手动编辑商品或日期后，提交并推送 `docs/` 中的变化。
