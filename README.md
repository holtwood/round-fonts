# 墨圆体与清圆体 · Ink Round & Clear Round

两套为中英混排、阅读与写作设计的圆体字体，支持桌面、Web 和 Nerd Fonts。可以同时安装，在同一篇文档里切换。英文均采用 Code New Roman，汉字风格各有侧重。

| 中文名称 | 英文名称 | 汉字底库 | 视觉特点 | 覆盖码位 |
| --- | --- | --- | --- | ---: |
| 墨圆体 | Ink Round | 资源圆体 | 加粗对比鲜明，适合强调标题和重点 | 32,495 |
| 清圆体 | Clear Round | 文渊圆体 | 加粗较轻，样文中与英文的加粗幅度接近 | 35,391 |

**[下载 v0.6.0](https://github.com/holtwood/round-fonts/releases/tag/v0.6.0)** · [安装与使用](docs/usage.md) · [开发笔记与验证记录](docs/v0.6.0.md)

日常阅读和笔记优先下载普通版的 `desktop-ttc.zip`。需要文件、开发工具或 Git 图标时，选择名称带 NF 的桌面版。四个字体族可以同时安装。

![墨圆体与清圆体的中英混排及加粗对照](preview/holtwood-rounded-notes-preview.png)

[查看 12–24px 小字号对照](preview/holtwood-rounded-notes-small-sizes.png) · [v0.5.0 与 v0.6.0 对比](preview/v0.6.0-before-after.png) · [阅读样张](preview/reading.png) · [线框与进度条样张](preview/grid.png) · [本地交互预览](preview/index.html)（构建后用浏览器打开，可输入自己的笔记并调整字号）

## NF 桌面版

| 中文名称 | 英文名称 | 汉字底库 | 覆盖码位 |
| --- | --- | --- | ---: |
| 墨圆体 NF | Ink Round NF | 资源圆体 | 42,548 |
| 清圆体 NF | Clear Round NF | 文渊圆体 | 45,444 |

两套 NF 版分别增加 10,053 个私用区图标，选自 Nerd Fonts 3.5.1 的 9 组图标。原有字符的字形和字宽保持不变。图标在四个字型中保持直立，普通图标宽 1000，Powerline 分隔符宽 594。中英文宽度比仍为 1000∶594，依赖严格两格中文的终端可能出现错位。分享含私用区图标的笔记时，接收方需要兼容字体。

![桌面图标、状态栏分隔符和紧凑数学符号对照](preview/desktop.png)

## 字形选项与笔记符号

两套字体都保留默认斜线零、英文字宽和原有混排规则。打开[本地预览](preview/index.html)，用同一段文字切换字母、数字和连字选项。安装到系统后，具体可用的选项取决于应用是否提供 OpenType 设置。

![数字零、英文字母、笔记连字和符号对照](preview/features.png)

| 功能 | OpenType 标签 | 用法 |
| --- | --- | --- |
| 数字零 | `ss07`、`ss08` | 分别显示空心零、带点零，选其中一种 |
| 字母变体 | `ss04`、`ss05`、`ss06` | 使用 Code New Roman 的三组替代字形，可对照 `file join fr &`，不同字型的覆盖略有区别 |
| 紧凑数学符号 | `ss09` | 将 ×、÷、± 从中文全角换为与数字等宽的西文字形，可用于 1920×1080 和 30±5℃ |
| 西文撇号 | `ss10` | 默认关闭。将独立年代缩写 `’90s` 和四位年份所有格 `2026’s plan` 中的撇号换为窄字形 |
| 旧式数字 | `onum` | 让部分数字有升部或降部，可与零的样式组合 |
| 上标与下标 | `sups`、`subs` | 只应用于要升降的数字或受支持的字母，例如 x² 和 H₂O |
| 笔记连字 | `dlig` | 默认关闭。启用后保持原字符串及其总字宽 |

`dlig` 支持 `->`、`<-`、`=>`、`<=>`、`!=`、`>=`、`<=`、`[ ]`、`[x]`、`[X]`。排版引擎需要把整个组合交给同一字体连续处理。在部分中英混排场景中，例如 `- [x] 事项`，方括号和英文字母可能分段，仍显示原字符。需要稳定显示任务框时可直接输入 `☐`、`☑`、`☒`。

项目补充的 27 个 Unicode 字符不需要打开任何选项。

- 任务与标记　☐ ☑ ☒ ✔ ✗ ✘ ⚙ ✎ ✉ ✦ ✧
- 层级与键盘　↳ ↪ ↩ ➜ ⌥ ⌃ ⌫ ⌦ ⇥ ↵ ⎋ ⇤ ⇪ ↲ ‣
- 数学下标　ₙ

原有的细勾 `✓`（U+2713）已按 1000 单位居中，`☐☑☒✓✔✗✘` 加空格后的前缀宽度一致。160 个线框与方块字符统一为 594 单位宽，并贴合字体行框。

网页中可将选项限制在需要的区域，避免连字干扰编辑。以下示例保留中文标点压缩。

```css
.notes { font-family: "Ink Round", sans-serif; font-feature-settings: "chws", "ss08", "ss05"; }
.notes .shortcuts { font-feature-settings: "chws", "ss08", "ss05", "dlig"; }
.notes .exponent { font-feature-settings: "sups"; }
.notes .index { font-feature-settings: "subs"; }
```

将字体族改为 `"Clear Round"` 即可在清圆体中使用相同选项。

## 选择与安装

先按用途选字体族，再按运行环境选压缩包。四个字体族可以同时安装。

| 选择 | 含义与适用场景 |
| --- | --- |
| 墨圆体 / Ink Round | 资源圆体底库，加粗对比鲜明；适合标题、重点标记和需要明显粗细层次的笔记 |
| 清圆体 / Clear Round | 文渊圆体底库，加粗较轻；适合长文阅读和希望中文加粗幅度接近英文的正文 |
| 普通版 | 不占用 Unicode 私用区；适合日常阅读、写作、网页和跨设备分享 |
| NF 版 | 增加 10,053 个 Nerd Fonts 图标；适合本地终端、状态栏、文件和开发工具图标。接收方也需要兼容 NF 的字体 |

文件名依次由字体族、可选的 NF、版本号和格式组成，例如 `InkRound-v0.6.0-desktop-ttc.zip`、`ClearRoundNF-v0.6.0-ttf.zip`。

| 压缩包后缀 | 内容 | 适用场景 |
| --- | --- | --- |
| `desktop-ttc.zip` | 单个 TTC，含常规、粗体、斜体、粗斜体 | 桌面安装首选；体积小，四个字型不易漏装 |
| `ttf.zip` | 四个独立 TTF | 应用不识别 TTC，或要求选择独立字体文件 |
| `woff2.zip` | 四个完整 WOFF2 和一份 CSS | 网页、多端同步；只提供普通版 |
| `web-split.zip` | 四个文字 WOFF2、两个共享汉字 WOFF2 和一份 CSS | 网页同时使用四种字型且重视流量；需保持包内文件相对位置 |

**为什么只有 TTF/TTC，没有 OTF？** 扩展名不代表是否支持 OpenType 特性。发布的 `.ttf` / `.ttc` 仍是 OpenType 字体，包含 GSUB/GPOS 等排版特性，只是轮廓采用 TrueType `glyf` 形式。常见意义上的 `.otf` 使用 CFF/PostScript 轮廓，需要额外转换和验证，对目标桌面环境没有明确兼容性收益，因此桌面只发布 TTF/TTC，网页发布 WOFF2。

从 [v0.6.0 发布页](https://github.com/holtwood/round-fonts/releases/tag/v0.6.0) 下载对应的压缩包。每包都附有使用指南和许可证。同一字体族的桌面安装请选择 TTC 或 TTF 其中一种。

- Windows 解压后右键单击所选字体的 TTC 或 TTF，选择“安装”。
- macOS 双击字体文件，通过字体册安装。
- Linux 可将选中的桌面字体复制到 `~/.local/share/fonts/`，再运行 `fc-cache -f`。

重启笔记软件后，按应用的显示语言选择 **墨圆体 / Ink Round** 或 **清圆体 / Clear Round**，图标版名称末尾另有 **NF**。旧字体族 `Holtwood Rounded Notes` 和 `Holtwood Notes Trial` 可以保留。已经指定旧字体名的笔记或 CSS 需要手动切换到新名称。

### 在笔记软件中使用

- Trilium 在 `Options → Appearance → Fonts` 启用 “Use different fonts”，设置 Document text。导入 TTF 时，可在字体预览中启用 “In font picker”。
- UpNote 在 `Settings → Editor → Font` 中选择字体。
- 思源笔记在 `设置 → 编辑器 → 字体` 中选择字体。多端同步时可把 WOFF2 和对应的 `ink-round.css` 或 `clear-round.css` 放在同一目录，在 CSS 片段中导入样式表。CSS 字体族名使用 `"Ink Round"` 或 `"Clear Round"`。

## 字形与字重

墨圆体采用资源圆体 CN v0.990 的 Regular 和 Bold。清圆体使用文渊圆体 SC v1.110 的 30,665 个统一汉字，源字体的 `wght` 坐标分别为 380 和 570。系统对两套字体均按常规 400 和粗体 700 匹配，斜体中的汉字保持直立。

两套字体共用英文、标点、行距和共有字符的字宽。清圆体保留资源圆体的 3 个补充汉字（`U+2420E`、`U+2967F`、`U+2D544`），比墨圆体多覆盖 2,896 个汉字。遇到这些字时，系统字体回退可能影响换行。

上方对照图来自两套实际 TTC。在每个字号下，分别测量四组中文和四组英文样文。每组用粗体灰度蒙版像素总和除以常规体的像素总和，再减一，表中给出增幅的中位数。该数值反映同一字体加粗前后的变化。不同屏幕和渲染引擎上的效果可能不同。

## 共用混排特性

- 单一字体文件内同时包含英文和中文，适合只能选择一个字体的笔记软件。
- 拉丁字母、数字和 ASCII 符号来自 Code New Roman。
- 中文标点和全角符号来自 Resource Han Rounded CN。
- 不强制中英 `2:1` 宽度，保留自然 fallback 比例。
- 提供完整的 **Regular、Bold、Italic、Bold Italic** 四字型，桌面版可选合并 `.ttc` 或独立 `.ttf`，普通版另有网页 `.woff2`。
- Italic 与 Bold Italic 的英文为斜体（`-11°`），中文保持正体，避免 `***粗斜体***` 时中文被强制拉斜。
- 中文常用的 `——`（支持无缝 2-em / 3-em 连字）、`……`、弯引号、间隔号以及 `①–⑳`、`→←`、`×÷±`、`■□●○` 等高频符号优先使用中文侧字形。
- 拉丁字形做了 `1.08×` 光学放大，使中英视觉高度与粗细更协调。
- 支持 OpenType `chws` 连续中文标点压缩，独立标点仍保持全角。需要统一压缩时可单独启用 `halt`，两者不应同时开启。
- 启用 `calt` 时，非全角拉丁字母之间的 `’` 使用西文撇号字形，如 `don’t`、`O’Reilly`、`l’été`。中文引号和单独的 `’` 保持全角。若应用关闭上下文替换，词内也会显示全角字形。可选的 `ss10` 仅扩展两位年代缩写与四位年份所有格。为避免单侧缩窄成对引号，`James’ notes` 等词尾撇号保持原样。
- `i`、`j` 紧接上方组合音标（Unicode 组合类别 230）时使用无点字形，如 `i̋`、`j̄`。下方音标不触发此规则。
- 细空格 `U+2009` 和窄不换行空格 `U+202F` 宽 0.2em，发丝空格 `U+200A` 宽 0.1em，零宽空格 `U+200B` 宽度为 0。普通空格与数字仍等宽。
- 用同字重的“令”和“和”左右合成 `㋿`（U+32FF），补齐上游字体中的空白字形。

## 自行构建

安装 Python 3.11+、[uv](https://docs.astral.sh/uv/) 和 GNU Make 后，在仓库根目录运行以下命令。Windows 可使用 WSL。

```bash
uv sync
make build
make package
```

- `make build` 下载并校验固定版本的上游字体，生成两套普通版和两套 NF 版、网页样式表与 `dist/build-manifest.json`。
- `make check` 检查中英文名称、字符覆盖、字宽、表结构、字型匹配和实际排版，并重新生成混排、桌面图标、字形选项和小字号预览图。
- `make package` 包含 `make check` 与 `make web-split`，按字体族和格式打出十二个独立压缩包，生成 `dist/SHA256SUMS.txt`。打包时会核对包内清单、字体、许可和校验和。用 `make archive-check` 可单独复验已有压缩包。
- 上游字体与生成的字体二进制文件不入库。字体族名称与文渊圆体字重在 [scripts/families.py](scripts/families.py) 中定义。

[原实施方案](docs/implementation-plan.md) 保留了 v0.5.0 的字宽基线、复现命令和 v0.6.0 的验收标准。

## 平台验证与渲染选项

### Windows 字体识别

将四套 TTC 解压到同一个独立目录，在 Windows 的 PowerShell 7 中运行以下命令，将目录参数改为实际路径。脚本用 WPF 读取四套字体的中英文名称，排除系统模拟的样式，检查各族的四个字型、代表字符的轮廓与 NF 图标覆盖，并核对 160 个网格字符和 12 个任务与阅读符号的字宽。无需全局安装。

```powershell
./scripts/verify_windows.ps1 -FontDirectory C:\Fonts\Round
```

### Linux 字体识别

在装有 Fontconfig 的 Linux 系统上执行 `uv run --frozen scripts/verify_fontconfig.py`。脚本为 TTC 和 TTF 分别创建临时字体目录与缓存，按中英文族名查询常规、粗体、斜体、粗斜体，核对实际匹配的名称、样式和字型索引。无需安装字体。

### 网页按需加载

运行 `make web-split`，在 `dist/web-split/` 生成普通版的拆分文件，在 `dist/` 生成对应的压缩包。解压后让六个 WOFF2 与 CSS 同目录，页面只引入该字体族的拆分样式表。字体族名称以及可选样式的用法与完整包一致。

每套保留四个小文件，包含英文、标点、组合音标、符号和连字。统一汉字按常规和粗体分别存放，英文斜体与正体共用同一份直立汉字。CSS 使用 `unicode-range` 选择文件。下表按全部四个字型同时使用时的 WOFF2 总字节数计算，1 MB 为 1,000,000 字节。

| 字体 | 完整包 | 拆分包 | 节省 |
| --- | ---: | ---: | ---: |
| 墨圆体 | 19.84 MB | 10.59 MB | 46.6% |
| 清圆体 | 26.62 MB | 13.86 MB | 48.0% |

若正文只用常规体和粗体，拆分的体积优势会缩小。Chromium 默认渲染下，两种格式可能出现小字号灰度和行宽差异。预览页对正文设置了 `text-rendering: geometricPrecision`，在测试样文中两种格式的行宽与位置一致。需要固定换行、单文件导入或应用无法加载 `unicode-range` 时优先使用完整包。

### 低 DPI 的自动 Hinting

运行 `make hint-preview`，通过 uv 临时使用 `ttfautohint-py==0.6.1` 处理两套常规体，在 12、13、14、16px 下生成 [FreeType 对照图](preview/hinting.png)。临时字体在实验结束后删除，无需安装。

这次配置只在 24px 及以下启用 Hinting。墨圆体常规 TTF 从 14.38 MB 增至 22.50 MB，清圆体从 18.99 MB 增至 29.00 MB。12px 时 `☐☑☒✗✘` 的灰度蒙版像素总和下降约 19%。当前版本默认不嵌入 Hinting 指令。实际可读性还取决于字号、缩放和应用的渲染引擎，低 DPI 环境可用上面的命令单独对照。

## 设计参数

| 项目 | 当前值 |
| --- | --- |
| 输出格式 | static TTF / 共享字形桌面 TTC / Web WOFF2 |
| 字型覆盖 | Regular, Bold, Italic, Bold Italic（英斜 `-11°` / 中正） |
| UPM | 1000 |
| 拉丁光学缩放 | 1.08×（capHeight 689, xHeight 529） |
| ASCII 宽度 | 594 units |
| 中文全角宽度 | 1000 units |
| 中英宽度比 | 约 1.684:1 |
| hhea / typo metrics | ascent 920, descent -251, lineGap 0（开启 `USE_TYPO_METRICS`） |
| Windows 裁切边界 | usWinAscent 1160, usWinDescent 340 |
| 删除线位置 | y = 320 |
| 渲染平滑 | `gasp` v1 (`0xFFFF -> 0x000A`，灰度 + ClearType 对称平滑) |
| 可选字形 | `ss04–ss10`、`onum`、`sups`、`subs`、`dlig` |
| 共用排版 | `GSUB calt`（词内撇号）、`ccmp`（无缝破折号、组合音标去点），`GPOS chws` / `halt`（标点压缩）、`mark` / `mkmk`（组合变音符号定位） |
| 脚本覆盖声明 | `meta.dlng = Latn, Hans`；`meta.slng = Latn, Hans, Hant, Jpan` |
| 字体版本 | 0.6.0（`head.fontRevision = 0.600`） |

`——`、`……`、`·`、弯引号、`U+2003` 全角空格，以及带圈数字（`①–⑳`、`❶–❿`）、箭头（`←↑→↓↔↕`）、常用几何/算术符号等重叠码位优先使用 Resource Han Rounded；制表符与方块字符宽 594，并由 `scripts/boxdrawing.py` 按统一单元重绘以贴合代码块和行框。详细规则见 `scripts/build.py`。

## 当前边界

- Bold Italic 英文由 `CodeNewRoman-Bold` 程控斜切 `-11°` 合成（制表符与中文保持正体）。
- 不做严格终端等宽网格。
- 不做竖排 OpenType 特性。
- 当前为 unhinted 版本（已配置 `gasp` 对称平滑）；低 DPI 小字号表现仍可按需单独调优。
- 仅合并设计参数表中列出的 OpenType 排版特性。

## 项目结构

```text
scripts/download_sources.py   # 下载并校验上游字体
scripts/build.py              # 合并、裁剪、重建字体
scripts/build_nf.py           # 桌面 NF 图标和字型构建
scripts/families.py           # 字体族、字重及上游版本
scripts/boxdrawing.py         # 线框、方块与进度条网格
scripts/notes.py              # 笔记符号、可选字形与音标定位
scripts/verify.py             # 结构、字宽与渲染验证
scripts/render_preview.py     # 双栏 PNG 预览
scripts/verify_windows.ps1    # Windows WPF 识别检查
scripts/verify_fontconfig.py  # Linux 字体族和字型匹配
scripts/split_web.py          # 网页字体拆分和验证
scripts/hint_preview.py       # 自动 Hinting 对照实验
scripts/package_release.py    # release zip 与校验和
scripts/check_release_archives.py # ZIP 内容、CRC、清单与哈希验证
scripts/audit_release_diff.py # 基线、TTC 与 NF 差异审计
docs/release-guide.md         # GitHub Releases 标题与正文规范
licenses/                     # 本项目与上游许可证文本
preview/                      # 预览图与本地 HTML 预览
dist/                         # 构建清单、生成的字体与发布包
sources/                      # 上游字体缓存（不入库）
```

## 许可证与 attribution

- 墨圆体和清圆体的字体软件使用 [SIL Open Font License 1.1](licenses/OFL-1.1.txt)。
- 本项目的原创构建脚本和文档使用 [MIT License](licenses/MIT.txt)。
- 英文部分来自 Sam Radian 的 Code New Roman；上游链接按许可证要求保留：`http://fb.com/Code.New.Roman`。
- 两套字体均使用 Cyano Hao 的 [Resource Han Rounded CN](https://github.com/CyanoHao/Resource-Han-Rounded)，其中包含 Adobe Source Han Sans 的衍生内容。
- 清圆体还使用 Takushun Wu 及相关贡献者的[文渊圆体](https://github.com/takushun-wu/WenYuanFonts/releases/tag/v1.110)，详见[版权与许可证](licenses/WenYuan-LICENSE.md)。
- NF 图标选自 [Nerd Fonts 3.5.1](https://github.com/ryanoasis/nerd-fonts/releases/tag/v3.5.1)，图标各自的来源、修改及许可见[图标说明](licenses/nerd-fonts/NOTICE.md)。
- 本字体不使用 Adobe 的 Reserved Font Name `Source`。
- 完整 attribution 见 [licenses/NOTICE.txt](licenses/NOTICE.txt)。

这是一个非官方个人衍生构建，与上游作者无关，也不由上游作者背书。
