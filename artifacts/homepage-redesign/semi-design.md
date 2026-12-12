# Semi Design 在 Echoes 里的落地方式

## 1. 先确认指的是哪个库

「semidesign」指 **Semi Design**（字节跳动开源设计系统，<https://semi.design>），
不是另一个同名小组件库。它的组成包括：

- `@douyinfe/semi-ui`：React 组件库；
- `@douyinfe/semi-foundation`：组件逻辑与样式基础；
- Design Token 体系：约 2800 个变量，颜色、圆角、字号、间距、阴影等以
  CSS 自定义属性（`--semi-*`）暴露，官方文档在
  <https://semi.design/zh-CN/basic/tokens>。

## 2. 能否直接引入

**结论：不能把 Semi 的 React 组件直接挂进现有 Streamlit 页面。**

| 方案 | 可行性 | 原因 |
| --- | --- | --- |
| 在 `st.markdown` 里写 Semi 的 class / HTML | 不可行 | Semi 组件的 DOM 结构、状态和交互由 React 运行时生成，静态 HTML 只拿到空壳 |
| 把 `semi-ui` 的 React 组件挂到 Streamlit DOM | 不可行 | Streamlit 自己持有 React 树和渲染循环，外部 React root 会与它的 diff、事件和状态冲突 |
| 封装成 Streamlit Custom Component（iframe） | 技术上可行，但不采用 | 需要另建前端工程、引入 npm 依赖和构建链；组件被 iframe 隔离，和现有 `st.checkbox`、文件上传、页签状态难以互通，属于「换框架」而非沿用现有栈 |
| 采用 Semi 的 token 层与组件规格 | **采用** | 零运行时依赖，不改 Streamlit 交互，颜色/圆角/字号集中管理，后续可整体换主题 |

因此本次交付不是「从零手写一套组件」，而是把现有页面的样式变量接到 Semi
的语义 token 上，并按 Semi 的控件规格统一圆角、描边和状态色。

## 3. 实际改动位置

`app.py` 的 `CUSTOM_CSS` 顶部新增 `:root` token 层：

- 先定义 `--semi-color-primary`、`--semi-color-bg-0..4`、
  `--semi-color-text-0..4`、`--semi-color-border`、`--semi-color-fill-0..2`、
  `--semi-color-success/warning/danger` 及其 light/hover/active 变体；
- 再定义 `--semi-border-radius-small: 3px`、`--semi-font-size-*`；
- 原有 `--ec-*` 全部改为 `var(--semi-*)` 别名，页面其余 CSS 不改选择器。

这意味着：以后换品牌色或做暗色模式，只需要改 `:root` 里的 `--semi-*`，
不用逐条搜索组件样式。

### 关键映射

| 项目别名 | Semi token | 当前值 |
| --- | --- | --- |
| `--ec-canvas` | `--semi-color-bg-0` | `#f3efe6` 暖纸底 |
| `--ec-surface` | `--semi-color-bg-1` | `#faf7ef` 卡片纸面 |
| `--ec-ink` | `--semi-color-text-0` | `#1c1a17` 墨黑 |
| `--ec-slate` | `--semi-color-text-2` | `#575146` 次级文字 |
| `--ec-red` | `--semi-color-danger` | `#c3442a` 校样红 |
| `--ec-green` | `--semi-color-success` | `#2f6b4f` 保留绿 |
| `--ec-amber` | `--semi-color-warning` | `#a9761c` 弱化琥珀 |
| `--ec-hairline` | `--semi-color-border` | `#d8cfbf` 细线 |
| `--ec-radius-card/input/pill` | `--semi-border-radius-small` | `3px` |
| `--ec-font` | `--semi-font-family-regular` | Inter / Noto Sans SC |

## 4. 采用的 Semi 规格

- **语义色**：成功、警示、危险分别对应保留、弱化、遗漏/矛盾，不再让同一个
  红色同时承担「品牌强调」和「错误」两种含义。
- **小圆角 3px**：按钮、输入框、状态标签、卡片统一，保持 Semi 默认的紧凑感，
  也符合「校样纸」的硬边气质。
- **状态标签结构**：浅色底 + 深色文字 + 1px 同色系描边，对应 Semi Tag 的
  `light` 形态。
- **字号层级**：12 / 14 / 16 / 20 / 24 / 28 / 32 / 40 / 48，与 Semi 的
  `font-size-small` 到 `header-1` 对齐。

## 5. 没有采用的部分

- 没有引入 `semi-ui`、React 或 npm 构建链；`requirements.txt` 不变。
- 没有使用 Semi 的默认蓝色主题和无衬线大标题，因为目标用户是独立开发者，
  首页需要「校样/审阅」的辨识度；brand primary 被映射为墨黑，hover 才出现
  校样红。
- 没有复制 Semi 的整份 685 KB 编译 CSS；只取 token 名称和取值规则，避免
  全局样式污染 Streamlit 自带组件。

## 6. 验证

- `python -m py_compile app.py` 通过。
- `python -m pytest tests -q`：54 passed。
- Playwright 回归：首页 CTA 锚点、单篇降级分析、CSV 批量分析均通过，
  无页面 JS 错误。
- 改版前后截图见同目录 `before-fold.png`、`after-fold.png`、
  `after-full.png`、`after-mobile.png`。
