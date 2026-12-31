# 墨圆体与清圆体使用指南

## 选包和安装

- 墨圆体（Ink Round）采用资源圆体，加粗对比明显。清圆体（Clear Round）采用文渊圆体，加粗较轻。
- 普通版适合阅读和笔记。名称带 NF 的桌面版额外提供开发工具图标，可与普通版并存。已有笔记若指定了旧名称，请手动切换字体。
- 桌面系统优先安装 TTC。应用只接受 TTF 时使用同一字体族的四个独立 TTF。请避免同时安装同名字体的两种格式。升级时先关闭使用字体的应用。
- Windows 右键安装，macOS 用字体册安装。Linux 可将字体放入 `~/.local/share/fonts/` 后执行 `fc-cache -f`。
- 每个字体族都有常规、粗体、斜体和粗斜体。中文和 NF 图标保持直立。中英文宽度约为 1.684:1，严格依赖两格中文的终端或表格可能错位。

## 网页

完整 WOFF2 版含四个文件。Web Split 版含四个文字文件和两个共享的汉字文件。保留同一包内所有 WOFF2 与 CSS 的相对位置，只引入其中一种 CSS。网页包使用普通版，没有 NF 图标。

```css
@import "./ink-round.css";
.notes { font-family: "Ink Round", sans-serif; font-feature-settings: "chws"; text-rendering: geometricPrecision; }
.formula { font-feature-settings: "chws", "ss09"; }
```

清圆体使用 `clear-round.css` 和 `"Clear Round"`。

在 Chromium 默认渲染模式下，完整包与拆分包的小字号行宽可能相差几个像素，临近行末的字可能换行。需要在两种格式间切换时，建议对正文使用示例中的 `text-rendering: geometricPrecision`，并在目标浏览器核对。排版固定或应用无法自定义 CSS 时优先用完整包。

## 字形选项

| 标签 | 效果 |
| --- | --- |
| `ss04`、`ss05`、`ss06` | 字母变体，任选一组 |
| `ss07`、`ss08` | 空心零、带点零，默认斜线零 |
| `ss09` | 紧凑的 ×、÷、±，可只在公式区域开启 |
| `onum`、`sups`、`subs` | 旧式数字、上标、下标 |
| `dlig` | 可选箭头、比较符和任务框连字，默认关闭 |

切换字形需要应用支持 OpenType。连字要求整段字符在同一排版片段中，分段处理时可能保留 `[x]`，也可以直接输入 ☑。在不支持 Nerd Fonts 的设备上，私用区图标可能显示为空框。
