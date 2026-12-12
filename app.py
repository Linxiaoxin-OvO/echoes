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
    initial_sidebar_state="expanded",
)

VALUE_NONE = "未指定"
LANGUAGE_OPTIONS = [VALUE_NONE, "zh", "en", "other"]

# 对齐状态的中文名、语义色与一句话解释。
# 颜色用于快速区分问题类型，均为浅底深字，不抢主内容的注意力。
STATUS_META = {
    "preserved": {
        "label": "完整保留",
        "fg": "#00684a",
        "bg": "#c3f0d2",
        "bar": "#00684a",
        "desc": "译文完整表达了原文主张",
    },
    "partial": {
        "label": "部分保留",
        "fg": "#946f3f",
        "bg": "#fff8e0",
        "bar": "#946f3f",
        "desc": "主要意思在，但细节有缺失或弱化",
    },
    "omitted": {
        "label": "遗漏",
        "fg": "#a51d1d",
        "bg": "#fde8e8",
        "bar": "#a51d1d",
        "desc": "原文主张在译文中找不到",
    },
    "added": {
        "label": "增添",
        "fg": "#3d4f5b",
        "bg": "#e8eef0",
        "bar": "#3d4f5b",
        "desc": "译文出现原文没有的信息",
    },
    "contradicted": {
        "label": "矛盾",
        "fg": "#7f1d1d",
        "bg": "#f9dcdc",
        "bar": "#7f1d1d",
        "desc": "译文意思与原文相冲突",
    },
    "tone_shift": {
        "label": "语气变化",
        "fg": "#8a4b00",
        "bg": "#fdebd7",
        "bar": "#b45309",
        "desc": "事实相近但立场、语气发生偏移",
    },
    "needs_review": {
        "label": "需复核",
        "fg": "#5c6c7a",
        "bg": "#eef1f3",
        "bar": "#5c6c7a",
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
  :root {
    --ec-canvas: #ffffff;
    --ec-surface: #f9fbfa;
    --ec-surface-soft: #f4f7f6;
    --ec-surface-feature: #e3fcef;
    --ec-ink: #001e2b;
    --ec-charcoal: #1c2d38;
    --ec-slate: #3d4f5b;
    --ec-steel: #5c6c7a;
    --ec-muted: #a8b3bc;
    --ec-green: #00ed64;
    --ec-green-deep: #00b545;
    --ec-green-dark: #00684a;
    --ec-green-soft: #c3f0d2;
    --ec-teal: #003d4f;
    --ec-hairline: #e1e5e8;
    --ec-hairline-soft: #eceff1;
    --ec-hairline-strong: #c1ccd6;
    --ec-radius-card: 12px;
    --ec-radius-input: 8px;
    --ec-radius-pill: 9999px;
    --ec-font: "Euclid Circular A", "Inter", "Geist Sans", "Noto Sans SC",
      "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
    --ec-mono: "Source Code Pro", "JetBrains Mono", ui-monospace, monospace;
  }

  html, body, .stApp {
    background: var(--ec-canvas);
    color: var(--ec-ink);
    font-family: var(--ec-font);
  }

  .stApp {
    font-size: 16px;
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
  }

  .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea,
  .stApp button, .stApp select {
    font-family: var(--ec-font);
  }

  .stApp p { color: var(--ec-charcoal); }

  [data-testid="stHeader"] {
    background: rgba(255, 255, 255, .88);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid var(--ec-hairline-soft);
  }

  [data-testid="stToolbar"],
  [data-testid="stAppDeployButton"],
  #MainMenu,
  footer {
    display: none !important;
  }

  [data-testid="stMainBlockContainer"],
  .block-container {
    max-width: 1280px;
    padding: 32px 32px 80px;
  }

  [data-testid="stSidebar"] {
    background: var(--ec-surface);
    border-right: 1px solid var(--ec-hairline);
  }

  [data-testid="stSidebarContent"] {
    padding: 28px 22px 40px;
  }

  /* ---------- 侧边栏 ---------- */
  .ec-side-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding-bottom: 24px;
    border-bottom: 1px solid var(--ec-hairline);
    margin-bottom: 24px;
  }

  .ec-side-mark {
    width: 40px;
    height: 40px;
    display: grid;
    place-items: center;
    border-radius: var(--ec-radius-card);
    background: var(--ec-ink);
    color: var(--ec-green);
    font-size: 18px;
    font-weight: 600;
  }

  .ec-side-name {
    color: var(--ec-ink);
    font-size: 18px;
    font-weight: 600;
    line-height: 1.2;
  }

  .ec-side-sub {
    color: var(--ec-steel);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: .9px;
    text-transform: uppercase;
    margin-top: 3px;
  }

  .ec-side-copy {
    color: var(--ec-slate) !important;
    font-size: 14px !important;
    line-height: 1.6 !important;
    margin: 0 0 24px !important;
  }

  .ec-side-label {
    color: var(--ec-steel);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin: 0 0 12px;
  }

  .ec-weight-row {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    color: var(--ec-charcoal);
    font-size: 13px;
    margin: 12px 0 6px;
  }

  .ec-weight-row strong {
    color: var(--ec-ink);
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }

  .ec-weight-track {
    height: 4px;
    border-radius: var(--ec-radius-pill);
    background: var(--ec-hairline-soft);
    overflow: hidden;
    margin-bottom: 12px;
  }

  .ec-weight-fill {
    height: 100%;
    border-radius: inherit;
    background: var(--ec-green-dark);
  }

  .ec-legend-row {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 8px 0;
    border-bottom: 1px solid var(--ec-hairline-soft);
    color: var(--ec-steel);
    font-size: 12px;
    line-height: 1.45;
  }

  .ec-legend-row:last-child { border-bottom: 0; }
  .ec-legend-row .ec-badge { flex: 0 0 auto; margin-top: 1px; }

  .ec-side-note {
    margin-top: 24px;
    padding: 14px 16px;
    border: 1px solid #bde9cf;
    border-radius: var(--ec-radius-card);
    background: var(--ec-surface-feature);
    color: #00573d;
    font-size: 12px;
    line-height: 1.55;
  }

  /* ---------- Hero ---------- */
  .st-key-echo-hero {
    position: relative;
    overflow: hidden;
    border-radius: 16px;
    padding: 48px;
    background:
      radial-gradient(80% 120% at 92% 0%, rgba(0, 237, 100, .15), transparent 46%),
      linear-gradient(132deg, #001e2b 0%, #002b3a 58%, #003d4f 100%);
    margin-bottom: 24px;
  }

  .st-key-echo-hero::after {
    content: "";
    position: absolute;
    inset: 0;
    pointer-events: none;
    background-image:
      linear-gradient(rgba(255, 255, 255, .045) 1px, transparent 1px),
      linear-gradient(90deg, rgba(255, 255, 255, .045) 1px, transparent 1px);
    background-size: 44px 44px;
    mask-image: linear-gradient(90deg, transparent 25%, #000 100%);
  }

  .st-key-echo-hero [data-testid="stMarkdownContainer"],
  .st-key-echo-hero [data-testid="stHeadingWithActionElements"] {
    position: relative;
    z-index: 1;
  }

  .st-key-echo-hero h1 {
    color: #ffffff;
    font-size: 44px;
    font-weight: 500;
    line-height: 1.2;
    letter-spacing: -.5px;
    margin: 10px 0 16px;
    padding: 0;
    max-width: 100%;
  }

  .ec-eyebrow {
    color: var(--ec-muted);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.4px;
    text-transform: uppercase;
  }

  .ec-hero-lead {
    color: #d6dfe3 !important;
    font-size: 18px !important;
    line-height: 1.55 !important;
    max-width: 42em;
    margin: 0 0 22px !important;
  }

  .ec-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  .ec-tag {
    display: inline-flex;
    align-items: center;
    padding: 6px 12px;
    border: 1px solid rgba(255, 255, 255, .18);
    border-radius: var(--ec-radius-pill);
    color: #ffffff;
    font-size: 12px;
    font-weight: 500;
    line-height: 1.3;
  }

  .ec-spec {
    position: relative;
    z-index: 1;
    padding: 20px;
    border: 1px solid rgba(255, 255, 255, .16);
    border-radius: 16px;
    background: rgba(0, 104, 74, .28);
  }

  .ec-spec-title {
    color: var(--ec-muted);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    margin-bottom: 8px;
  }

  .ec-spec-row {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
    padding: 12px 0;
    border-bottom: 1px solid rgba(255, 255, 255, .12);
  }

  .ec-spec-row:last-child { border-bottom: 0; padding-bottom: 2px; }

  .ec-spec-label {
    color: var(--ec-muted);
    font-size: 12px;
  }

  .ec-spec-value {
    color: #ffffff;
    font-size: 18px;
    font-weight: 500;
  }

  .ec-spec-value--green { color: var(--ec-green); }

  /* ---------- 通用卡片与章节 ---------- */
  .st-key-echo-settings,
  .st-key-echo-single-input,
  .st-key-echo-batch-input {
    background: var(--ec-canvas);
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-card);
    padding: 24px;
  }

  .ec-sec {
    margin: 0 0 20px;
  }

  .ec-sec-kicker {
    color: var(--ec-green-dark);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.1px;
    text-transform: uppercase;
  }

  .ec-sec h2 {
    color: var(--ec-ink);
    font-size: 28px;
    font-weight: 500;
    line-height: 1.3;
    letter-spacing: -.3px;
    margin: 6px 0 6px;
    padding: 0;
  }

  .ec-sec p {
    color: var(--ec-steel);
    font-size: 14px;
    line-height: 1.55;
    margin: 0;
    max-width: 72ch;
  }

  .ec-sec--compact { margin-bottom: 12px; }
  .ec-sec--compact h2 { font-size: 22px; }

  .ec-card {
    height: 100%;
    padding: 24px;
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-card);
    background: var(--ec-canvas);
  }

  .ec-card-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 16px;
  }

  .ec-card-head h3 {
    color: var(--ec-ink);
    font-size: 18px;
    font-weight: 600;
    line-height: 1.4;
    margin: 0;
    padding: 0;
  }

  .ec-card-head span {
    color: var(--ec-steel);
    font-size: 12px;
  }

  .ec-result-rule {
    height: 1px;
    background: var(--ec-hairline);
    margin: 32px 0 28px;
  }

  .ec-muted {
    color: var(--ec-steel) !important;
    font-size: 13px !important;
    margin: 0 !important;
  }

  .ec-note {
    padding: 14px 16px;
    border: 1px solid var(--ec-hairline);
    border-left: 3px solid var(--ec-green-dark);
    border-radius: var(--ec-radius-input);
    background: var(--ec-surface);
    color: var(--ec-slate);
    font-size: 13px;
    line-height: 1.55;
  }

  /* ---------- 标签、徽章、提示 ---------- */
  .ec-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: var(--ec-radius-pill);
    font-size: 12px;
    font-weight: 600;
    line-height: 1.3;
    white-space: nowrap;
  }

  .ec-badge::before {
    content: "";
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: currentColor;
    opacity: .85;
  }

  .ec-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 10px;
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-pill);
    background: var(--ec-surface);
    color: var(--ec-steel);
    font-size: 12px;
    line-height: 1.4;
  }

  .ec-chip strong {
    color: var(--ec-ink);
    font-weight: 600;
  }

  .ec-meta-row {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 14px 0;
  }

  .ec-alert {
    display: grid;
    grid-template-columns: 30px 1fr;
    gap: 12px;
    padding: 14px 16px;
    border: 1px solid;
    border-radius: var(--ec-radius-card);
    margin: 10px 0;
  }

  .ec-alert-mark {
    width: 26px;
    height: 26px;
    display: grid;
    place-items: center;
    border-radius: 50%;
    font-size: 13px;
    font-weight: 700;
    line-height: 1;
  }

  .ec-alert-title {
    font-size: 13px;
    font-weight: 600;
    line-height: 1.4;
    margin-bottom: 2px;
  }

  .ec-alert-body {
    font-size: 13px;
    line-height: 1.55;
  }

  .ec-alert--error {
    background: #fdf1f1;
    border-color: #f3c6c6;
    color: #7f1d1d;
  }
  .ec-alert--error .ec-alert-mark { background: #fbe0e0; color: #a51d1d; }

  .ec-alert--success {
    background: #ecfaf1;
    border-color: #bde9cf;
    color: #00573d;
  }
  .ec-alert--success .ec-alert-mark { background: #d7f5e2; color: #00684a; }

  .ec-alert--warning {
    background: #fff9ea;
    border-color: #f0dfb3;
    color: #7a5a2e;
  }
  .ec-alert--warning .ec-alert-mark { background: #fdf0cf; color: #946f3f; }

  .ec-alert--info {
    background: var(--ec-surface);
    border-color: var(--ec-hairline);
    color: var(--ec-slate);
  }
  .ec-alert--info .ec-alert-mark { background: #e3ecef; color: #003d4f; }

  /* ---------- 综合分 ---------- */
  .ec-score {
    padding: 28px;
    border: 1px solid var(--ec-hairline);
    border-radius: 16px;
    background:
      radial-gradient(120% 120% at 100% 0%, #f0faf4 0%, transparent 60%),
      var(--ec-canvas);
  }

  .ec-score-kicker {
    color: var(--ec-steel);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
    text-transform: uppercase;
  }

  .ec-score .num {
    font-size: 64px;
    font-weight: 500;
    line-height: 1.05;
    letter-spacing: -1.5px;
    margin: 10px 0 14px;
    font-variant-numeric: tabular-nums;
  }

  .ec-score .num small {
    color: var(--ec-muted);
    font-size: 16px;
    font-weight: 500;
    letter-spacing: 0;
    margin-left: 2px;
  }

  .ec-score-foot {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .ec-score-hint {
    color: var(--ec-steel);
    font-size: 12px;
  }

  /* ---------- 进度条 ---------- */
  .ec-meter {
    margin: 15px 0;
  }

  .ec-meter-head {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 16px;
    margin-bottom: 7px;
  }

  .ec-meter-label {
    color: var(--ec-charcoal);
    font-size: 14px;
    font-weight: 500;
  }

  .ec-meter-weight {
    color: var(--ec-steel);
    font-size: 11px;
    font-weight: 400;
    margin-left: 6px;
  }

  .ec-meter-score {
    color: var(--ec-ink);
    font-size: 14px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }

  .ec-meter-track {
    height: 8px;
    border-radius: var(--ec-radius-pill);
    background: var(--ec-surface-soft);
    overflow: hidden;
  }

  .ec-meter-fill {
    height: 100%;
    border-radius: inherit;
    transition: width 180ms ease;
  }

  .ec-dist-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    margin: 14px 0 6px;
  }

  .ec-dist-count {
    color: var(--ec-steel);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }

  /* ---------- 表格 ---------- */
  .ec-table-wrap {
    overflow-x: auto;
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-card);
    background: var(--ec-canvas);
  }

  .ec-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    line-height: 1.5;
    min-width: 900px;
  }

  .ec-table thead th {
    background: var(--ec-surface-soft);
    color: var(--ec-steel);
    font-size: 11px;
    font-weight: 600;
    letter-spacing: .6px;
    text-align: left;
    padding: 12px 14px;
    border-bottom: 1px solid var(--ec-hairline);
    white-space: nowrap;
  }

  .ec-table td {
    padding: 14px;
    color: var(--ec-charcoal);
    border-bottom: 1px solid var(--ec-hairline-soft);
    vertical-align: top;
  }

  .ec-table tbody tr:last-child td { border-bottom: 0; }
  .ec-table tbody tr:hover { background: var(--ec-surface); }

  /* ---------- Streamlit 控件 ---------- */
  .stApp [data-testid="stTextInputRootElement"],
  .stApp [data-testid="stTextAreaRootElement"],
  .stApp [data-testid="stSelectbox"] [role="group"] {
    border: 1px solid var(--ec-hairline-strong) !important;
    border-radius: var(--ec-radius-input) !important;
    background: var(--ec-canvas) !important;
  }

  .stApp [data-testid="stTextInputRootElement"]:focus-within,
  .stApp [data-testid="stTextAreaRootElement"]:focus-within,
  .stApp [data-testid="stSelectbox"] [role="group"]:focus-within {
    border-color: var(--ec-green-dark) !important;
    box-shadow: 0 0 0 2px rgba(0, 104, 74, .14);
  }

  .stApp [data-baseweb="input"] input,
  .stApp [data-testid="stTextInputField"],
  .stApp [data-testid="stTextAreaRootElement"] textarea,
  .stApp [data-testid="stSelectbox"] input {
    color: var(--ec-ink) !important;
    font-size: 15px;
  }

  .stApp [data-testid="stTextAreaRootElement"] textarea {
    background: transparent !important;
  }

  .stApp [data-testid="stWidgetLabel"] p {
    color: var(--ec-slate);
    font-size: 13px;
    font-weight: 500;
  }

  .stApp .stButton > button,
  .stApp [data-testid="stDownloadButton"] button,
  .stApp [data-testid="stFileUploaderDropzone"] button {
    min-height: 44px;
    padding: 10px 22px;
    border: 1px solid var(--ec-hairline-strong);
    border-radius: var(--ec-radius-pill);
    background: transparent;
    color: var(--ec-ink);
    font-size: 14px;
    font-weight: 600;
    line-height: 1.3;
    transition: background 160ms ease, border-color 160ms ease,
      box-shadow 160ms ease;
  }

  .stApp .stButton > button:hover,
  .stApp [data-testid="stDownloadButton"] button:hover,
  .stApp [data-testid="stFileUploaderDropzone"] button:hover {
    border-color: var(--ec-ink);
    background: var(--ec-surface-soft);
    box-shadow: 0 4px 12px rgba(0, 30, 43, .08);
  }

  .stApp button[kind="primary"],
  .stApp [data-testid="stBaseButton-primary"] {
    border-color: var(--ec-green) !important;
    background: var(--ec-green) !important;
    color: var(--ec-ink) !important;
  }

  .stApp button[kind="primary"]:hover,
  .stApp [data-testid="stBaseButton-primary"]:hover {
    border-color: var(--ec-green-deep) !important;
    background: var(--ec-green-deep) !important;
  }

  .stApp button:focus-visible,
  .stApp [data-testid="stDownloadButton"] button:focus-visible {
    outline: 2px solid var(--ec-green-dark);
    outline-offset: 2px;
    box-shadow: none;
  }

  .st-key-run_single button,
  .st-key-run_batch button {
    min-width: 200px;
    min-height: 48px;
    padding: 12px 28px;
    font-size: 15px;
  }

  .st-key-load_example button {
    min-height: 38px;
    padding: 7px 16px;
    font-size: 13px;
  }

  .stApp [data-testid="stCheckbox"] label p {
    color: var(--ec-ink);
    font-size: 15px;
    font-weight: 600;
  }

  .stApp [data-testid="stCheckbox"] label > div:first-of-type {
    display: grid;
    place-items: center;
    width: 18px;
    height: 18px;
    border: 1.5px solid var(--ec-hairline-strong);
    border-radius: 4px;
    background: var(--ec-canvas);
  }

  .stApp [data-testid="stCheckbox"][data-selected="true"] label > div:first-of-type {
    border-color: var(--ec-green-dark) !important;
    background: var(--ec-green-dark) !important;
  }

  .stApp [data-testid="stCheckbox"] svg {
    width: 12px;
    height: 12px;
  }

  .stApp [data-testid="stCheckbox"] svg polyline {
    fill: none;
    stroke: #ffffff !important;
    stroke-width: 2;
  }

  .stApp [data-testid="stCheckbox"] label:focus-within > div:first-of-type {
    box-shadow: 0 0 0 2px rgba(0, 104, 74, .22);
  }

  .stApp [data-testid="stCaptionContainer"] p {
    color: var(--ec-steel);
    font-size: 12px;
    line-height: 1.5;
  }

  .stApp [data-testid="stTabs"] [role="tablist"] {
    width: fit-content !important;
    gap: 4px;
    padding: 4px;
    border: 1px solid var(--ec-hairline) !important;
    border-bottom: 1px solid var(--ec-hairline) !important;
    border-radius: var(--ec-radius-pill);
    background: var(--ec-surface-soft);
    box-shadow: none;
  }

  .stApp [data-testid="stTab"] {
    min-height: 38px;
    padding: 7px 20px;
    border: 0 !important;
    border-radius: var(--ec-radius-pill);
    background: transparent;
    color: var(--ec-steel);
    cursor: pointer;
    transition: background 160ms ease, color 160ms ease;
  }

  .stApp [data-testid="stTab"] p {
    margin: 0 !important;
    color: inherit !important;
    font-size: 14px !important;
    font-weight: 600 !important;
  }

  .stApp [data-testid="stTab"]:hover {
    color: var(--ec-ink) !important;
    background: rgba(255, 255, 255, .78);
  }

  .stApp [data-testid="stTab"][aria-selected="true"] {
    background: var(--ec-ink) !important;
    color: #ffffff !important;
  }

  .stApp [data-testid="stTab"][aria-selected="true"]:hover {
    background: var(--ec-ink) !important;
  }

  .stApp [data-testid="stTab"] .react-aria-SelectionIndicator {
    display: none !important;
  }

  .stApp [data-testid="stTabPanel"] {
    padding-top: 28px;
  }

  .stApp [data-testid="stExpander"] details {
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-card);
    background: var(--ec-canvas);
    overflow: hidden;
  }

  .stApp [data-testid="stExpander"] summary {
    padding: 14px 18px;
    color: var(--ec-ink);
    font-size: 14px;
    font-weight: 600;
  }

  .stApp [data-testid="stExpander"] summary:hover {
    background: var(--ec-surface);
  }

  .stApp [data-testid="stFileUploaderDropzone"] {
    padding: 28px;
    border: 1px dashed var(--ec-hairline-strong);
    border-radius: var(--ec-radius-card);
    background: var(--ec-surface);
  }

  .stApp [data-testid="stFileUploaderDropzone"]:hover {
    border-color: var(--ec-green-dark);
    background: var(--ec-surface-feature);
  }

  .stApp [data-testid="stMetric"] {
    padding: 20px 24px;
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-card);
    background: var(--ec-canvas);
  }

  .stApp [data-testid="stMetricLabel"] p {
    color: var(--ec-steel);
    font-size: 13px;
    font-weight: 500;
  }

  .stApp [data-testid="stMetricValue"] {
    color: var(--ec-ink);
    font-size: 36px;
    font-weight: 500;
    letter-spacing: -.5px;
    font-variant-numeric: tabular-nums;
  }

  .stApp [data-testid="stDataFrame"] {
    border: 1px solid var(--ec-hairline);
    border-radius: var(--ec-radius-card);
    overflow: hidden;
  }

  .stApp [data-testid="stSpinner"] p {
    color: var(--ec-steel);
    font-size: 13px;
  }

  @media (max-width: 900px) {
    [data-testid="stMainBlockContainer"],
    .block-container { padding: 20px 20px 56px; }
    .st-key-echo-hero { padding: 32px; }
    .st-key-echo-hero h1 { font-size: 38px; }
  }

  @media (max-width: 640px) {
    .st-key-echo-hero { padding: 24px; border-radius: var(--ec-radius-card); }
    .st-key-echo-hero h1 { font-size: 30px; }
    .ec-hero-lead { font-size: 16px !important; }
    .ec-sec h2 { font-size: 24px; }
    .st-key-echo-settings,
    .st-key-echo-single-input,
    .st-key-echo-batch-input { padding: 18px; }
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
        return "未评估", "#5c6c7a", "#eef1f3"
    v = float(score)
    if v >= 85:
        return "优秀", "#00684a", "#c3f0d2"
    if v >= 70:
        return "良好", "#003d4f", "#e3ecef"
    if v >= 55:
        return "一般", "#946f3f", "#fff8e0"
    return "偏低", "#a51d1d", "#fde8e8"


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
_legend_html = "".join(
    f'<div class="ec-legend-row">{_badge(key)}<span>{html.escape(meta["desc"])}</span></div>'
    for key, meta in STATUS_META.items()
)
_sidebar_html = f"""
<div class="ec-side-brand">
  <div class="ec-side-mark">E</div>
  <div>
    <div class="ec-side-name">Echoes</div>
    <div class="ec-side-sub">Cross-lingual fidelity</div>
  </div>
</div>
<p class="ec-side-copy">把原文和它的传播版本（翻译 / 摘要 / 转述）逐条对齐，
检查信息在传播中是否保留、弱化或走样。</p>
<div class="ec-side-label">四维评分</div>
{_weights_html}
<div class="ec-side-label" style="margin-top:24px">状态图例</div>
{_legend_html}
<div class="ec-side-note">本工具只比较两段文本之间的信息保真度，
不判断原文主张本身是否真实。</div>
"""
with st.sidebar:
    st.markdown(_sidebar_html, unsafe_allow_html=True)

# ============================================================
# 5. 页头
# ============================================================

with st.container(key="echo-hero"):
    hero_left, hero_right = st.columns([2.7, 1], gap="large")
    with hero_left:
        st.markdown(
            '<div class="ec-eyebrow">Cross-lingual information fidelity</div>',
            unsafe_allow_html=True,
        )
        st.title("Echoes｜跨语言信息保真度评估")
        st.markdown(
            """
            <p class="ec-hero-lead">逐条对齐原文与译文中的事实主张，
            量化信息在传播中的保留、弱化与走样。</p>
            <div class="ec-tags">
              <span class="ec-tag">主张级对齐</span>
              <span class="ec-tag">四维加权评分</span>
              <span class="ec-tag">多轮稳定性提示</span>
              <span class="ec-tag">CSV 批量</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hero_right:
        st.markdown(
            """
            <div class="ec-spec">
              <div class="ec-spec-title">System check</div>
              <div class="ec-spec-row">
                <span class="ec-spec-label">对齐粒度</span>
                <span class="ec-spec-value">主张级</span>
              </div>
              <div class="ec-spec-row">
                <span class="ec-spec-label">评分结构</span>
                <span class="ec-spec-value">4 维加权</span>
              </div>
              <div class="ec-spec-row">
                <span class="ec-spec-label">状态类型</span>
                <span class="ec-spec-value ec-spec-value--green">7 种</span>
              </div>
              <div class="ec-spec-row">
                <span class="ec-spec-label">失败策略</span>
                <span class="ec-spec-value">安全降级</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

llm_ready = is_available()
if not llm_ready:
    _alert(
        "warning",
        "未检测到模型密钥",
        "抽取会降级为按标点分句，对齐结果整篇标记「需复核」，不会输出自动评分。"
        "这是刻意设计的安全降级，不是程序出错。"
        "如需完整体验，请在仓库根目录配置 <code>.env</code> 后重启。",
    )

with st.container(key="echo-settings"):
    _section_header(
        "Config / 分析设置",
        "运行模式",
        "单篇与批量共用同一个模型开关；关闭后只做分句演示，不产生自动评分。",
        compact=True,
    )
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
        "02 / 单篇结果",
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
        "03 / 评分维度",
        "四维得分",
        "缺少证据的维度不计分，其余维度重新归一化。",
        compact=True,
    )
    meter_colors = ["#00684a", "#00a35c", "#003d4f", "#5c6c7a"]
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
        "04 / 对齐明细",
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
    _section_header("05 / 导出", "报告", compact=True)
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
        "01 / 单篇输入",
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
        "02 / 批量结果",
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
            meter_colors = ["#00684a", "#00a35c", "#003d4f", "#5c6c7a"]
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
        "03 / 样本明细",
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
        "01 / 批量输入",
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
