# Formula 1 车模目录与商品监控

采集 Spark、Looksmart、Minichamps 和 Carmodel（Burago）的 Formula 1 车模信息，整理商品属性、详情和图片，生成支持本地浏览与 GitHub Pages 发布的静态目录。项目提供商品搜索、条件筛选、图片查看、手动编辑、日期标注和钉钉通知功能。

HTTP 采集与本地服务使用 Python 标准库，网页使用 HTML、CSS 和 JavaScript。Carmodel 的可见浏览器验证模式使用 Playwright 和本机 Chrome / Edge。

## 本地使用

在 `sparkmodel-monitor` 目录中操作。本地运行环境为 Python 3，GitHub Actions 使用 Python 3.12。

| 入口 | 用途 |
| --- | --- |
| `浏览目录.bat` | 启动本地服务，打开商品目录 |
| `管理商品与时间.bat` | 打开日期标注与商品管理页面 |
| `更新比美高.bat` | 采集 Carmodel（Burago）商品，生成详情、图片、目录及差异记录 |

本地服务运行依赖启动窗口。Windows 启动脚本的 Python 选择优先级为 `PYTHON_HOME`、`D:\conda\env3.10\python.exe`、系统 `py -3`。

终端入口：

```powershell
python scripts/serve_local.py --page index.html
```

| 页面 | 地址 | 用途 |
| --- | --- | --- |
| 商品目录 | <http://127.0.0.1:410/> | 搜索、筛选和查看商品 |
| 日期标注 | <http://127.0.0.1:410/annotate.html> | 进入目录编辑模式，填写 `published` 与 `shipped` 字段 |
| 商品管理 | <http://127.0.0.1:410/product-editor.html> | 商品编辑、属性填写、图片管理 |
| 差异记录 | <http://127.0.0.1:410/updates.html> | 查看商品字段与图片的比较结果 |

`python scripts/serve_local.py` 默认打开两个管理页面。`--port 8000` 指定服务端口，`--no-browser` 采用手动访问方式。

[商品目录](docs/index.html)与[差异记录](docs/updates.html)支持直接打开 HTML 文件浏览。商品管理的保存接口由本地服务提供。

浏览页面通过 `docs/toc.js` 定位商品和更新记录。页面打开时加载目录与当前内容所需的详情分片，向下滚动时继续追加正文。搜索、筛选和按商品属性排序会读取该页面的全部分片，结果覆盖全部商品或历史记录，已读取的数据由缓存复用。报告目录支持跳转到指定批次，加载失败时提供重试入口。

分片位于 `docs/data/`，按实际 UTF-8 JS 文件大小打包，默认上限为 512 KiB，由 `scripts/shards.py` 中的 `SHARD_BYTES` 配置。每个分片具有固定片号和成员。商品修改、删除作用于所属分片，新增商品写入活动尾片。更新历史按时间顺序分配稳定的批次和记录标识，新批次追加到活动尾片，历史图片清理作用于相关记录所在的分片。分片增长超过上限时进行局部拆分，单条记录超过上限时独立存放。

网页数据由 `catalog/` 商品分片、`updates/` 更新分片和 TOC 组成。TOC 保存片号、记录定位与数量、批次顺序、筛选选项和版本号，更新记录的位置用批次内的连续范围表示。浏览器通过版本查询参数管理缓存，并依据 TOC 组织商品和批次的展示顺序。生成文件按内容变化写入，生成时间记录在 TOC 中。页面每次追加的条数与分片的文件大小分别控制。

采集、差异报告生成及本地商品保存会自动维护分片与目录引用，并清理失去引用的分片文件。`data/catalog.json` 和 `data/updates.json` 保存完整采集目录与更新历史，用于本地生成脚本和 Git 基线比较。手动修改源数据后，运行 `python scripts/shards.py` 生成网页数据。站点发布内容为完整的 `docs/` 目录。】

## 目录功能

- 搜索商品名称、车型、年份、车手等商品文本。
- 按年份、车队、厂商、大奖赛、比例、Availability、样品及出货状态筛选。
- 按日期、大奖赛、车队、货号、比例、Availability 和样品排序，支持升序与降序。
- 查看商品属性、描述、来源链接、缩略图和大图。
- 商品目录与差异报告的大图均支持滚轮缩放、拖动及双击缩放；移动端支持双指缩放（1–8 倍）、放大后单指拖动、双击放大或复原，原始大小下单指左右滑动切图。
- 浏览器保存搜索、筛选和排序条件，清除按钮用于重置条件。

大奖赛筛选依赖年份选择，`OTHERS` 用于容纳其余分类。样品状态依据图片数量及来源类型判断；出货状态依据 `shipped` 字段判断。Availability 对应来源网站的商品属性。

## 商品编辑

商品管理页提供商品搜索、选择和“添加商品”入口。

| 字段 | 填写规则 |
| --- | --- |
| Year、Manufacturer、Scale、Product number、Availability | 必填；货号具有唯一性 |
| 商品名称 | 选填；默认名称由厂商、货号和年份组成 |
| 商品链接、商品描述 | 选填 |
| 其他商品详情 | 通过“＋ 添加详情项”填写；字段名具有唯一性，使用固定字段以外的名称 |

图片支持 PNG、JPEG、GIF、WebP，单张上限为 15 MB，单次添加上限为 30 张，本地服务单次请求体上限为 64 MiB。点击图片可查看大图，“保存商品”用于提交表单和图片操作，页面以“已保存”表示保存结果。

手动数据位于 `docs/manual-products.js`，上传图片位于 `docs/manual-images/`。目录合并使用手动属性、详情项及图片配置。手动图片具有展示优先级，图片去重依据 SHA-256 内容指纹，采集图片的删除配置也采用内容指纹。

## 日期字段

目录编辑模式提供 `published` 与 `shipped` 两个日期字段，填写格式为 `YYYY-MM-DD`。字段采用自动保存，空值显示为“无”。数据位于 `docs/product-times.js`，以货号为 key，由目录页面读取。

日期字段用于详情展示、卡片展示及排序。按 `shipped` 排序时，空值条目位于末尾，同组商品按相同方向的 `published` 排序。

日期保存支持两种方式：

- 本地服务：通过 `scripts/serve_local.py` 提供的接口保存。
- 浏览器文件写入：使用支持文件写入的 Chrome / Edge 打开 `docs/annotate.html`，点击“选择时间 JS，启用自动保存”，选择 `docs/product-times.js` 并授予写入权限。

## 数据采集

采集依赖来源网站与图片地址的网络访问。钉钉通知依赖机器人 Webhook。差异记录依赖 Git 仓库与有效提交。

### Carmodel（Burago）

本地入口为 `更新比美高.bat`，所需快照文件为 `data/state.json`。终端命令：

```powershell
python scripts/refresh_carmodel.py --build
```

| 参数 | 用途 |
| --- | --- |
| 默认参数 | 采集配置范围内的 Carmodel 商品，保存商品快照 |
| `--build` | 生成商品详情、图片、目录及差异记录 |
| `--browser` | 从启动起使用可见浏览器；默认在遇到 Cloudflare 验证时自动切换 |
| `--http-only` | 使用纯 HTTP 请求 |
| `--browser-channel msedge` | 使用 Edge；默认使用 Chrome |
| `--verification-timeout 120` | 等待验证或页面正常显示的最长秒数，默认 120 秒；超时停止 |

本地刷新遇到 Cloudflare 验证时会打开独立 Chrome 窗口，并等待用户完成验证。商品页面显示后，脚本继续采集；采集过程中出现验证时进入相同的等待流程。页面与图片请求共用浏览器会话，采集期间保持窗口打开。完整列表采集结束后保存快照，关闭窗口或在终端按 `Ctrl+C` 可结束任务。

浏览器模式使用本机 Chrome / Edge，Playwright 安装在运行脚本的 Python 环境中：

```powershell
python -m pip install playwright
python scripts/refresh_carmodel.py --build --browser
```

双击 `更新比美高.bat` 支持同样的浏览器验证流程。脚本启动本机 Chrome / Edge，通过本机调试端口连接浏览器。会话数据位于 `.carmodel-browser/native-chrome/` 或 `.carmodel-browser/native-msedge/`，每个专用目录供一个刷新任务使用，Git 忽略规则覆盖这些目录。页面请求按串行执行，间隔至少 3 秒。验证由用户在浏览器中完成，等待时间由 `--verification-timeout` 控制，默认 120 秒，超时结束任务。

Carmodel 使用 Encyclopedia（`enc=1`）检索，覆盖符合年份、品牌和车型条件的各类商品状态，支持分页与 Show all。商品以 Carmodel ID 去重，货号、比例和套装作为商品信息保存。`Catalogue` 对应目录收录状态，`Expected release` 保存来源提供的季度信息。

线上目录的数据来源为仓库中的 `data/state.json` 和 `docs/`。

### 监控、目录与差异记录

钉钉机器人配置使用环境变量：

```powershell
$env:DINGTALK_WEBHOOK = '钉钉机器人的完整 HTTPS Webhook 地址'
$env:DINGTALK_KEYWORD = '成绩'
python scripts/run_monitor.py
```

GitHub Actions 和上述入口依次执行检索、通知、目录更新与差异发布。快照无变化时跳过构建。通知与目录共用本轮已获取的商品详情，最后统一发布一次分片。下列脚本也可单独执行。

BBR 每轮检索列表并保留未出现在本轮列表中的历史商品。仅新增商品或封面链接、销售状态、名称、商品链接、货号、比例、年份、车型变化时抓取相应商品的详情和全部图片。列表字段不变时不检查图库，原链接换图或仅增加副图不会触发更新。

本地图片校验缓存保存在 `tmp/image-hashes.json`，首次运行会建立缓存。手动保存时仅校验相关图片。如需强制重算全部哈希，用 `python scripts/serve_local.py --rehash` 启动服务。

| 脚本 | 职责 | 输出 |
| --- | --- | --- |
| `scripts/monitor.py` | 检索来源商品，比较封面链接、Availability 及 BBR 的其他列表字段，发送钉钉通知 | `data/state.json` |
| `scripts/catalog.py` | 读取快照，采集详情与图片，生成商品目录并整理图片引用 | `data/catalog.json`、`docs/data/`、`docs/images/` |
| `scripts/updates.py` | 比较目录与 Git 基线，生成商品字段及图片的差异记录 | `data/updates.json`、`docs/data/`、`docs/toc.js` |

钉钉通知覆盖初始化及商品差异，每类最多展开 20 件商品。通知成功是对应快照写入的条件。检索失败、详情抓取失败及空图库使用快照或目录中的对应数据，运行输出提供失败信息。

Carmodel 对 HTTP 401、403、429 默认采用来源级终止策略；本地 `refresh_carmodel.py` 检测到 Cloudflare 验证时会切换到上述可见浏览器模式。网络错误与部分服务端错误的尝试上限为 3 次；纯 HTTP 请求超时为 20 秒，重试间隔为 2、4 秒。

差异记录的默认比较基线为 `HEAD`。指定提交或分支的命令：

```powershell
python scripts/updates.py --base <提交或分支>
```

### 环境变量

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `DINGTALK_WEBHOOK` | 空 | 钉钉机器人 HTTPS Webhook，通知所需凭据，通过环境变量或 GitHub Secret 配置 |
| `DINGTALK_KEYWORD` | `成绩` | 与机器人配置一致的通知关键词 |
| `MINICHAMPS_ENABLED` | `true` | Minichamps 检索开关；`false` 使用快照中的对应数据 |
| `CARMODEL_ENABLED` | 脚本：`true`；Actions：`false` | Carmodel 采集开关；本地比美高入口使用 `true`，Actions 使用 `false`，读取仓库中的比美高数据 |
| `CATALOG_WORKERS` | `6` | 详情采集并发数，取正整数 |
| `PYTHON_HOME` | 空 | Windows 启动脚本使用的 Python 目录 |

## 商品来源与范围

检索范围由 `scripts/monitor.py` 和 `scripts/carmodel.py` 中的配置定义。

| 来源 | 2025 赛季车型 | 2026 赛季车型 |
| --- | --- | --- |
| Spark | C45、A525、FW47、MCL39、W16、RB21、VF-25、VCARB 02、AMR25 | VF26、MAC26、FW48、AMR26、A526、W17、R26、MCL40、VCARB03、RB22 |
| Sparkmodelshop | VCARB 02、RB21、SF-25（Looksmart 商品） | SF-26（Looksmart 商品） |
| Looksmart | SF-25 | SF-26 |
| Minichamps | 2025 Formula 1 分类 | W17、VF-26、AMR26、VCARB 03、MAC-26、A526、Audi R26、RB22、FW48、MCL40、SF-26 |
| Carmodel（Burago） | AMR25、A525、RB21、SF-25、MCL39、W16 | AMR26、A526、SF-26、RB22、MCL40、W17、VCARB-03、VF-26、FW48、MAC-26、R26 |

Spark 与 Sparkmodelshop 按货号去重，Spark 官网条目具有优先级。Shop 补充范围为符合配置条件的 2025 Spark 商品。Spark 的 2026 商品按标题年份与比例规则筛选。

SF-25 和 SF-26 的 Looksmart 商品按货号合并，沿用已有商品 ID。两站都有时，商品信息和首图以 Sparkmodelshop 为准。首次匹配或 Looksmart 封面、商品链接变化时，检查 Looksmart 详情图库。仅有一张图时跳过，多张时按原顺序追加到 Sparkmodelshop 图片之后，跳过内容相同的图片。只有一家收录时，保留该站的图片，包括单张占位图。

## GitHub Actions 与 Pages

### 工作流配置

项目内容作为 GitHub 仓库根目录，工作流配置位于 `.github/workflows/monitor.yml`。

在仓库 **Settings → Secrets and variables → Actions** 中配置：

| 名称 | 类型 | 用途 |
| --- | --- | --- |
| `DINGTALK_WEBHOOK` | Secret | 机器人完整 Webhook 地址 |
| `DINGTALK_KEYWORD` | Variable，选填 | 通知关键词，默认值为 `成绩` |

`Monitor Spark Models` 工作流支持定时触发与手动 **Run workflow**，调度间隔为 10 分钟，单次任务上限为 30 分钟，同组任务采用排队方式。

云端采集来源为 Spark、Sparkmodelshop、Looksmart、Minichamps 和 BBR，Carmodel 数据取自仓库。`data/state.json` 出现差异时，工作流生成商品目录与差异记录，并使用 `contents: write` 权限提交、推送 `data/` 和 `docs/` 中的变动。

### 静态站点配置

GitHub Pages 的发布内容为仓库中的完整 `docs/` 目录。在 **Settings → Pages** 选择 **Deploy from a branch**，指定项目分支和 `/docs` 目录，页面提供站点地址。

手动维护数据的发布文件包括 `docs/manual-products.js`、`docs/manual-images/` 和 `docs/product-times.js`。GitHub Pages 提供目录浏览，商品写入通过本地服务完成。

## 文件说明

| 路径 | 用途 |
| --- | --- |
| `scripts/monitor.py` / `data/state.json` | 商品检索、通知与快照 |
| `scripts/paths.py` | 项目路径配置 |
| `scripts/catalog.py` | 详情采集、图片下载与目录生成 |
| `scripts/carmodel.py` / `scripts/refresh_carmodel.py` | Carmodel 解析与 Burago 本地采集 |
| `scripts/updates.py` | Git 基线比较与差异记录生成 |
| `scripts/shards.py` / `docs/toc.js` | 统一数据目录、稳定增量分片与版本管理 |
| `docs/data-loader.js` / `docs/data/` | 按需加载、缓存与静态分片 |
| `浏览目录.bat` / `管理商品与时间.bat` / `更新比美高.bat` | Windows 操作入口 |
| `scripts/serve_local.py` / `scripts/run_local.bat` | 本地服务与共享启动逻辑 |
| `scripts/manual_products.py` | 手动商品合并、校验与图片指纹管理 |
| `docs/index.html` / `docs/updates.html` | 商品目录与差异记录页面 |
| `docs/annotate.html` / `docs/product-editor.html` | 日期标注入口与商品管理页面 |
| `data/catalog.json` / `data/updates.json` | 完整采集目录与更新历史，供生成脚本和 Git 基线比较使用 |
| `docs/images/` | 采集图片 |
| `docs/manual-products.js` / `docs/manual-images/` | 手动商品数据与上传图片 |
| `docs/product-times.js` | 以货号索引的日期字段 |
| `.github/workflows/monitor.yml` | 自动采集与提交配置 |
| `tests/` | 本地测试，Git 忽略规则覆盖此目录 |
