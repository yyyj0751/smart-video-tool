"""
表现层 (Presentation Layer - Pro Studio Web UI v3.2 · Best-First & Seedance Direct Edition)
核心体验升级：
1. 【极简严选侧边栏】：将最佳方案前置——默认仅需填写 1 个密钥即可驱动「火山全能旗舰（豆包+Seedream+Seedance）」或「智谱免费方案」，
   复杂多平台混搭与细节参数全部折叠收纳，界面清爽零杂乱；
2. 【双模式主工作台】：
   - 模式 A：图文转完整演示大片（智能分镜 -> Seedance 动态工坊 -> 配音字幕配乐混剪）；
   - 模式 B：Seedance 提示词直出视频（输入一句提示词或上传首帧图，直接生成并下载高清动态视频）。
"""

import importlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

import db_service
import tts_service
import llm_service
import seedance_service
import render_service
import demo_assets

# 云端热更新防旧缓存保护
for _mod in (
    db_service,
    tts_service,
    llm_service,
    seedance_service,
    render_service,
    demo_assets,
):
    importlib.reload(_mod)

from demo_assets import DEMO_TEMPLATES, get_demo_bundle
from llm_service import (
    IMAGE_ART_STYLES,
    IMAGE_PROVIDERS,
    LLM_PROVIDERS,
    SCRIPT_STYLES,
    generate_ai_illustration,
    generate_storyboard,
    test_api_connection,
)
from render_service import (
    THEMES,
    render_presentation_video,
    render_scene_preview_frame,
)
from seedance_service import (
    SEEDANCE_PROMPT_PRESETS,
    SEEDANCE_PROVIDERS,
    VIDEO_DISPLAY_MODES,
    generate_seedance_video_clip,
)
from tts_service import (
    BGM_OPTIONS,
    SPEECH_RATES,
    VOICE_OPTIONS,
    split_narration_clauses,
)

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
AI_IMG_DIR = BASE_DIR / "data" / "ai_images"
AI_VID_DIR = BASE_DIR / "data" / "ai_videos"
OUTPUT_DIR = BASE_DIR / "data" / "outputs"

st.set_page_config(
    page_title="智能图文与 Seedance 短视频生成工坊",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==================== 全局精装修 CSS ====================
st.markdown(
    """
    <style>
    .stApp { background-color: #f8fafc; }
    header[data-testid="stHeader"] {
        background-color: rgba(248, 250, 252, 0.85);
        backdrop-filter: blur(6px);
    }
    .block-container {
        padding-top: 3.6rem !important;
        padding-bottom: 2.5rem !important;
        max-width: 1300px;
    }
    section[data-testid="stSidebar"] {
        background-color: #ffffff;
        border-right: 1px solid #e2e8f0;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 2.2rem !important;
    }

    /* 统一分段开关激活态为蓝紫色 */
    button[aria-pressed="true"] {
        background-color: #eef2ff !important;
        border-color: #4f46e5 !important;
        color: #3730a3 !important;
        font-weight: 700 !important;
    }

    button[kind="primary"],
    div.stDownloadButton > button[kind="primary"] {
        background: linear-gradient(135deg, #4f46e5 0%, #2563eb 100%) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.05rem !important;
        box-shadow: 0 4px 14px rgba(79, 70, 229, 0.23) !important;
        transition: all 0.18s ease !important;
    }
    button[kind="primary"]:hover,
    div.stDownloadButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #4338ca 0%, #1d4ed8 100%) !important;
        box-shadow: 0 6px 18px rgba(79, 70, 229, 0.33) !important;
        transform: translateY(-1px);
    }

    button[kind="secondary"],
    div.stDownloadButton > button[kind="secondary"] {
        border-radius: 10px !important;
        border: 1px solid #cbd5e1 !important;
        background-color: #ffffff !important;
        color: #1e293b !important;
        font-weight: 500 !important;
    }
    button[kind="secondary"]:hover {
        border-color: #6366f1 !important;
        color: #4338ca !important;
        background-color: #f5f3ff !important;
    }

    .hero-banner {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 52%, #3730a3 100%);
        border: 1px solid rgba(129, 140, 248, 0.35);
        border-radius: 16px;
        padding: 1.25rem 1.65rem;
        color: #f8fafc;
        box-shadow: 0 10px 26px rgba(15, 23, 42, 0.13);
        margin-bottom: 0.9rem;
    }
    .hero-header-row {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .hero-title {
        font-size: 1.56rem;
        font-weight: 800;
        letter-spacing: 0.3px;
        color: #ffffff;
        margin: 0;
    }
    .hero-ver {
        background: rgba(99, 102, 241, 0.38);
        border: 1px solid rgba(165, 180, 252, 0.55);
        color: #e0e7ff;
        font-size: 0.77rem;
        font-weight: 700;
        padding: 0.16rem 0.66rem;
        border-radius: 999px;
    }
    .hero-sub {
        font-size: 0.88rem;
        color: #cbd5e1;
        margin: 0.3rem 0 0.78rem 0;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.48rem;
    }
    .status-pill {
        background: rgba(255, 255, 255, 0.12);
        border: 1px solid rgba(255, 255, 255, 0.2);
        padding: 0.2rem 0.68rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        color: #f1f5f9;
    }
    .pill-green {
        background: rgba(16, 185, 129, 0.24);
        border-color: rgba(52, 211, 153, 0.55);
        color: #a7f3d0;
    }
    .pill-purple {
        background: rgba(168, 85, 247, 0.28);
        border-color: rgba(216, 180, 254, 0.6);
        color: #f3e8ff;
    }
    .pill-cyan {
        background: rgba(6, 182, 212, 0.28);
        border-color: rgba(103, 232, 249, 0.65);
        color: #cffafe;
    }

    .pick-card {
        border-radius: 11px;
        padding: 0.68rem 0.85rem;
        font-size: 0.8rem;
        line-height: 1.45;
        margin: 0.25rem 0 0.65rem 0;
    }
    .pick-best {
        background: linear-gradient(135deg, #eef2ff 0%, #e0e7ff 100%);
        border: 1px solid #a5b4fc;
        color: #1e1b4b;
    }
    .pick-free {
        background: #ecfdf5;
        border: 1px solid #6ee7b7;
        color: #065f46;
    }
    .pick-custom {
        background: #f8fafc;
        border: 1px solid #cbd5e1;
        color: #334155;
    }

    .metric-card {
        border-radius: 12px;
        padding: 0.72rem 0.85rem;
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3px solid #4f46e5;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        text-align: center;
    }
    .metric-num {
        font-size: 1.2rem;
        font-weight: 800;
        color: #0f172a;
    }
    .metric-txt {
        font-size: 0.76rem;
        color: #64748b;
        margin-top: 0.14rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==================== 初始化数据库与会话状态 ====================
db_service.init_db()

defaults: Dict[str, Any] = {
    "studio_mode": "storyboard",  # "storyboard" | "seedance_direct"
    "active_stage": 1,
    "raw_text": "",
    "uploaded_image_paths": [],
    "video_title": "智能图文演示短视频",
    "scenes": [],
    "current_project_id": None,
    "last_video_path": "",
    "last_srt_path": "",
    "last_duration": "",
    "last_sub_count": "",
    "engine_used": "待生成",
    "volc_master_key": "",
    "zhipu_free_key": "",
    "api_keys_map": {},
    "img_keys_map": {},
    "seedance_key": "",
    "direct_prompt": SEEDANCE_PROMPT_PRESETS["chip_macro"]["prompt"],
    "direct_ref_img": "",
    "direct_last_video": "",
    "direct_history": [],
    "video_display_mode": "fullscreen_broll",
    "sb_rev": 0,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ==================== 左侧边栏：严选最佳方案前置（极简零杂乱） ====================
with st.sidebar:
    st.markdown("### 核心引擎精选")

    suite_mode = st.segmented_control(
        "选择推荐配置方案",
        options=["火山全能旗舰", "智谱免费方案", "自由混搭"],
        default="火山全能旗舰",
    ) or "火山全能旗舰"

    # 初始化各引擎运行时变量
    api_key = ""
    base_url = ""
    model_name = "offline-rule-engine"
    p_tier = "offline"
    tier_badge = "离线引擎"

    img_provider_key = "none_card"
    img_api_key = ""
    img_base_url = ""
    image_model = "built-in-vector-card"
    img_tier = "offline"
    auto_ai_image = False

    sd_enabled = False
    sd_api_key = ""
    sd_base_url = "https://ark.cn-beijing.volces.com/api/v3"
    sd_model = "doubao-seedance-1-0-pro-250528"
    sd_use_i2v = True

    # ---------------- 方案 A：最佳推荐 · 火山方舟一码全通 ----------------
    if suite_mode == "火山全能旗舰":
        st.markdown(
            '<div class="pick-card pick-best">'
            "<b>[最佳推荐 · 一码全通]</b> 仅需填 1 个火山方舟 Key，同时驱动 <b>豆包脚本 + Seedream 生图 + Seedance 动态视频</b>（新号自带体验额度）。"
            '<br/><a href="https://console.volcengine.com/ark/region:ark+cn-beijing/apikey" target="_blank" style="font-weight:700;color:#3730a3;">前往火山方舟获取 API Key →</a>'
            "</div>",
            unsafe_allow_html=True,
        )
        v_key = st.text_input(
            "火山方舟 API Key",
            value=st.session_state.volc_master_key,
            type="password",
            placeholder="粘贴火山方舟 ARK API Key",
        )
        st.session_state.volc_master_key = v_key
        st.session_state.seedance_key = v_key

        sd_models_top = [
            "doubao-seedance-1-0-pro-250528",
            "doubao-seedance-2-0",
            "doubao-seedance-2-0-fast",
            "doubao-seedance-2-5-260628",
            "doubao-seedance-2-6-261215",
            "doubao-seedance-1-0-lite-t2v-250428",
            "doubao-seedance-1-0-lite-i2v-250428",
            "手动输入火山模型号 / ep-xxxx...",
        ]
        picked_sd = st.selectbox("Seedance 视频模型", options=sd_models_top, index=0)
        if picked_sd.startswith("手动输入"):
            sd_model = st.text_input(
                "粘贴火山后台模型 ID 或 ep-xxxx",
                value="doubao-seedance-1-0-pro-250528",
            )
        else:
            sd_model = picked_sd

        if v_key.strip():
            # 绑定火山全家桶（若用户仅开通了 Seedance 未开通文本模型，分镜时会自动无感回退离线拆分，绝不报错）
            api_key = v_key
            base_url = "https://ark.cn-beijing.volces.com/api/v3"
            model_name = "doubao-1-5-pro-32k-250115"
            p_tier = "paid"
            tier_badge = "火山旗舰"

            img_provider_key = "paid_volc_seedream"
            img_api_key = v_key
            img_base_url = "https://ark.cn-beijing.volces.com/api/v3"
            image_model = "doubao-seedream-3-0-t2i-250415"
            img_tier = "paid"

            sd_enabled = True
            sd_api_key = v_key

        auto_ai_image = st.toggle(
            "分镜缺图自动 AI 绘图", value=False, help="若在火山开通了 Seedream 模型可开启自动配图"
        )

    # ---------------- 方案 B：零成本精选 · 智谱双免费 / 免 Key 离线 ----------------
    elif suite_mode == "智谱免费方案":
        st.markdown(
            '<div class="pick-card pick-free">'
            "<b>[零成本白嫖首选]</b> 填 1 个智谱免费 Key 即享 <b>GLM-4-Flash 文案 + CogView-3-Flash 免费自动配图</b>；留空不填则直接走本地免 Key 离线引擎！"
            '<br/><a href="https://open.bigmodel.cn/usercenter/apikeys" target="_blank" style="font-weight:700;color:#065f46;">免费领取智谱 API Key →</a>'
            "</div>",
            unsafe_allow_html=True,
        )
        z_key = st.text_input(
            "智谱免费 API Key（留空=离线免Key模式）",
            value=st.session_state.zhipu_free_key,
            type="password",
            placeholder="粘贴智谱 Key，或不填直接使用离线模式",
        )
        st.session_state.zhipu_free_key = z_key

        if z_key.strip():
            api_key = z_key
            base_url = "https://open.bigmodel.cn/api/paas/v4/"
            model_name = "glm-4-flash"
            p_tier = "free"
            tier_badge = "智谱免费"

            img_provider_key = "zhipu_cogview"
            img_api_key = z_key
            img_base_url = "https://open.bigmodel.cn/api/paas/v4"
            image_model = "cogview-3-flash"
            img_tier = "free"
            auto_ai_image = st.toggle("分镜缺图自动免费 AI 绘图", value=True)

        with st.expander("可选：额外接入 Seedance 动态视频", expanded=False):
            opt_sd_key = st.text_input(
                "火山方舟 Seedance Key",
                value=st.session_state.seedance_key,
                type="password",
            )
            st.session_state.seedance_key = opt_sd_key
            sd_model = st.text_input(
                "Seedance 模型 ID", value="doubao-seedance-1-0-pro-250528"
            )
            if opt_sd_key.strip():
                sd_enabled = True
                sd_api_key = opt_sd_key

    # ---------------- 方案 C：高阶自由混搭（DeepSeek / 通义千问+万相 / OpenAI 等） ----------------
    else:
        st.markdown(
            '<div class="pick-card pick-custom">'
            "<b>[高级自由混搭]</b> 可分别指定不同平台的付费或免费接口（例如：DeepSeek 写文案 + 阿里云通义万相画图 + Seedance 生视频）。"
            "</div>",
            unsafe_allow_html=True,
        )
        with st.expander("文本分镜接口 (DeepSeek / 千问 / Kimi 等)", expanded=True):
            provider_key = st.selectbox(
                "文本服务商",
                options=list(LLM_PROVIDERS.keys()),
                format_func=lambda k: LLM_PROVIDERS[k]["label"],
                index=2,  # 默认指向 DeepSeek
            )
            pcfg = LLM_PROVIDERS[provider_key]
            p_tier = pcfg["tier"]
            tier_badge = pcfg["tier_badge"]
            base_url = pcfg["base_url"]
            model_name = pcfg["default_model"]

            if p_tier != "offline":
                api_key = st.text_input(
                    "文本 API Key",
                    value=st.session_state.api_keys_map.get(provider_key, ""),
                    type="password",
                    key=f"adv_llm_{provider_key}",
                )
                st.session_state.api_keys_map[provider_key] = api_key
                m_list = list(pcfg["models"]) + ["手动输入模型名..."]
                pm = st.selectbox("文本模型", m_list, index=0)
                model_name = (
                    st.text_input("自定义文本模型", value=pcfg["default_model"])
                    if pm.startswith("手动")
                    else pm
                )
                base_url = st.text_input("文本 Base URL", value=base_url)
                if st.button("测试文本接口", use_container_width=True):
                    ok, msg = test_api_connection(api_key, base_url, model_name)
                    (st.success if ok else st.error)(msg)

        with st.expander("AI 生图接口 (通义万相 / DALL·E / FLUX)", expanded=False):
            img_provider_key = st.selectbox(
                "生图服务商",
                options=list(IMAGE_PROVIDERS.keys()),
                format_func=lambda k: IMAGE_PROVIDERS[k]["label"],
                index=1,  # 阿里云通义万相
            )
            icfg = IMAGE_PROVIDERS[img_provider_key]
            img_tier = icfg["tier"]
            img_base_url = icfg["base_url"]
            image_model = icfg["default_model"]

            if icfg["protocol"] not in ("none", "pollinations"):
                img_api_key = st.text_input(
                    "生图 API Key",
                    value=st.session_state.img_keys_map.get(img_provider_key, ""),
                    type="password",
                    key=f"adv_img_{img_provider_key}",
                )
                st.session_state.img_keys_map[img_provider_key] = img_api_key
                im_list = list(icfg["models"]) + ["手动输入生图模型..."]
                pim = st.selectbox("生图模型", im_list, index=0)
                image_model = (
                    st.text_input("自定义生图模型", value=icfg["default_model"])
                    if pim.startswith("手动")
                    else pim
                )
                auto_ai_image = st.toggle(
                    "自动为缺图页生图", value=bool(img_api_key.strip())
                )

        with st.expander("Seedance 动态视频接口", expanded=True):
            adv_sd_key = st.text_input(
                "火山方舟 Seedance Key",
                value=st.session_state.seedance_key,
                type="password",
                key="adv_sd_key",
            )
            st.session_state.seedance_key = adv_sd_key
            sd_m_opts = SEEDANCE_PROVIDERS["volc_seedance"]["models"] + [
                "手动输入模型号 / ep-xxxx..."
            ]
            psdm = st.selectbox("Seedance 型号", sd_m_opts, index=0)
            sd_model = (
                st.text_input(
                    "自定义 Seedance 模型或 ep-xxxx",
                    value="doubao-seedance-1-0-pro-250528",
                )
                if psdm.startswith("手动")
                else psdm
            )
            sd_base_url = st.text_input("Seedance 网关地址", value=sd_base_url)
            if adv_sd_key.strip():
                sd_enabled = True
                sd_api_key = adv_sd_key

    st.divider()
    st.markdown("### 画面与配音核心")

    aspect_ratio = (
        st.segmented_control(
            "视频画幅比例",
            options=["16:9", "9:16"],
            format_func=lambda r: "16:9 横屏演示" if r == "16:9" else "9:16 竖屏短视频",
            default="16:9",
        )
        or "16:9"
    )

    theme_options = {k: v["label"].split("（")[0] for k, v in THEMES.items()}
    theme_key = st.selectbox(
        "视觉配色主题",
        options=list(theme_options.keys()),
        format_func=lambda k: theme_options[k],
        index=0,
    )

    voice_label = st.selectbox(
        "解说配音音色", list(VOICE_OPTIONS.keys()), index=0
    )
    voice_code = VOICE_OPTIONS[voice_label]

    # 进阶细节统一折叠收纳，保持主边栏极度清爽
    art_style_key = "3d_tech"
    speech_rate = "+10%"
    bgm_key = "tech_pulse"
    with st.expander("更多视听细节（语速 / 配乐 / 画风 / 混剪版式）", expanded=False):
        rate_label = st.selectbox("口播语速节奏", list(SPEECH_RATES.keys()), index=0)
        speech_rate = SPEECH_RATES[rate_label]

        bgm_key = st.selectbox(
            "背景轻音乐",
            options=list(BGM_OPTIONS.keys()),
            format_func=lambda k: BGM_OPTIONS[k],
            index=0,
        )

        art_style_key = st.selectbox(
            "AI 插画统一画风",
            options=list(IMAGE_ART_STYLES.keys()),
            format_func=lambda k: IMAGE_ART_STYLES[k]["label"],
            index=0,
        )

        sd_use_i2v = st.toggle(
            "Seedance 优先图生视频 (I2V)",
            value=True,
            help="有配图的分镜自动以配图作为首帧生成动态视频",
        )

        st.session_state.video_display_mode = st.selectbox(
            "Seedance 混剪版式",
            options=list(VIDEO_DISPLAY_MODES.keys()),
            format_func=lambda k: VIDEO_DISPLAY_MODES[k],
            index=0,
        )

    with st.expander("历史项目存档 (SQLite)", expanded=False):
        history_list = db_service.list_projects(limit=6)
        if not history_list:
            st.caption("暂无保存的项目记录")
        else:
            for proj in history_list:
                status_tag = {
                    "COMPLETED": "已出片",
                    "RENDERING": "渲染中",
                    "FAILED": "失败",
                }.get(proj["status"], "草稿")
                with st.container(border=True):
                    st.markdown(f"**#{proj['id']} {proj['title']}** `{status_tag}`")
                    hc1, hc2 = st.columns(2)
                    if hc1.button(
                        "加载", key=f"load_{proj['id']}", use_container_width=True
                    ):
                        st.session_state.studio_mode = "storyboard"
                        st.session_state.current_project_id = proj["id"]
                        st.session_state.video_title = proj["title"]
                        st.session_state.raw_text = proj["raw_text"]
                        st.session_state.scenes = proj["storyboard"]
                        st.session_state.last_video_path = proj.get("video_path", "")
                        st.session_state.last_srt_path = proj.get("srt_path", "")
                        st.session_state.engine_used = "历史存档"
                        hist_imgs = [
                            sc.get("image_path", "")
                            for sc in proj["storyboard"]
                            if sc.get("image_path") and Path(sc["image_path"]).exists()
                        ]
                        st.session_state.uploaded_image_paths = list(
                            dict.fromkeys(hist_imgs)
                        )
                        st.session_state.sb_rev += 1
                        st.session_state.active_stage = (
                            3
                            if (
                                st.session_state.last_video_path
                                and Path(st.session_state.last_video_path).exists()
                            )
                            else 2
                        )
                        st.rerun()
                    if hc2.button(
                        "删除", key=f"del_{proj['id']}", use_container_width=True
                    ):
                        db_service.delete_project(proj["id"])
                        st.rerun()


# ==================== 主页面顶部 Hero 状态看板 ====================
llm_pill_cls = (
    "pill-green"
    if (p_tier == "free" and api_key.strip())
    else ("pill-purple" if (p_tier == "paid" and api_key.strip()) else "")
)
llm_status_txt = (
    f"{tier_badge} · {model_name.split('/')[-1]}"
    if (p_tier != "offline" and api_key.strip())
    else "免 Key 离线引擎"
)
sd_pill_cls = "pill-cyan" if (sd_enabled and sd_api_key.strip()) else ""
sd_status_txt = (
    f"已连接 ({sd_model})"
    if (sd_enabled and sd_api_key.strip())
    else "待填入火山 Key"
)

st.markdown(
    f"""
    <div class="hero-banner">
        <div class="hero-header-row">
            <div class="hero-title">智能图文与 Seedance 短视频生成工坊</div>
            <span class="hero-ver">Pro Studio v3.2</span>
        </div>
        <div class="hero-sub">既支持「长文自动分镜 + 配音字幕混剪成片」，也支持「输入一句提示词直接调用 Seedance 生成高清动态视频」</div>
        <div class="badge-row">
            <span class="status-pill {llm_pill_cls}">分镜引擎：{llm_status_txt}</span>
            <span class="status-pill {sd_pill_cls}">Seedance 视频：{sd_status_txt}</span>
            <span class="status-pill">画幅与主题：{aspect_ratio} · {theme_options[theme_key]}</span>
            <span class="status-pill">配音：{voice_label.split('（')[0]} ({speech_rate})</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==================== 顶部主工作模式切换栏 ====================
mode_c1, mode_c2 = st.columns(2)
if mode_c1.button(
    "图文转完整演示大片（智能分镜 + 配音字幕合成）",
    type="primary" if st.session_state.studio_mode == "storyboard" else "secondary",
    use_container_width=True,
):
    st.session_state.studio_mode = "storyboard"
    st.rerun()

if mode_c2.button(
    "Seedance 提示词直出视频（一句话 / 首帧图生视频）",
    type="primary" if st.session_state.studio_mode == "seedance_direct" else "secondary",
    use_container_width=True,
):
    st.session_state.studio_mode = "seedance_direct"
    st.rerun()


# ==============================================================================
# 独立快捷模式：Seedance 提示词直出动态视频工作台
# ==============================================================================
if st.session_state.studio_mode == "seedance_direct":
    with st.container(border=True):
        st.markdown("#### Seedance 提示词直出动态视频工作台")
        st.caption(
            "无需走分镜和配音流程：直接输入一段画面与镜头运动描述（或上传一张首帧参考图），一键调用火山方舟 Seedance 生成动态 MP4 视频。"
        )

        # 精选灵感提示词一键填入栏
        st.markdown("**精选电影级运镜灵感（点击一键填入）：**")
        preset_cols = st.columns(len(SEEDANCE_PROMPT_PRESETS))
        for p_i, (p_k, p_obj) in enumerate(SEEDANCE_PROMPT_PRESETS.items()):
            if preset_cols[p_i].button(
                p_obj["title"], key=f"sd_pre_{p_k}", use_container_width=True
            ):
                st.session_state.direct_prompt = p_obj["prompt"]
                st.rerun()

        d_left, d_right = st.columns([3, 2])
        with d_left:
            prompt_val = st.text_area(
                "视频画面与镜头运动提示词（支持中文或英文）：",
                value=st.session_state.direct_prompt,
                height=155,
                placeholder="描述主体动作、环境光影与镜头运动（如：推镜头、环绕航拍、慢动作特写）...",
            )
            st.session_state.direct_prompt = prompt_val

            ref_upload = st.file_uploader(
                "可选：上传首帧参考图（传图即自动开启 I2V 图生视频让照片动起来；不传则为纯文生视频 T2V）",
                type=["png", "jpg", "jpeg", "webp"],
                key="direct_ref_uploader",
            )
            if ref_upload is not None:
                UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                ref_dest = (
                    UPLOAD_DIR
                    / f"direct_{datetime.now().strftime('%H%M%S')}_{ref_upload.name}"
                )
                ref_dest.write_bytes(ref_upload.getbuffer())
                st.session_state.direct_ref_img = str(ref_dest)

            if (
                st.session_state.direct_ref_img
                and Path(st.session_state.direct_ref_img).exists()
            ):
                rc1, rc2 = st.columns([3, 1])
                rc1.caption(
                    f"已绑定首帧图：`{Path(st.session_state.direct_ref_img).name}`（将以图生视频模式驱动）"
                )
                if rc2.button("移除首帧图"):
                    st.session_state.direct_ref_img = ""
                    st.rerun()

            p_c1, p_c2, p_c3 = st.columns(3)
            d_ratio = p_c1.selectbox(
                "视频画幅比例", ["16:9", "9:16", "1:1"], index=0
            )
            d_res = p_c2.selectbox("生成清晰度", ["720p", "1080p"], index=0)
            d_dur = p_c3.selectbox(
                "单段时长",
                [5, 10],
                format_func=lambda s: f"{s} 秒",
                index=0,
            )

            if st.button(
                f"立即调用 Seedance ({sd_model}) 生成动态视频",
                type="primary",
                use_container_width=True,
            ):
                if not sd_api_key.strip():
                    st.warning(
                        "请先在左侧边栏顶部粘贴你的「火山方舟 API Key」（若刚在自由混搭模式，请在 Seedance 栏填 Key）！"
                    )
                elif not st.session_state.direct_prompt.strip():
                    st.warning("请输入视频画面提示词！")
                else:
                    prog_box = st.status(
                        "正在向火山方舟提交 Seedance 视频生成任务...", expanded=True
                    )
                    has_ref = bool(
                        st.session_state.direct_ref_img
                        and Path(st.session_state.direct_ref_img).exists()
                    )
                    v_file, v_msg = generate_seedance_video_clip(
                        prompt=st.session_state.direct_prompt,
                        save_dir=AI_VID_DIR,
                        api_key=sd_api_key,
                        base_url=sd_base_url,
                        model=sd_model,
                        aspect_ratio=d_ratio,
                        duration_sec=d_dur,
                        resolution=d_res,
                        ref_image_path=(
                            st.session_state.direct_ref_img if has_ref else ""
                        ),
                        use_i2v=has_ref,
                        filename_prefix="seedance_direct",
                        progress_cb=lambda m: prog_box.write(f"· {m}"),
                    )
                    if v_file:
                        st.session_state.direct_last_video = v_file
                        st.session_state.direct_history.insert(
                            0,
                            {
                                "path": v_file,
                                "prompt": st.session_state.direct_prompt[:36],
                                "spec": f"{d_ratio} · {d_res} · {d_dur}s",
                            },
                        )
                        prog_box.update(label=v_msg, state="complete", expanded=False)
                        st.rerun()
                    else:
                        prog_box.update(
                            label="生成未成功，请查看下方详细原因", state="error"
                        )
                        st.error(v_msg)

        with d_right:
            st.markdown("**成片预览与下载**")
            if (
                st.session_state.direct_last_video
                and Path(st.session_state.direct_last_video).exists()
            ):
                dv_path = Path(st.session_state.direct_last_video)
                st.video(str(dv_path))
                st.caption(
                    f"文件：`{dv_path.name}` ({dv_path.stat().st_size / 1024 / 1024:.2f} MB)"
                )
                st.download_button(
                    label="下载 Seedance 高清动态视频 (.mp4)",
                    data=dv_path.read_bytes(),
                    file_name=dv_path.name,
                    mime="video/mp4",
                    type="primary",
                    use_container_width=True,
                )
            else:
                st.info(
                    "在左侧填好提示词并点击生成后（约需 30~60 秒），高清动态视频将直接在此处播放并提供一键下载。"
                )

            if len(st.session_state.direct_history) > 1:
                with st.expander(
                    f"本次会话已生成的其他视频 ({len(st.session_state.direct_history)} 条)"
                ):
                    for h_i, h_item in enumerate(st.session_state.direct_history):
                        hp = Path(h_item["path"])
                        if hp.exists():
                            st.caption(f"{h_i + 1}. `{h_item['spec']}` {h_item['prompt']}…")
                            if st.button(
                                f"切换预览 #{h_i + 1}",
                                key=f"hist_v_{h_i}",
                                use_container_width=True,
                            ):
                                st.session_state.direct_last_video = str(hp)
                                st.rerun()


# ==============================================================================
# 完整成片模式：图文转多幕配音演示大片（三步向导）
# ==============================================================================
else:
    has_scenes = len(st.session_state.scenes) > 0
    nav_c1, nav_c2, nav_c3 = st.columns(3)
    if nav_c1.button(
        "① 素材导入与 AI 策划",
        type="primary" if st.session_state.active_stage == 1 else "secondary",
        use_container_width=True,
    ):
        st.session_state.active_stage = 1
        st.rerun()

    if nav_c2.button(
        f"② 分镜与 Seedance 工坊 ({len(st.session_state.scenes)} 幕)"
        if has_scenes
        else "② 分镜与 Seedance 工坊",
        type="primary" if st.session_state.active_stage == 2 else "secondary",
        disabled=(not has_scenes),
        use_container_width=True,
    ):
        st.session_state.active_stage = 2
        st.rerun()

    if nav_c3.button(
        "③ 混剪影院与成片导出",
        type="primary" if st.session_state.active_stage == 3 else "secondary",
        disabled=(not has_scenes),
        use_container_width=True,
    ):
        st.session_state.active_stage = 3
        st.rerun()

    # -------------------- 视图 1：素材导入与策划 --------------------
    if st.session_state.active_stage == 1:
        with st.container(border=True):
            st.markdown("#### 第一步：导入图文素材与编导风格设定")

            tpl_cols = st.columns([2, 2, 2, 1])
            for t_idx, (t_key, t_info) in enumerate(DEMO_TEMPLATES.items()):
                if tpl_cols[t_idx].button(
                    str(t_info["name"]),
                    key=f"tpl_btn_{t_key}",
                    use_container_width=True,
                ):
                    bundle = get_demo_bundle(BASE_DIR, template_key=t_key)
                    st.session_state.raw_text = str(bundle["text"])
                    st.session_state.uploaded_image_paths = list(bundle["images"])  # type: ignore
                    st.rerun()

            if tpl_cols[3].button("清空重填", use_container_width=True):
                st.session_state.raw_text = ""
                st.session_state.uploaded_image_paths = []
                st.rerun()

            in_left, in_right = st.columns([3, 2])
            with in_left:
                raw_text_val = st.text_area(
                    "原始文章 / 报告段落 / 科普文稿：",
                    value=st.session_state.raw_text,
                    height=205,
                    placeholder="在此粘贴需要转成演示短视频的文字资料...",
                )
                st.session_state.raw_text = raw_text_val

                opt_c1, opt_c2 = st.columns([2, 1])
                style_key = opt_c1.selectbox(
                    "口播解说词风格",
                    options=list(SCRIPT_STYLES.keys()),
                    format_func=lambda k: SCRIPT_STYLES[k],
                    index=0,
                )
                target_scenes = opt_c2.slider(
                    "期望分镜幕数", min_value=3, max_value=6, value=4
                )

            with in_right:
                uploaded_files = st.file_uploader(
                    "上传本地参考配图（可选，上传后亦可用 Seedance 让图动起来）：",
                    type=["png", "jpg", "jpeg", "webp"],
                    accept_multiple_files=True,
                )
                if uploaded_files:
                    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                    saved_paths: List[str] = []
                    stamp = datetime.now().strftime("%H%M%S")
                    for uf in uploaded_files:
                        dest = UPLOAD_DIR / f"{stamp}_{uf.name}"
                        dest.write_bytes(uf.getbuffer())
                        saved_paths.append(str(dest))
                    st.session_state.uploaded_image_paths = saved_paths

                valid_uploads = [
                    p
                    for p in st.session_state.uploaded_image_paths
                    if Path(p).exists()
                ]
                if valid_uploads:
                    cap_c1, cap_c2 = st.columns([3, 1])
                    cap_c1.caption(f"已就绪本地配图（共 {len(valid_uploads)} 张）")
                    if cap_c2.button("清空配图", key="clear_imgs"):
                        st.session_state.uploaded_image_paths = []
                        st.rerun()
                    g_cols = st.columns(min(3, len(valid_uploads)))
                    for i, p in enumerate(valid_uploads[:3]):
                        g_cols[i].image(
                            p, caption=Path(p).name[:12], use_container_width=True
                        )
                else:
                    if sd_enabled and sd_api_key.strip():
                        st.success(
                            f"已就绪 Seedance (`{sd_model}`)：生成分镜后可一键将各幕转化为动态视频片段！"
                        )
                    elif auto_ai_image and img_provider_key != "none_card":
                        st.success(
                            f"已启用 AI 自动生图：将调用 `{image_model.split('/')[-1]}` 为每幕绘制插图。"
                        )
                    else:
                        st.info(
                            "未传图时默认使用动态几何信息卡；也可在左侧填入火山或智谱 Key 解锁 AI 动态视频/配图。"
                        )

            st.write("")
            if st.button(
                "生成 AI 分镜脚本并进入故事板工坊 →",
                type="primary",
                use_container_width=True,
            ):
                if not st.session_state.raw_text.strip():
                    st.warning("请先输入一段文字素材，或点击上方示例按钮！")
                else:
                    status_box = st.status("正在生成分镜与运镜脚本...", expanded=True)
                    try:
                        res = generate_storyboard(
                            raw_text=st.session_state.raw_text,
                            image_paths=valid_uploads,
                            api_key=api_key,
                            base_url=base_url,
                            model=model_name,
                            style_key=style_key,
                            target_scenes=target_scenes,
                            auto_ai_image=auto_ai_image,
                            img_provider_key=img_provider_key,
                            img_api_key=img_api_key,
                            img_base_url=img_base_url,
                            image_model=image_model,
                            art_style_key=art_style_key,
                            image_save_dir=AI_IMG_DIR,
                            progress_cb=lambda msg: status_box.write(f"· {msg}"),
                        )
                    except Exception:
                        status_box.write(
                            "文本接口未开通或暂不可用，已自动使用本地规则引擎完成分镜拆解..."
                        )
                        res = generate_storyboard(
                            raw_text=st.session_state.raw_text,
                            image_paths=valid_uploads,
                            style_key=style_key,
                            target_scenes=target_scenes,
                            auto_ai_image=False,
                        )

                    st.session_state.video_title = res["video_title"]
                    st.session_state.scenes = res["scenes"]
                    st.session_state.engine_used = res.get("engine", "离线引擎")
                    proj_id = db_service.save_project(
                        title=st.session_state.video_title,
                        raw_text=st.session_state.raw_text,
                        storyboard=st.session_state.scenes,
                        theme=theme_key,
                        aspect_ratio=aspect_ratio,
                        voice=voice_code,
                        status="DRAFT",
                    )
                    st.session_state.current_project_id = proj_id
                    st.session_state.last_video_path = ""
                    st.session_state.sb_rev += 1
                    st.session_state.active_stage = 2
                    status_box.update(
                        label=f"成功生成 {len(st.session_state.scenes)} 幕演示分镜！",
                        state="complete",
                        expanded=False,
                    )
                    st.rerun()

    # -------------------- 视图 2：分镜与 Seedance 工坊 --------------------
    elif st.session_state.active_stage == 2 and has_scenes:
        total_sc = len(st.session_state.scenes)
        total_chars = sum(
            len(sc.get("narration", "")) for sc in st.session_state.scenes
        )
        est_seconds = max(5, int(total_chars / 4.6))
        img_covered = sum(
            1
            for sc in st.session_state.scenes
            if sc.get("image_path") and Path(sc["image_path"]).exists()
        )
        vid_covered = sum(
            1
            for sc in st.session_state.scenes
            if sc.get("video_clip_path") and Path(sc["video_clip_path"]).exists()
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.markdown(
            f'<div class="metric-card"><div class="metric-num">{total_sc} 幕</div><div class="metric-txt">分镜总页数</div></div>',
            unsafe_allow_html=True,
        )
        m2.markdown(
            f'<div class="metric-card"><div class="metric-num">约 {est_seconds} 秒</div><div class="metric-txt">预估成片总时长 ({total_chars} 字)</div></div>',
            unsafe_allow_html=True,
        )
        m3.markdown(
            f'<div class="metric-card"><div class="metric-num">{vid_covered} 视频 / {img_covered} 配图</div><div class="metric-txt">动态视频与图片覆盖</div></div>',
            unsafe_allow_html=True,
        )
        m4.markdown(
            f'<div class="metric-card"><div class="metric-num" style="font-size:1.0rem;line-height:1.5rem;">{st.session_state.engine_used}</div><div class="metric-txt">脚本策划引擎</div></div>',
            unsafe_allow_html=True,
        )
        st.write("")

        with st.container(border=True):
            bar1, bar2, bar3, bar4, bar5 = st.columns([2.5, 1.4, 1.2, 0.9, 0.9])
            bar1.markdown("#### 第二步：分镜故事板与 Seedance 动态视频工作台")

            if bar2.button(
                "批量 Seedance 生视频", type="primary", use_container_width=True
            ):
                if not sd_api_key.strip():
                    st.warning("请先在左侧边栏填入火山方舟 API Key！")
                else:
                    todo_vids = [
                        i
                        for i, s in enumerate(st.session_state.scenes)
                        if not s.get("video_clip_path")
                        or not Path(s["video_clip_path"]).exists()
                    ]
                    if not todo_vids:
                        st.info("所有分镜均已绑定动态视频！")
                    else:
                        sd_box = st.status(
                            f"正在批量为 {len(todo_vids)} 幕生成 Seedance 动态视频...",
                            expanded=True,
                        )
                        ok_vids = 0
                        for s_idx in todo_vids:
                            sc_item = st.session_state.scenes[s_idx]
                            v_prompt = sc_item.get("video_prompt") or sc_item.get(
                                "image_prompt", sc_item.get("title", "")
                            )
                            v_file, v_info = generate_seedance_video_clip(
                                prompt=v_prompt,
                                save_dir=AI_VID_DIR,
                                api_key=sd_api_key,
                                base_url=sd_base_url,
                                model=sd_model,
                                aspect_ratio=aspect_ratio,
                                duration_sec=5,
                                resolution="720p",
                                ref_image_path=sc_item.get("image_path", ""),
                                use_i2v=sd_use_i2v,
                                filename_prefix=f"batch_vid_s{s_idx + 1:02d}",
                                progress_cb=lambda msg, _i=s_idx: sd_box.write(
                                    f"[第 {_i + 1} 幕] {msg}"
                                ),
                            )
                            if v_file:
                                st.session_state.scenes[s_idx][
                                    "video_clip_path"
                                ] = v_file
                                ok_vids += 1
                            else:
                                sd_box.write(f"[第 {s_idx + 1} 幕未成功] {v_info}")

                        if ok_vids > 0:
                            st.session_state.sb_rev += 1
                            sd_box.update(
                                label=f"成功生成 {ok_vids} 段动态视频！",
                                state="complete",
                            )
                            st.rerun()
                        else:
                            sd_box.update(
                                label="生成未成功，请展开查看提示", state="error"
                            )

            if bar3.button("批量 AI 补全配图", use_container_width=True):
                if img_provider_key == "none_card" or not img_api_key.strip():
                    st.warning("请先在左侧填入支持生图的智谱/火山/自由混搭 API Key！")
                else:
                    missing_indices = [
                        i
                        for i, s in enumerate(st.session_state.scenes)
                        if not s.get("image_path")
                        or not Path(s["image_path"]).exists()
                    ]
                    if not missing_indices:
                        st.info("所有分镜均已有配图！")
                    else:
                        p_box = st.progress(0.0, text="正在批量绘制 AI 插图...")
                        generated_cnt = 0
                        for step_i, s_idx in enumerate(missing_indices):
                            sc_item = st.session_state.scenes[s_idx]
                            p_box.progress(
                                step_i / len(missing_indices),
                                text=f"正在为第 {s_idx + 1} 幕绘制插图...",
                            )
                            g_path, _ = generate_ai_illustration(
                                prompt=sc_item.get(
                                    "image_prompt", sc_item.get("title", "")
                                ),
                                save_dir=AI_IMG_DIR,
                                filename_prefix=f"batch_s{s_idx + 1:02d}",
                                img_provider_key=img_provider_key,
                                api_key=img_api_key,
                                base_url=img_base_url,
                                image_model=image_model,
                                art_style_key=art_style_key,
                            )
                            if g_path:
                                st.session_state.scenes[s_idx]["image_path"] = g_path
                                generated_cnt += 1
                        p_box.progress(1.0, text="完成！")
                        if generated_cnt > 0:
                            st.session_state.sb_rev += 1
                            st.rerun()
                        else:
                            st.error("未能生成配图，请确认对应生图模型已在后台开通。")

            if bar4.button("+ 新增分镜", use_container_width=True):
                next_id = total_sc + 1
                st.session_state.scenes.append(
                    {
                        "scene_id": next_id,
                        "title": f"补充看点 {next_id}",
                        "bullets": ["核心补充说明要点一", "核心补充说明要点二"],
                        "narration": "这里输入本幕补充讲解的口播解说词。",
                        "image_path": "",
                        "image_prompt": "Modern clean technology concept illustration, high detail",
                        "video_prompt": "Cinematic smooth camera push-in shot of modern high-tech system, realistic lighting",
                        "video_clip_path": "",
                    }
                )
                st.session_state.sb_rev += 1
                st.rerun()

            if bar5.button("保存草稿", use_container_width=True):
                pid = db_service.save_project(
                    title=st.session_state.video_title,
                    raw_text=st.session_state.raw_text,
                    storyboard=st.session_state.scenes,
                    theme=theme_key,
                    aspect_ratio=aspect_ratio,
                    voice=voice_code,
                    project_id=st.session_state.current_project_id,
                    status="DRAFT",
                )
                st.session_state.current_project_id = pid
                st.toast("已保存至 SQLite 数据库！")

            st.session_state.video_title = st.text_input(
                "演示短视频总标题：", value=st.session_state.video_title
            )

            available_imgs = [""] + [
                p
                for p in st.session_state.uploaded_image_paths
                if Path(p).exists()
            ]
            for sc in st.session_state.scenes:
                ip = sc.get("image_path", "")
                if ip and Path(ip).exists() and ip not in available_imgs:
                    available_imgs.append(ip)

            rev = st.session_state.sb_rev
            tab_labels = [
                f"第 {i + 1} 幕{' [动态]' if (sc.get('video_clip_path') and Path(sc['video_clip_path']).exists()) else ''} · {sc.get('title', '')[:5]}"
                for i, sc in enumerate(st.session_state.scenes)
            ] + ["故事板总览墙"]
            tabs = st.tabs(tab_labels)

            updated_scenes: List[Dict[str, Any]] = []
            action_cmd = ("", -1)

            for idx, sc in enumerate(st.session_state.scenes):
                with tabs[idx]:
                    edit_col, prev_col = st.columns([3, 2])
                    cur_vid_clip = str(sc.get("video_clip_path", ""))
                    has_vid_clip = bool(cur_vid_clip and Path(cur_vid_clip).exists())

                    with edit_col:
                        hdr_c1, hdr_c2, hdr_c3, hdr_c4 = st.columns([5, 1, 1, 1])
                        new_title = hdr_c1.text_input(
                            f"第 {idx + 1} 幕小标题",
                            value=sc.get("title", ""),
                            key=f"sc_title_{rev}_{idx}",
                        )
                        if hdr_c2.button(
                            "前移", key=f"up_{rev}_{idx}", disabled=(idx == 0)
                        ):
                            action_cmd = ("move_up", idx)
                        if hdr_c3.button(
                            "后移",
                            key=f"dn_{rev}_{idx}",
                            disabled=(idx == total_sc - 1),
                        ):
                            action_cmd = ("move_down", idx)
                        if hdr_c4.button(
                            "删除",
                            key=f"del_sc_{rev}_{idx}",
                            disabled=(total_sc <= 1),
                        ):
                            action_cmd = ("delete", idx)

                        bullets_str = "\n".join(sc.get("bullets", []))
                        new_bullets_raw = st.text_area(
                            "核心看点列表（每行一条）",
                            value=bullets_str,
                            height=82,
                            key=f"sc_bul_{rev}_{idx}",
                        )
                        new_bullets = [
                            b.strip()
                            for b in new_bullets_raw.splitlines()
                            if b.strip()
                        ]

                        new_narration = st.text_area(
                            f"口播解说词（{len(sc.get('narration', ''))} 字 · 约 {max(2, int(len(sc.get('narration', '')) / 4.6))} 秒）",
                            value=sc.get("narration", ""),
                            height=82,
                            key=f"sc_nar_{rev}_{idx}",
                        )

                        cur_img = sc.get("image_path", "")
                        sel_idx = (
                            available_imgs.index(cur_img)
                            if cur_img in available_imgs
                            else 0
                        )
                        chosen_img = st.selectbox(
                            "静态配图（开启 I2V 时亦作为 Seedance 首帧图）",
                            options=available_imgs,
                            index=sel_idx,
                            format_func=lambda p: (
                                "动态几何信息卡（无外部图）"
                                if not p
                                else f"配图：{Path(p).name}"
                            ),
                            key=f"sc_img_{rev}_{idx}",
                        )

                        new_vid_prompt = st.text_input(
                            "Seedance 视频运镜提示词（可直接修改为中文或英文）",
                            value=sc.get(
                                "video_prompt",
                                f"Cinematic smooth camera push-in shot showcasing {new_title}, realistic high-tech motion",
                            ),
                            key=f"sc_vprm_{rev}_{idx}",
                        )
                        new_img_prompt = sc.get(
                            "image_prompt",
                            f"Modern technology concept illustration of {new_title}",
                        )

                        btn_c1, btn_c2, btn_c3 = st.columns([2, 2, 1.2])
                        if btn_c1.button(
                            "Seedance 生成本幕视频",
                            key=f"gen_vid_{rev}_{idx}",
                            type="primary",
                            use_container_width=True,
                        ):
                            if not sd_api_key.strip():
                                st.warning("请先在左侧边栏填入火山方舟 API Key！")
                            else:
                                live_tip = st.empty()
                                v_out, v_msg = generate_seedance_video_clip(
                                    prompt=new_vid_prompt,
                                    save_dir=AI_VID_DIR,
                                    api_key=sd_api_key,
                                    base_url=sd_base_url,
                                    model=sd_model,
                                    aspect_ratio=aspect_ratio,
                                    duration_sec=5,
                                    resolution="720p",
                                    ref_image_path=chosen_img,
                                    use_i2v=sd_use_i2v,
                                    filename_prefix=f"scene_{idx + 1:02d}_seedance",
                                    progress_cb=lambda m: live_tip.info(m),
                                )
                                live_tip.empty()
                                if v_out:
                                    st.session_state.scenes[idx][
                                        "video_clip_path"
                                    ] = v_out
                                    st.session_state.scenes[idx][
                                        "video_prompt"
                                    ] = new_vid_prompt
                                    st.session_state.sb_rev += 1
                                    st.rerun()
                                else:
                                    st.error(v_msg)

                        if btn_c2.button(
                            "AI 生成静态配图",
                            key=f"gen_img_{rev}_{idx}",
                            use_container_width=True,
                        ):
                            if (
                                img_provider_key == "none_card"
                                or not img_api_key.strip()
                            ):
                                st.warning("请先在左侧填入支持生图的 API Key！")
                            else:
                                with st.spinner(
                                    f"正在调用 `{image_model}` 绘制插图..."
                                ):
                                    gen_file, gen_msg = generate_ai_illustration(
                                        prompt=new_vid_prompt or new_img_prompt,
                                        save_dir=AI_IMG_DIR,
                                        filename_prefix=f"scene_{idx + 1:02d}",
                                        img_provider_key=img_provider_key,
                                        api_key=img_api_key,
                                        base_url=img_base_url,
                                        image_model=image_model,
                                        art_style_key=art_style_key,
                                    )
                                    if gen_file:
                                        st.session_state.scenes[idx][
                                            "image_path"
                                        ] = gen_file
                                        st.session_state.sb_rev += 1
                                        st.rerun()
                                    else:
                                        st.error(f"生图失败：{gen_msg}")

                        if has_vid_clip and btn_c3.button(
                            "移除视频",
                            key=f"clr_vid_{rev}_{idx}",
                            use_container_width=True,
                        ):
                            st.session_state.scenes[idx]["video_clip_path"] = ""
                            st.session_state.sb_rev += 1
                            st.rerun()

                    new_sc_obj = {
                        "scene_id": idx + 1,
                        "title": new_title,
                        "bullets": new_bullets,
                        "narration": new_narration,
                        "image_path": chosen_img,
                        "image_prompt": new_img_prompt,
                        "video_prompt": new_vid_prompt,
                        "video_clip_path": cur_vid_clip if has_vid_clip else "",
                    }
                    updated_scenes.append(new_sc_obj)

                    with prev_col:
                        clauses = split_narration_clauses(new_narration)
                        step_opts = [
                            f"第 {ci + 1} 句" for ci in range(len(clauses))
                        ] + ["全览态"]
                        picked_step = (
                            st.segmented_control(
                                "合成画面实时预览",
                                options=step_opts,
                                default=step_opts[0],
                                key=f"prev_step_{rev}_{idx}",
                            )
                            or step_opts[0]
                        )

                        if picked_step == "全览态":
                            vis_cnt = None
                            act_idx = 0
                            p_sub = clauses[0]
                        else:
                            c_idx = min(
                                len(clauses) - 1,
                                max(0, step_opts.index(picked_step)),
                            )
                            nb_cnt = max(1, min(4, len(new_bullets)))
                            act_idx = min(
                                nb_cnt - 1,
                                int((c_idx * nb_cnt) / max(1, len(clauses))),
                            )
                            vis_cnt = act_idx + 1
                            p_sub = clauses[c_idx]

                        p_arr = render_scene_preview_frame(
                            video_title=st.session_state.video_title,
                            scene=new_sc_obj,
                            scene_idx=idx,
                            total_scenes=total_sc,
                            subtitle_text=p_sub,
                            theme_key=theme_key,
                            aspect_ratio=aspect_ratio,
                            visible_bullet_count=vis_cnt,
                            active_bullet_idx=act_idx,
                            video_display_mode=st.session_state.video_display_mode,
                        )
                        st.image(p_arr, use_container_width=True)

                        if has_vid_clip:
                            with st.expander("播放本幕 Seedance 原始动态片段"):
                                st.video(cur_vid_clip)

            cmd, target_i = action_cmd
            if cmd == "delete" and total_sc > 1:
                updated_scenes.pop(target_i)
                st.session_state.scenes = updated_scenes
                st.session_state.sb_rev += 1
                st.rerun()
            elif cmd == "move_up" and target_i > 0:
                updated_scenes[target_i - 1], updated_scenes[target_i] = (
                    updated_scenes[target_i],
                    updated_scenes[target_i - 1],
                )
                st.session_state.scenes = updated_scenes
                st.session_state.sb_rev += 1
                st.rerun()
            elif cmd == "move_down" and target_i < total_sc - 1:
                updated_scenes[target_i + 1], updated_scenes[target_i] = (
                    updated_scenes[target_i],
                    updated_scenes[target_i + 1],
                )
                st.session_state.scenes = updated_scenes
                st.session_state.sb_rev += 1
                st.rerun()
            else:
                st.session_state.scenes = updated_scenes

            with tabs[-1]:
                grid_cols = st.columns(
                    min(3, max(1, len(st.session_state.scenes)))
                )
                for g_i, g_sc in enumerate(st.session_state.scenes):
                    with grid_cols[g_i % len(grid_cols)]:
                        g_first = split_narration_clauses(
                            g_sc.get("narration", "")
                        )[0]
                        g_arr = render_scene_preview_frame(
                            video_title=st.session_state.video_title,
                            scene=g_sc,
                            scene_idx=g_i,
                            total_scenes=len(st.session_state.scenes),
                            subtitle_text=g_first,
                            theme_key=theme_key,
                            aspect_ratio=aspect_ratio,
                            video_display_mode=st.session_state.video_display_mode,
                        )
                        st.image(
                            g_arr,
                            caption=f"第 {g_i + 1} 幕：{g_sc.get('title', '')}",
                            use_container_width=True,
                        )

            st.divider()
            b_nav1, b_nav2 = st.columns([1, 2])
            if b_nav1.button("← 返回修改素材", use_container_width=True):
                st.session_state.active_stage = 1
                st.rerun()
            if b_nav2.button(
                "下一步：前往混剪影院导出完整大片 →",
                type="primary",
                use_container_width=True,
            ):
                st.session_state.active_stage = 3
                st.rerun()

    # -------------------- 视图 3：混剪影院与成片导出 --------------------
    elif st.session_state.active_stage == 3 and has_scenes:
        with st.container(border=True):
            st.markdown("#### 第三步：动态音视频混剪合成与多格式导出")

            vid_clip_cnt = sum(
                1
                for s in st.session_state.scenes
                if s.get("video_clip_path")
                and Path(s["video_clip_path"]).exists()
            )

            cfg_c1, cfg_c2, cfg_c3 = st.columns(3)
            dynamic_reveal = cfg_c1.toggle(
                "要点逐条发光高亮 + 镜头推进", value=True
            )
            enable_sfx = cfg_c2.toggle(
                "叠加翻页水晶铃音与弹出轻音效", value=True
            )
            fps_choice = cfg_c3.selectbox(
                "编码流畅度",
                options=[18, 24, 15],
                format_func=lambda f: {
                    18: "18 FPS（均衡流畅）",
                    24: "24 FPS（电影高帧率 · 推荐动态视频）",
                    15: "15 FPS（极速合成）",
                }[f],
                index=(1 if vid_clip_cnt > 0 else 0),
            )

            if vid_clip_cnt > 0:
                st.session_state.video_display_mode = st.radio(
                    f"已包含 {vid_clip_cnt} 段 Seedance 动态视频，选择混剪版式：",
                    options=list(VIDEO_DISPLAY_MODES.keys()),
                    format_func=lambda k: VIDEO_DISPLAY_MODES[k],
                    index=(
                        0
                        if st.session_state.video_display_mode
                        == "fullscreen_broll"
                        else 1
                    ),
                    horizontal=True,
                )

            act_c1, act_c2 = st.columns([1, 3])
            if act_c1.button("← 返回分镜工坊", use_container_width=True):
                st.session_state.active_stage = 2
                st.rerun()

            if act_c2.button(
                "开始合成高清配音演示短视频 (.mp4)",
                type="primary",
                use_container_width=True,
            ):
                pid = db_service.save_project(
                    title=st.session_state.video_title,
                    raw_text=st.session_state.raw_text,
                    storyboard=st.session_state.scenes,
                    theme=theme_key,
                    aspect_ratio=aspect_ratio,
                    voice=voice_code,
                    project_id=st.session_state.current_project_id,
                    status="RENDERING",
                )
                st.session_state.current_project_id = pid

                prog_bar = st.progress(0.0, text="正在启动混剪合成引擎...")
                try:
                    result = render_presentation_video(
                        video_title=st.session_state.video_title,
                        scenes=st.session_state.scenes,
                        output_dir=OUTPUT_DIR,
                        theme_key=theme_key,
                        aspect_ratio=aspect_ratio,
                        voice=voice_code,
                        speech_rate=speech_rate,
                        bgm_style=bgm_key,
                        dynamic_reveal=dynamic_reveal,
                        enable_sfx=enable_sfx,
                        fps=fps_choice,
                        video_display_mode=st.session_state.video_display_mode,
                        progress_callback=lambda p, msg: prog_bar.progress(
                            min(1.0, float(p)), text=msg
                        ),
                    )
                    st.session_state.last_video_path = result["video_path"]
                    st.session_state.last_srt_path = result["srt_path"]
                    st.session_state.last_duration = result["duration"]
                    st.session_state.last_sub_count = result.get(
                        "subtitle_count", ""
                    )
                    db_service.update_project_status(
                        pid,
                        status="COMPLETED",
                        video_path=result["video_path"],
                        srt_path=result["srt_path"],
                    )
                    st.success(
                        f"合成成功！全片总时长 {result['duration']} 秒。"
                    )
                except Exception as err:
                    db_service.update_project_status(pid, status="FAILED")
                    st.error(f"合成异常：{err}")

            if (
                st.session_state.last_video_path
                and Path(st.session_state.last_video_path).exists()
            ):
                st.divider()
                v_path = Path(st.session_state.last_video_path)
                vid_col, dl_col = st.columns([3, 2])
                with vid_col:
                    st.video(str(v_path))
                with dl_col:
                    st.markdown("##### 成片交付与多格式下载")
                    with st.container(border=True):
                        st.markdown(f"- **文件名**：`{v_path.name}`")
                        st.markdown(
                            f"- **规格**：`{aspect_ratio} HD · {fps_choice}fps`"
                        )
                        if st.session_state.last_duration:
                            st.markdown(
                                f"- **时长**：`{st.session_state.last_duration} 秒`（`{st.session_state.last_sub_count}` 条同步字幕）"
                            )
                        st.markdown(
                            f"- **大小**：`{v_path.stat().st_size / 1024 / 1024:.2f} MB`"
                        )

                    st.download_button(
                        label="下载高清 MP4 演示短视频",
                        data=v_path.read_bytes(),
                        file_name=v_path.name,
                        mime="video/mp4",
                        type="primary",
                        use_container_width=True,
                    )
                    if (
                        st.session_state.last_srt_path
                        and Path(st.session_state.last_srt_path).exists()
                    ):
                        s_path = Path(st.session_state.last_srt_path)
                        st.download_button(
                            label="下载 SRT 时间轴字幕 (.srt)",
                            data=s_path.read_bytes(),
                            file_name=s_path.name,
                            mime="text/plain",
                            use_container_width=True,
                        )
                    sb_export = json.dumps(
                        {
                            "video_title": st.session_state.video_title,
                            "scenes": st.session_state.scenes,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    st.download_button(
                        label="导出分镜脚本 (.json)",
                        data=sb_export.encode("utf-8"),
                        file_name=f"storyboard_{v_path.stem}.json",
                        mime="application/json",
                        use_container_width=True,
                    )
