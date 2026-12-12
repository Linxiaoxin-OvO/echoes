"""Echoes｜跨语言信息保真度评估 —— 正式演示界面。

这一层只做两件事：收集输入、把结果展示清楚。
真正的抽取 / 对齐 / 评分 / 报告都在 src/ 里完成，界面不重复实现任何算法。

视觉规范来自 WL-Design「开发者数据风」：白色画布、深青 hero、
亮绿主操作、12px 卡片、胶囊按钮与状态标签。
没有配置模型密钥时依然能打开界面，但结果会整篇标记「需人工复核」，
不会伪造自动评分 —— 这是项目边界，不要在演示时把它藏掉。
"""

from __future__ import annotations

import csv
import html
import io
import json
from collections import Counter

import streamlit as st

from src.batch_analysis import analyze_pair, analyze_rows
from src.llm_client import is_available

# ============================================================
# 1. 页面配置与常量
# ============================================================

st.set_page_config(
    page_title="Echoes｜跨语言信息保真度评估",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="auto",
)

VALUE_NONE = "未指定"
LANGUAGE_OPTIONS = [VALUE_NONE, "zh", "en", "other"]

# 对齐状态的中文名、语义色与一句话解释。
# 颜色用于快速区分问题类型，均为浅底深字，不抢主内容的注意力。
STATUS_META = {
    "preserved": {
        "label": "完整保留",
        "fg": "#234f3b",
        "bg": "#dce8de",
        "bar": "#2f6b4f",
        "desc": "译文完整表达了原文主张",
    },
    "partial": {
        "label": "部分保留",
        "fg": "#7a5514",
        "bg": "#f3e6c9",
        "bar": "#a9761c",
        "desc": "主要意思在，但细节有缺失或弱化",
    },
    "omitted": {
        "label": "遗漏",
        "fg": "#8e2f1d",
        "bg": "#f3ddd6",
        "bar": "#c3442a",
        "desc": "原文主张在译文中找不到",
    },
    "added": {
        "label": "增添",
        "fg": "#35586c",
        "bg": "#e1e9ee",
        "bar": "#35586c",
        "desc": "译文出现原文没有的信息",
    },
    "contradicted": {
        "label": "矛盾",
        "fg": "#7a2417",
        "bg": "#f1d3ca",
        "bar": "#b03a24",
        "desc": "译文意思与原文相冲突",
    },
    "tone_shift": {
        "label": "语气变化",
        "fg": "#8a4b00",
        "bg": "#f6e3cb",
        "bar": "#b45309",
        "desc": "事实相近但立场、语气发生偏移",
    },
    "needs_review": {
        "label": "需复核",
        "fg": "#575146",
        "bg": "#ebe5d9",
        "bar": "#786f60",
        "desc": "无法自动判断，需要人工确认",
    },
}

# 示例：一段真实的英译中，用来演示界面，不需要用户自己找文本。
EXAMPLE_SOURCE = "It's not just you - recent research showed nature can regulate our sense of time."
EXAMPLE_TARGET = "不仅仅是你，最近的研究表明，大自然可以调节我们的时间感。"

# ============================================================
# 2. 视觉样式（只作用于本页，用 .ec- 前缀避免污染）
# ============================================================

CUSTOM_CSS = """
<style>
  /*
   * Semi Design token layer.
   * Semi (https://semi.design) 是字节跳动的 React 组件库；Streamlit 自己持有
   * React 树，无法直接挂载 Semi 组件，因此这里采用它的语义 token 命名、
   * 3px 小圆角和组件规格，而不是手写一套组件。项目内的 --ec-* 全部通过
   * var() 映射到这一层，换主题只需改下面的 --semi-* 值。
   */
  :root {
    --semi-color-primary: #1c1a17;
    --semi-color-primary-hover: #c3442a;
    --semi-color-primary-active: #8e2f1d;
    --semi-color-primary-disabled: #d8cfbf;
    --semi-color-primary-light-default: #f3ddd6;
    --semi-color-primary-light-hover: #f7e7e1;
    --semi-color-primary-light-active: #f1d3ca;
    --semi-color-focus-border: #1c1a17;
    --semi-color-bg-0: #f3efe6;
    --semi-color-bg-1: #faf7ef;
    --semi-color-bg-2: #fffdf7;
    --semi-color-bg-3: #ece6da;
    --semi-color-bg-4: #e4ecdf;
    --semi-color-text-0: #1c1a17;
    --semi-color-text-1: #2b2823;
    --semi-color-text-2: #575146;
    --semi-color-text-3: #786f60;
    --semi-color-text-4: #a89d8b;
    --semi-color-border: #d8cfbf;
    --semi-color-fill-0: #ece6da;
    --semi-color-fill-1: #e8e1d4;
    --semi-color-fill-2: #e4ecdf;
    --semi-color-success: #2f6b4f;
    --semi-color-success-hover: #2a5f46;
    --semi-color-success-active: #234f3b;
    --semi-color-success-light-default: #dce8de;
    --semi-color-warning: #a9761c;
    --semi-color-warning-hover: #96671a;
    --semi-color-warning-active: #7a5514;
    --semi-color-warning-light-default: #f3e6c9;
    --semi-color-danger: #c3442a;
    --semi-color-danger-hover: #b03a24;
    --semi-color-danger-active: #8e2f1d;
    --semi-color-danger-light-default: #f3ddd6;
    --semi-color-link: #35586c;
    --semi-border-radius-small: 3px;
    --semi-border-radius-medium: 6px;
    --semi-border-radius-large: 12px;
    --semi-border-radius-circle: 50%;
    --semi-font-family-regular: "Inter", "Segoe UI", "Noto Sans SC",
      "Microsoft YaHei", system-ui, sans-serif;
    --semi-font-size-small: 12px;
    --semi-font-size-regular: 14px;
    --semi-font-size-medium: 16px;
    --semi-font-size-large: 20px;
    --semi-font-size-header-5: 24px;
    --semi-font-size-header-4: 28px;
    --semi-font-size-header-3: 32px;
    --semi-font-size-header-2: 40px;
    --semi-font-size-header-1: 48px;

    /* 项目别名：所有颜色、圆角、字体都落到上面的 Semi token 层。 */
    --ec-canvas: var(--semi-color-bg-0);
    --ec-surface: var(--semi-color-bg-1);
    --ec-surface-soft: var(--semi-color-fill-0);
    --ec-surface-feature: var(--semi-color-bg-4);
    --ec-ink: var(--semi-color-text-0);
    --ec-primary: var(--semi-color-primary);
    --ec-primary-hover: var(--semi-color-primary-hover);
    --ec-charcoal: var(--semi-color-text-1);
    --ec-slate: var(--semi-color-text-2);
    --ec-steel: var(--semi-color-text-3);
    --ec-muted: var(--semi-color-text-4);
    --ec-red: var(--semi-color-danger);
    --ec-red-deep: var(--semi-color-danger-active);
    --ec-red-soft: var(--semi-color-danger-light-default);
    --ec-green: var(--semi-color-success);
    --ec-green-deep: var(--semi-color-success-active);
    --ec-green-dark: var(--semi-color-success);
    --ec-green-soft: var(--semi-color-success-light-default);
    --ec-amber: var(--semi-color-warning);
    --ec-amber-soft: var(--semi-color-warning-light-default);
    --ec-teal: var(--semi-color-link);
    --ec-hairline: var(--semi-color-border);
    --ec-hairline-soft: var(--semi-color-fill-1);
    --ec-hairline-strong: #b5a992;
    --ec-radius-card: var(--semi-border-radius-small);
    --ec-radius-input: var(--semi-border-radius-small);
    --ec-radius-pill: var(--semi-border-radius-small);
    --ec-font: var(--semi-font-family-regular);
    --ec-serif: "Source Serif 4", "Iowan Old Style", "Noto Serif SC",
      "Songti SC", "SimSun", Georgia, serif;
    --ec-mono: "JetBrains Mono", "Cascadia Mono", "Source Code Pro",
      ui-monospace, monospace;
  }

  html, body, .stApp {
    background-color: var(--ec-canvas);
    color: var(--ec-ink);
    font-family: var(--ec-font);
  }

  .stApp {
    font-size: 16px;
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
    background-image: radial-gradient(rgba(28, 26, 23, .026) 0.6px, transparent 0.6px);
    background-size: 6px 6px;
  }

  .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea,
  .stApp button, .stApp select {
    font-family: var(--ec-font);
  }

  [data-testid="stHeader"] {
    background: transparent;
    border-bottom: 0;
    height: 0;
  }

  [data-testid="stToolbar"],
  [data-testid="stAppDeployButton"],
  #MainMenu,
  footer {
    display: none !important;
  }

  [data-testid="stMainBlockContainer"],
  .block-container {
    max-width: 1320px;
    padding: 22px 40px 80px;
  }

  [data-testid="stSidebar"] {
    width: 244px !important;
    min-width: 244px !important;
    background: #efe9dd;
    border-right: 1px solid var(--ec-hairline);
  }

  [data-testid="stSidebarContent"] {
    padding: 26px 22px 40px;
  }

  [data-testid="stSidebarCollapsedControl"] button {
    color: var(--ec-ink);
  }

  /* ---------- 报头 ---------- */
  .ec-masthead {
    display: grid;
    grid-template-columns: 1fr auto auto;
    align-items: end;
    gap: 28px;
    padding: 6px 0 14px;
    border-bottom: 2px solid var(--ec-ink);
  }

  .ec-brand {
    display: inline-block;
    color: var(--ec-ink) !important;
    text-decoration: none !important;
    font-family: var(--ec-serif);
    font-size: 30px;
    font-weight: 600;
    line-height: .9;
    letter-spacing: -0.8px;
  }

  .ec-brand em {
    font-style: normal;
    color: var(--ec-red);
  }

  .ec-brand span {
    display: block;
    margin-top: 7px;
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    font-weight: 500;
    letter-spacing: 1.5px;
    text-transform: uppercase;
  }

  .ec-nav {
    display: flex;
    align-items: center;
    gap: 22px;
    padding-bottom: 2px;
  }

  .ec-nav a {
    color: var(--ec-slate) !important;
    font-family: var(--ec-mono);
    font-size: 11px;
    letter-spacing: .6px;
    text-decoration: none !important;
    padding-bottom: 4px;
    border-bottom: 1px solid transparent;
    transition: color 140ms ease, border-color 140ms ease;
  }

  .ec-nav a:hover {
    color: var(--ec-red) !important;
    border-bottom-color: var(--ec-red);
  }

  .ec-edition {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    line-height: 1.7;
    letter-spacing: .7px;
    text-align: right;
    text-transform: uppercase;
  }

  .ec-live {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin-top: 5px;
    color: var(--ec-green-deep);
  }

  .ec-live::before {
    content: "";
    width: 6px;
    height: 6px;
    background: var(--ec-green);
    border-radius: 50%;
  }

  .ec-live--off {
    color: var(--ec-amber);
  }

  .ec-live--off::before {
    background: var(--ec-amber);
  }

  .ec-anchor {
    display: block;
    height: 0;
    scroll-margin-top: 24px;
  }

  /* ---------- 首屏 ---------- */
  .st-key-echo-hero {
    position: relative;
    background: transparent;
    border-bottom: 1px solid var(--ec-ink);
    box-shadow: inset 3px 0 0 var(--ec-red);
    padding: 42px 0 46px 30px;
    margin-bottom: 6px;
    overflow: visible;
  }

  .st-key-echo-hero [data-testid="stMarkdownContainer"] {
    position: relative;
    z-index: 1;
  }

  .st-key-echo-hero [data-testid="stColumn"]:first-child {
    display: flex;
    flex-direction: column;
    justify-content: center;
  }

  .ec-kicker {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 0 0 20px;
    color: var(--ec-red);
    font-family: var(--ec-mono);
    font-size: 10px;
    font-weight: 500;
    letter-spacing: 1.6px;
    text-transform: uppercase;
  }

  .ec-kicker::before {
    content: "";
    width: 26px;
    height: 1px;
    background: var(--ec-red);
  }

  .st-key-echo-hero h1.ec-hero-title {
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 62px;
    font-weight: 500;
    line-height: 1.06;
    letter-spacing: -1.6px;
    margin: 0 0 24px;
    padding: 0;
  }

  .ec-hero-title em {
    font-style: italic;
    color: var(--ec-red);
  }

  .ec-hero-lead {
    color: var(--ec-slate) !important;
    font-size: 17px !important;
    line-height: 1.68 !important;
    max-width: 40em;
    margin: 0 0 28px !important;
  }

  .ec-hero-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
    margin: 0 0 26px;
  }

  .ec-btn {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    min-height: 44px;
    padding: 10px 18px;
    border: 1px solid var(--ec-ink);
    border-radius: 2px;
    font-family: var(--ec-mono);
    font-size: 11px;
    font-weight: 500;
    letter-spacing: .7px;
    line-height: 1.2;
    text-decoration: none !important;
    transition: background 150ms ease, color 150ms ease,
      border-color 150ms ease;
  }

  .ec-btn--primary {
    background: var(--ec-primary);
    color: #faf7ef !important;
  }

  .ec-btn--primary:hover {
    background: var(--ec-primary-hover);
    border-color: var(--ec-primary-hover);
    color: #ffffff !important;
  }

  .ec-btn--ghost {
    background: transparent;
    color: var(--ec-ink) !important;
  }

  .ec-btn--ghost:hover {
    background: var(--ec-ink);
    color: #faf7ef !important;
  }

  .ec-btn span {
    font-size: 13px;
    line-height: 1;
    opacity: .75;
  }

  .ec-hero-meta {
    display: flex;
    flex-wrap: wrap;
    max-width: 540px;
    border-top: 1px solid var(--ec-hairline-strong);
    padding-top: 11px;
  }

  .ec-hero-meta span {
    padding: 0 14px;
    border-left: 1px solid var(--ec-hairline);
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: .7px;
    line-height: 1.4;
    text-transform: uppercase;
  }

  .ec-hero-meta span:first-child {
    padding-left: 0;
    border-left: 0;
  }

  .ec-hero-caveat {
    margin: 12px 0 0 !important;
    color: var(--ec-steel) !important;
    font-family: var(--ec-mono);
    font-size: 9px !important;
    letter-spacing: .3px;
    line-height: 1.5 !important;
  }

  .ec-hero-caveat::before {
    content: "";
    display: inline-block;
    width: 5px;
    height: 5px;
    margin-right: 7px;
    background: var(--ec-red);
    border-radius: 50%;
    vertical-align: 1px;
  }

  /* ---------- 校样卡 ---------- */
  .ec-proof-wrap {
    padding: 6px 8px 4px 12px;
  }

  .ec-proof {
    position: relative;
    padding: 20px 22px 15px;
    background: #fffdf7;
    border: 1px solid var(--ec-ink);
    box-shadow: 6px 6px 0 rgba(28, 26, 23, .045);
    transform: rotate(-.35deg);
  }

  .ec-proof > * {
    position: relative;
    z-index: 1;
  }

  .ec-proof-head {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding-bottom: 9px;
    margin-bottom: 13px;
    border-bottom: 1px solid var(--ec-hairline);
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: 1.1px;
    text-transform: uppercase;
  }

  .ec-proof-pair {
    margin-bottom: 14px;
  }

  .ec-proof-label {
    margin: 0 0 4px;
    color: var(--ec-muted);
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: 1.2px;
    text-transform: uppercase;
  }

  .ec-proof-src {
    margin: 0 0 9px;
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 15px;
    line-height: 1.5;
  }

  .ec-proof-src mark {
    padding: 0 2px;
    background: var(--ec-green-soft);
    color: var(--ec-green-deep);
  }

  .ec-proof-tgt {
    margin: 0 0 8px;
    color: var(--ec-charcoal);
    font-size: 14px;
    line-height: 1.6;
  }

  .ec-proof-tgt--bad {
    color: var(--ec-red-deep);
    text-decoration: line-through;
    text-decoration-color: var(--ec-red);
    text-decoration-thickness: 1.5px;
  }

  .ec-circle {
    padding: 1px 4px;
    border: 1.5px solid var(--ec-red);
    border-radius: 50%;
    color: var(--ec-red-deep);
  }

  .ec-mark {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding-top: 6px;
    border-top: 1px dashed var(--ec-hairline-strong);
    font-family: var(--ec-mono);
    font-size: 10px;
    letter-spacing: .3px;
  }

  .ec-mark span {
    font-weight: 600;
  }

  .ec-mark b {
    color: var(--ec-steel);
    font-weight: 400;
  }

  .ec-mark--ok {
    color: var(--ec-green-deep);
  }

  .ec-mark--bad {
    color: var(--ec-red-deep);
  }

  .ec-proof-foot {
    display: flex;
    align-items: flex-end;
    gap: 18px;
    padding-top: 13px;
    border-top: 1px solid var(--ec-ink);
  }

  .ec-stamp {
    flex: 0 0 auto;
    padding: 5px 9px 6px;
    border: 2px solid var(--ec-red);
    color: var(--ec-red);
    font-family: var(--ec-mono);
    text-align: center;
    transform: rotate(-2deg);
  }

  .ec-stamp b {
    display: block;
    font-size: 27px;
    font-weight: 600;
    line-height: 1;
    letter-spacing: -1.2px;
  }

  .ec-stamp small {
    font-size: 9px;
    letter-spacing: 0;
  }

  .ec-stamp span {
    display: block;
    margin-top: 4px;
    font-size: 8px;
    font-weight: 500;
    letter-spacing: 1.2px;
    text-transform: uppercase;
  }

  .ec-mini-bars {
    flex: 1 1 auto;
    min-width: 0;
  }

  .ec-mini-bar {
    display: grid;
    grid-template-columns: 58px 1fr 24px;
    align-items: center;
    gap: 7px;
    margin-bottom: 5px;
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 8px;
    letter-spacing: .2px;
  }

  .ec-mini-bar span:last-child {
    color: var(--ec-ink);
    text-align: right;
  }

  .ec-mini-track {
    height: 4px;
    background: var(--ec-surface-soft);
  }

  .ec-mini-fill {
    height: 100%;
    background: var(--ec-green);
  }

  .ec-proof-caption {
    margin-top: 11px;
    color: var(--ec-muted);
    font-family: var(--ec-mono);
    font-size: 8px;
    letter-spacing: .5px;
    text-align: right;
  }

  /* ---------- 章节标题 ---------- */
  .ec-sec {
    display: grid;
    grid-template-columns: 170px minmax(0, 1fr);
    column-gap: 28px;
    row-gap: 6px;
    margin: 0 0 26px;
    padding-top: 30px;
  }

  .ec-sec-kicker {
    grid-column: 1;
    grid-row: 1 / span 2;
    padding-top: 9px;
    color: var(--ec-red);
    font-family: var(--ec-mono);
    font-size: 9px;
    font-weight: 500;
    letter-spacing: 1.4px;
    line-height: 1.5;
    text-transform: uppercase;
  }

  .ec-sec h2 {
    grid-column: 2;
    grid-row: 1;
    margin: 0;
    padding: 0;
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 38px;
    font-weight: 500;
    line-height: 1.14;
    letter-spacing: -0.8px;
  }

  .ec-sec p {
    grid-column: 2;
    grid-row: 2;
    margin: 0;
    max-width: 72ch;
    color: var(--ec-slate);
    font-size: 14px;
    line-height: 1.65;
  }

  .ec-sec--compact {
    margin-bottom: 14px;
    padding-top: 22px;
  }

  .ec-sec--compact h2 {
    font-size: 27px;
    letter-spacing: -0.4px;
  }

  /* ---------- 能力表 ---------- */
  .ec-cap-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    border-top: 2px solid var(--ec-ink);
  }

  .ec-cap {
    min-height: 258px;
    padding: 24px 26px 24px;
    border-bottom: 1px solid var(--ec-hairline);
    background: transparent;
    transition: background 160ms ease;
  }

  .ec-cap:nth-child(odd) {
    border-right: 1px solid var(--ec-hairline);
  }

  .ec-cap:hover {
    background: rgba(255, 253, 247, .6);
  }

  .ec-cap-no {
    margin-bottom: 18px;
    color: var(--ec-red);
    font-family: var(--ec-mono);
    font-size: 10px;
    letter-spacing: 1.2px;
  }

  .ec-cap h3 {
    margin: 0 0 8px;
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 24px;
    font-weight: 600;
    line-height: 1.2;
    letter-spacing: -0.3px;
  }

  .ec-cap p {
    margin: 0 0 18px;
    max-width: 34em;
    color: var(--ec-slate);
    font-size: 13px;
    line-height: 1.65;
  }

  .ec-cap-visual {
    padding-top: 14px;
    border-top: 1px solid var(--ec-hairline);
  }

  .ec-mini-pair {
    font-family: var(--ec-mono);
    font-size: 10px;
    line-height: 1.5;
  }

  .ec-mini-line {
    display: flex;
    gap: 10px;
    padding: 5px 0;
    border-bottom: 1px dotted var(--ec-hairline);
    color: var(--ec-slate);
  }

  .ec-mini-id {
    flex: 0 0 22px;
    color: var(--ec-muted);
  }

  .ec-mini-line--tgt {
    color: var(--ec-ink);
  }

  .ec-mini-tag {
    margin-left: auto;
    color: var(--ec-green-deep);
    white-space: nowrap;
  }

  .ec-cap-bar {
    display: grid;
    grid-template-columns: 72px 1fr 28px;
    align-items: center;
    gap: 9px;
    margin-bottom: 7px;
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 10px;
  }

  .ec-cap-bar span:last-child {
    color: var(--ec-ink);
    text-align: right;
  }

  .ec-cap-bar i {
    display: block;
    height: 5px;
    background: var(--ec-surface-soft);
  }

  .ec-cap-bar i b {
    display: block;
    height: 100%;
    background: var(--ec-green);
  }

  .ec-stamp-row {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }

  .ec-stamp-chip {
    padding: 4px 8px;
    border: 1px solid;
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: .3px;
    line-height: 1.4;
  }

  .ec-stamp-chip--ok { border-color: #9fbea8; color: var(--ec-green-deep); background: var(--ec-green-soft); }
  .ec-stamp-chip--warn { border-color: #dcc38d; color: #7a5514; background: var(--ec-amber-soft); }
  .ec-stamp-chip--bad { border-color: #dfb2a5; color: var(--ec-red-deep); background: var(--ec-red-soft); }
  .ec-stamp-chip--muted { border-color: var(--ec-hairline-strong); color: var(--ec-steel); background: var(--ec-surface-soft); }

  .ec-mini-table {
    width: 100%;
    border-collapse: collapse;
    font-family: var(--ec-mono);
    font-size: 9.5px;
  }

  .ec-mini-table td {
    padding: 5px 0;
    border-bottom: 1px solid var(--ec-hairline);
    color: var(--ec-steel);
  }

  .ec-mini-table td:last-child {
    color: var(--ec-ink);
    text-align: right;
  }

  /* ---------- 运行步骤 ---------- */
  .ec-steps {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    border-top: 2px solid var(--ec-ink);
  }

  .ec-step {
    padding: 22px 26px 8px 0;
    border-right: 1px solid var(--ec-hairline);
  }

  .ec-step:last-child {
    border-right: 0;
  }

  .ec-step:not(:first-child) {
    padding-left: 26px;
  }

  .ec-step-no {
    display: inline-grid;
    place-items: center;
    width: 30px;
    height: 30px;
    margin-bottom: 14px;
    border: 1px solid var(--ec-ink);
    border-radius: 50%;
    color: var(--ec-ink);
    font-family: var(--ec-mono);
    font-size: 10px;
  }

  .ec-step h3 {
    margin: 0 0 6px;
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 21px;
    font-weight: 600;
    line-height: 1.25;
  }

  .ec-step p {
    margin: 0;
    color: var(--ec-slate);
    font-size: 13px;
    line-height: 1.65;
  }

  .ec-step code {
    padding: 1px 4px;
    background: var(--ec-surface-soft);
    color: var(--ec-charcoal);
    font-family: var(--ec-mono);
    font-size: 11px;
  }

  /* ---------- 试用区 ---------- */
  .st-key-echo-settings {
    padding: 18px 22px;
    background: var(--ec-surface);
    border: 1px solid var(--ec-hairline-strong);
    border-left: 3px solid var(--ec-red);
    border-radius: 0;
    margin-bottom: 16px;
  }

  .ec-setting-label {
    margin: 0 0 3px;
    color: var(--ec-ink);
    font-family: var(--ec-mono);
    font-size: 10px;
    font-weight: 500;
    letter-spacing: 1px;
    text-transform: uppercase;
  }

  .ec-setting-copy {
    margin: 0;
    color: var(--ec-slate);
    font-size: 13px;
    line-height: 1.55;
  }

  .st-key-echo-single-input,
  .st-key-echo-batch-input {
    padding: 24px;
    background: var(--ec-surface);
    border: 1px solid var(--ec-hairline-strong);
    border-radius: 0;
    box-shadow: 8px 8px 0 rgba(28, 26, 23, .035);
  }

  .ec-result-rule {
    height: 1px;
    margin: 32px 0 4px;
    background: var(--ec-ink);
  }

  .ec-muted {
    color: var(--ec-steel) !important;
    font-size: 13px !important;
    margin: 0 !important;
  }

  .ec-note {
    padding: 12px 14px;
    border: 1px solid var(--ec-hairline);
    border-left: 3px solid var(--ec-red);
    border-radius: 0;
    background: var(--ec-surface);
    color: var(--ec-slate);
    font-size: 12px;
    line-height: 1.6;
  }

  /* ---------- 状态标签 ---------- */
  .ec-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 7px;
    border-radius: 2px;
    font-family: var(--ec-mono);
    font-size: 9px;
    font-weight: 500;
    letter-spacing: .3px;
    line-height: 1.35;
    white-space: nowrap;
  }

  .ec-badge::before {
    content: "";
    width: 5px;
    height: 5px;
    border-radius: 50%;
    background: currentColor;
    opacity: .9;
  }

  .ec-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 9px;
    border: 1px solid var(--ec-hairline-strong);
    border-radius: 2px;
    background: var(--ec-surface);
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    line-height: 1.5;
    letter-spacing: .2px;
  }

  .ec-chip strong {
    color: var(--ec-ink);
    font-weight: 600;
  }

  .ec-meta-row {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    margin: 12px 0;
  }

  .ec-alert {
    display: grid;
    grid-template-columns: 26px 1fr;
    gap: 11px;
    margin: 10px 0;
    padding: 12px 14px;
    border: 1px solid;
    border-left-width: 3px;
    border-radius: 0;
  }

  .ec-alert-mark {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: 2px;
    font-family: var(--ec-mono);
    font-size: 12px;
    font-weight: 600;
    line-height: 1;
  }

  .ec-alert-title {
    margin-bottom: 2px;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: .2px;
    line-height: 1.45;
  }

  .ec-alert-body {
    font-size: 12px;
    line-height: 1.6;
  }

  .ec-alert-body code {
    padding: 1px 4px;
    background: rgba(28, 26, 23, .06);
    font-family: var(--ec-mono);
    font-size: 11px;
  }

  .ec-alert--error {
    background: #fbf0ec;
    border-color: #dfb2a5;
    color: var(--ec-red-deep);
  }
  .ec-alert--error .ec-alert-mark { background: var(--ec-red-soft); color: var(--ec-red-deep); }

  .ec-alert--success {
    background: #eef4ed;
    border-color: #b6cbb9;
    color: var(--ec-green-deep);
  }
  .ec-alert--success .ec-alert-mark { background: var(--ec-green-soft); color: var(--ec-green-deep); }

  .ec-alert--warning {
    background: #faf3e2;
    border-color: #dcc38d;
    color: #7a5514;
  }
  .ec-alert--warning .ec-alert-mark { background: var(--ec-amber-soft); color: #7a5514; }

  .ec-alert--info {
    background: var(--ec-surface);
    border-color: var(--ec-hairline-strong);
    color: var(--ec-slate);
  }
  .ec-alert--info .ec-alert-mark { background: var(--ec-surface-soft); color: var(--ec-teal); }

  /* ---------- 结果卡 ---------- */
  .ec-score {
    position: relative;
    padding: 26px;
    border: 1px solid var(--ec-ink);
    border-radius: 0;
    background: #fffdf7;
  }

  .ec-score::after {
    content: "SCORE";
    position: absolute;
    top: 12px;
    right: 14px;
    color: var(--ec-muted);
    font-family: var(--ec-mono);
    font-size: 8px;
    letter-spacing: 1.5px;
  }

  .ec-score-kicker {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    font-weight: 500;
    letter-spacing: 1.1px;
    text-transform: uppercase;
  }

  .ec-score .num {
    margin: 8px 0 14px;
    font-family: var(--ec-serif);
    font-size: 72px;
    font-weight: 500;
    line-height: 1;
    letter-spacing: -2px;
    font-variant-numeric: tabular-nums;
  }

  .ec-score .num small {
    margin-left: 2px;
    color: var(--ec-muted);
    font-family: var(--ec-mono);
    font-size: 13px;
    font-weight: 400;
    letter-spacing: 0;
  }

  .ec-score-foot {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 9px;
  }

  .ec-score-hint {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
  }

  .ec-meter {
    margin: 14px 0;
  }

  .ec-meter-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 6px;
  }

  .ec-meter-label {
    color: var(--ec-charcoal);
    font-size: 13px;
    font-weight: 500;
  }

  .ec-meter-weight {
    margin-left: 7px;
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    font-weight: 400;
  }

  .ec-meter-score {
    color: var(--ec-ink);
    font-family: var(--ec-mono);
    font-size: 12px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }

  .ec-meter-track {
    height: 6px;
    overflow: hidden;
    border-radius: 0;
    background: var(--ec-surface-soft);
  }

  .ec-meter-fill {
    height: 100%;
    border-radius: 0;
    transition: width 180ms ease;
  }

  .ec-dist-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin: 12px 0 5px;
  }

  .ec-dist-count {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    font-variant-numeric: tabular-nums;
  }

  .ec-card {
    height: 100%;
    padding: 22px;
    border: 1px solid var(--ec-ink);
    border-radius: 0;
    background: #fffdf7;
  }

  .ec-card-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 14px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--ec-hairline);
  }

  .ec-card-head h3 {
    margin: 0;
    padding: 0;
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 19px;
    font-weight: 600;
    line-height: 1.35;
  }

  .ec-card-head span {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
  }

  /* ---------- 表格 ---------- */
  .ec-table-wrap {
    overflow-x: auto;
    border: 1px solid var(--ec-ink);
    border-radius: 0;
    background: #fffdf7;
  }

  .ec-table {
    width: 100%;
    min-width: 900px;
    border-collapse: collapse;
    font-size: 12px;
    line-height: 1.55;
  }

  .ec-table thead th {
    padding: 10px 12px;
    border-bottom: 1px solid var(--ec-ink);
    background: var(--ec-surface-soft);
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 8px;
    font-weight: 500;
    letter-spacing: .8px;
    text-align: left;
    text-transform: uppercase;
    white-space: nowrap;
  }

  .ec-table td {
    padding: 12px;
    border-bottom: 1px solid var(--ec-hairline-soft);
    color: var(--ec-charcoal);
    vertical-align: top;
  }

  .ec-table tbody tr:last-child td { border-bottom: 0; }
  .ec-table tbody tr:hover { background: rgba(250, 247, 239, .8); }

  /* ---------- Streamlit 控件 ---------- */
  .stApp [data-testid="stTextInputRootElement"],
  .stApp [data-testid="stTextAreaRootElement"],
  .stApp [data-testid="stSelectbox"] [role="group"] {
    border: 1px solid var(--ec-hairline-strong) !important;
    border-radius: 2px !important;
    background: #fffdf7 !important;
  }

  .stApp [data-testid="stTextInputRootElement"]:focus-within,
  .stApp [data-testid="stTextAreaRootElement"]:focus-within,
  .stApp [data-testid="stSelectbox"] [role="group"]:focus-within {
    border-color: var(--ec-red) !important;
    box-shadow: 0 0 0 2px rgba(195, 68, 42, .12);
  }

  .stApp [data-baseweb="input"] input,
  .stApp [data-testid="stTextInputField"],
  .stApp [data-testid="stTextAreaRootElement"] textarea,
  .stApp [data-testid="stSelectbox"] input {
    color: var(--ec-ink) !important;
    font-size: 14px;
  }

  .stApp [data-testid="stTextAreaRootElement"] textarea {
    background: transparent !important;
    line-height: 1.6;
  }

  .stApp [data-testid="stWidgetLabel"] p {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 10px;
    font-weight: 500;
    letter-spacing: .3px;
  }

  .stApp .stButton > button,
  .stApp [data-testid="stDownloadButton"] button,
  .stApp [data-testid="stFileUploader"] button {
    min-height: 42px;
    padding: 9px 18px;
    border: 1px solid var(--ec-ink);
    border-radius: 2px;
    background: transparent;
    color: var(--ec-ink);
    font-family: var(--ec-mono);
    font-size: 11px;
    font-weight: 500;
    letter-spacing: .4px;
    line-height: 1.3;
    transition: background 150ms ease, color 150ms ease,
      border-color 150ms ease;
  }

  .stApp .stButton > button:hover,
  .stApp [data-testid="stDownloadButton"] button:hover,
  .stApp [data-testid="stFileUploader"] button:hover {
    border-color: var(--ec-ink);
    background: var(--ec-ink);
    color: #faf7ef;
  }

  .stApp button[kind="primary"],
  .stApp [data-testid="stBaseButton-primary"] {
    border-color: var(--ec-ink) !important;
    background: var(--ec-ink) !important;
    color: #faf7ef !important;
  }

  .stApp button[kind="primary"]:hover,
  .stApp [data-testid="stBaseButton-primary"]:hover {
    border-color: var(--ec-red) !important;
    background: var(--ec-red) !important;
    color: #ffffff !important;
  }

  .stApp button:focus-visible,
  .stApp [data-testid="stDownloadButton"] button:focus-visible {
    outline: 2px solid var(--ec-red);
    outline-offset: 2px;
    box-shadow: none;
  }

  .st-key-run_single button,
  .st-key-run_batch button {
    min-width: 190px;
    min-height: 46px;
    padding: 11px 24px;
    font-size: 12px;
  }

  .st-key-load_example button {
    min-height: 36px;
    padding: 6px 14px;
    font-size: 10px;
  }

  .stApp [data-testid="stCheckbox"] label p {
    color: var(--ec-ink);
    font-size: 14px;
    font-weight: 600;
  }

  .stApp [data-testid="stCheckbox"] label > div:first-of-type {
    display: grid;
    place-items: center;
    width: 17px;
    height: 17px;
    border: 1.5px solid var(--ec-hairline-strong);
    border-radius: 2px;
    background: #fffdf7;
  }

  .stApp [data-testid="stCheckbox"][data-selected="true"] label > div:first-of-type {
    border-color: var(--ec-ink) !important;
    background: var(--ec-ink) !important;
  }

  .stApp [data-testid="stCheckbox"] svg {
    width: 11px;
    height: 11px;
  }

  .stApp [data-testid="stCheckbox"] svg polyline {
    fill: none;
    stroke: #faf7ef !important;
    stroke-width: 2.2;
  }

  .stApp [data-testid="stCheckbox"] label:focus-within > div:first-of-type {
    box-shadow: 0 0 0 2px rgba(195, 68, 42, .18);
  }

  .stApp [data-testid="stCaptionContainer"] p {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: .3px;
    line-height: 1.5;
  }

  .stApp [data-testid="stTabs"] [role="tablist"] {
    width: 100% !important;
    gap: 0;
    padding: 0;
    border: 0 !important;
    border-bottom: 1px solid var(--ec-ink) !important;
    border-radius: 0;
    background: transparent;
    box-shadow: none;
  }

  .stApp [data-testid="stTab"] {
    min-height: 44px;
    margin-right: 28px;
    padding: 10px 2px;
    border: 0 !important;
    border-radius: 0;
    background: transparent;
    color: var(--ec-steel);
    cursor: pointer;
    transition: color 150ms ease, box-shadow 150ms ease;
  }

  .stApp [data-testid="stTab"] p {
    margin: 0 !important;
    color: inherit !important;
    font-family: var(--ec-mono) !important;
    font-size: 11px !important;
    font-weight: 500 !important;
    letter-spacing: .6px !important;
    text-transform: uppercase;
  }

  .stApp [data-testid="stTab"]:hover {
    background: transparent !important;
    color: var(--ec-red) !important;
  }

  .stApp [data-testid="stTab"][aria-selected="true"] {
    background: transparent !important;
    color: var(--ec-ink) !important;
    box-shadow: inset 0 -3px 0 var(--ec-red);
  }

  .stApp [data-testid="stTab"][aria-selected="true"]:hover {
    background: transparent !important;
    color: var(--ec-ink) !important;
  }

  .stApp [data-testid="stTab"] .react-aria-SelectionIndicator {
    display: none !important;
  }

  .stApp [data-testid="stTabPanel"] {
    padding-top: 26px;
  }

  .stApp [data-testid="stExpander"] details {
    overflow: hidden;
    border: 1px solid var(--ec-hairline-strong);
    border-radius: 0;
    background: var(--ec-surface);
  }

  .stApp [data-testid="stExpander"] summary {
    padding: 13px 16px;
    color: var(--ec-ink);
    font-family: var(--ec-mono);
    font-size: 10px;
    font-weight: 500;
    letter-spacing: .4px;
  }

  .stApp [data-testid="stExpander"] summary:hover {
    background: var(--ec-surface-soft);
  }

  .stApp [data-testid="stFileUploaderDropzone"] {
    padding: 26px;
    border: 1px dashed var(--ec-hairline-strong);
    border-radius: 2px;
    background: var(--ec-surface);
  }

  .stApp [data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--ec-red);
    background: #fbf0ec;
  }

  .stApp [data-testid="stMetric"] {
    padding: 20px 22px;
    border: 1px solid var(--ec-ink);
    border-radius: 0;
    background: #fffdf7;
  }

  .stApp [data-testid="stMetricLabel"] p {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: .6px;
    text-transform: uppercase;
  }

  .stApp [data-testid="stMetricValue"] {
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 40px;
    font-weight: 500;
    letter-spacing: -1px;
    font-variant-numeric: tabular-nums;
  }

  .stApp [data-testid="stDataFrame"] {
    overflow: hidden;
    border: 1px solid var(--ec-ink);
    border-radius: 0;
  }

  .stApp [data-testid="stSpinner"] p {
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 10px;
  }

  /* ---------- 侧边栏 ---------- */
  .ec-side-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding-bottom: 20px;
    margin-bottom: 22px;
    border-bottom: 2px solid var(--ec-ink);
  }

  .ec-side-mark {
    display: grid;
    place-items: center;
    width: 38px;
    height: 38px;
    border-radius: 0;
    background: var(--ec-ink);
    color: #faf7ef;
    font-family: var(--ec-serif);
    font-size: 19px;
    font-weight: 600;
  }

  .ec-side-name {
    color: var(--ec-ink);
    font-family: var(--ec-serif);
    font-size: 19px;
    font-weight: 600;
    line-height: 1.1;
  }

  .ec-side-sub {
    margin-top: 3px;
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 8px;
    font-weight: 500;
    letter-spacing: 1px;
    text-transform: uppercase;
  }

  .ec-side-copy {
    margin: 0 0 22px !important;
    color: var(--ec-slate) !important;
    font-size: 13px !important;
    line-height: 1.65 !important;
  }

  .ec-side-label {
    margin: 0 0 10px;
    color: var(--ec-red);
    font-family: var(--ec-mono);
    font-size: 9px;
    font-weight: 500;
    letter-spacing: 1.2px;
    text-transform: uppercase;
  }

  .ec-weight-row {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    margin: 10px 0 5px;
    color: var(--ec-charcoal);
    font-size: 12px;
  }

  .ec-weight-row strong {
    color: var(--ec-ink);
    font-family: var(--ec-mono);
    font-size: 10px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }

  .ec-weight-track {
    height: 3px;
    margin-bottom: 10px;
    overflow: hidden;
    border-radius: 0;
    background: var(--ec-hairline);
  }

  .ec-weight-fill {
    height: 100%;
    border-radius: 0;
    background: var(--ec-ink);
  }

  .ec-legend-row {
    display: flex;
    align-items: flex-start;
    gap: 9px;
    padding: 7px 0;
    border-bottom: 1px dotted var(--ec-hairline);
    color: var(--ec-steel);
    font-size: 11px;
    line-height: 1.5;
  }

  .ec-legend-row:last-child { border-bottom: 0; }
  .ec-legend-row .ec-badge { flex: 0 0 auto; margin-top: 1px; }

  .ec-side-jump {
    display: inline-block;
    margin-top: 18px;
    padding-bottom: 3px;
    border-bottom: 1px solid var(--ec-red);
    color: var(--ec-red) !important;
    font-family: var(--ec-mono);
    font-size: 10px;
    letter-spacing: .5px;
    text-decoration: none !important;
  }

  .ec-side-jump:hover {
    background: var(--ec-red);
    color: #ffffff !important;
  }

  .ec-footer {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 12px 24px;
    margin-top: 54px;
    padding-top: 14px;
    border-top: 1px solid var(--ec-ink);
    color: var(--ec-steel);
    font-family: var(--ec-mono);
    font-size: 9px;
    letter-spacing: .4px;
    line-height: 1.6;
  }

  .ec-side-key {
    margin: 0;
    color: var(--ec-slate);
    font-size: 11px;
    line-height: 1.7;
  }

  .ec-side-note {
    margin-top: 22px;
    padding: 12px 14px;
    border: 1px solid var(--ec-hairline-strong);
    border-left: 3px solid var(--ec-red);
    border-radius: 0;
    background: #f8f4ea;
    color: var(--ec-slate);
    font-size: 11px;
    line-height: 1.6;
  }

  @media (max-width: 1100px) {
    .st-key-echo-hero h1.ec-hero-title { font-size: 50px; }
    .ec-proof-src { font-size: 13px; }
    .ec-proof-tgt { font-size: 12px; }
    .ec-proof { padding: 16px; }
  }

  @media (max-width: 980px) {
    .st-key-echo-hero [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
    .st-key-echo-hero [data-testid="stColumn"] {
      width: 100% !important;
      flex: 1 1 100% !important;
    }
    .ec-proof-wrap { padding: 24px 0 0; }
  }

  @media (max-width: 900px) {
    [data-testid="stMainBlockContainer"],
    .block-container { padding: 18px 22px 56px; }
    .st-key-echo-hero { padding: 32px 0 36px 22px; }
    .st-key-echo-hero h1.ec-hero-title { font-size: 42px; letter-spacing: -1px; }
    .ec-masthead { grid-template-columns: 1fr auto; }
    .ec-nav { display: none; }
    .ec-sec { grid-template-columns: 1fr; row-gap: 4px; }
    .ec-sec-kicker, .ec-sec h2, .ec-sec p { grid-column: 1; grid-row: auto; }
    .ec-sec-kicker { padding-top: 0; }
    .ec-sec h2 { font-size: 31px; }
    .ec-cap { min-height: 0; }
  }

  @media (max-width: 640px) {
    .ec-masthead { grid-template-columns: 1fr; gap: 10px; }
    .ec-edition { text-align: left; }
    .st-key-echo-hero { padding: 26px 0 30px 18px; box-shadow: inset 2px 0 0 var(--ec-red); }
    .st-key-echo-hero h1.ec-hero-title { font-size: 34px; letter-spacing: -.8px; }
    .ec-hero-lead { font-size: 15px !important; }
    .ec-proof { transform: none; box-shadow: 6px 6px 0 rgba(28, 26, 23, .07); }
    .ec-proof-wrap { padding: 18px 0 0; }
    .ec-cap-grid { grid-template-columns: 1fr; }
    .ec-cap:nth-child(odd) { border-right: 0; }
    .ec-steps { grid-template-columns: 1fr; }
    .ec-step, .ec-step:not(:first-child) { padding: 18px 0; border-right: 0; border-bottom: 1px solid var(--ec-hairline); }
    .ec-step:last-child { border-bottom: 0; }
    .st-key-echo-single-input,
    .st-key-echo-batch-input,
    .st-key-echo-settings { padding: 16px; }
    .ec-sec h2 { font-size: 27px; }
    .ec-hero-meta span { padding: 0 9px; }
  }

  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
      transition-duration: .01ms !important;
      animation-duration: .01ms !important;
      animation-iteration-count: 1 !important;
    }
  }
</style>

"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ============================================================
# 3. 小工具函数：把结果里的数字 / 状态变成好看的展示
# ============================================================


def _score_text(value) -> str:
    """分数统一显示为两位小数；没有证据时写「未评估」，不拿 0 分冒充。"""
    if value is None:
        return "未评估"
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return "未评估"


def _to_ratio(value) -> float:
    """0-100 的分数转成 0-1，给进度条用。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(v / 100.0, 1.0))


def _grade(score) -> tuple[str, str, str]:
    """按综合分给一个等级、前景色和浅底色。"""
    if score is None:
        return "未评估", "#575146", "#ebe5d9"
    v = float(score)
    if v >= 85:
        return "优秀", "#234f3b", "#dce8de"
    if v >= 70:
        return "良好", "#35586c", "#e1e9ee"
    if v >= 55:
        return "一般", "#7a5514", "#f3e6c9"
    return "偏低", "#8e2f1d", "#f3ddd6"


def _status(status: str) -> dict:
    return STATUS_META.get(status, STATUS_META["needs_review"])


def _badge(status: str) -> str:
    """把英文状态渲染成浅底胶囊标签。未知状态一律当「需复核」。"""
    meta = _status(status)
    return (
        f'<span class="ec-badge" style="background:{meta["bg"]};color:{meta["fg"]}">'
        f"{html.escape(meta['label'])}</span>"
    )


def _bar_row(label: str, score, weight: float = None, color: str = "#00684a") -> str:
    """一维分数条：左边名称，中间进度条，右边分数。"""
    ratio = _to_ratio(score)
    weight_text = f"权重 {weight * 100:.0f}%" if weight is not None else ""
    weight_html = f'<span class="ec-meter-weight">{weight_text}</span>' if weight_text else ""
    return f"""
    <div class="ec-meter">
      <div class="ec-meter-head">
        <span class="ec-meter-label">{html.escape(label)}{weight_html}</span>
        <span class="ec-meter-score">{_score_text(score)}</span>
      </div>
      <div class="ec-meter-track">
        <div class="ec-meter-fill" style="width:{ratio * 100:.1f}%;background:{color}"></div>
      </div>
    </div>
    """


def _escaped(value) -> str:
    """往 HTML 表格里塞文本前先转义，防止译文里的尖括号破坏页面。"""
    text = "" if value is None else str(value)
    return html.escape(text).replace("\n", "<br>")


def _alert(kind: str, title: str, body: str = "") -> None:
    """统一的提示条。body 需先由调用方转义。"""
    marks = {"error": "!", "warning": "!", "success": "✓", "info": "i"}
    mark = marks.get(kind, "i")
    st.markdown(
        f'<div class="ec-alert ec-alert--{kind}" role="alert">'
        f'<div class="ec-alert-mark">{mark}</div>'
        f'<div><div class="ec-alert-title">{html.escape(title)}</div>'
        f'<div class="ec-alert-body">{body}</div></div></div>',
        unsafe_allow_html=True,
    )


def _section_header(kicker: str, title: str, description: str = "", *, compact: bool = False) -> None:
    klass = "ec-sec ec-sec--compact" if compact else "ec-sec"
    desc = f"<p>{html.escape(description)}</p>" if description else ""
    st.markdown(
        f'<div class="{klass}">'
        f'<div class="ec-sec-kicker">{html.escape(kicker)}</div>'
        f"<h2>{html.escape(title)}</h2>{desc}</div>",
        unsafe_allow_html=True,
    )


# ============================================================
# 4. 侧边栏：方法说明 + 图例（答辩时评委常问这两块）
# ============================================================

_weight_rows = [
    ("核心主张保留度", 35),
    ("事实细节一致度", 30),
    ("立场与语气一致度", 20),
    ("来源与证据可追溯性", 15),
]
_weights_html = "".join(
    f'<div class="ec-weight-row"><span>{label}</span><strong>{weight}%</strong></div>'
    f'<div class="ec-weight-track"><div class="ec-weight-fill" style="width:{weight}%"></div></div>'
    for label, weight in _weight_rows
)
_sidebar_html = f"""
<div class="ec-side-label">Margin notes / 方法边注</div>
<p class="ec-side-copy">一次检验看四件事：主张有没有保留、细节是否一致、
立场语气是否偏移、来源还能不能追溯。</p>
<div class="ec-side-label">四维评分</div>
{_weights_html}
<div class="ec-side-label" style="margin-top:24px">状态读法</div>
<p class="ec-side-key">绿＝保留　琥珀＝弱化<br>红＝遗漏 / 矛盾<br>灰＝需复核</p>
<a class="ec-side-jump" href="#try">开始试用 →</a>
"""
with st.sidebar:
    st.markdown(_sidebar_html, unsafe_allow_html=True)

# ============================================================
# 5. 报头、首屏、能力与运行方式
# ============================================================

llm_ready = is_available()
_llm_state = "MODEL READY" if llm_ready else "SAFE MODE"
_llm_class = "ec-live" if llm_ready else "ec-live ec-live--off"

st.markdown(
    f"""
    <header class="ec-masthead" id="top">
      <a class="ec-brand" href="#top">Echoes<em>.</em>
        <span>Cross-lingual fidelity desk</span></a>
      <nav class="ec-nav">
        <a href="#capabilities">能查出什么</a>
        <a href="#method">怎么运行</a>
        <a href="#try">开始试用</a>
      </nav>
      <div class="ec-edition">Specimen 026 · 2026<br>
        <span class="{_llm_class}">{_llm_state}</span></div>
    </header>
    """,
    unsafe_allow_html=True,
)

_PROOF_HTML = """
<div class="ec-proof-wrap">
  <div class="ec-proof">
    <div class="ec-proof-head"><span>Proof / 026</span><span>EN → ZH</span></div>
    <div class="ec-proof-pair">
      <div class="ec-proof-label">原文 · S1</div>
      <p class="ec-proof-src">It's not just you — recent research showed
        <mark>nature can regulate our sense of time</mark>.</p>
      <div class="ec-proof-label">译文 · T1</div>
      <p class="ec-proof-tgt">不仅仅是你，最近的研究表明，大自然可以调节我们的时间感。</p>
      <div class="ec-mark ec-mark--ok"><span>✓ 完整保留</span><b>置信度 0.99</b></div>
    </div>
    <div class="ec-proof-pair">
      <div class="ec-proof-label">原文 · S2</div>
      <p class="ec-proof-src">The effect
        <span class="ec-circle">may be permanent</span>.</p>
      <div class="ec-proof-label">译文 · T2</div>
      <p class="ec-proof-tgt ec-proof-tgt--bad">该研究证实这种影响是永久的。</p>
      <div class="ec-mark ec-mark--bad"><span>✗ 矛盾</span><b>原文只说「可能」</b></div>
    </div>
    <div class="ec-proof-foot">
      <div class="ec-stamp"><b>77.6</b><small>/ 100</small><span>部分走样</span></div>
      <div class="ec-mini-bars">
        <div class="ec-mini-bar"><span>主张保留</span>
          <div class="ec-mini-track"><div class="ec-mini-fill" style="width:75%"></div></div>
          <span>75</span></div>
        <div class="ec-mini-bar"><span>细节一致</span>
          <div class="ec-mini-track"><div class="ec-mini-fill" style="width:76.5%"></div></div>
          <span>76.5</span></div>
        <div class="ec-mini-bar"><span>立场语气</span>
          <div class="ec-mini-track"><div class="ec-mini-fill" style="width:74.5%"></div></div>
          <span>74.5</span></div>
        <div class="ec-mini-bar"><span>可追溯</span>
          <div class="ec-mini-track"><div class="ec-mini-fill" style="width:90%"></div></div>
          <span>90</span></div>
      </div>
    </div>
    <div class="ec-proof-caption">示意数据 · 展示输出结构，不是真实评分</div>
  </div>
</div>
"""

with st.container(key="echo-hero"):
    hero_left, hero_right = st.columns([1.3, 1.05], gap="large")
    with hero_left:
        st.markdown(
            '<div class="ec-kicker">Specimen 026 · EN → ZH · 传播校验</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<h1 class="ec-hero-title">译文哪里走了样，<br>'
            '<em>逐条</em>标给你看。</h1>',
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <p class="ec-hero-lead">Echoes 把原文和译文拆成一条条事实主张，逐条对齐，
            用四维评分和七种状态标出保留、弱化、增添与矛盾。为要发布产品文档、
            README 和更新日志的独立开发者准备。</p>
            <div class="ec-hero-actions">
              <a class="ec-btn ec-btn--primary" href="#try">用示例文本试用 <span>↓</span></a>
              <a class="ec-btn ec-btn--ghost" href="#capabilities">先看它能标出什么</a>
            </div>
            <div class="ec-hero-meta">
              <span>无需安装</span><span>兼容 OpenAI 协议</span>
              <span>单篇 / CSV 批量</span><span>未配置密钥也能打开</span>
            </div>
            <p class="ec-hero-caveat">只比较两段文本之间的信息保真度，不判断原文主张本身是否真实。</p>
            """,
            unsafe_allow_html=True,
        )
    with hero_right:
        st.markdown(_PROOF_HTML, unsafe_allow_html=True)

# ---------- 能力 ----------
st.markdown('<div id="capabilities" class="ec-anchor"></div>', unsafe_allow_html=True)
_section_header(
    "01 / 产品能力",
    "不是笼统的「翻译好不好」，而是每条主张去了哪里。",
    "首页直接给出你能拿到的证据：主张级对齐、四维加权、七种状态和批量导出。",
)
st.markdown(
    """
    <div class="ec-cap-grid">
      <article class="ec-cap">
        <div class="ec-cap-no">A / ALIGN</div>
        <h3>主张级对齐</h3>
        <p>先把两段文本拆成原子主张，再一条条配对。看得到哪句保留、哪句只留了一半、哪句是译文自己加的。</p>
        <div class="ec-cap-visual ec-mini-pair">
          <div class="ec-mini-line"><span class="ec-mini-id">S1</span>
            <span>nature can regulate our sense of time</span></div>
          <div class="ec-mini-line ec-mini-line--tgt"><span class="ec-mini-id">T1</span>
            <span>大自然可以调节我们的时间感</span><span class="ec-mini-tag">✓ 保留</span></div>
        </div>
      </article>
      <article class="ec-cap">
        <div class="ec-cap-no">B / SCORE</div>
        <h3>四维加权评分</h3>
        <p>核心主张 35%、事实细节 30%、立场语气 20%、来源可追溯 15%。没有证据的维度不计分，其余重新归一化。</p>
        <div class="ec-cap-visual">
          <div class="ec-cap-bar"><span>主张 35%</span><i><b style="width:75%"></b></i><span>75</span></div>
          <div class="ec-cap-bar"><span>细节 30%</span><i><b style="width:76.5%"></b></i><span>76.5</span></div>
          <div class="ec-cap-bar"><span>语气 20%</span><i><b style="width:74.5%"></b></i><span>74.5</span></div>
          <div class="ec-cap-bar"><span>来源 15%</span><i><b style="width:90%"></b></i><span>90</span></div>
        </div>
      </article>
      <article class="ec-cap">
        <div class="ec-cap-no">C / STATUS</div>
        <h3>七种状态，一眼定位问题</h3>
        <p>完整保留、部分保留、遗漏、增添、矛盾、语气变化、需复核。无法判断时明确写「需复核」，不拿 0 分冒充模型判断。</p>
        <div class="ec-cap-visual ec-stamp-row">
          <span class="ec-stamp-chip ec-stamp-chip--ok">完整保留</span>
          <span class="ec-stamp-chip ec-stamp-chip--warn">部分保留</span>
          <span class="ec-stamp-chip ec-stamp-chip--bad">遗漏</span>
          <span class="ec-stamp-chip ec-stamp-chip--muted">增添</span>
          <span class="ec-stamp-chip ec-stamp-chip--bad">矛盾</span>
          <span class="ec-stamp-chip ec-stamp-chip--warn">语气变化</span>
          <span class="ec-stamp-chip ec-stamp-chip--muted">需复核</span>
        </div>
      </article>
      <article class="ec-cap">
        <div class="ec-cap-no">D / BATCH</div>
        <h3>批量与导出</h3>
        <p>上传含 <code>source_text</code> / <code>translated_text</code> 的 CSV，一次跑完整个发布批次，输出分布统计、逐样本分数和 JSON。</p>
        <div class="ec-cap-visual">
          <table class="ec-mini-table">
            <tr><td>source_text</td><td>原文</td></tr>
            <tr><td>translated_text</td><td>译文</td></tr>
            <tr><td>overall_score</td><td>77.6</td></tr>
            <tr><td>export</td><td>Markdown / JSON</td></tr>
          </table>
        </div>
      </article>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------- 运行方式 ----------
st.markdown('<div id="method" class="ec-anchor"></div>', unsafe_allow_html=True)
_section_header(
    "02 / 运行方式",
    "三段，跑完一次检验。",
    "不训练模型，不建索引；一次请求内完成抽取、对齐和评分，结果始终可以退回人工复核。",
)
st.markdown(
    """
    <div class="ec-steps">
      <div class="ec-step">
        <div class="ec-step-no">01</div>
        <h3>粘贴或上传</h3>
        <p>单篇输入两段文本；批量上传含 <code>source_text</code> 和
        <code>translated_text</code> 两列的 CSV。</p>
      </div>
      <div class="ec-step">
        <div class="ec-step-no">02</div>
        <h3>抽取并逐条对齐</h3>
        <p>默认跑两轮对齐降低随机波动；状态或分数不一致时，结果会明确标为「不稳定」。</p>
      </div>
      <div class="ec-step">
        <div class="ec-step-no">03</div>
        <h3>复核证据并导出</h3>
        <p>综合分、四维条和逐条明细一起看；可下载 Markdown 报告或完整 JSON。</p>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------- 试用 ----------
st.markdown('<div id="try" class="ec-anchor"></div>', unsafe_allow_html=True)
_section_header(
    "03 / 开始试用",
    "把一段原文和译文放进来。",
    "先用示例文本跑一遍，再看批量。没有配置模型密钥也能打开，只是会走「需复核」的安全降级。",
)

if not llm_ready:
    _alert(
        "warning",
        "未检测到模型密钥",
        "抽取会降级为按标点分句，对齐结果整篇标记「需复核」，不会输出自动评分。"
        "这是刻意设计的安全降级，不是程序出错。"
        "如需完整体验，请在仓库根目录配置 <code>.env</code> 后重启。",
    )

with st.container(key="echo-settings"):
    setting_left, setting_right = st.columns([3.2, 1], gap="large")
    with setting_left:
        st.markdown(
            '<div class="ec-setting-label">Config / 运行模式</div>'
            '<p class="ec-setting-copy">单篇与批量共用这个开关；关闭后只做分句演示，'
            "不产生自动评分。</p>",
            unsafe_allow_html=True,
        )
    with setting_right:
        use_llm = st.checkbox("使用模型分析", value=llm_ready)

# ============================================================
# 6. 结果展示区（单篇用）
# ============================================================


def _render_result(result: dict) -> None:
    """渲染一篇分析的结果：总分卡片 → 四维条 → 对齐明细 → 报告。"""
    evaluation = result.get("evaluation", {})
    overall = evaluation.get("overall_score")
    grade, grade_fg, grade_bg = _grade(overall)
    dimensions = evaluation.get("dimensions", {})

    st.markdown('<div class="ec-result-rule"></div>', unsafe_allow_html=True)
    _section_header(
        "RESULT / 单篇结果",
        "保真度评估",
        "综合分衡量两段文本之间的信息保真度，不替代人工判断。",
    )

    # --- 综合分 + 降级提示 ---
    left, right = st.columns([1, 1.7], gap="large")
    with left:
        score_html = _score_text(overall)
        show_denom = score_html != "未评估"
        denom_html = "<small>/ 100</small>" if show_denom else ""
        st.markdown(
            f"""<div class="ec-score">
              <div class="ec-score-kicker">综合保真度 / 0–100</div>
              <div class="num" style="color:{grade_fg}">{html.escape(score_html)}
                {denom_html}</div>
              <div class="ec-score-foot">
                <span class="ec-badge" style="background:{grade_bg};color:{grade_fg}">
                  {html.escape(grade)}</span>
                <span class="ec-score-hint">四维加权得分</span>
              </div>
            </div>""",
            unsafe_allow_html=True,
        )
    with right:
        if result.get("degraded"):
            reasons = "；".join(result.get("degraded_reasons") or []) or "存在降级"
            _alert("error", "本次结果整篇退回人工复核", _escaped(reasons))
        else:
            _alert(
                "success",
                "本次分析完成了自动对齐与评分",
                "结果可用于演示，但仍应结合原文逐条核对。",
            )
        if result.get("unstable"):
            stability = result.get("stability") or {}
            body = (
                f"本次运行 {stability.get('attempted') or stability.get('runs') or '多'} 轮，"
                f"状态变化 {stability.get('status_changes', '?')} 处，"
                f"分数变化 {stability.get('score_changes', '?')} 处。"
                "以下分数为聚合值，建议逐条复核。"
            )
            _alert("warning", "多轮对齐结果不一致", _escaped(body))

        method = result.get("alignment_method") or "未记录"
        weight = evaluation.get("evaluated_weight") or 0
        st.markdown(
            '<div class="ec-meta-row">'
            f'<span class="ec-chip">对齐方式 <strong>{_escaped(method)}</strong></span>'
            f'<span class="ec-chip">评估权重覆盖 <strong>{weight * 100:.0f}%</strong></span>'
            "</div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="ec-note">分数衡量的是两段文本之间的信息保真度，'
            "不代表原文主张为真，也不替代人工判断。</div>",
            unsafe_allow_html=True,
        )

    # --- 四维得分 ---
    _section_header(
        "DIMENSIONS / 评分维度",
        "四维得分",
        "缺少证据的维度不计分，其余维度重新归一化。",
        compact=True,
    )
    meter_colors = ["#2f6b4f", "#5d8a6f", "#35586c", "#786f60"]
    bars = "".join(
        _bar_row(
            item.get("label", key),
            item.get("score"),
            item.get("weight"),
            meter_colors[i % len(meter_colors)],
        )
        for i, (key, item) in enumerate(dimensions.items())
    )
    st.markdown(bars, unsafe_allow_html=True)

    # --- 对齐明细 ---
    _section_header(
        "ALIGNMENT / 对齐明细",
        "逐条对齐",
        "每一行对应一组原文与译文主张；无法判断的项目明确标为「需复核」。",
        compact=True,
    )
    source_texts = {c.get("id"): c.get("text", "") for c in result.get("source_claims", [])}
    target_texts = {c.get("id"): c.get("text", "") for c in result.get("target_claims", [])}
    rows = []
    for item in result.get("alignments", []):
        rows.append(
            "<tr>"
            f"<td>{_escaped(source_texts.get(item.get('source_id'), '—'))}</td>"
            f"<td>{_escaped(target_texts.get(item.get('target_id'), '—'))}</td>"
            f"<td>{_badge(item.get('status', 'needs_review'))}</td>"
            f"<td>{_score_text(item.get('confidence'))}</td>"
            f"<td>{_score_text(item.get('detail_score'))}</td>"
            f"<td>{_score_text(item.get('tone_score'))}</td>"
            f"<td>{_escaped(item.get('reason'))}</td>"
            "</tr>"
        )
    if rows:
        st.markdown(
            '<div class="ec-table-wrap"><table class="ec-table" aria-label="逐条对齐明细">'
            "<thead><tr>"
            "<th>原文主张</th><th>译文主张</th><th>状态</th>"
            "<th>置信度</th><th>细节 (0–1)</th><th>语气 (0–1)</th><th>判断理由</th>"
            "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>",
            unsafe_allow_html=True,
        )
    else:
        _alert("info", "没有可展示的对齐明细")

    # --- 报告 ---
    _section_header("EXPORT / 导出", "报告", compact=True)
    markdown = result.get("report_markdown", "")
    st.download_button(
        "下载 Markdown 报告",
        data=markdown.encode("utf-8"),
        file_name="echoes_report.md",
        mime="text/markdown",
    )
    with st.expander("查看完整报告"):
        st.markdown(markdown)


# ============================================================
# 7. 页签一：单篇分析
# ============================================================

tab_single, tab_batch = st.tabs(["单篇分析", "CSV 批量"])

with tab_single:
    _section_header(
        "SINGLE / 单篇输入",
        "原文与译文",
        "输入一段原文和它的译文，逐条查看信息保留情况。",
    )
    single_result = None
    with st.container(key="echo-single-input"):
        if st.button("载入示例文本", key="load_example"):
            st.session_state["example_loaded"] = True

        meta_cols = st.columns([1.1, 1.4, 0.8, 0.8], gap="medium")
        with meta_cols[0]:
            source_title = st.text_input("原文标题（可选）")
        with meta_cols[1]:
            source_url = st.text_input("原文链接（可选）")
        with meta_cols[2]:
            source_language = st.selectbox("原文语言", LANGUAGE_OPTIONS, index=0)
        with meta_cols[3]:
            target_language = st.selectbox("译文语言", LANGUAGE_OPTIONS, index=0)

        default_source = EXAMPLE_SOURCE if st.session_state.get("example_loaded") else ""
        default_target = EXAMPLE_TARGET if st.session_state.get("example_loaded") else ""
        text_cols = st.columns(2, gap="large")
        with text_cols[0]:
            source_text = st.text_area("原文", value=default_source, height=170)
        with text_cols[1]:
            translated_text = st.text_area("译文", value=default_target, height=170)

        if st.button("开始分析", type="primary", key="run_single"):
            if not source_text.strip() or not translated_text.strip():
                _alert("error", "原文和译文都不能为空")
            else:
                with st.spinner("正在抽取主张、逐条对齐并评分…"):
                    try:
                        single_result = analyze_pair(
                            source_text,
                            translated_text,
                            source_title=source_title,
                            source_url=source_url,
                            source_language=None if source_language == VALUE_NONE else source_language,
                            target_language=None if target_language == VALUE_NONE else target_language,
                            use_llm=use_llm,
                        )
                    except Exception as exc:
                        _alert("error", "分析失败", _escaped(exc))

    if single_result is not None:
        _render_result(single_result)

# ============================================================
# 8. 页签二：CSV 批量 + 统计可视化
# ============================================================


def _render_batch_results(results: list[dict]) -> None:
    st.markdown('<div class="ec-result-rule"></div>', unsafe_allow_html=True)
    _section_header(
        "BATCH / 批量结果",
        "统计概览",
        "先看整体分布，再下钻到单个样本。",
    )

    # 统计一：各对齐状态出现次数；统计二：维度均分；统计三：样本分。
    status_counts = Counter()
    dimension_sums = Counter()
    dimension_n = Counter()
    overall_values = []

    for item in results:
        evaluation = item.get("evaluation", {})
        for status, count in (evaluation.get("counts") or {}).items():
            status_counts[status] += count
        for key, dim in (evaluation.get("dimensions") or {}).items():
            score = dim.get("score")
            if score is not None:
                dlabel = dim.get("label", key)
                dimension_sums[dlabel] += float(score)
                dimension_n[dlabel] += 1
        if evaluation.get("overall_score") is not None:
            overall_values.append(float(evaluation["overall_score"]))

    col_a, col_b = st.columns(2, gap="large")
    with col_a:
        if status_counts:
            total = sum(status_counts.values())
            dist_rows = []
            for status, count in status_counts.most_common():
                meta = _status(status)
                pct = count / total * 100
                dist_rows.append(
                    '<div class="ec-dist-row">'
                    f'{_badge(status)}'
                    f'<span class="ec-dist-count">{count} 条 · {pct:.0f}%</span>'
                    "</div>"
                    '<div class="ec-meter-track">'
                    f'<div class="ec-meter-fill" style="width:{pct:.1f}%;'
                    f'background:{meta["bar"]}"></div></div>'
                )
            dist_body = "".join(dist_rows)
            dist_meta = f"{total} 条判断"
        else:
            dist_body = '<p class="ec-muted">没有状态统计。</p>'
            dist_meta = "暂无数据"
        st.markdown(
            '<div class="ec-card"><div class="ec-card-head">'
            f"<h3>对齐状态分布</h3><span>{dist_meta}</span></div>"
            f"{dist_body}</div>",
            unsafe_allow_html=True,
        )

    with col_b:
        if dimension_sums:
            meter_colors = ["#2f6b4f", "#5d8a6f", "#35586c", "#786f60"]
            avg_body = "".join(
                _bar_row(
                    dlabel,
                    total / dimension_n[dlabel],
                    color=meter_colors[i % len(meter_colors)],
                )
                for i, (dlabel, total) in enumerate(dimension_sums.items())
            )
            avg_meta = f"{len(dimension_sums)} 个维度"
        else:
            avg_body = '<p class="ec-muted">没有可用的维度分数（可能全部降级）。</p>'
            avg_meta = "暂无数据"
        st.markdown(
            '<div class="ec-card"><div class="ec-card-head">'
            f"<h3>各维度平均分</h3><span>{avg_meta}</span></div>"
            f"{avg_body}</div>",
            unsafe_allow_html=True,
        )

    if overall_values:
        st.metric(
            "样本平均综合分",
            f"{sum(overall_values) / len(overall_values):.2f}",
            help=f"基于 {len(overall_values)} 条有评分的样本",
        )

    _section_header(
        "SAMPLES / 样本明细",
        "逐样本结果",
        "降级与不稳定状态会直接标在表格里，便于定位需要复核的样本。",
        compact=True,
    )
    st.dataframe(
        [
            {
                "样本": item.get("sample_id"),
                "综合分": _score_text(item.get("evaluation", {}).get("overall_score")),
                "降级": "是" if item.get("degraded") else "否",
                "不稳定": "是" if item.get("unstable") else "否",
                "原因": "；".join(
                    list(item.get("degraded_reasons") or [])
                    + (["多轮对齐结果不一致"] if item.get("unstable") else [])
                ),
            }
            for item in results
        ],
        width="stretch",
        hide_index=True,
    )
    payload = json.dumps(results, ensure_ascii=False, indent=2)
    st.download_button(
        "下载 JSON 结果",
        data=payload.encode("utf-8"),
        file_name="echoes_batch.json",
        mime="application/json",
    )


with tab_batch:
    _section_header(
        "BATCH / 批量输入",
        "上传 CSV",
        "上传含 source_text 和 translated_text 两列的 CSV，批量分析后直接看到分布统计和逐样本分数。",
    )
    batch_results = []
    with st.container(key="echo-batch-input"):
        uploaded = st.file_uploader("上传 CSV", type=["csv"])

        if uploaded is not None:
            try:
                text = uploaded.getvalue().decode("utf-8-sig")
                rows = list(csv.DictReader(io.StringIO(text)))
            except Exception as exc:
                _alert("error", "CSV 读取失败", _escaped(exc))
                rows = []

            if rows:
                st.caption(f"共读到 {len(rows)} 条样本")
                if st.button("开始批量分析", type="primary", key="run_batch"):
                    with st.spinner(f"正在分析 {len(rows)} 条样本…"):
                        try:
                            batch_results = analyze_rows(rows, use_llm=use_llm)
                        except Exception as exc:
                            _alert("error", "批量分析失败", _escaped(exc))
                            batch_results = []

    if batch_results:
        _render_batch_results(batch_results)

st.markdown(
    """
    <footer class="ec-footer">
      <span>Echoes · 跨语言信息保真度评估</span>
      <span>只比较两段文本之间的信息，不判断原文真假</span>
      <span>Specimen 026 · 2026</span>
    </footer>
    """,
    unsafe_allow_html=True,
)
