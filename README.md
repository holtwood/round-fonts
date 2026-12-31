# Holtwood Rounded Notes

一款面向笔记软件的中英混排字体与可复现构建工具：英文使用 Code New Roman，中文使用 Resource Han Rounded CN，并保留接近系统字体 fallback 的自然宽度关系。

A personal composite notes font and reproducible build pipeline: Code New Roman for Latin text, Resource Han Rounded CN for CJK text, with natural fallback-like widths rather than a strict terminal grid.

![Holtwood Rounded Notes preview](preview/holtwood-rounded-notes-preview.png)

## 特点

- 单一字体文件内同时包含英文和中文，适合只能选择一个字体的笔记软件。
- 拉丁字母、数字和 ASCII 符号来自 Code New Roman。
- 汉字、中文标点和全角字符来自 Resource Han Rounded CN。
- 不强制中英 `2:1` 宽度，保留自然 fallback 比例。
- 不包含 Nerd Font 图标。
- 提供完整的 **Regular、Bold、Italic、Bold Italic** 四字型，同时发布桌面合并版 `.ttc`、独立 `.ttf` 和 Web 同步版 `.woff2`。
- Italic 与 Bold Italic 中英文为斜体（`-11°`），中文保持正体，避免 `***粗斜体***` 时中文被强制拉斜。
- 中文常用的 `——`（支持无缝 2-em / 3-em 连字）、`……`、弯引号、间隔号以及 `①–⑳`、`→←`、`×÷±`、`■□●○` 等高频符号优先使用中文侧字形。
- 拉丁字形做了 `1.08×` 光学放大，使中英视觉高度与粗细更协调。
- 支持标准 OpenType `chws` / `halt` 连续中文标点压缩（现代 Chromium / Electron / Safari 默认生效，不改变独立标点全角宽度）。

## 下载

编译好的字体不直接提交在 git 仓库中，请从 [GitHub Releases](../../releases) 下载：

- **桌面端推荐（单文件四字型，共享汉字表约 28MB）**：`HoltwoodRoundedNotes-v0.2.1-desktop-ttc.zip`（内含 `HoltwoodRoundedNotes.ttc`）
- **独立 TTF（适用于仅识别 `.ttf` 的软件）**：`HoltwoodRoundedNotes-v0.2.1-ttf.zip`（4 个独立 `.ttf`，单个约 14MB）
- **Web / 多端同步推荐（压缩率约 34%，单个约 4.9MB）**：`HoltwoodRoundedNotes-v0.2.1-woff2.zip`（4 个 `.woff2` + 开箱即用的 `holtwood-rounded-notes.css`）
- **校验和**：`SHA256SUMS.txt`

> 升级提示：从旧版本升级（尤其从独立 `.ttf` 切换到 `.ttc`）时，请先关闭笔记软件并卸载旧版，再安装新版。

## 安装

### Windows

1. 推荐下载并解压 `desktop-ttc.zip`（单文件 `HoltwoodRoundedNotes.ttc`），或下载 `ttf.zip` 解压得到 4 个 `.ttf`。
2. 选中字体文件，右键选择“安装”或“为所有用户安装”。
3. 重启笔记软件。

### macOS

双击 `HoltwoodRoundedNotes.ttc`（或 4 个 `.ttf`），通过 Font Book 安装，然后重启笔记软件。

### Linux

```bash
mkdir -p ~/.local/share/fonts/holtwood-rounded-notes
cp HoltwoodRoundedNotes.ttc ~/.local/share/fonts/holtwood-rounded-notes/
fc-cache -f
```

## 在笔记软件中使用

安装系统字体后，选择字体族：

```text
Holtwood Rounded Notes
```

### Trilium

桌面端进入：

```text
Options → Appearance → Fonts
```

启用 “Use different fonts”，把 Document text 设置为 `Holtwood Rounded Notes`。也可以按需设置 Interface text、Note tree 和 Monospace text。

服务器端或需要同步字体文件时，也可以把 TTF 作为字体文件导入 Trilium，并在字体预览中启用 “In font picker”。

### UpNote

桌面端进入：

```text
Settings → Editor → Font
```

选择 `Holtwood Rounded Notes`。如果没有出现，重启应用并确认 UpNote 是支持系统自定义字体的版本。

### 思源笔记

Windows 桌面端进入：

```text
设置 → 编辑器 → 字体
```

选择 `Holtwood Rounded Notes`。

如果需要在多端同步字体，推荐下载 `woff2.zip`，把 4 个 `.woff2` 和附带的 `holtwood-rounded-notes.css` 放到思源工作空间的 `data/plugins/fonts/`（总大小不到 20MB，比 4 个 TTF 节省约 65%），再用 CSS 代码片段导入。

## 自行构建

依赖：

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)
- GNU Make（Windows 可使用 WSL）

构建与验证：

```bash
git clone https://github.com/holtwood/holtwood-rounded-notes.git
cd holtwood-rounded-notes
uv sync
make build
make check
make package
```

说明：

- `make build` 会下载固定版本的上游字体并校验 SHA-256。
- `make check` 会验证 cmap、宽度、表结构、样式元数据，并生成预览图。
- `make package` 会生成 release zip 和 `SHA256SUMS.txt`。
- 上游源字体和生成的 TTF 不会提交到仓库；发布时以 GitHub Release 资产分发。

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
| OpenType 特性 | `GSUB ccmp`（`——` / `———` 无缝破折号）；`GPOS chws` / `halt`（连续标点压缩）、`mark` / `mkmk`（组合变音符号定位） |
| 脚本覆盖声明 | `meta.dlng = Latn, Hans`；`meta.slng = Latn, Hans, Hant, Jpan` |
| 字体版本 | 0.2.1（`head.fontRevision = 0.201`） |

`——`、`……`、`·`、弯引号、`U+2003` 全角空格，以及带圈数字（`①–⑳`、`❶–❿`）、箭头（`←↑→↓↔↕`）、常用几何/算术符号等重叠码位优先使用 Resource Han Rounded；制表符与方块字符保留在 Code New Roman 侧以贴合代码块对齐。详细规则见 `scripts/build.py`。

## 当前边界

v0.2.1 已具备四字型、光学比例、破折号连字、`chws` 连续标点压缩、`mark/mkmk` 组合音标定位以及 TTC / WOFF2 分发格式，仍保留以下范围边界：

- 不包含 Nerd Font 图标。
- Bold Italic 英文由 `CodeNewRoman-Bold` 程控斜切 `-11°` 合成（制表符与中文保持正体）。
- 不做严格终端等宽网格。
- 不做竖排 OpenType 特性。
- 当前为 unhinted 版本（已配置 `gasp` 对称平滑）；低 DPI 小字号表现仍可按需单独调优。
- 除 `GSUB ccmp` 与 `GPOS chws` / `halt` / `mark` / `mkmk` 外，竖排度量和其他高级特性尚未合并。

## 项目结构

```text
scripts/download_sources.py   # 下载并校验上游字体
scripts/build.py              # 合并、裁剪、重建字体
scripts/verify.py             # 结构与宽度验证
scripts/render_preview.py     # PNG/HTML 预览
scripts/package_release.py    # release zip 与校验和
licenses/                     # 本项目与上游许可证文本
preview/                      # 预览图与本地 HTML 预览
dist/                         # 生成的字体与发布包（不入库）
sources/                      # 上游字体缓存（不入库）
```

## 许可证与 attribution

- Holtwood Rounded Notes 字体软件使用 [SIL Open Font License 1.1](licenses/OFL-1.1.txt)。
- 本项目的原创构建脚本和文档使用 [MIT License](licenses/MIT.txt)。
- 英文部分来自 Sam Radian 的 Code New Roman；上游链接按许可证要求保留：`http://fb.com/Code.New.Roman`。
- 中文部分来自 Cyano Hao 的 Resource Han Rounded CN，其中包含 Adobe Source Han Sans 的衍生内容。
- 本字体不使用 Adobe 的 Reserved Font Name `Source`。
- 完整 attribution 见 [licenses/NOTICE.txt](licenses/NOTICE.txt)。

这是一个非官方个人衍生构建，与上游作者无关，也不由上游作者背书。
