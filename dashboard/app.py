"""
T12: BW Morph Migration Suite (3-Page Vibrant SAP Light-Mode Frontend)
Decoupled Streamlit frontend communicating exclusively with FastAPI (localhost:8001).
Zero transactional/master business data fetched — pure BW metadata & architecture replication.
"""

import html as html_lib
import io
import json
import os
from typing import Any, Dict, List, Optional, Tuple
import zipfile
import pandas as pd
import requests
import streamlit as st

API_BASE = os.getenv("BW_MORPH_API_URL", "http://127.0.0.1:8001/api/v1")

st.set_page_config(
    page_title="BWMorph | SAP Datasphere Migration Suite",
    layout="wide",
    initial_sidebar_state="expanded",
)

TYPE_LABELS: Dict[str, str] = {
    "ALL": "All Types",
    "BEX_QUERY": "BEx Query",
    "COMPOSITE_PROVIDER": "CompositeProvider",
    "ADSO": "ADSO (Storage)",
    "DATASOURCE": "DataSource (RSDS)",
    "INFOSOURCE": "InfoSource",
    "TRANSFORMATION": "Transformation",
    "INFOOBJECT": "InfoObject",
    "PROCESS_CHAIN": "Process Chain",
}

TYPE_TAGS: Dict[str, str] = {
    "BEX_QUERY": "[QRY]",
    "COMPOSITE_PROVIDER": "[CUBE]",
    "ADSO": "[ADSO]",
    "DATASOURCE": "[RSDS]",
    "INFOSOURCE": "[ISRC]",
    "TRANSFORMATION": "[TRFN]",
    "INFOOBJECT": "[IOBJ]",
    "PROCESS_CHAIN": "[CHAIN]",
    "SOURCE_SYSTEM": "[SYS]",
}

_FLOW_KIND_PALETTE: Dict[str, Tuple[str, str, str]] = {
    "DATASOURCE": ("#0052CC", "#E6F0FF", "RSDS"),
    "INFOOBJECT": ("#0284C7", "#E6F0FF", "INFOOBJ"),
    "TRANSFORMATION": ("#B45309", "#FFF8EB", "TRFN"),
    "ADSO": ("#0066FF", "#E6F0FF", "ADSO"),
    "PROJECTION": ("#0284C7", "#E6F0FF", "PROJ"),
    "JOIN": ("#0D542B", "#D3F5E0", "JOIN"),
    "UNION": ("#0052CC", "#E6F0FF", "UNION"),
    "COMPOSITE_PROVIDER": ("#0D542B", "#D3F5E0", "#CUBE"),
    "BEX_QUERY": ("#0066FF", "#E6F0FF", "QUERY"),
    "PROCESS_CHAIN": ("#334155", "#F4F8FF", "CHAIN"),
}


# ------------------------------------------------------------------------------
# Vibrant SAP Light-Mode Design System (#F4F8FF / #E6F0FF / #0066FF / #D3F5E0)
# ------------------------------------------------------------------------------
def _inject_theme_css(cur_page: str) -> None:
    sidebar_css = """
        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none !important;
        }
        """
    container_max = "min(45rem, 92vw)" if cur_page == "landing" else ("min(95vw, 82rem)" if cur_page == "select" else "min(94vw, 80rem)")
    landing_css = (
        """
        header[data-testid="stHeader"] {
            display: none !important;
        }
        html, body, .stApp, [data-testid="stAppViewContainer"], section[data-testid="stMain"] {
            background:
                radial-gradient(65% 45% at 50% 38%, rgba(10, 108, 255, 0.08) 0%, rgba(11, 60, 158, 0.03) 50%, transparent 78%),
                #F5F8FF !important;
            overflow-x: clip !important;
        }
        [data-testid="stMainBlockContainer"].block-container {
            min-height: 100dvh !important;
            width: 100% !important;
            max-width: min(45rem, 100%) !important;
            margin: 0 auto !important;
            padding: clamp(1rem, 4vw, 3rem) !important;
            display: flex !important;
            flex-direction: column !important;
            justify-content: center !important;
            align-items: center !important;
            box-sizing: border-box !important;
        }
        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"],
        [data-testid="stMainBlockContainer"] [data-testid="stVerticalBlockBorderWrapper"] > div > [data-testid="stVerticalBlock"] {
            width: 100% !important;
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            justify-content: center !important;
            gap: clamp(1.25rem, 2.6vh, 2rem) !important;
        }
        [data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(style):not(:has(.bw-landing-main)) {
            display: none !important;
            margin: 0 !important;
            padding: 0 !important;
            height: 0 !important;
        }
        @keyframes bwLandingFadeUp {
            from {
                opacity: 0;
                transform: translateY(0.5rem);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }
        .bw-landing-main {
            width: 100%;
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            gap: clamp(0.85rem, 2vh, 1.35rem);
            animation: bwLandingFadeUp 180ms ease-out both;
        }
        [data-testid="stHeaderActionElements"],
        .bw-landing-h1 a {
            display: none !important;
        }
        .bw-landing-appname {
            display: inline-block;
            font-size: clamp(1rem, 1vw + 0.7rem, 1.25rem) !important;
            font-weight: 800 !important;
            letter-spacing: -0.015em !important;
            line-height: 1.2 !important;
            color: #0B3C9E !important;
            background: linear-gradient(135deg, #0B3C9E 0%, #0A6CFF 100%);
            -webkit-background-clip: text;
            background-clip: text;
            -webkit-text-fill-color: transparent;
            margin: 0 !important;
        }
        .stApp .bw-landing-main h1.bw-landing-h1 {
            font-size: clamp(1.75rem, 4vw + 0.5rem, 3.5rem) !important;
            font-weight: 800 !important;
            line-height: 1.1 !important;
            letter-spacing: -0.03em !important;
            color: #0B1F44 !important;
            margin: 0 !important;
            max-width: 100%;
            text-wrap: balance;
        }
        .stApp .bw-landing-main p.bw-landing-desc {
            font-size: clamp(1rem, 1.2vw + 0.6rem, 1.25rem) !important;
            font-weight: 400 !important;
            line-height: 1.5 !important;
            color: #5B6B82 !important;
            margin: 0 !important;
            max-width: 46ch;
            text-wrap: pretty;
        }
        div[data-testid="stMainBlockContainer"] div.stButton {
            width: auto !important;
            display: flex !important;
            justify-content: center !important;
            margin-top: clamp(1.25rem, 3.2vh, 2rem) !important;
            animation: bwLandingFadeUp 180ms ease-out both;
        }
        div[data-testid="stMainBlockContainer"] div.stButton > button[kind="primary"] {
            min-height: 3.25rem !important;
            border-radius: 0.75rem !important;
            padding: 0.85rem clamp(1.5rem, 3.5vw, 2.25rem) !important;
            background: linear-gradient(135deg, #0B3C9E 0%, #0A6CFF 100%) !important;
            border: none !important;
            color: #FFFFFF !important;
            font-size: clamp(0.95rem, 0.5vw + 0.8rem, 1.0625rem) !important;
            font-weight: 700 !important;
            letter-spacing: -0.01em !important;
            box-shadow: 0 0.35rem 1.1rem rgba(10, 108, 255, 0.22) !important;
            transition: transform 160ms ease, filter 160ms ease, box-shadow 160ms ease !important;
            white-space: nowrap !important;
        }
        div[data-testid="stMainBlockContainer"] div.stButton > button[kind="primary"]:hover {
            filter: brightness(1.08) !important;
            transform: translateY(-0.125rem) !important;
            box-shadow: 0 0.6rem 1.5rem rgba(10, 108, 255, 0.3) !important;
        }
        div[data-testid="stMainBlockContainer"] div.stButton > button[kind="primary"]:active {
            transform: translateY(0) scale(0.99) !important;
            filter: brightness(0.96) !important;
            box-shadow: 0 0.2rem 0.6rem rgba(11, 60, 158, 0.24) !important;
        }
        div[data-testid="stMainBlockContainer"] div.stButton > button[kind="primary"]:focus-visible {
            outline: 0.1875rem solid #0A6CFF !important;
            outline-offset: 0.1875rem !important;
        }
        @media (max-height: 44rem) {
            [data-testid="stMainBlockContainer"].block-container {
                padding: clamp(0.75rem, 2.5vh, 1.5rem) clamp(1rem, 4vw, 2rem) !important;
            }
            [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {
                gap: clamp(0.85rem, 2vh, 1.25rem) !important;
            }
            .bw-landing-main {
                gap: clamp(0.45rem, 1.2vh, 0.75rem);
            }
        }
        @media (max-width: 37.5rem) {
            div[data-testid="stMainBlockContainer"] [data-testid="stElementContainer"]:has(div.stButton),
            div[data-testid="stMainBlockContainer"] div.stButton,
            div[data-testid="stMainBlockContainer"] div.stButton > button[kind="primary"] {
                width: 100% !important;
            }
        }
        @media (prefers-reduced-motion: reduce) {
            .bw-landing-main,
            div[data-testid="stMainBlockContainer"] div.stButton,
            div[data-testid="stMainBlockContainer"] div.stButton > button[kind="primary"] {
                animation: none !important;
                transition: none !important;
            }
        }
        """
        if cur_page == "landing"
        else ""
    )

    st.markdown(
        f"""
        <style>
        :root {{
            --bg-canvas: #F4F8FF;
            --bg-surface: #FFFFFF;
            --bg-tint: #E6F0FF;
            --bg-tint-hover: #D0E3FF;
            --accent: #0066FF;
            --accent-hover: #0052CC;
            --accent-deep: #003E9C;
            --accent-ink: #004EB8;
            --ok-bg: #D3F5E0;
            --ok-bd: #8FDCAE;
            --ok-ink: #0D542B;
            --warn-bg: #FFF8EB;
            --warn-bd: #F3D19E;
            --warn-ink: #7C4A03;
            --border: #C7DCF8;
            --border-strong: #96BDF2;
            --ink: #0F172A;
            --ink-muted: #334155;
        }}
        header[data-testid="stHeader"],
        #MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"] {{
            display: none !important;
        }}
        ::selection {{
            background: #CFE2FF;
            color: #0F172A;
        }}
        ::-webkit-scrollbar {{
            width: 8px;
            height: 8px;
        }}
        ::-webkit-scrollbar-track {{
            background: #F4F8FF;
        }}
        ::-webkit-scrollbar-thumb {{
            background: #96BDF2;
            border-radius: 4px;
        }}
        ::-webkit-scrollbar-thumb:hover {{
            background: #0066FF;
        }}
        html, body, .stApp, [data-testid="stAppViewContainer"] {{
            background-color: var(--bg-canvas) !important;
            color: var(--ink) !important;
            font-family: "Segoe UI", "72", "72full", system-ui, -apple-system, sans-serif !important;
        }}
        {sidebar_css}
        .stApp p, .stApp li, .stApp label, .stApp span, .stApp td, .stApp th,
        [data-testid="stCaptionContainer"], [data-testid="stMetricLabel"],
        [data-testid="stMetricValue"], [data-testid="stMarkdownContainer"] {{
            color: var(--ink) !important;
        }}
        .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
            color: var(--ink) !important;
            font-weight: 700 !important;
            letter-spacing: -0.02em !important;
            margin-top: 0.6rem !important;
            margin-bottom: 0.35rem !important;
        }}
        .block-container {{
            padding: clamp(0.6rem, 1.8vh, 1.15rem) clamp(0.75rem, 2.5vw, 1.75rem) clamp(0.85rem, 2vh, 1.5rem) !important;
            max-width: {container_max} !important;
            width: 100% !important;
            margin: 0 auto !important;
            box-sizing: border-box !important;
        }}
        [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {{
            gap: clamp(0.45rem, 1.1vh, 0.85rem) !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: var(--bg-surface) !important;
            border-radius: 12px !important;
            border: 1px solid var(--border) !important;
            box-shadow: none !important;
            padding: clamp(0.55rem, 1.2vw, 0.85rem) clamp(0.7rem, 1.6vw, 1rem) !important;
        }}
        [data-testid="stHorizontalBlock"] {{
            gap: clamp(0.65rem, 1.25vw, 1rem) !important;
            align-items: center !important;
        }}
        @media (max-width: 48rem) {{
            [data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap !important;
                gap: 0.65rem !important;
            }}
            [data-testid="stHorizontalBlock"] > [data-testid="column"],
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
                flex: 1 1 100% !important;
                min-width: 100% !important;
            }}
        }}
        /* Clean Top Shell Bar — Big App Title Only */
        [data-testid="stMarkdownContainer"] p.bw-shell-title,
        .bw-shell-title {{
            font-size: 1.72rem !important;
            font-weight: 800 !important;
            color: var(--accent-deep) !important;
            letter-spacing: -0.025em !important;
            margin: 0.1rem 0 0 0 !important;
            line-height: 1.18 !important;
        }}
        /* Vibrant SAP Blue Hero Panel (Page 1) */
        .bw-hero-banner {{
            background: linear-gradient(135deg, #003E9C 0%, #0066FF 58%, #2589FF 100%);
            border-radius: 16px;
            padding: 1.85rem 2rem 1.65rem 2rem;
            color: #FFFFFF !important;
            margin-bottom: 1rem;
            border: 1px solid #004EB8;
        }}
        .stApp div.bw-hero-banner h1,
        .stApp div.bw-hero-banner h1 * {{
            font-size: 2.25rem !important;
            line-height: 1.14 !important;
            font-weight: 800 !important;
            letter-spacing: -0.028em !important;
            color: #FFFFFF !important;
            margin: 0 0 0.7rem 0 !important;
        }}
        .stApp div.bw-hero-banner p,
        .stApp div.bw-hero-banner p * {{
            font-size: 1.02rem !important;
            line-height: 1.58 !important;
            color: #E6F0FF !important;
            max-width: 60ch;
            margin: 0 0 1rem 0 !important;
        }}
        .bw-hero-pills {{
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: 0.35rem;
        }}
        .stApp div.bw-hero-banner .bw-hero-pill,
        .bw-hero-pill {{
            display: inline-block;
            background: rgba(255, 255, 255, 0.16);
            color: #FFFFFF !important;
            border: 1px solid rgba(255, 255, 255, 0.38);
            border-radius: 999px;
            padding: 0.25rem 0.78rem;
            font-size: 0.79rem;
            font-weight: 700;
        }}
        /* Page 2 Vibrant Header Strip */
        .bw-page-accent {{
            background: linear-gradient(90deg, #0047B3 0%, #0066FF 100%);
            border-radius: 12px;
            padding: 0.95rem 1.25rem;
            margin-bottom: 0.85rem;
        }}
        .stApp div.bw-page-accent h2,
        .stApp div.bw-page-accent h2 * {{
            color: #FFFFFF !important;
            margin: 0 !important;
            font-size: 1.35rem !important;
        }}
        .stApp div.bw-page-accent p,
        .stApp div.bw-page-accent p * {{
            color: #DCEBFD !important;
            margin: 0.2rem 0 0 0 !important;
            font-size: 0.86rem !important;
        }}
        .bw-section-title {{
            text-align: center;
            font-size: 1.6rem !important;
            font-weight: 800 !important;
            color: var(--ink) !important;
            margin: 0.5rem 0 0.9rem 0 !important;
        }}
        .bw-section-title span {{
            color: var(--accent) !important;
        }}
        .bw-sync-title {{
            text-align: center;
            font-size: clamp(1.3rem, 2.2vw + 0.45rem, 2.15rem) !important;
            font-weight: 800 !important;
            color: #0B1F44 !important;
            letter-spacing: -0.025em !important;
            margin: 0 !important;
            line-height: 1.15 !important;
        }}
        .bw-sync-title span {{
            color: #0A6CFF !important;
        }}
        .bw-sync-bar {{
            width: 4rem;
            height: 0.25rem;
            border-radius: 999px;
            background: linear-gradient(90deg, #0B3C9E 0%, #0A6CFF 100%);
            margin: 0.35rem auto 0 auto;
        }}
        .bw-status-strip {{
            background-color: #EBF3FF;
            border: 1px solid #CFE2FF;
            border-radius: 10px;
            padding: 0.48rem 0.8rem;
            font-size: clamp(0.8rem, 0.5vw + 0.65rem, 0.88rem);
            font-weight: 600;
            color: #0F172A;
            margin: 0.35rem 0 0.35rem 0;
        }}
        .bw-scenario-pill {{
            display: inline-block;
            background: #E6F0FF;
            color: #0B3C9E;
            border: 1px solid #96BDF2;
            border-radius: 999px;
            padding: 0.3rem 0.85rem;
            font-size: 0.82rem;
            font-weight: 700;
        }}
        .bw-strip-item {{
            border-top: 3px solid var(--accent);
            background: var(--bg-surface);
            border-left: 1px solid var(--border);
            border-right: 1px solid var(--border);
            border-bottom: 1px solid var(--border);
            border-radius: 0 0 12px 12px;
            padding: 0.95rem 1rem;
        }}
        .bw-strip-title {{
            font-size: 1rem;
            font-weight: 700;
            color: var(--accent-deep) !important;
            margin-bottom: 0.3rem;
        }}
        .bw-strip-desc {{
            font-size: 0.88rem;
            line-height: 1.5;
            color: var(--ink-muted) !important;
        }}
        .bw-sidebar-card {{
            background-color: var(--bg-surface);
            border: 1px solid var(--border-strong);
            border-radius: 10px;
            padding: 0.65rem 0.8rem;
            margin-bottom: 0.65rem;
            font-size: 0.82rem;
        }}
        /* Tabs */
        [data-baseweb="tab-list"] {{
            background-color: var(--bg-tint) !important;
            border: 1px solid var(--border-strong) !important;
            border-radius: 10px !important;
            padding: 0.22rem 0.3rem !important;
            gap: 0.25rem !important;
        }}
        [data-baseweb="tab"] {{
            color: var(--ink) !important;
            font-weight: 600 !important;
            font-size: 0.84rem !important;
            border-radius: 7px !important;
            padding: 0.35rem 0.8rem !important;
        }}
        [data-baseweb="tab"][aria-selected="true"] {{
            background-color: var(--bg-surface) !important;
            color: var(--accent) !important;
            font-weight: 700 !important;
            border-bottom: 2px solid var(--accent) !important;
        }}
        /* Inputs & Dropdowns */
        [data-baseweb="select"] > div,
        .stTextInput input,
        .stTextArea textarea {{
            background-color: var(--bg-surface) !important;
            color: var(--ink) !important;
            border-color: var(--border-strong) !important;
            border-radius: 8px !important;
            font-size: 0.85rem !important;
        }}
        .stTextInput input::placeholder,
        .stTextArea textarea::placeholder {{
            color: #475569 !important;
            opacity: 1 !important;
        }}
        /* Bright SAP Blue Native Checkboxes (Clear Select / Deselect Blue Ticks!) */
        [data-testid="stCheckbox"] label > span:first-of-type,
        [data-testid="stCheckbox"] label > div:first-of-type:not([data-testid="stWidgetLabel"]),
        [data-baseweb="checkbox"] > span:first-of-type,
        [data-baseweb="checkbox"] > div:first-of-type {{
            border: 2px solid #0066FF !important;
            border-radius: 5px !important;
            background-color: #FFFFFF !important;
            transition: background-color 140ms ease, border-color 140ms ease !important;
        }}
        [data-testid="stCheckbox"] label:has(input:checked) > span:first-of-type,
        [data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type:not([data-testid="stWidgetLabel"]),
        [data-testid="stCheckbox"] label:has(svg) > span:first-of-type,
        [data-testid="stCheckbox"] label:has(svg) > div:first-of-type:not([data-testid="stWidgetLabel"]),
        [data-baseweb="checkbox"]:has(input:checked) > span:first-of-type,
        [data-baseweb="checkbox"]:has(input:checked) > div:first-of-type {{
            background-color: #0066FF !important;
            border-color: #0066FF !important;
        }}
        [data-testid="stCheckbox"] svg,
        [data-baseweb="checkbox"]:has(input:checked) svg {{
            color: #FFFFFF !important;
            stroke: #FFFFFF !important;
            fill: none !important;
        }}
        /* Standardized Buttons */
        div.stButton,
        div.stDownloadButton {{
            margin: 0.15rem 0 !important;
        }}
        div.stButton > button,
        div.stDownloadButton > button {{
            min-height: 2.65rem !important;
            border-radius: 9px !important;
            font-weight: 700 !important;
            font-size: 0.85rem !important;
            letter-spacing: -0.01em !important;
            transition: background-color 160ms ease, border-color 160ms ease, box-shadow 160ms ease !important;
            padding: 0.48rem 0.95rem !important;
        }}
        div.stButton > button:focus-visible,
        div.stDownloadButton > button:focus-visible {{
            outline: 2px solid var(--accent) !important;
            outline-offset: 2px !important;
        }}
        div.stButton > button[kind="primary"]:not(:disabled),
        div.stDownloadButton > button[kind="primary"]:not(:disabled) {{
            background-color: var(--accent) !important;
            color: #FFFFFF !important;
            border: 1px solid var(--accent) !important;
        }}
        div.stButton > button[kind="primary"]:not(:disabled) p,
        div.stButton > button[kind="primary"]:not(:disabled) span,
        div.stDownloadButton > button[kind="primary"]:not(:disabled) p,
        div.stDownloadButton > button[kind="primary"]:not(:disabled) span {{
            color: #FFFFFF !important;
        }}
        div.stButton > button[kind="primary"]:not(:disabled):hover,
        div.stDownloadButton > button[kind="primary"]:not(:disabled):hover {{
            background-color: var(--accent-hover) !important;
            border-color: var(--accent-hover) !important;
        }}
        div.stButton > button[kind="secondary"]:not(:disabled),
        div.stDownloadButton > button[kind="secondary"]:not(:disabled) {{
            background-color: var(--bg-tint) !important;
            color: var(--accent-deep) !important;
            border: 1px solid var(--border-strong) !important;
        }}
        div.stButton > button[kind="secondary"]:not(:disabled):hover,
        div.stDownloadButton > button[kind="secondary"]:not(:disabled):hover {{
            background-color: var(--bg-tint-hover) !important;
            border-color: var(--accent) !important;
        }}
        div.stButton > button:disabled,
        div.stDownloadButton > button:disabled {{
            background-color: #E2E8F0 !important;
            color: #334155 !important;
            border: 1px solid #CBD5E1 !important;
            opacity: 1 !important;
        }}
        div.stButton > button:disabled p,
        div.stButton > button:disabled span,
        div.stDownloadButton > button:disabled p,
        div.stDownloadButton > button:disabled span {{
            background-color: transparent !important;
            color: #334155 !important;
        }}
        /* Field Selector Enterprise Grid Table (Aligned Header + Row/Column Dividers) */
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) {{
            padding: 0 !important;
            border: 1px solid var(--border-strong) !important;
            border-radius: 10px !important;
            background: var(--bg-surface) !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) > div > [data-testid="stVerticalBlock"] {{
            gap: 0 !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stElementContainer"]:has(.bw-field-table-flag) {{
            display: none !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stHorizontalBlock"] {{
            gap: 0 !important;
            margin: 0 !important;
            padding: 0.34rem 0.5rem !important;
            border-bottom: 1px solid #DCE8FA !important;
            align-items: center !important;
            background: #FFFFFF;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stHorizontalBlock"]:hover {{
            background: #F4F8FF !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stHorizontalBlock"]:has(.bw-th-cell) {{
            position: sticky !important;
            top: 0 !important;
            z-index: 4 !important;
            background: var(--bg-tint) !important;
            border-bottom: 2px solid var(--border-strong) !important;
            padding: 0.48rem 0.5rem !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stHorizontalBlock"] > div {{
            border-right: 1px solid #E2ECF9 !important;
            padding: 0 0.55rem !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stHorizontalBlock"] > div:first-child {{
            display: flex !important;
            justify-content: center !important;
            align-items: center !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.bw-field-table-flag) [data-testid="stHorizontalBlock"] > div:last-child {{
            border-right: none !important;
        }}
        .bw-th-cell {{
            font-size: 0.8rem !important;
            font-weight: 700 !important;
            color: var(--accent-deep) !important;
            white-space: nowrap !important;
            line-height: 1.25 !important;
        }}
        .bw-th-center {{
            text-align: center !important;
            width: 100%;
        }}
        .bw-key-pill {{
            display: inline-block;
            background: var(--bg-tint);
            color: var(--accent-ink);
            border: 1px solid var(--border-strong);
            border-radius: 5px;
            padding: 0.08rem 0.42rem;
            font-size: 0.72rem;
            font-weight: 700;
        }}
        /* DataFrames & Code */
        [data-testid="stDataFrame"], [data-testid="stDataEditor"] {{
            border: 1px solid var(--border) !important;
            border-radius: 10px !important;
            overflow: hidden !important;
            background-color: var(--bg-surface) !important;
        }}
        code, pre {{
            font-family: "JetBrains Mono", "Consolas", monospace !important;
            font-weight: 600 !important;
            color: var(--ink) !important;
            background-color: var(--bg-tint) !important;
            font-variant-numeric: tabular-nums !important;
        }}
        [data-testid="stCode"] pre {{
            background-color: #F8FBFF !important;
            border: 1px solid var(--border) !important;
            border-radius: 10px !important;
        }}
        [data-testid="stCode"] code {{
            background-color: transparent !important;
        }}
        [data-testid="stExpander"] {{
            background-color: var(--bg-surface) !important;
            border: 1px solid var(--border) !important;
            border-radius: 10px !important;
        }}
        [data-testid="stExpander"] summary {{
            background-color: var(--bg-tint) !important;
            color: var(--ink) !important;
            font-weight: 700 !important;
            border-radius: 10px !important;
        }}
        [data-stale="true"],
        [data-testid="stAppViewBlockContainer"] [data-stale="true"],
        .element-container[data-stale="true"],
        [data-testid="stVerticalBlock"] [data-stale="true"] {{
            opacity: 1 !important;
            filter: none !important;
            transition: none !important;
        }}
        /* Semantic Enterprise Data Tables */
        .ms-table-wrap {{
            border: 1px solid var(--border);
            border-radius: 10px;
            overflow-y: auto;
            overflow-x: auto;
            background: var(--bg-surface);
            margin-bottom: 0.45rem;
            max-height: clamp(8.5rem, 24vh, 17rem) !important;
        }}
        table.ms-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.83rem;
            color: var(--ink);
            background: var(--bg-surface);
        }}
        table.ms-table thead th {{
            position: sticky;
            top: 0;
            background: var(--bg-tint);
            color: var(--accent-deep);
            font-weight: 700;
            text-align: left;
            padding: 0.48rem 0.7rem;
            border-bottom: 1px solid var(--border-strong);
            white-space: nowrap;
            z-index: 1;
        }}
        table.ms-table tbody td {{
            padding: 0.44rem 0.7rem;
            border-bottom: 1px solid #E8F0FA;
            color: var(--ink);
            vertical-align: top;
            font-variant-numeric: tabular-nums;
        }}
        table.ms-table tbody tr:nth-child(even) {{
            background: #F8FBFF;
        }}
        table.ms-table tbody tr:hover {{
            background: #E6F0FF;
        }}
        .ms-badge-pass {{
            display: inline-block;
            background: var(--ok-bg);
            color: var(--ok-ink);
            border: 1px solid var(--ok-bd);
            border-radius: 6px;
            padding: 0.1rem 0.5rem;
            font-weight: 700;
            font-size: 0.75rem;
        }}
        .ms-badge-fail {{
            display: inline-block;
            background: #FEF2F2;
            color: #991B1B;
            border: 1px solid #FECACA;
            border-radius: 6px;
            padding: 0.1rem 0.5rem;
            font-weight: 700;
            font-size: 0.75rem;
        }}
        {landing_css}
        </style>
        """,
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------------------
# FastAPI HTTP Helpers & Caching (Single Source of Truth)
# ------------------------------------------------------------------------------
@st.cache_resource
def _http_session() -> requests.Session:
    """Reuse persistent loopback HTTP connections across Streamlit reruns."""
    return requests.Session()


def api_get(path: str, timeout: int = 30) -> Optional[Dict[str, Any]]:
    try:
        r = _http_session().get(f"{API_BASE}{path}", timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"API GET Error ({path}): {exc}")
        return None


def api_post(path: str, payload: Dict[str, Any], timeout: int = 30) -> Optional[Dict[str, Any]]:
    try:
        r = _http_session().post(f"{API_BASE}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"API POST Error ({path}): {exc}")
        return None


def api_upload_zip(path: str, filename: str, raw_bytes: bytes, timeout: int = 60) -> Optional[Dict[str, Any]]:
    try:
        r = _http_session().post(
            f"{API_BASE}{path}",
            files={"file": (filename, raw_bytes, "application/zip")},
            timeout=timeout,
        )
        r.raise_for_status()
        return r.json()
    except Exception as exc:
        st.error(f"Package Upload Error ({path}): {exc}")
        return None


def api_get_bytes(path: str, timeout: int = 60) -> Optional[bytes]:
    try:
        r = _http_session().get(f"{API_BASE}{path}", timeout=timeout)
        r.raise_for_status()
        return r.content
    except Exception as exc:
        st.error(f"Package Download Error ({path}): {exc}")
        return None


@st.cache_data(ttl=25, show_spinner=False)
def cached_health() -> Optional[Dict[str, Any]]:
    try:
        r = _http_session().get(f"{API_BASE}/health", timeout=8)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


@st.cache_data(ttl=25, show_spinner=False)
def cached_repo_stats() -> Dict[str, Any]:
    try:
        r = _http_session().get(f"{API_BASE}/repository/stats", timeout=15)
        r.raise_for_status()
        return r.json() or {}
    except Exception:
        return {}


@st.cache_data(ttl=25, show_spinner=False)
def cached_explorer_tree(include_standard: bool) -> Dict[str, Any]:
    try:
        q = "true" if include_standard else "false"
        r = _http_session().get(f"{API_BASE}/repository/explorer-tree?include_standard={q}", timeout=20)
        r.raise_for_status()
        return r.json() or {}
    except Exception:
        return {}


@st.cache_data(ttl=25, show_spinner=False)
def cached_graph_scope(tech_name: str) -> Optional[Dict[str, Any]]:
    if not tech_name:
        return None
    try:
        r = _http_session().get(f"{API_BASE}/graph/scope/{tech_name}", timeout=20)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def _render_html_table(rows: List[Dict[str, Any]], columns: List[str], max_height: int = 220) -> None:
    """Render an accessible HTML table with #E6F0FF sticky header and dark ink."""
    if not rows:
        return
    hdr_cells = "".join(f"<th>{html_lib.escape(c)}</th>" for c in columns)
    body_rows: List[str] = []
    for row in rows:
        tds: List[str] = []
        for col in columns:
            val = row.get(col, "")
            sval = str(val)
            if col == "Status" and sval in {"PASS", "FAIL"}:
                cls = "ms-badge-pass" if sval == "PASS" else "ms-badge-fail"
                tds.append(f'<td><span class="{cls}">{sval}</span></td>')
            else:
                tds.append(f"<td>{html_lib.escape(sval)}</td>")
        body_rows.append(f"<tr>{''.join(tds)}</tr>")
    st.markdown(
        f'<div class="ms-table-wrap" style="max-height:{max_height}px;">'
        f'<table class="ms-table"><thead><tr>{hdr_cells}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>',
        unsafe_allow_html=True,
    )


def _render_blue_tick_field_table(
    rows: List[Dict[str, Any]],
    key_prefix: str,
    target_key: str = "name",
) -> List[Dict[str, Any]]:
    """Render an editable field grid with bright SAP Blue (#0066FF) native checkboxes."""
    if not rows:
        return []

    c_info, c_all, c_none = st.columns([2.2, 0.75, 0.75], vertical_alignment="center")
    selected_cnt = sum(
        1 for idx, r in enumerate(rows)
        if st.session_state.get(f"{key_prefix}_inc_{idx}", bool(r.get("include", True)))
    )
    with c_info:
        st.caption(f"{selected_cnt} of {len(rows)} columns included")
    with c_all:
        if st.button("Select All", key=f"{key_prefix}_sel_all", type="secondary", use_container_width=True):
            for idx in range(len(rows)):
                st.session_state[f"{key_prefix}_inc_{idx}"] = True
            st.rerun()
    with c_none:
        if st.button("Deselect Non-Keys", key=f"{key_prefix}_sel_none", type="secondary", use_container_width=True):
            for idx, r in enumerate(rows):
                st.session_state[f"{key_prefix}_inc_{idx}"] = bool(r.get("is_key", False))
            st.rerun()

    updated: List[Dict[str, Any]] = []
    col_spec = [0.55, 1.05, 1.4, 1.45, 0.95]
    with st.container(height=300):
        st.markdown('<span class="bw-field-table-flag"></span>', unsafe_allow_html=True)
        h1, h2, h3, h4, h5 = st.columns(col_spec, vertical_alignment="center")
        with h1:
            st.markdown('<div class="bw-th-cell bw-th-center">Include</div>', unsafe_allow_html=True)
        with h2:
            st.markdown('<div class="bw-th-cell">BW Field</div>', unsafe_allow_html=True)
        with h3:
            st.markdown('<div class="bw-th-cell">Datasphere Column</div>', unsafe_allow_html=True)
        with h4:
            st.markdown('<div class="bw-th-cell">Business Label</div>', unsafe_allow_html=True)
        with h5:
            st.markdown('<div class="bw-th-cell">Type &amp; Key</div>', unsafe_allow_html=True)

        for idx, row in enumerate(rows):
            src_nm = str(row.get("source_name") or row.get("name", ""))
            tgt_default = str(row.get(target_key) or row.get("name", src_nm))
            lbl_default = str(row.get("label") or src_nm)
            bw_type = str(row.get("type", "CHAR"))
            bw_len = int(row.get("length", 30) or 30)
            bw_dec = int(row.get("decimals", 0) or 0)
            is_key = bool(row.get("is_key", False))
            type_str = f"{bw_type}({bw_len},{bw_dec})" if bw_dec else f"{bw_type}({bw_len})"

            c1, c2, c3, c4, c5 = st.columns(col_spec, vertical_alignment="center")
            with c1:
                inc_val = st.checkbox(
                    f"Include {src_nm}",
                    value=bool(row.get("include", True)),
                    key=f"{key_prefix}_inc_{idx}",
                    label_visibility="collapsed",
                )
            with c2:
                st.markdown(f"<code>{html_lib.escape(src_nm)}</code>", unsafe_allow_html=True)
            with c3:
                tgt_val = st.text_input(
                    f"Target {src_nm}",
                    value=tgt_default,
                    key=f"{key_prefix}_tgt_{idx}",
                    label_visibility="collapsed",
                )
            with c4:
                lbl_val = st.text_input(
                    f"Label {src_nm}",
                    value=lbl_default,
                    key=f"{key_prefix}_lbl_{idx}",
                    label_visibility="collapsed",
                )
            with c5:
                key_html = '<span class="bw-key-pill">KEY</span>' if is_key else ""
                st.markdown(f"<span style='font-size:0.78rem;font-weight:600;'>{html_lib.escape(type_str)}</span> {key_html}", unsafe_allow_html=True)

            rec = dict(row)
            rec["include"] = bool(inc_val)
            rec[target_key] = tgt_val.strip() or tgt_default
            if target_key != "name":
                rec["name"] = str(row.get("name", src_nm))
            rec["label"] = lbl_val.strip() or lbl_default
            updated.append(rec)

    return updated


def _render_top_stepper_bar(stages: List[str], state_key: str) -> int:
    """Render Prev + 5 Stage Stepper + Next in one compact top bar."""
    cur = int(st.session_state.get(state_key, 1))
    if cur < 1 or cur > len(stages):
        cur = 1
        st.session_state[state_key] = 1

    col_weights = [0.72, 1.28, 1.22, 1.08, 1.26, 1.22, 1.12] if len(stages) == 5 else ([0.85] + [1.15] * len(stages) + [1.05])
    cols = st.columns(col_weights)

    with cols[0]:
        if st.button(
            "← Prev",
            key=f"{state_key}_top_prev",
            use_container_width=True,
            type="secondary",
            disabled=(cur <= 1),
        ):
            st.session_state[state_key] = cur - 1
            st.rerun()

    for idx, lbl in enumerate(stages, start=1):
        btn_type = "primary" if idx == cur else "secondary"
        with cols[idx]:
            if st.button(lbl, key=f"{state_key}_btn_{idx}", use_container_width=True, type=btn_type):
                st.session_state[state_key] = idx
                st.rerun()

    with cols[-1]:
        next_lbl = f"Next: Step {cur + 1} →" if cur < len(stages) else "✓ Final Step"
        if st.button(
            next_lbl,
            key=f"{state_key}_top_next",
            use_container_width=True,
            type="primary" if cur < len(stages) else "secondary",
            disabled=(cur >= len(stages)),
        ):
            st.session_state[state_key] = cur + 1
            st.rerun()

    return cur


# ------------------------------------------------------------------------------
# Vector Flow Diagram (Pure Geometric SVG — Zero Raster Images)
# ------------------------------------------------------------------------------
def _build_flow_svg(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, str]],
    selected_id: Optional[str] = None,
) -> str:
    """Build a responsive Calculation-View-style left-to-right SVG flow diagram."""
    if not nodes:
        return ""
    by_tier: Dict[int, List[Dict[str, Any]]] = {}
    for n in nodes:
        by_tier.setdefault(int(n.get("tier", 0)), []).append(n)

    max_tier = max(by_tier.keys()) if by_tier else 0
    max_rows = max((len(v) for v in by_tier.values()), default=1)

    card_w, card_h = 192, 72
    col_step, row_step = 260, 88
    pad_x, top_lane, band_gap, pad_bot = 46, 36, 56, 18
    total_tiers = max_tier + 1
    cols_per_row = total_tiers if total_tiers <= 4 else (total_tiers + 1) // 2

    bands: Dict[int, Dict[int, List[Dict[str, Any]]]] = {}
    for t, t_nodes in sorted(by_tier.items()):
        band_idx = 0 if t < cols_per_row else 1
        bands.setdefault(band_idx, {})[t] = t_nodes

    band_heights: Dict[int, int] = {}
    for b_idx, b_tiers in bands.items():
        b_rows = max((len(v) for v in b_tiers.values()), default=1)
        band_heights[b_idx] = b_rows * row_step - (row_step - card_h)

    band_y_start: Dict[int, int] = {0: top_lane}
    if 1 in bands:
        band_y_start[1] = top_lane + band_heights.get(0, card_h) + band_gap

    width = max(680, cols_per_row * col_step - (col_step - card_w) + pad_x * 2)
    last_band = max(bands.keys()) if bands else 0
    height = max(165, band_y_start[last_band] + band_heights.get(last_band, card_h) + pad_bot)

    positions: Dict[str, tuple] = {}
    node_band_col: Dict[str, tuple] = {}
    for b_idx, b_tiers in bands.items():
        by0 = band_y_start[b_idx]
        bh = band_heights[b_idx]
        for t, t_nodes in sorted(b_tiers.items()):
            col_in_band = t if b_idx == 0 else t - cols_per_row
            col_h = len(t_nodes) * row_step - (row_step - card_h)
            start_y = by0 + max(0, (bh - col_h) // 2)
            for idx, n in enumerate(t_nodes):
                positions[n["id"]] = (pad_x + col_in_band * col_step, start_y + idx * row_step)
                node_band_col[n["id"]] = (b_idx, col_in_band)

    parts: List[str] = [
        '<div class="bw-flow-wrap" style="overflow-x:hidden;overflow-y:visible;background:#F4F8FF;border:1px solid #C7DCF8;border-radius:12px;padding:8px 12px;margin-bottom:0.65rem;">',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid meet" style="width:100%;max-width:900px;max-height:295px;height:auto;margin:0 auto;display:block;font-family:Segoe UI,system-ui,sans-serif;">',
        '<defs><marker id="bwArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.0" markerHeight="6.0" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#0066FF"/></marker>',
    ]
    for idx, n in enumerate(nodes):
        x, y = positions[n["id"]]
        parts.append(f'<clipPath id="bwClip{idx}"><rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="9"/></clipPath>')
    parts.append("</defs>")

    valid_edges = [e for e in edges if e["from"] in positions and e["to"] in positions]
    out_groups: Dict[str, List[int]] = {}
    in_groups: Dict[str, List[int]] = {}
    for idx_e, e in enumerate(valid_edges):
        out_groups.setdefault(e["from"], []).append(idx_e)
        in_groups.setdefault(e["to"], []).append(idx_e)

    def _port_off(grp: List[int], idx_e: int) -> float:
        return (grp.index(idx_e) - (len(grp) - 1) / 2.0) * 11.0 if len(grp) > 1 else 0.0

    occupied_rects = [(float(px) - 4, float(py) - 4, float(px + card_w) + 4, float(py + card_h) + 4) for px, py in positions.values()]
    label_specs = []
    skip_cnt: Dict[int, int] = {}
    cross_cnt = 0

    for idx_e, e in enumerate(valid_edges):
        x1, y1 = positions[e["from"]]
        x2, y2 = positions[e["to"]]
        b1, c1 = node_band_col[e["from"]]
        b2, c2 = node_band_col[e["to"]]
        sx = x1 + card_w
        sy = y1 + card_h / 2.0 + _port_off(out_groups[e["from"]], idx_e)
        tx = x2
        ty = y2 + card_h / 2.0 + _port_off(in_groups[e["to"]], idx_e)

        if b1 == b2 and c2 == c1 + 1:
            cx = (sx + tx) / 2.0
            path_d = f"M {sx:.1f} {sy:.1f} C {cx:.1f} {sy:.1f}, {cx:.1f} {ty:.1f}, {tx:.1f} {ty:.1f}"
            lx, ly = cx, (sy + ty) / 2.0
        elif b1 == b2:
            lane = skip_cnt.get(b1, 0)
            skip_cnt[b1] = lane + 1
            detour_y = max(12.0, band_y_start[b1] - 15.0 - lane * 18.0)
            out_x, in_x = sx + 16.0, tx - 16.0
            path_d = f"M {sx:.1f} {sy:.1f} C {out_x:.1f} {sy:.1f}, {out_x:.1f} {detour_y:.1f}, {(sx + tx) / 2.0:.1f} {detour_y:.1f} S {in_x:.1f} {ty:.1f}, {tx:.1f} {ty:.1f}"
            lx, ly = (sx + tx) / 2.0, detour_y
        else:
            mid_y = band_y_start[0] + band_heights[0] + band_gap / 2.0 + (cross_cnt % 3 - 1) * 12.0
            cross_cnt += 1
            out_x, in_x = sx + 12.0, tx - 12.0
            path_d = f"M {sx:.1f} {sy:.1f} L {out_x:.1f} {sy:.1f} C {out_x + 16:.1f} {sy:.1f}, {out_x + 16:.1f} {mid_y:.1f}, {out_x - 8:.1f} {mid_y:.1f} L {in_x + 8:.1f} {mid_y:.1f} C {in_x - 16:.1f} {mid_y:.1f}, {in_x - 16:.1f} {ty:.1f}, {in_x:.1f} {ty:.1f} L {tx:.1f} {ty:.1f}"
            lx, ly = width / 2.0 + (cross_cnt % 3 - 1) * 68.0, mid_y

        parts.append(f'<path d="{path_d}" fill="none" stroke="#0A6CFF" stroke-width="2.0" marker-end="url(#bwArrow)"/>')
        lbl = html_lib.escape(str(e.get("label", ""))[:16])
        if lbl:
            bw = max(44.0, len(lbl) * 5.8 + 10.0)
            cand_ly = ly
            for step_y in (0.0, -16.0, 16.0, -32.0, 32.0):
                ty_c = ly + step_y
                rx1, ry1, rx2, ry2 = lx - bw / 2.0, ty_c - 7.8, lx + bw / 2.0, ty_c + 7.8
                if not any(not (rx2 < ox1 or rx1 > ox2 or ry2 < oy1 or ry1 > oy2) for ox1, oy1, ox2, oy2 in occupied_rects):
                    cand_ly = ty_c
                    break
            occupied_rects.append((lx - bw / 2.0 - 2, cand_ly - 9.8, lx + bw / 2.0 + 2, cand_ly + 9.8))
            label_specs.append((lx, cand_ly, bw, lbl))

    for idx, n in enumerate(nodes):
        x, y = positions[n["id"]]
        kind = n.get("node_kind", "ADSO")
        accent, bg_tint, badge_txt = _FLOW_KIND_PALETTE.get(kind, ("#0066FF", "#E6F0FF", kind[:6]))
        is_sel = n["id"] == selected_id
        border_col = "#0066FF" if is_sel else "#96BDF2"
        border_w = "2.4" if is_sel else "1.3"
        is_empty = bool((n.get("metadata") or {}).get("is_empty_shell"))
        dash_attr = ' stroke-dasharray="5,3"' if is_empty else ""

        full_lbl = html_lib.escape(str(n.get("label", "")))
        short_lbl = html_lib.escape(str(n.get("label", ""))[:21])
        sub_txt = html_lib.escape(str(n.get("subtitle", ""))[:27])
        f_count = len(n.get("fields") or [])
        right_pill = "EMPTY SHELL" if is_empty else f"{f_count} cols"
        right_col = "#7C4A03" if is_empty else "#0F172A"

        parts.append(f'<g class="bw-flow-node" data-node-id="{full_lbl}">')
        parts.append(f'<title>{full_lbl} — {sub_txt}</title>')
        parts.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="9" fill="#FFFFFF" stroke="{border_col}" stroke-width="{border_w}"{dash_attr}/>')
        parts.append(f'<g clip-path="url(#bwClip{idx})"><rect x="{x}" y="{y}" width="{card_w}" height="5" fill="{accent}"/></g>')
        parts.append(f'<rect x="{x + 9}" y="{y + 11}" width="58" height="16" rx="4" fill="{bg_tint}" stroke="{accent}" stroke-width="0.8"/>')
        parts.append(f'<text x="{x + 38}" y="{y + 22}" text-anchor="middle" font-size="9.2" font-weight="800" fill="{accent}">{badge_txt}</text>')
        parts.append(f'<text x="{x + card_w - 9}" y="{y + 22}" text-anchor="end" font-size="9.5" font-weight="700" fill="{right_col}">{right_pill}</text>')
        parts.append(f'<text x="{x + 9}" y="{y + 42.5}" font-size="12.5" font-weight="800" fill="#0B1F44">{short_lbl}</text>')
        parts.append(f'<text x="{x + 9}" y="{y + 58}" font-size="9.8" font-weight="500" fill="#475569">{sub_txt}</text>')
        if n.get("join_conditions"):
            jc = " & ".join(f"{c.get('left_field')}={c.get('right_field')}" for c in n["join_conditions"][:2])
            parts.append(f'<text x="{x + 9}" y="{y + 68.5}" font-size="8.8" font-weight="700" fill="#0D542B">ON {html_lib.escape(jc[:26])}</text>')
        parts.append("</g>")

    for lx, ly, bw, lbl in label_specs:
        parts.append(f'<rect x="{lx - bw / 2.0:.1f}" y="{ly - 7.8:.1f}" width="{bw:.1f}" height="15.5" rx="4" fill="#FFFFFF" stroke="#96BDF2" stroke-width="1"/>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 3.2:.1f}" text-anchor="middle" font-size="9" font-weight="700" fill="#0B1F44">{lbl}</text>')

    parts.append("</svg></div>")
    return "".join(parts)


def _render_interactive_flow_panel(
    tech_name: str,
    state_prefix: str,
    scenario_scope: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Render Interactive Flow SVG directly (without node-picker clutter), Mapping Matrix, & Save/Export."""
    c_m, c_d, c_col, c_save, c_dl = st.columns([1.15, 1.25, 1.35, 0.85, 0.95])
    with c_m:
        mode_val = st.selectbox(
            "Analysis Mode",
            options=["full", "data", "dependency"],
            format_func=lambda x: {"full": "Full Flow", "data": "Data Analysis", "dependency": "Dependency Analysis"}[x],
            key=f"{state_prefix}_flow_mode_{tech_name}",
        )
    with c_d:
        dir_val = st.selectbox(
            "Trace Direction",
            options=["full", "lineage", "impact"],
            format_func=lambda x: {"full": "Lineage + Impact", "lineage": "Upstream Lineage", "impact": "Downstream Impact"}[x],
            key=f"{state_prefix}_flow_dir_{tech_name}",
        )

    flow_url = f"/graph/flow/{tech_name}?mode={mode_val}&direction={dir_val}"
    flow_base = api_get(flow_url)
    if not flow_base or not flow_base.get("nodes"):
        st.info(f"No multi-node flow topology recorded yet for `{tech_name}`.")
        return flow_base

    col_opts = [""] + list(flow_base.get("available_columns") or [])
    with c_col:
        trace_col = st.selectbox(
            "Column-Level Trace",
            options=col_opts,
            format_func=lambda c: "All Columns (No Trace)" if not c else f"Trace: {c}",
            key=f"{state_prefix}_flow_trace_{tech_name}",
        )

    flow = api_get(f"{flow_url}&trace_column={trace_col}") if trace_col else flow_base
    if not flow:
        flow = flow_base

    nodes = flow["nodes"]
    edges = flow.get("edges", [])
    mappings = flow.get("field_mappings", [])
    infoobjs = flow.get("infoobjects_summary", [])
    svg_raw = flow.get("flow_svg") or ""

    with c_save:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        if st.button("Save Flow", key=f"{state_prefix}_save_flow_{tech_name}", use_container_width=True):
            saved = api_post(f"/graph/flow/{tech_name}/save", {"mode": mode_val, "direction": dir_val, "trace_column": trace_col})
            if saved:
                st.toast(f"Saved flow snapshot for {tech_name} ({saved.get('nodes_count', 0)} nodes).")
    with c_dl:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        if svg_raw:
            st.download_button(
                "Export SVG",
                data=svg_raw,
                file_name=f"{tech_name}_flow.svg",
                mime="image/svg+xml",
                use_container_width=True,
                key=f"{state_prefix}_dl_svg_{tech_name}",
            )

    imp = flow.get("impact_summary") or {}
    if dir_val == "impact" or imp.get("downstream_count", 0) > 0:
        st.caption(
            f"Downstream Impact for `{tech_name}`: **{imp.get('downstream_count', 0)}** dependent object(s) "
            f"(Views: {', '.join(imp.get('affected_views') or []) or 'None'} | "
            f"Queries: {', '.join(imp.get('affected_queries') or []) or 'None'})"
        )

    scope_names = (scenario_scope or {}).get("scope_names") or []
    tab_titles = [
        f"Interactive Flow Diagram ({len(nodes)} nodes)",
        f"Complete Table & Column Mapping ({len(mappings)} fields)",
        "BW Architecture & InfoObjects Guide",
    ]
    if scope_names:
        tab_titles.append(f"Scenario Build Order ({len(scope_names)})")
    tabs = st.tabs(tab_titles)
    tab_vis, tab_matrix, tab_arch = tabs[0], tabs[1], tabs[2]

    with tab_vis:
        # Default directly to the selected/root object node so the flow & schema appear immediately
        active_node = next(
            (n for n in nodes if str(n.get("label", "")).upper() == tech_name.upper()),
            nodes[-1] if nodes else nodes[0],
        )
        active_nid = active_node["id"]

        if svg_raw:
            st.markdown(
                f'<div class="bw-flow-wrap" style="overflow-x:hidden;overflow-y:visible;background:#F4F8FF;border:1px solid #C7DCF8;border-radius:12px;padding:8px 12px;margin-bottom:0.65rem;">{svg_raw}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(_build_flow_svg(nodes, edges, selected_id=active_nid), unsafe_allow_html=True)

        col_trace = flow.get("column_lineage_trace") or []
        if trace_col and col_trace:
            st.markdown(f"**Column-Level Lineage Path for `{trace_col}` ({len(col_trace)} hops):**")
            st.dataframe(pd.DataFrame(col_trace), use_container_width=True, hide_index=True, height=175)

        n_meta = active_node.get("metadata") or {}
        in_edges = [e["from"].split(":")[-1] for e in edges if e["to"] == active_nid]
        out_edges = [e["to"].split(":")[-1] for e in edges if e["from"] == active_nid]

        col_n_info, col_n_cols = st.columns([0.92, 1.48])
        with col_n_info:
            st.markdown(f"#### Selected Node: `{active_node['label']}`")
            node_rows: List[Dict[str, str]] = [
                {"Attribute": "Node Kind", "Detail": str(active_node.get("node_kind", ""))},
                {"Attribute": "Subtitle", "Detail": str(active_node.get("subtitle", ""))},
                {"Attribute": "Upstream Inputs", "Detail": ", ".join(in_edges) or "Base Source"},
                {"Attribute": "Downstream Targets", "Detail": ", ".join(out_edges) or "Top Consumption"},
            ]
            if n_meta.get("description"):
                node_rows.append({"Attribute": "Description", "Detail": str(n_meta["description"])})
            if active_node.get("join_conditions"):
                jc_txt = " AND ".join(f"L.{c.get('left_field')} = R.{c.get('right_field')}" for c in active_node["join_conditions"])
                node_rows.append({"Attribute": "Join Conditions", "Detail": jc_txt})
            ptables = n_meta.get("physical_tables")
            if isinstance(ptables, dict):
                for tk, tv in ptables.items():
                    node_rows.append({"Attribute": f"BW Table ({tk})", "Detail": str(tv or "None")})
            elif ptables:
                node_rows.append({"Attribute": "Physical BW Tables", "Detail": str(ptables)})
            _render_html_table(node_rows, ["Attribute", "Detail"], max_height=235)
            if n_meta.get("is_empty_shell"):
                st.warning("Empty Draft Query Shell in SAP BW — 0 Rows, 0 Key Figures, and 0 Variables defined in source BW system.")

        with col_n_cols:
            nf = active_node.get("fields") or []
            st.markdown(f"#### Node Column Schema ({len(nf)} fields)")
            if nf:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "Source Field": f.get("name", ""),
                            "Target Column": f.get("target_column", f.get("name", "")),
                            "BW Type": f"{f.get('bw_type', 'CHAR')}({f.get('length', 30)})",
                            "Datasphere CDS Type": f.get("cds_type", "cds.String"),
                            "Role": f.get("role", "Dimension"),
                            "Key": bool(f.get("is_key", False)),
                        }
                        for f in nf
                    ]),
                    use_container_width=True,
                    hide_index=True,
                    height=235,
                )
            else:
                st.info("No explicit column schema persisted on this node yet.")

    with tab_matrix:
        if mappings:
            search_col = st.text_input("Filter Field Mapping Matrix", placeholder="Type field name, table, or role...", key=f"{state_prefix}_map_filter_{tech_name}")
            m_df = pd.DataFrame([
                {
                    "Source Object / Table": m.get("source_object", ""),
                    "Source Field": m.get("source_field", ""),
                    "Transform / Op": m.get("operation", ""),
                    "Target Object": m.get("target_object", ""),
                    "Target Column": m.get("target_column", ""),
                    "BW Type": m.get("bw_type", ""),
                    "CDS Type": m.get("cds_type", ""),
                    "Role": m.get("role", ""),
                    "Key": bool(m.get("is_key", False)),
                }
                for m in mappings
            ])
            if search_col.strip():
                sq = search_col.strip().lower()
                mask = m_df.apply(lambda r: sq in " ".join(str(v).lower() for v in r.values), axis=1)
                m_df = m_df[mask]
            st.dataframe(m_df, use_container_width=True, hide_index=True, height=340)
        else:
            st.info("No field-level mappings available for this object yet.")

    with tab_arch:
        arch_rows = [
            {"Tier": "1", "BW Layer": "InfoObjects", "Path": "Path 2", "Datasphere Target": "#DIMENSION & #TEXT Entities", "Rule": "Natural keys preserved, BW SIDs stripped"},
            {"Tier": "2", "BW Layer": "DataSources & Transformations", "Path": "Paths 1 & 3", "Datasphere Target": "Staging + Pure-SELECT SQL Views", "Rule": "RSTRAN rules transpiled cleanly"},
            {"Tier": "3", "BW Layer": "ADSOs (*1 / *2 / *3)", "Path": "Path 4", "Datasphere Target": "Local Tables (#FACT / #STAGING)", "Rule": "*2 Active Fact as primary consumption table"},
            {"Tier": "4", "BW Layer": "CompositeProviders", "Path": "Path 5", "Datasphere Target": "CSN v2.0 CQN Virtual Views (#CUBE)", "Rule": "Joins, Unions & Projections flattened"},
            {"Tier": "5", "BW Layer": "BEx Queries", "Path": "Path 6", "Datasphere Target": "Analytic Models (kind: analyticModel)", "Rule": "Empty shells use RECORD_COUNT fallback"},
        ]
        _render_html_table(arch_rows, ["Tier", "BW Layer", "Path", "Datasphere Target", "Rule"], max_height=215)
        if infoobjs:
            st.markdown(f"**Linked InfoObjects ({len(infoobjs)}):**")
            io_tbl_rows = [{"Seq": i + 1, "InfoObject": io, "Datasphere Role": "#DIMENSION / #TEXT"} for i, io in enumerate(infoobjs)]
            _render_html_table(io_tbl_rows, ["Seq", "InfoObject", "Datasphere Role"], max_height=165)

    if scope_names and len(tabs) > 3:
        with tabs[3]:
            st_map = (scenario_scope or {}).get("stages") or {}
            role_lookup: Dict[str, tuple] = {}
            for k, lbl_stage in [
                ("base_datasources", ("Base Ingestion", "DataSource (RSDS)")),
                ("base_infosources", ("Base Ingestion", "InfoSource")),
                ("base_infoobjects", ("Master Data", "InfoObject (#DIMENSION)")),
                ("base_adsos", ("Storage Persistence", "ADSO (*1/*2/*3)")),
                ("transformations", ("ETL Logic", "Transformation (TRFN)")),
                ("views_ordered", ("Virtual Model", "CompositeProvider (#CUBE)")),
                ("queries", ("Consumption", "BEx Query (Analytic Model)")),
            ]:
                for obj_nm in st_map.get(k) or []:
                    role_lookup[obj_nm] = lbl_stage
            build_rows = [
                {
                    "Build Seq": idx + 1,
                    "Object": nm,
                    "Pipeline Layer": role_lookup.get(nm, ("Connected Scope", "BW Object"))[0],
                    "BW Artifact Type": role_lookup.get(nm, ("Connected Scope", "BW Object"))[1],
                }
                for idx, nm in enumerate(scope_names)
            ]
            _render_html_table(build_rows, ["Build Seq", "Object", "Pipeline Layer", "BW Artifact Type"], max_height=320)

    return flow


# ------------------------------------------------------------------------------
# 5-Step Connected Scenario Pipeline Steps
# ------------------------------------------------------------------------------
def _render_scenario_step1_explorer_flow(root_tech: str, scope: Dict[str, Any]) -> None:
    """Step 1: Direct Interactive Flow SVG & Selected Flow Details."""
    _render_interactive_flow_panel(root_tech, "unif", scenario_scope=scope)


def _render_scenario_step2_base_layer(scope: Dict[str, Any]) -> None:
    """Step 2: Base Storage Layer (object name + physical tier table + blue-tick columns)."""
    stages = scope.get("stages", {})
    adsos = stages.get("base_adsos", [])
    infoobjs = stages.get("base_infoobjects", [])
    root_tech = scope.get("root_object", "")
    root_type = scope.get("root_type", "")

    st.markdown("### Base Storage Layer")

    st.session_state.setdefault("unif_adso_overrides", {})
    st.session_state.setdefault("unif_io_overrides", {})

    tab_adso_lbl = f"ADSO Local Tables ({len(adsos)})"
    tab_io_lbl = f"Linked InfoObjects & DataSources ({len(infoobjs) + (1 if root_type == 'DATASOURCE' else 0)})"
    tab_adso, tab_io = st.tabs([tab_adso_lbl, tab_io_lbl])

    with tab_adso:
        if adsos:
            adso_containers = st.tabs([f"ADSO {nm}" for nm in adsos]) if len(adsos) > 1 else [st.container()]
            for idx, adso_name in enumerate(adsos):
                with adso_containers[idx]:
                    anatomy = api_get(f"/generate/flow/adso/{adso_name}")
                    if not anatomy:
                        continue
                    saved = anatomy.get("saved_mapping") or {}
                    ptables = anatomy.get("physical_tables", {})

                    tgt_tbl = saved.get("target_name", adso_name)
                    lbl_tbl = saved.get("description", anatomy.get("description", adso_name))
                    c_inb = bool(ptables.get("inbound")) and bool(saved.get("include_inbound", False))
                    c_cl = bool(ptables.get("changelog")) and bool(saved.get("include_changelog", bool(ptables.get("changelog"))))

                    col_name, col_ptbl = st.columns([0.95, 1.25], vertical_alignment="center")
                    with col_name:
                        st.markdown(f"#### ADSO `{adso_name}` — {anatomy.get('description', adso_name)}")
                    with col_ptbl:
                        pt_rows = [
                            {"BW Tier": "*1 Inbound Queue", "Physical Table": ptables.get("inbound") or "None", "Export": "Included" if c_inb else "Skipped"},
                            {"BW Tier": "*2 Active Data", "Physical Table": ptables.get("active") or "None", "Export": "Primary (#FACT)"},
                            {"BW Tier": "*3 Change Log", "Physical Table": ptables.get("changelog") or "None", "Export": "Included" if c_cl else "Skipped"},
                        ]
                        _render_html_table(pt_rows, ["BW Tier", "Physical Table", "Export"], max_height=142)

                    raw_fields = anatomy.get("fields", [])
                    saved_fmap = {str(sf.get("source_name") or sf.get("name", "")).upper(): sf for sf in (saved.get("fields") or [])}
                    init_rows = [
                        {
                            "include": bool(saved_fmap.get(str(f.get("name", "")).upper(), {}).get("include", True)),
                            "source_name": f.get("name", ""),
                            "name": saved_fmap.get(str(f.get("name", "")).upper(), {}).get("name", f.get("name", "")),
                            "label": saved_fmap.get(str(f.get("name", "")).upper(), {}).get("label", f.get("label", f.get("name", ""))),
                            "type": f.get("type", "CHAR"),
                            "length": int(f.get("length", 30) or 30),
                            "decimals": int(f.get("decimals", 0) or 0),
                            "is_key": bool(f.get("is_key", False)),
                        }
                        for f in raw_fields
                    ]
                    edited_records = _render_blue_tick_field_table(
                        init_rows,
                        key_prefix=f"u_adso_fld_{adso_name}",
                        target_key="name",
                    )
                    st.session_state["unif_adso_overrides"][adso_name] = {
                        "tech_name": adso_name,
                        "space_name": "",
                        "target_name": tgt_tbl,
                        "description": lbl_tbl,
                        "adso_type": anatomy.get("adso_type", "STANDARD"),
                        "include_inbound": c_inb,
                        "include_changelog": c_cl,
                        "fields": edited_records,
                    }
        else:
            st.info("No upstream ADSO storage tables attached to this scenario.")

    with tab_io:
        if not adsos and root_type == "DATASOURCE":
            ds_obj = api_get(f"/repository/object/{root_tech}") or {}
            st.markdown(f"#### Source DataSource: `{root_tech}`")
            ds_fields = ds_obj.get("raw_metadata", {}).get("fields", [])
            if ds_fields:
                st.dataframe(pd.DataFrame(ds_fields), use_container_width=True, hide_index=True, height=260)
            else:
                st.info(f"DataSource `{root_tech}` has no extracted RSDSSEGFD columns yet.")

        if infoobjs:
            io_summary_rows: List[Dict[str, Any]] = []
            io_details: List[tuple] = []
            for io_nm in infoobjs:
                io_anat = api_get(f"/generate/flow/infoobject/{io_nm}")
                if not io_anat:
                    continue
                saved_io = io_anat.get("saved_mapping") or {}
                io_summary_rows.append({
                    "InfoObject": io_nm,
                    "Description": io_anat.get("description", io_nm),
                    "BW Type": f"{io_anat.get('datatype', 'CHAR')}({io_anat.get('length', 10)})",
                    "Has Texts": bool(io_anat.get("has_texts")),
                    "Has Attributes": bool(io_anat.get("has_attributes")),
                    "Default Target": saved_io.get("target_name", io_nm),
                })
                io_details.append((io_nm, io_anat, saved_io))

            if io_summary_rows:
                st.markdown("#### Linked InfoObjects (#DIMENSION & #TEXT Tables)")
                _render_html_table(io_summary_rows, ["InfoObject", "Description", "BW Type", "Has Texts", "Has Attributes", "Default Target"], max_height=195)

            for io_nm, io_anat, saved_io in io_details:
                c_i1, c_i2 = st.columns([1.4, 0.8])
                with c_i1:
                    io_tgt = st.text_input(f"Target Dimension Name ({io_nm})", value=saved_io.get("target_name", io_nm), key=f"u_io_tgt_{io_nm}")
                with c_i2:
                    st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
                    inc_txt = st.checkbox(f"Include {io_nm}_TEXT", value=bool(io_anat.get("has_texts")) and bool(saved_io.get("include_texts", True)), disabled=not io_anat.get("has_texts"), key=f"u_io_txt_{io_nm}")
                st.session_state["unif_io_overrides"][io_nm] = {
                    "tech_name": io_nm,
                    "space_name": "",
                    "target_name": io_tgt,
                    "include_texts": inc_txt,
                    "strict_mirror": True,
                }
        elif root_type != "DATASOURCE":
            st.info("No linked InfoObjects attached to this scenario.")


def _render_scenario_step3_views_layer(scope: Dict[str, Any]) -> None:
    """Step 3: Transformations & CompositeProvider (#CUBE Views) inheriting Step 2 edits."""
    stages = scope.get("stages", {})
    trfns = stages.get("transformations", [])
    views = stages.get("views_ordered", [])
    st.session_state.setdefault("unif_hcpr_overrides", {})
    st.session_state["unif_ns"] = ""

    st.markdown("### Transformations & CompositeProvider Virtual `#CUBE` Views")

    adso_ov_map = st.session_state.get("unif_adso_overrides", {})
    live_renames: Dict[str, str] = {}
    live_excluded: set[str] = set()
    for _aname, aov in adso_ov_map.items():
        for fld in aov.get("fields") or []:
            src_f = str(fld.get("source_name") or fld.get("name", "")).upper().strip()
            tgt_f = str(fld.get("name", "")).strip()
            if src_f:
                if fld.get("include") is False:
                    live_excluded.add(src_f)
                elif tgt_f and tgt_f.upper() != src_f:
                    live_renames[src_f] = tgt_f

    if live_renames or live_excluded:
        st.success(
            f"**Option B Inheritance Active from Step 2:** "
            f"Renames={live_renames or '{}'}, Excluded={sorted(live_excluded) or '[]'}"
        )

    tab_cp, tab_tr = st.tabs([
        f"CompositeProvider Views (#CUBE) ({len(views)})",
        f"Feeding Transformations (RSTRAN) ({len(trfns)})",
    ])

    with tab_cp:
        if views:
            cp_containers = st.tabs([f"View {nm}" for nm in views]) if len(views) > 1 else [st.container()]
            for idx, cp_nm in enumerate(views):
                with cp_containers[idx]:
                    anat = api_get(f"/generate/flow/composite-provider/{cp_nm}")
                    if not anat:
                        continue
                    saved_cp = anat.get("saved_mapping") or {}
                    st.markdown(f"#### CompositeProvider `{cp_nm}` — {anat.get('description', cp_nm)} (#CUBE CQN View)")
                    c1, c2 = st.columns(2)
                    with c1:
                        cp_tgt = st.text_input("Target Datasphere View Name", value=saved_cp.get("target_name", cp_nm), key=f"u_cp_tgt_{cp_nm}")
                        cp_vmode = st.selectbox(
                            "CSN CQN View Export Mode",
                            options=["flattened_cte", "multi_view"],
                            index=0 if saved_cp.get("view_mode", "flattened_cte") == "flattened_cte" else 1,
                            format_func=lambda m: "Consolidated CQN View (1 #CUBE Entity + Pure SELECT SQL)" if m == "flattened_cte" else "Multi-Tier Linked Views (#RELATIONAL Tiers + #CUBE)",
                            key=f"u_cp_vmode_{cp_nm}",
                        )
                    with c2:
                        cp_lbl = st.text_input("Business Label", value=saved_cp.get("description", anat.get("description", cp_nm)), key=f"u_cp_lbl_{cp_nm}")
                        cp_ehv = st.checkbox("External HANA View Flag", value=bool(saved_cp.get("external_hana_view", anat.get("external_hana_view", False))), key=f"u_cp_ehv_{cp_nm}")

                    base_tree = dict(saved_cp.get("tree") or anat.get("tree", {}))
                    proj_fields = base_tree.get("fields", [])
                    if proj_fields:
                        rows_ui = []
                        for f in proj_fields:
                            raw_fn = str(f.get("name", ""))
                            fn_up = raw_fn.upper()
                            if fn_up in live_excluded:
                                continue
                            inherited_tgt = live_renames.get(fn_up, f.get("target_column", raw_fn))
                            rows_ui.append({
                                "include": bool(f.get("include", True)),
                                "source_name": raw_fn,
                                "name": raw_fn,
                                "target_column": inherited_tgt,
                                "label": f.get("label", raw_fn),
                                "type": f.get("type", "CHAR"),
                                "length": int(f.get("length", 30) or 30),
                                "decimals": int(f.get("decimals", 0) or 0),
                                "is_key": bool(f.get("is_key", False)),
                                "source_alias": f.get("source_alias", "L"),
                            })
                        base_tree["fields"] = _render_blue_tick_field_table(
                            rows_ui,
                            key_prefix=f"u_cp_fld_{cp_nm}",
                            target_key="target_column",
                        )
                    st.session_state["unif_hcpr_overrides"][cp_nm] = {
                        "tech_name": cp_nm,
                        "space_name": "",
                        "target_name": cp_tgt,
                        "description": cp_lbl,
                        "external_hana_view": cp_ehv,
                        "reusable_in_cp": True,
                        "bundle_dependencies": True,
                        "strict_associations": True,
                        "view_mode": cp_vmode,
                        "tree": base_tree,
                    }
        else:
            st.info("No CompositeProvider view layer in this scope — base tables and transformations export directly in Step 5.")

    with tab_tr:
        if trfns:
            tr_summary: List[Dict[str, Any]] = []
            tr_maps_by_name: Dict[str, List[Dict[str, Any]]] = {}
            for tr_nm in trfns:
                tr_obj = api_get(f"/repository/object/{tr_nm}") or {}
                tr_rm = tr_obj.get("raw_metadata", {})
                maps = tr_rm.get("mappings") or tr_rm.get("field_mappings") or []
                tr_summary.append({
                    "Transformation": tr_nm,
                    "Source Provider": tr_rm.get("source_provider", "?"),
                    "Target Provider": tr_rm.get("target_provider", "?"),
                    "Field Rules": len(maps),
                })
                tr_maps_by_name[tr_nm] = maps
            _render_html_table(tr_summary, ["Transformation", "Source Provider", "Target Provider", "Field Rules"], max_height=160)
            picked_tr = st.selectbox("Inspect Transformation Field Rules", options=trfns, key="u_trfn_inspect_sel")
            if picked_tr and tr_maps_by_name.get(picked_tr):
                st.dataframe(pd.DataFrame(tr_maps_by_name[picked_tr]), use_container_width=True, hide_index=True, height=235)
        else:
            st.info("No RSTRAN feeding transformations in this scenario scope.")


def _render_scenario_step4_bex_layer(scope: Dict[str, Any]) -> None:
    """Step 4: BEx Query Analytic Models (kind='analyticModel') without OLAP scorecard clutter."""
    stages = scope.get("stages", {})
    queries = stages.get("queries", [])
    st.session_state.setdefault("unif_bex_overrides", {})

    st.markdown("### Consumption Layer — BEx Queries (`kind: \"analyticModel\"`)")
    if not queries:
        st.info("This scenario ends at the View/ADSO layer (no BEx Queries attached). Proceed to Step 5 to validate and export the bundle.")
        return

    q_containers = st.tabs([f"Query {q}" for q in queries]) if len(queries) > 1 else [st.container()]
    for idx, q_nm in enumerate(queries):
        with q_containers[idx]:
            anat = api_get(f"/generate/flow/bex-query/{q_nm}")
            if not anat:
                continue
            saved_q = anat.get("saved_mapping") or {}
            st.markdown(f"#### BEx Query `{q_nm}` — {anat.get('description', q_nm)}")

            if anat.get("is_empty_shell"):
                st.warning(
                    f"**Empty Draft Query Shell in SAP BW:** `{q_nm}` has 0 Rows, 0 Key Figures, and 0 Variables in source BW. "
                    "It exports safely with a `RECORD_COUNT` measure fallback, or you can add Measures below."
                )

            b1, b2 = st.columns(2)
            with b1:
                q_tgt = st.text_input("Target Analytic Model Name", value=saved_q.get("target_name", q_nm), key=f"u_q_tgt_{q_nm}")
            with b2:
                q_lbl = st.text_input("Business Label", value=saved_q.get("description", anat.get("description", q_nm)), key=f"u_q_lbl_{q_nm}")

            raw_rows = saved_q.get("rows") if saved_q.get("rows") is not None else anat.get("rows", [])
            r_list = [
                {
                    "include": bool(r.get("include", True)) if isinstance(r, dict) else True,
                    "source_name": (r.get("source_name") or r.get("name", "")) if isinstance(r, dict) else str(r),
                    "name": r.get("name", "") if isinstance(r, dict) else str(r),
                    "label": r.get("label", r.get("name", "")) if isinstance(r, dict) else str(r),
                }
                for r in (raw_rows or [])
            ]
            raw_kfs = saved_q.get("key_figures") if saved_q.get("key_figures") is not None else anat.get("key_figures", [])
            kf_init = [
                {
                    "include": bool(k.get("include", True)),
                    "source_name": k.get("source_name") or k.get("tech_name", ""),
                    "tech_name": k.get("tech_name", ""),
                    "label": k.get("label", k.get("tech_name", "")),
                    "kf_type": k.get("kf_type", "CKF" if k.get("formula") else ("RKF" if k.get("restriction") else "BASE")),
                    "formula": k.get("formula") or "",
                }
                for k in (raw_kfs or [])
            ] or [{"include": True, "source_name": "", "tech_name": "", "label": "", "kf_type": "CKF", "formula": ""}]

            vars_list = anat.get("variables", []) or []
            fixed_filters = anat.get("fixed_filters", []) or []
            free_chars = anat.get("free_characteristics", []) or []

            qt_kf, qt_rows, qt_meta = st.tabs([
                f"Measures & CKF/RKF ({len(kf_init)})",
                f"Drilldown Rows ({len(r_list)})",
                f"Variables & Filters ({len(vars_list) + len(fixed_filters) + len(free_chars)})",
            ])

            with qt_kf:
                ed_kf = st.data_editor(pd.DataFrame(kf_init), num_rows="dynamic", use_container_width=True, height=235, key=f"u_q_kfs_{q_nm}")
                kfs_payload = [
                    {
                        "include": bool(r.get("include", True)),
                        "source_name": str(r.get("source_name") or r.get("tech_name", "")),
                        "tech_name": str(r.get("tech_name", "")),
                        "label": str(r.get("label", "")),
                        "kf_type": str(r.get("kf_type", "BASE")),
                        **({"formula": str(r["formula"])} if str(r.get("formula", "")).strip() else {}),
                    }
                    for r in ed_kf.to_dict(orient="records")
                    if str(r.get("tech_name", "")).strip()
                ]

            with qt_rows:
                if r_list:
                    rows_payload = _render_blue_tick_field_table(
                        r_list,
                        key_prefix=f"u_q_rows_{q_nm}",
                        target_key="name",
                    )
                else:
                    rows_payload = []
                    st.info("No explicit drilldown Rows defined on this query.")

            with qt_meta:
                if vars_list:
                    st.markdown("**BEx Variables (Input Parameters)**")
                    st.dataframe(pd.DataFrame(vars_list), use_container_width=True, hide_index=True, height=160)
                if fixed_filters:
                    st.markdown("**Fixed Characteristic Filters**")
                    st.dataframe(
                        pd.DataFrame([f if isinstance(f, dict) else {"Filter": str(f)} for f in fixed_filters]),
                        use_container_width=True,
                        hide_index=True,
                        height=150,
                    )
                if free_chars:
                    st.markdown("**Free Characteristics**")
                    st.dataframe(
                        pd.DataFrame([fc if isinstance(fc, dict) else {"Characteristic": str(fc)} for fc in free_chars]),
                        use_container_width=True,
                        hide_index=True,
                        height=150,
                    )
                if not vars_list and not fixed_filters and not free_chars:
                    st.info("No BEx Variables, Fixed Filters, or Free Characteristics defined on this query.")

            st.session_state["unif_bex_overrides"][q_nm] = {
                "tech_name": q_nm,
                "space_name": "",
                "target_name": q_tgt,
                "description": q_lbl,
                "infoprovider": anat.get("infoprovider", ""),
                "bundle_dependencies": True,
                "rows": rows_payload,
                "free_characteristics": free_chars,
                "fixed_filters": fixed_filters,
                "key_figures": kfs_payload,
                "variables": vars_list,
            }


def _render_scenario_step5_validate_deliver(root_tech: str, scope: Dict[str, Any]) -> None:
    """Step 5: Compile, Validate & Deliver the Connected Scenario Package."""
    st.markdown(f"### Unified Pre-Import Quality Gate & Package Delivery — `{root_tech}`")
    payload = {
        "root_tech_name": root_tech,
        "space_name": "",
        "view_mode": next(iter(st.session_state.get("unif_hcpr_overrides", {}).values()), {}).get("view_mode", "flattened_cte"),
        "save_mappings": True,
        "io_overrides": st.session_state.get("unif_io_overrides", {}),
        "adso_overrides": st.session_state.get("unif_adso_overrides", {}),
        "hcpr_overrides": st.session_state.get("unif_hcpr_overrides", {}),
        "bex_overrides": st.session_state.get("unif_bex_overrides", {}),
    }
    compiled = api_post("/generate/scenario/bundle", payload, timeout=45)
    if not compiled:
        return
    st.session_state["unif_bundle_result"] = compiled

    val = compiled.get("validation", {})
    csn_str = json.dumps(compiled.get("csn", {}), indent=2)
    sql_str = compiled.get("sql", "")
    cli_am_str = json.dumps(compiled.get("analytic_model_cli_csn", {}), indent=2) if compiled.get("analytic_model_cli_csn") else ""
    defs_cnt = len(compiled.get("csn", {}).get("definitions", {}))
    scope_q = ",".join(scope.get("scope_names", []))

    zip_cache_key = f"u_zip_cache_{root_tech}_{len(scope_q)}_{defs_cnt}"
    if st.session_state.get("u_zip_cache_key") != zip_cache_key:
        zb = api_get_bytes(f"/generate/export-package?scope={scope_q}") or st.session_state.get("hdr_zip_bytes")
        if zb:
            st.session_state["u_zip_bytes"] = zb
            st.session_state["u_zip_cache_key"] = zip_cache_key
    zip_bytes = st.session_state.get("u_zip_bytes")

    if val.get("valid"):
        st.success(f"All Pre-Import Gates PASSED — `{root_tech}` ({defs_cnt} self-contained entities) ready for SAP Datasphere.")
    else:
        st.error("Validation detected missing references or SQL blockers — review checks below.")

    d1, d2, d3, d4 = st.columns(4)
    with d1:
        if zip_bytes:
            st.download_button(
                label="Download .zip Package",
                data=zip_bytes,
                file_name=f"{root_tech}_bwmorph.zip",
                mime="application/zip",
                type="primary",
                use_container_width=True,
                key=f"u_dl_zip_{root_tech}",
            )
        else:
            st.button(".zip Unavailable", disabled=True, use_container_width=True, key=f"u_zip_na_{root_tech}")
    with d2:
        st.download_button(
            label=f"Complete CSN ({defs_cnt} entities)",
            data=csn_str,
            file_name=f"{root_tech}_scenario_bundle.csn.json",
            mime="application/json",
            type="secondary",
            use_container_width=True,
            key=f"u_dl_csn_{root_tech}",
        )
    with d3:
        if sql_str.strip():
            st.download_button(
                label="Pure SELECT SQL (.sql)",
                data=sql_str,
                file_name=f"{root_tech}.sql",
                mime="text/plain",
                type="secondary",
                use_container_width=True,
                key=f"u_dl_sql_{root_tech}",
            )
        else:
            st.button("CSN-Only Scenario", disabled=True, use_container_width=True, key=f"u_sql_na_{root_tech}")
    with d4:
        if st.button("Save & Mark Validated", type="secondary", use_container_width=True, key=f"u_save_btn_{root_tech}"):
            deliv = api_post(
                "/generate/deliver",
                {"tech_name": root_tech, "target_name": f"{root_tech}_scenario_bundle", "csn": compiled["csn"], "sql": sql_str},
            )
            if deliv:
                st.session_state["unif_delivery"] = deliv
                st.success(f"Saved complete bundle for `{root_tech}` and marked VALIDATED.")
                st.rerun()

    main_view_nm = compiled.get("main_view_name") or f"MAIN_VIEW_{root_tech.upper()}"
    st.caption(
        f"SAP Datasphere Import: Single CSN bundle includes Local Tables, #CUBE Views, Analytic Models (_AM), and unified lineage view {main_view_nm}. Go to Data Builder -> Import -> Import Objects from CSN/JSON File -> Select All -> Import -> Deploy, then search {main_view_nm} for full Impact & Lineage."
    )

    c_left, c_right = st.columns([1.05, 1.35])
    with c_left:
        st.markdown("#### Unified Pre-Import Quality Gates")
        gate_rows = [
            {
                "Gate Check": chk.get("name", ""),
                "Status": "PASS" if chk.get("passed") else "FAIL",
                "Details": chk.get("message", ""),
            }
            for chk in val.get("checks", [])
        ]
        if gate_rows:
            _render_html_table(gate_rows, ["Gate Check", "Status", "Details"], max_height=245)
        for w in compiled.get("warnings", []):
            st.warning(w)

        zip_entries: List[Dict[str, Any]] = []
        if zip_bytes:
            try:
                with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                    for info in zf.infolist():
                        zip_entries.append({"Archive Path": info.filename, "Bytes": info.file_size})
            except zipfile.BadZipFile:
                zip_entries = []

        inv_tabs_lbl = [
            f"Bundled Entities ({len(compiled.get('entities_summary') or [])})",
            f".zip Manifest ({len(zip_entries)})",
        ]
        if st.session_state.get("unif_delivery"):
            inv_tabs_lbl.append("Delivery Receipt")
        inv_tabs = st.tabs(inv_tabs_lbl)

        with inv_tabs[0]:
            if compiled.get("entities_summary"):
                st.dataframe(pd.DataFrame(compiled["entities_summary"]), use_container_width=True, hide_index=True, height=195)
            else:
                st.info("No entity summary entries returned.")
        with inv_tabs[1]:
            if zip_entries:
                _render_html_table(zip_entries, ["Archive Path", "Bytes"], max_height=195)
            else:
                st.info(".zip package manifest unavailable.")
        if st.session_state.get("unif_delivery") and len(inv_tabs) > 2:
            with inv_tabs[2]:
                deliv_obj = st.session_state["unif_delivery"]
                deliv_rows = [{"Field": str(k), "Value": str(v)} for k, v in deliv_obj.items()]
                _render_html_table(deliv_rows, ["Field", "Value"], max_height=195)

    with c_right:
        tabs_list = [
            "CSN v2.0 CQN JSON",
            "Pure SELECT SQL",
            "Multi-Tier / CTE SQLs",
        ]
        if cli_am_str:
            tabs_list.append("Analytic Model CLI")
        tabs = st.tabs(tabs_list)
        with tabs[0]:
            with st.container(height=360):
                st.code(csn_str, language="json")
        with tabs[1]:
            with st.container(height=360):
                if sql_str:
                    st.code(sql_str, language="sql")
                else:
                    st.info("Pure CSN Entity / Consumption View package (no standalone SQL required).")
        with tabs[2]:
            with st.container(height=360):
                for ts in compiled.get("tier_sqls") or []:
                    st.markdown(f"**Tier {ts.get('tier')}: `{ts.get('view_tech_name')}`** ({ts.get('operation')})")
                    st.code(ts.get("sql", ""), language="sql")
                if compiled.get("cte_sql_preview"):
                    st.markdown("**Readable WITH CTE Preview:**")
                    st.code(compiled["cte_sql_preview"], language="sql")
        if cli_am_str and len(tabs) > 3:
            with tabs[3]:
                with st.container(height=360):
                    st.code(cli_am_str, language="json")


# ------------------------------------------------------------------------------
# Shared State & Explorer Resolution Helpers
# ------------------------------------------------------------------------------
def _activate_root(target_name: str) -> None:
    if st.session_state.get("unif_root") != target_name:
        st.session_state["unif_root"] = target_name
        st.session_state["unif_stage"] = 1
        st.session_state["unif_bundle_result"] = None
        st.session_state["unif_delivery"] = None


def _build_page_wave_svg() -> str:
    """Clean SAP blue curved wave vector divider for the bottom of Page 2."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 72" preserveAspectRatio="none" '
        'style="width:100%;height:3.4rem;display:block;margin-top:0.85rem;border-radius:0 0 14px 14px;">'
        '<defs><linearGradient id="sapWave" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#0B3C9E"/><stop offset="55%" stop-color="#0A6CFF"/><stop offset="100%" stop-color="#2589FF"/>'
        '</linearGradient></defs>'
        '<path d="M0,38 C280,74 520,6 860,38 C1020,54 1120,30 1200,18 L1200,72 L0,72 Z" fill="url(#sapWave)"/>'
        '</svg>'
    )


def _resolve_explorer_and_active_root(total_cnt: int) -> Tuple[Dict[str, Any], Optional[str], Optional[Dict[str, Any]]]:
    include_std = bool(st.session_state.get("include_standard_queries", False))
    explorer = cached_explorer_tree(include_std) if total_cnt > 0 else {}
    infoareas = explorer.get("infoareas", [])
    all_catalog = explorer.get("all_objects", [])

    default_root = None
    for ia in infoareas:
        for sc in ia.get("scenarios", []):
            if sc.get("root_type") == "BEX_QUERY" and not sc.get("is_empty_shell"):
                default_root = sc["root_object"]
                break
        if default_root:
            break
    if not default_root and infoareas:
        for ia in infoareas:
            if ia.get("scenarios"):
                default_root = ia["scenarios"][0]["root_object"]
                break
    if not default_root and all_catalog:
        default_root = all_catalog[0]["tech_name"]

    active_root = st.session_state.get("unif_root") or default_root
    if active_root:
        st.session_state["unif_root"] = active_root

    scope = cached_graph_scope(active_root) if active_root else None
    return explorer, active_root, scope


# ------------------------------------------------------------------------------
# PAGE 1: LANDING PAGE (Minimal Single-Screen Entrypoint)
# ------------------------------------------------------------------------------
def render_landing_page() -> None:
    """Render minimal, responsive, single-screen landing page for BW Morph."""
    st.markdown(
        """
        <main class="bw-landing-main" aria-label="BW Morph overview">
            <div class="bw-landing-appname">BW Morph</div>
            <h1 class="bw-landing-h1">Migrate SAP BW to SAP Datasphere with zero data movement.</h1>
            <p class="bw-landing-desc">BW Morph reads your BW metadata read-only and builds a ready-to-import Datasphere package.</p>
        </main>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Next: Select BW Objects →", key="land_cta_select", type="primary"):
        st.session_state["nav_page"] = "select"
        st.rerun()


# ------------------------------------------------------------------------------
# PAGE 2: SYNC, EXPLORE & OBJECT SELECTION (Matches Clean Mockup + Top-Left Back)
# ------------------------------------------------------------------------------
def render_object_selection_page(
    explorer: Dict[str, Any],
    active_root: Optional[str],
    scope: Optional[Dict[str, Any]],
    total_cnt: int,
    sap_ok: bool,
    hana_ok: bool,
    keepalive_on: bool,
) -> None:
    top_back, top_mid, top_next = st.columns([0.15, 0.58, 0.27], vertical_alignment="center")
    with top_back:
        if st.button("← Back", key="p2_back_btn", type="secondary", use_container_width=True):
            st.session_state["nav_page"] = "landing"
            st.rerun()
    with top_mid:
        st.markdown('<h1 class="bw-sync-title">Sync, Explore &amp; Export <span>with Ease</span></h1><div class="bw-sync-bar"></div>', unsafe_allow_html=True)
    with top_next:
        if st.button(
            "Next: Migration Pipeline →",
            key="sel_proceed_btn",
            type="primary",
            use_container_width=True,
            disabled=(total_cnt == 0 or not active_root),
        ):
            st.session_state["nav_page"] = "pipeline"
            st.session_state["unif_stage"] = 1
            st.rerun()

    with st.container(border=True):
        a1, a2, a3, a4 = st.columns([1.25, 1.45, 0.95, 1.0], vertical_alignment="center")
        with a2:
            include_std_val = st.checkbox(
                "Include 2C* Standard S/4 Queries",
                value=bool(st.session_state.get("include_standard_queries", False)),
                key="sb_include_std_chk",
            )
            if include_std_val != bool(st.session_state.get("include_standard_queries", False)):
                st.session_state["include_standard_queries"] = include_std_val
                st.cache_data.clear()
                st.rerun()
        with a1:
            if st.button("Sync Live SAP Metadata", type="primary", use_container_width=True, key="sb_sync_btn"):
                if not sap_ok and not hana_ok:
                    st.error("Live SAP HTTP/HANA ports are unreachable. Using cached repository or .zip import.")
                else:
                    with st.spinner("Extracting live SAP BW metadata..."):
                        inc_q = "true" if include_std_val else "false"
                        scan_res = api_get(f"/scan/start?mode=live&limit=80&include_standard={inc_q}", timeout=90)
                        api_get("/classify/run")
                        api_get("/graph/build")
                    if scan_res:
                        st.session_state["unif_bundle_result"] = None
                        st.session_state["hdr_zip_key"] = None
                        st.session_state["sync_banner"] = f"Live sync completed ({scan_res.get('total_scanned', 0)} objects)."
                        st.cache_data.clear()
                        st.rerun()
        with a3:
            ka_lbl = "Keep-Alive: ON" if keepalive_on else "Enable Keep-Alive"
            if st.button(ka_lbl, type="secondary", use_container_width=True, key="sb_keepalive_btn"):
                api_post("/scan/keepalive/toggle", {"enabled": not keepalive_on})
                st.cache_data.clear()
                st.rerun()
        with a4:
            scope_names_q = ",".join((scope or {}).get("scope_names", [])) if scope else (active_root or "")
            built_key = f"hdr_zip_{active_root}_{len(scope_names_q)}" if active_root else ""
            if active_root and st.session_state.get("hdr_zip_key") == built_key and st.session_state.get("hdr_zip_bytes"):
                st.download_button(
                    label="Download .zip ✓",
                    data=st.session_state["hdr_zip_bytes"],
                    file_name=f"{active_root}_bwmorph.zip",
                    mime="application/zip",
                    type="secondary",
                    use_container_width=True,
                    key=f"p2_dl_zip_{active_root}",
                )
            else:
                if st.button("Export Scenario .zip", type="secondary", use_container_width=True, key="p2_prep_zip_btn", disabled=not active_root):
                    zb_hdr = api_get_bytes(f"/generate/export-package?scope={scope_names_q}")
                    if zb_hdr:
                        st.session_state["hdr_zip_bytes"] = zb_hdr
                        st.session_state["hdr_zip_key"] = built_key
                        st.rerun()

        if sap_ok or hana_ok:
            status_text = f"Live SAP S21 / HANA Active: {total_cnt} synced SAP BW objects ready in Explorer below."
        else:
            status_text = f"Offline Workspace Active: {total_cnt} synced SAP BW objects ready in Explorer below."
        st.markdown(f'<div class="bw-status-strip">{html_lib.escape(status_text)}</div>', unsafe_allow_html=True)

    all_catalog = explorer.get("all_objects", [])
    if total_cnt == 0 or not all_catalog:
        st.warning("Repository is empty. Click **Sync Live SAP Metadata** above to populate SAP BW objects.")
        return

    if st.session_state.get("sync_banner"):
        st.success(st.session_state["sync_banner"])

    with st.container(border=True):
        present_types = ["ALL"] + sorted({o["object_type"] for o in all_catalog if o["object_type"] in TYPE_LABELS})
        if st.session_state.get("unif_type_filter") not in present_types:
            st.session_state["unif_type_filter"] = "ALL"

        f1, f2 = st.columns([1.15, 1.35])
        with f1:
            picked_type = st.selectbox(
                "Filter by BW Object Type",
                options=present_types,
                index=present_types.index(st.session_state["unif_type_filter"]),
                format_func=lambda t: f"{TYPE_LABELS.get(t, t)}" + (f" ({len(all_catalog)})" if t == "ALL" else f" ({sum(1 for o in all_catalog if o['object_type'] == t)})"),
                key="exp_type_filter",
            )
            st.session_state["unif_type_filter"] = picked_type
        with f2:
            search_q = st.text_input(
                "Search by Name, InfoArea, or Description",
                value=st.session_state.get("unif_search_q", ""),
                placeholder="Type e.g. ZBW_Q001, ZCP_EKPO, ZAIS_EKPO...",
                key="exp_search_q",
            )
            st.session_state["unif_search_q"] = search_q

        filtered_items = all_catalog if picked_type == "ALL" else [o for o in all_catalog if o["object_type"] == picked_type]
        if search_q.strip():
            sq = search_q.strip().lower()
            filtered_items = [
                o for o in filtered_items
                if sq in o["tech_name"].lower()
                or sq in (o.get("description") or "").lower()
                or sq in (o.get("infoarea") or "").lower()
            ]

        if not filtered_items:
            st.info("No BW objects match the current type and search filter.")
            return

        obj_names = [o["tech_name"] for o in filtered_items]
        obj_meta = {o["tech_name"]: o for o in filtered_items}
        if active_root not in obj_names:
            active_root = obj_names[0]
            _activate_root(active_root)
            scope = cached_graph_scope(active_root)

        if st.session_state.get("exp_object_picker") not in obj_names:
            st.session_state["exp_object_picker"] = active_root

        picked_obj = st.selectbox(
            f"Select BW Object ({len(obj_names)})",
            options=obj_names,
            index=obj_names.index(active_root) if active_root in obj_names else 0,
            format_func=lambda nm: (
                f"{TYPE_TAGS.get(obj_meta[nm]['object_type'], '[OBJ]')} {nm} — "
                f"{(obj_meta[nm].get('description') or nm)[:42]} ({obj_meta[nm].get('infoarea') or 'BW'})"
            ),
            key="exp_object_picker",
        )
        if picked_obj and picked_obj != active_root:
            _activate_root(picked_obj)
            st.rerun()

        table_rows = [
            {
                "Tech Name": o["tech_name"],
                "BW Type": TYPE_LABELS.get(o["object_type"], o["object_type"]),
                "InfoArea": o.get("infoarea") or "BW",
                "Status": o.get("status", "PENDING"),
                "Description": o.get("description") or o["tech_name"],
            }
            for o in filtered_items[:80]
        ]
        _render_html_table(table_rows, ["Tech Name", "BW Type", "InfoArea", "Status", "Description"], max_height=165)

        sel_info = obj_meta.get(active_root, {})
        sel_rows = [
            {
                "Selected Object": str(active_root),
                "BW Type": str(TYPE_LABELS.get(sel_info.get("object_type", ""), sel_info.get("object_type", ""))),
                "InfoArea": str(sel_info.get("infoarea") or "BW"),
                "Connected Scope": f"{scope.get('total_in_scope', 0) if scope else 0} objects",
                "Pipeline Status": str(sel_info.get("status", "PENDING")),
            }
        ]
        _render_html_table(sel_rows, ["Selected Object", "BW Type", "InfoArea", "Connected Scope", "Pipeline Status"], max_height=90)

    st.markdown(_build_page_wave_svg(), unsafe_allow_html=True)


# ------------------------------------------------------------------------------
# PAGE 3: CONSTRAINED-WIDTH 5-STEP MIGRATION PIPELINE
# ------------------------------------------------------------------------------
def render_pipeline_page(
    active_root: Optional[str],
    scope: Optional[Dict[str, Any]],
    total_cnt: int,
) -> None:
    p3_back, p3_meta = st.columns([0.16, 0.84], vertical_alignment="center")
    with p3_back:
        if st.button("← Back", key="p3_back_btn", type="secondary", use_container_width=True):
            st.session_state["nav_page"] = "select"
            st.rerun()

    if total_cnt == 0 or not active_root:
        st.warning("No BW object selected yet. Select a BW object first.")
        return

    if not scope:
        scope = cached_graph_scope(active_root)
    if not scope:
        st.error(f"Could not resolve dependency scope for `{active_root}`.")
        return

    with p3_meta:
        st.markdown(
            f'<div style="text-align:right;"><span class="bw-scenario-pill">Active Scenario: {html_lib.escape(str(active_root))} &middot; {scope.get("total_in_scope", 0)} connected objects</span></div>',
            unsafe_allow_html=True,
        )

    stages_nav = [
        "1. BW Explorer & Flow",
        "2. Sources & ADSOs",
        "3. Views (#CUBE)",
        "4. BEx Analytic Model",
        "5. Validate & Deliver",
    ]
    cur_step = _render_top_stepper_bar(stages_nav, "unif_stage")

    with st.container(border=True):
        if cur_step == 1:
            _render_scenario_step1_explorer_flow(active_root, scope)
        elif cur_step == 2:
            _render_scenario_step2_base_layer(scope)
        elif cur_step == 3:
            _render_scenario_step3_views_layer(scope)
        elif cur_step == 4:
            _render_scenario_step4_bex_layer(scope)
        elif cur_step == 5:
            _render_scenario_step5_validate_deliver(active_root, scope)


# ------------------------------------------------------------------------------
# Main Application Entrypoint & 3-Page Router
# ------------------------------------------------------------------------------
if "nav_page" not in st.session_state:
    st.session_state["nav_page"] = "landing"
if "unif_stage" not in st.session_state:
    st.session_state["unif_stage"] = 1
if "unif_type_filter" not in st.session_state:
    st.session_state["unif_type_filter"] = "ALL"

cur_page = st.session_state["nav_page"]
_inject_theme_css(cur_page)

if cur_page == "landing":
    render_landing_page()
else:
    health = cached_health()
    if not health:
        st.error("FastAPI backend is not reachable at http://127.0.0.1:8001. Start it first.")
        st.stop()

    stats = cached_repo_stats()
    total_cnt = stats.get("total_objects", 0)
    sap_ok = bool(health and health.get("sap_reachable"))
    hana_ok = bool(health and health.get("hana_reachable"))
    keepalive_on = bool(health and health.get("keepalive_enabled"))
    explorer, active_root, scope = _resolve_explorer_and_active_root(total_cnt)

    if cur_page == "select":
        render_object_selection_page(explorer, active_root, scope, total_cnt, sap_ok, hana_ok, keepalive_on)
    elif cur_page == "pipeline":
        render_pipeline_page(active_root, scope, total_cnt)
