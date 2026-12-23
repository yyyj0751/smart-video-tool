"""
表现层 (Presentation Layer - Pro Studio Web UI v2.5)
智能图文转演示短视频生成工坊：
1. 独立解耦「文本分镜大模型」与「AI 文生图大模型」（均支持付费商业接口与免费接口自由混搭）；
2. 统一电光蓝紫渐变视觉设计体系，彻底消除默认刺眼红撞色与按钮文字截断；
3. 沉浸式三步向导切换工作台（① 素材与策划台 -> ② 分镜画布与 AI 配图室 -> ③ 渲染影院与交付中心）。
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

import db_service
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
    add_subtitle_overlay,
    render_base_slide,
    render_presentation_video,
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
OUTPUT_DIR = BASE_DIR / "data" / "outputs"

st.set_page_config(
    page_title="智能图文转演示短视频工坊 v2.5",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==================== 全局精装修 CSS（统一蓝紫视觉体系，消除默认番茄红） ====================
st.markdown(
    """
    <style>
    /* 页面整体容器与背景 */
    .stApp {
        background-color: #f8fafc;
    }
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2.5rem;
        max-width: 1300px;
    }
    section[data-testid="stSidebar"] {
        background-color: #ffffff;
        border-right: 1px solid #e2e8f0;
    }

    /* 主按钮统一升级为高级电光蓝紫渐变（覆盖默认红色） */
    button[kind="primary"],
    div.stDownloadButton > button[kind="primary"] {
        background: linear-gradient(135deg, #4f46e5 0%, #2563eb 100%) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
        padding: 0.52rem 1.1rem !important;
        box-shadow: 0 4px 14px rgba(79, 70, 229, 0.24) !important;
        transition: all 0.18s ease !important;
    }
    button[kind="primary"]:hover,
    div.stDownloadButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #4338ca 0%, #1d4ed8 100%) !important;
        box-shadow: 0 6px 18px rgba(79, 70, 229, 0.34) !important;
        transform: translateY(-1px);
    }

    /* 次级按钮圆角与防文字截断 */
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

    /* 顶部深海蓝紫渐变 Hero 看板 */
    .hero-banner {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 52%, #3730a3 100%);
        border: 1px solid rgba(129, 140, 248, 0.35);
        border-radius: 16px;
        padding: 1.35rem 1.7rem;
        color: #f8fafc;
        box-shadow: 0 10px 26px rgba(15, 23, 42, 0.14);
        margin-bottom: 1.0rem;
    }
    .hero-header-row {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .hero-title {
        font-size: 1.62rem;
        font-weight: 800;
        letter-spacing: 0.3px;
        color: #ffffff;
        margin: 0;
    }
    .hero-ver {
        background: rgba(99, 102, 241, 0.35);
        border: 1px solid rgba(165, 180, 252, 0.5);
        color: #e0e7ff;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 0.18rem 0.65rem;
        border-radius: 999px;
    }
    .hero-sub {
        font-size: 0.9rem;
        color: #cbd5e1;
        margin: 0.35rem 0 0.85rem 0;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .status-pill {
        background: rgba(255, 255, 255, 0.12);
        border: 1px solid rgba(255, 255, 255, 0.2);
        padding: 0.22rem 0.72rem;
        border-radius: 999px;
        font-size: 0.8rem;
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

    /* 侧边栏 API 属性说明卡片 */
    .tier-card {
        border-radius: 10px;
        padding: 0.68rem 0.85rem;
        font-size: 0.81rem;
        line-height: 1.45;
        margin: 0.35rem 0 0.65rem 0;
    }
    .tier-free {
        background: #ecfdf5;
        border: 1px solid #6ee7b7;
        color: #065f46;
    }
    .tier-paid {
        background: #f5f3ff;
        border: 1px solid #c4b5fd;
        color: #4c1d95;
    }
    .tier-offline {
        background: #f1f5f9;
        border: 1px solid #cbd5e1;
        color: #334155;
    }

    /* 顶部数据指标卡 */
    .metric-card {
        border-radius: 12px;
        padding: 0.75rem 0.9rem;
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-top: 3px solid #4f46e5;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        text-align: center;
    }
    .metric-num {
        font-size: 1.25rem;
        font-weight: 800;
        color: #0f172a;
    }
    .metric-txt {
        font-size: 0.77rem;
        color: #64748b;
        margin-top: 0.15rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==================== 初始化数据库与会话状态 ====================
db_service.init_db()

defaults: Dict[str, Any] = {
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
    "api_keys_map": {},
    "img_keys_map": {},
    "test_sample_img": "",
    "sb_rev": 0,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ==================== 左侧边栏：折叠收纳式双引擎与视听配置 ====================
with st.sidebar:
    st.markdown("#### 控制中心 · Engine & Studio")

    # -------- 抽屉 1：文本分镜大模型网关 --------
    with st.expander("1. 文本分镜大模型（免费 / 付费）", expanded=True):
        tier_filter = st.radio(
            "通道筛选",
            ["全部", "免费 / 免Key", "付费旗舰"],
            horizontal=True,
            index=0,
        )
        filtered_llm_keys = []
        for pk, pcfg in LLM_PROVIDERS.items():
            if tier_filter == "免费 / 免Key" and pcfg["tier"] not in ("free", "offline"):
                continue
            if tier_filter == "付费旗舰" and pcfg["tier"] != "paid":
                continue
            filtered_llm_keys.append(pk)

        provider_key = st.selectbox(
            "文本大模型服务商",
            options=filtered_llm_keys,
            format_func=lambda k: LLM_PROVIDERS[k]["label"],
            index=0,
        )
        provider_cfg = LLM_PROVIDERS[provider_key]
        p_tier = provider_cfg["tier"]

        t_cls = (
            "tier-free"
            if p_tier == "free"
            else ("tier-paid" if p_tier == "paid" else "tier-offline")
        )
        link_html = (
            f'<br/><a href="{provider_cfg["key_url"]}" target="_blank" style="font-weight:600;color:#4338ca;">前往官方控制台获取 Key →</a>'
            if provider_cfg.get("key_url")
            else ""
        )
        st.markdown(
            f'<div class="tier-card {t_cls}"><b>[{provider_cfg["tier_badge"]}]</b> {provider_cfg["desc"]}{link_html}</div>',
            unsafe_allow_html=True,
        )

        api_key = ""
        base_url = provider_cfg["base_url"]
        model_name = provider_cfg["default_model"]

        if p_tier != "offline":
            saved_key = st.session_state.api_keys_map.get(provider_key, "")
            api_key = st.text_input(
                "文本 API Key",
                value=saved_key,
                type="password",
                placeholder="粘贴 API Key（留空自动走离线引擎）",
                key=f"llm_key_{provider_key}",
            )
            st.session_state.api_keys_map[provider_key] = api_key

            m_opts = list(provider_cfg["models"]) + ["手动输入自定义模型..."]
            picked_m = st.selectbox("文本模型规格", options=m_opts, index=0)
            if picked_m.startswith("手动输入"):
                model_name = st.text_input(
                    "自定义文本模型名", value=provider_cfg["default_model"]
                )
            else:
                model_name = picked_m

            if p_tier == "paid":
                base_url = st.text_input(
                    "接口地址 (Base URL，中转可改)", value=base_url
                )

            if st.button("测试文本 API 连通性", use_container_width=True):
                with st.spinner("正在验证文本网关..."):
                    ok, msg = test_api_connection(api_key, base_url, model_name)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

    # -------- 抽屉 2：独立解耦 AI 文生图网关（支持付费商业与免费生图） --------
    with st.expander("2. AI 配图大模型（支持付费 / 免费混搭）", expanded=True):
        default_img_p = provider_cfg.get("default_img_provider", "siliconflow_flux")
        img_p_keys = list(IMAGE_PROVIDERS.keys())
        def_idx = img_p_keys.index(default_img_p) if default_img_p in img_p_keys else 0

        img_provider_key = st.selectbox(
            "独立生图模型通道",
            options=img_p_keys,
            format_func=lambda k: IMAGE_PROVIDERS[k]["label"],
            index=def_idx,
        )
        img_cfg = IMAGE_PROVIDERS[img_provider_key]
        img_tier = img_cfg["tier"]
        it_cls = (
            "tier-paid"
            if img_tier == "paid"
            else ("tier-free" if "free" in img_tier else "tier-offline")
        )
        ilink_html = (
            f'<br/><a href="{img_cfg["key_url"]}" target="_blank" style="font-weight:600;color:#4338ca;">获取该平台生图 Key →</a>'
            if img_cfg.get("key_url")
            else ""
        )
        st.markdown(
            f'<div class="tier-card {it_cls}"><b>[{img_cfg["tier_badge"]}]</b> {img_cfg["desc"]}{ilink_html}</div>',
            unsafe_allow_html=True,
        )

        img_api_key = ""
        img_base_url = img_cfg["base_url"]
        image_model = img_cfg["default_model"]
        art_style_key = "3d_tech"
        auto_ai_image = False

        if img_cfg["protocol"] not in ("none", "pollinations"):
            # 若与上方文本平台一致且上方已填 Key，默认自动复用，也可单独覆盖
            shared_llm = img_cfg.get("same_key_llm", "")
            inherited_key = (
                api_key
                if (shared_llm == provider_key and api_key.strip())
                else st.session_state.api_keys_map.get(shared_llm, "")
            )
            stored_img_key = st.session_state.img_keys_map.get(
                img_provider_key, inherited_key
            )
            if not stored_img_key and inherited_key:
                stored_img_key = inherited_key

            img_api_key = st.text_input(
                "生图 API Key（同平台可与上方共用）",
                value=stored_img_key,
                type="password",
                placeholder="粘贴该生图平台的付费或免费 API Key",
                key=f"img_key_{img_provider_key}",
            )
            st.session_state.img_keys_map[img_provider_key] = img_api_key

            im_opts = list(img_cfg["models"]) + ["手动输入自定义生图模型..."]
            picked_im = st.selectbox("生图模型规格", options=im_opts, index=0)
            if picked_im.startswith("手动输入"):
                image_model = st.text_input(
                    "自定义生图模型名", value=img_cfg["default_model"]
                )
            else:
                image_model = picked_im

            if img_provider_key == "paid_openai_dalle":
                img_base_url = st.text_input(
                    "生图网关 Base URL（中转站可改）", value=img_base_url
                )

        if img_cfg["protocol"] != "none":
            art_style_key = st.selectbox(
                "全片统一插画艺术风格",
                options=list(IMAGE_ART_STYLES.keys()),
                format_func=lambda k: IMAGE_ART_STYLES[k]["label"],
                index=0,
            )
            auto_ai_image = st.toggle(
                "策划分镜时自动为缺图页生成 AI 配图",
                value=bool(
                    img_cfg["protocol"] == "pollinations" or img_api_key.strip()
                ),
            )

            if st.button("实测生图接口（生成一张测试样图）", use_container_width=True):
                with st.spinner(f"正在调用 `{image_model}` 实测绘制样图..."):
                    t_path, t_info = generate_ai_illustration(
                        prompt="A futuristic glowing AI microchip floating above a glass platform",
                        save_dir=AI_IMG_DIR,
                        filename_prefix="api_test",
                        img_provider_key=img_provider_key,
                        api_key=img_api_key,
                        base_url=img_base_url,
                        image_model=image_model,
                        art_style_key=art_style_key,
                        allow_free_fallback=(img_provider_key == "free_pollinations"),
                    )
                    if t_path:
                        st.session_state.test_sample_img = t_path
                        st.success(f"生图成功！({t_info})")
                    else:
                        st.error(f"生图未成功：{t_info}")

            if (
                st.session_state.test_sample_img
                and Path(st.session_state.test_sample_img).exists()
            ):
                st.image(
                    st.session_state.test_sample_img,
                    caption="生图接口实测样图",
                    use_container_width=True,
                )

    # -------- 抽屉 3：画幅、主题与配音配乐 --------
    with st.expander("3. 画幅、卡片主题与配音配乐", expanded=False):
        aspect_label = st.radio(
            "视频画幅比例",
            ["16:9 横屏（科普汇报 / 发布会）", "9:16 竖屏（手机短视频）"],
            index=0,
        )
        aspect_ratio = "16:9" if aspect_label.startswith("16:9") else "9:16"

        theme_options = {k: v["label"] for k, v in THEMES.items()}
        theme_key = st.selectbox(
            "演示卡片视觉主题",
            options=list(theme_options.keys()),
            format_func=lambda k: theme_options[k],
            index=0,
        )

        voice_label = st.selectbox(
            "解说配音音色", list(VOICE_OPTIONS.keys()), index=0
        )
        voice_code = VOICE_OPTIONS[voice_label]

        rate_label = st.selectbox("口播语速节奏", list(SPEECH_RATES.keys()), index=0)
        speech_rate = SPEECH_RATES[rate_label]

        bgm_key = st.selectbox(
            "背景环境配乐",
            options=list(BGM_OPTIONS.keys()),
            format_func=lambda k: BGM_OPTIONS[k],
            index=0,
        )

    # -------- 抽屉 4：SQLite 历史项目存档库 --------
    with st.expander("4. 历史项目存档库 (SQLite)", expanded=False):
        history_list = db_service.list_projects(limit=8)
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
                    st.caption(proj["updated_at"])
                    hc1, hc2 = st.columns(2)
                    if hc1.button(
                        "加载", key=f"load_{proj['id']}", use_container_width=True
                    ):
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
                        if st.session_state.current_project_id == proj["id"]:
                            st.session_state.current_project_id = None
                        st.rerun()


# ==================== 主页面顶部 Hero 状态看板 ====================
llm_pill_cls = (
    "pill-green"
    if (p_tier == "free" and api_key.strip())
    else ("pill-purple" if (p_tier == "paid" and api_key.strip()) else "")
)
llm_status_txt = (
    f"{provider_cfg['tier_badge']} · {model_name.split('/')[-1]}"
    if (p_tier != "offline" and api_key.strip())
    else "免 Key 离线规则引擎"
)

img_pill_cls = (
    "pill-purple"
    if (img_tier == "paid" and img_api_key.strip())
    else (
        "pill-green"
        if (
            img_cfg["protocol"] == "pollinations"
            or ("free" in img_tier and img_api_key.strip())
        )
        else ""
    )
)
img_status_txt = (
    f"{image_model.split('/')[-1]} ({IMAGE_ART_STYLES[art_style_key]['label'][:4]}风)"
    if (
        img_cfg["protocol"] == "pollinations"
        or (img_cfg["protocol"] != "none" and img_api_key.strip())
    )
    else "本地配图 / 动态几何信息卡"
)

st.markdown(
    f"""
    <div class="hero-banner">
        <div class="hero-header-row">
            <div class="hero-title">智能图文转演示短视频生成工坊</div>
            <span class="hero-ver">Pro Studio v2.5</span>
        </div>
        <div class="hero-sub">文本与生图双引擎独立解耦（支持付费旗舰与免费 API 自由混搭） · 分步式故事板精修 · 动态高亮与轻音效合成</div>
        <div class="badge-row">
            <span class="status-pill {llm_pill_cls}">文本引擎：{llm_status_txt}</span>
            <span class="status-pill {img_pill_cls}">配图引擎：{img_status_txt}</span>
            <span class="status-pill">画幅与主题：{aspect_ratio} · {THEMES[theme_key]['label'].split('（')[0]}</span>
            <span class="status-pill">配音节奏：{voice_label.split('（')[0]} ({speech_rate})</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==================== 沉浸式三步切换导航条 ====================
has_scenes = len(st.session_state.scenes) > 0
nav_c1, nav_c2, nav_c3 = st.columns(3)
if nav_c1.button(
    "① 素材导入与 AI 策划台",
    type="primary" if st.session_state.active_stage == 1 else "secondary",
    use_container_width=True,
):
    st.session_state.active_stage = 1
    st.rerun()

if nav_c2.button(
    f"② 分镜画布与 AI 配图室 ({len(st.session_state.scenes)} 幕)"
    if has_scenes
    else "② 分镜画布与 AI 配图室",
    type="primary" if st.session_state.active_stage == 2 else "secondary",
    disabled=(not has_scenes),
    use_container_width=True,
):
    st.session_state.active_stage = 2
    st.rerun()

if nav_c3.button(
    "③ 渲染影院与成片导出",
    type="primary" if st.session_state.active_stage == 3 else "secondary",
    disabled=(not has_scenes),
    use_container_width=True,
):
    st.session_state.active_stage = 3
    st.rerun()


# ====================================================================
# 视图 1：素材导入与 AI 脚本策划台
# ====================================================================
if st.session_state.active_stage == 1:
    with st.container(border=True):
        st.markdown("#### 第一步：导入图文素材与编导风格设定")
        st.caption("可快速载入内置行业示例，或直接粘贴任意论文报告、产品介绍文稿并上传配图。")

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
                st.toast(f"已载入：{t_info['name']}")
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
                height=210,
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
                "上传本地参考配图（可选，支持多选 PNG / JPG）：",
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
                p for p in st.session_state.uploaded_image_paths if Path(p).exists()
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
                if auto_ai_image and img_cfg["protocol"] != "none":
                    st.success(
                        f"已启用 AI 自动生图：将调用 `{image_model.split('/')[-1]}` 按「{IMAGE_ART_STYLES[art_style_key]['label']}」画风自动为每幕绘制高清插画。"
                    )
                else:
                    st.info(
                        "当前未上传本地图片：缺图页面将使用动态几何信息卡（您也可以在左侧边栏开启付费/免费 AI 生图）。"
                    )

        st.write("")
        if st.button(
            "生成 AI 分镜脚本并进入故事板工作台 →",
            type="primary",
            use_container_width=True,
        ):
            if not st.session_state.raw_text.strip():
                st.warning("请先输入一段文字素材，或点击上方三个示例按钮！")
            else:
                status_box = st.status(
                    "正在执行 AI 分镜策划与多模态配图流水线...", expanded=True
                )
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
                except Exception as exc:
                    status_box.write(
                        f"在线文本 API 调用异常（{exc}），已自动切换至离线规则引擎..."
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


# ====================================================================
# 视图 2：分镜画布与 AI 配图精修室
# ====================================================================
elif st.session_state.active_stage == 2 and has_scenes:
    total_sc = len(st.session_state.scenes)
    total_chars = sum(len(sc.get("narration", "")) for sc in st.session_state.scenes)
    est_seconds = max(5, int(total_chars / 4.6))
    img_covered = sum(
        1
        for sc in st.session_state.scenes
        if sc.get("image_path") and Path(sc["image_path"]).exists()
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.markdown(
        f'<div class="metric-card"><div class="metric-num">{total_sc} 幕</div><div class="metric-txt">分镜总页数</div></div>',
        unsafe_allow_html=True,
    )
    m2.markdown(
        f'<div class="metric-card"><div class="metric-num">约 {est_seconds} 秒</div><div class="metric-txt">预估视频总时长 ({total_chars} 字)</div></div>',
        unsafe_allow_html=True,
    )
    m3.markdown(
        f'<div class="metric-card"><div class="metric-num">{img_covered} / {total_sc}</div><div class="metric-txt">高清实景 / AI 配图覆盖</div></div>',
        unsafe_allow_html=True,
    )
    m4.markdown(
        f'<div class="metric-card"><div class="metric-num" style="font-size:1.02rem;line-height:1.5rem;">{st.session_state.engine_used}</div><div class="metric-txt">分镜策划引擎</div></div>',
        unsafe_allow_html=True,
    )
    st.write("")

    with st.container(border=True):
        bar1, bar2, bar3, bar4 = st.columns([3, 1.3, 1, 1])
        bar1.markdown("#### 第二步：分镜故事板与 AI 插画工作台")

        if bar2.button("批量 AI 补全缺图页", use_container_width=True):
            if img_cfg["protocol"] == "none":
                st.warning("请先在左侧边栏「2. AI 配图大模型」中选择一个付费或免费生图通道！")
            else:
                missing_indices = [
                    i
                    for i, s in enumerate(st.session_state.scenes)
                    if not s.get("image_path") or not Path(s["image_path"]).exists()
                ]
                if not missing_indices:
                    st.info("当前所有分镜均已绑定配图！如需重绘某页，可点击该页内的「AI 重绘本幕配图」。")
                else:
                    p_box = st.progress(0.0, text="准备批量调用生图接口...")
                    generated_cnt = 0
                    for step_i, s_idx in enumerate(missing_indices):
                        sc_item = st.session_state.scenes[s_idx]
                        p_box.progress(
                            (step_i) / len(missing_indices),
                            text=f"正在为第 {s_idx + 1} 幕生成「{IMAGE_ART_STYLES[art_style_key]['label']}」配图...",
                        )
                        g_path, g_msg = generate_ai_illustration(
                            prompt=sc_item.get("image_prompt", sc_item.get("title", "")),
                            save_dir=AI_IMG_DIR,
                            filename_prefix=f"batch_s{s_idx + 1:02d}",
                            img_provider_key=img_provider_key,
                            api_key=img_api_key,
                            base_url=img_base_url,
                            image_model=image_model,
                            art_style_key=art_style_key,
                            allow_free_fallback=(img_provider_key == "free_pollinations"),
                        )
                        if g_path:
                            st.session_state.scenes[s_idx]["image_path"] = g_path
                            generated_cnt += 1
                    p_box.progress(1.0, text="批量生图处理完成！")
                    if generated_cnt > 0:
                        st.session_state.sb_rev += 1
                        st.toast(f"成功为 {generated_cnt} 幕生成高清 AI 插画！")
                        st.rerun()
                    else:
                        st.error("未能生成配图，请检查左侧生图 API Key 或额度是否正确。")

        if bar3.button("+ 新增分镜", use_container_width=True):
            next_id = total_sc + 1
            st.session_state.scenes.append(
                {
                    "scene_id": next_id,
                    "title": f"补充看点 {next_id}",
                    "bullets": ["核心补充说明要点一", "核心补充说明要点二"],
                    "narration": "这里输入本幕补充讲解的口播解说词。",
                    "image_path": "",
                    "image_prompt": "Modern clean technology concept illustration, high detail",
                }
            )
            st.session_state.sb_rev += 1
            st.rerun()

        if bar4.button("保存草稿", use_container_width=True):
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
            st.toast("分镜修改已保存至 SQLite 数据库！")

        st.session_state.video_title = st.text_input(
            "演示短视频总标题：", value=st.session_state.video_title
        )

        available_imgs = [""] + [
            p for p in st.session_state.uploaded_image_paths if Path(p).exists()
        ]
        for sc in st.session_state.scenes:
            ip = sc.get("image_path", "")
            if ip and Path(ip).exists() and ip not in available_imgs:
                available_imgs.append(ip)

        rev = st.session_state.sb_rev
        tab_labels = [
            f"第 {i + 1} 幕 · {sc.get('title', '')[:6]}"
            for i, sc in enumerate(st.session_state.scenes)
        ] + ["故事板总览墙"]
        tabs = st.tabs(tab_labels)

        updated_scenes: List[Dict[str, Any]] = []
        action_cmd = ("", -1)

        for idx, sc in enumerate(st.session_state.scenes):
            with tabs[idx]:
                edit_col, prev_col = st.columns([3, 2])
                with edit_col:
                    hdr_c1, hdr_c2, hdr_c3, hdr_c4 = st.columns([5, 1, 1, 1])
                    new_title = hdr_c1.text_input(
                        f"第 {idx + 1} 幕小标题",
                        value=sc.get("title", ""),
                        key=f"sc_title_{rev}_{idx}",
                    )
                    if hdr_c2.button(
                        "前移",
                        key=f"up_{rev}_{idx}",
                        disabled=(idx == 0),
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
                        "画面动态要点（每行一条，成片中将随解说逐条弹出并高亮）",
                        value=bullets_str,
                        height=90,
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
                        height=90,
                        key=f"sc_nar_{rev}_{idx}",
                    )

                    cur_img = sc.get("image_path", "")
                    sel_idx = (
                        available_imgs.index(cur_img)
                        if cur_img in available_imgs
                        else 0
                    )
                    img_c1, img_c2 = st.columns([3, 2])
                    chosen_img = img_c1.selectbox(
                        "当前绑定配图",
                        options=available_imgs,
                        index=sel_idx,
                        format_func=lambda p: (
                            "动态几何信息可视化卡（无外部图）"
                            if not p
                            else f"配图：{Path(p).name}"
                        ),
                        key=f"sc_img_{rev}_{idx}",
                    )

                    new_prompt = sc.get(
                        "image_prompt",
                        f"Modern technology concept illustration of {new_title}",
                    )
                    img_c2.write("")
                    if img_c2.button(
                        "AI 生成/重绘本幕配图",
                        key=f"gen_img_{rev}_{idx}",
                        use_container_width=True,
                    ):
                        if img_cfg["protocol"] == "none":
                            st.warning("请先在左侧边栏「2. AI 配图大模型」中选择付费或免费生图通道！")
                        else:
                            with st.spinner(f"正在调用 `{image_model}` 绘制本幕插画..."):
                                gen_file, gen_msg = generate_ai_illustration(
                                    prompt=new_prompt,
                                    save_dir=AI_IMG_DIR,
                                    filename_prefix=f"scene_{idx + 1:02d}",
                                    img_provider_key=img_provider_key,
                                    api_key=img_api_key,
                                    base_url=img_base_url,
                                    image_model=image_model,
                                    art_style_key=art_style_key,
                                    allow_free_fallback=(
                                        img_provider_key == "free_pollinations"
                                    ),
                                )
                                if gen_file:
                                    st.session_state.scenes[idx]["image_path"] = gen_file
                                    st.session_state.scenes[idx]["image_prompt"] = new_prompt
                                    st.session_state.sb_rev += 1
                                    st.toast(f"第 {idx + 1} 幕 AI 配图已更新！")
                                    st.rerun()
                                else:
                                    st.error(f"生图失败：{gen_msg}")

                    with st.expander("编辑本幕 AI 绘画提示词 (Prompt)"):
                        new_prompt = st.text_input(
                            "画面主体描述（将自动叠加左侧所选艺术画风）",
                            value=new_prompt,
                            key=f"sc_prm_{rev}_{idx}",
                        )

                new_sc_obj = {
                    "scene_id": idx + 1,
                    "title": new_title,
                    "bullets": new_bullets,
                    "narration": new_narration,
                    "image_path": chosen_img,
                    "image_prompt": new_prompt,
                }
                updated_scenes.append(new_sc_obj)

                with prev_col:
                    clauses = split_narration_clauses(new_narration)
                    step_opts = [f"第 {ci + 1} 句高亮" for ci in range(len(clauses))] + [
                        "完整静态页"
                    ]
                    picked_step = (
                        st.segmented_control(
                            "实时渲染画面预览（点击切换句子查看动态要点弹出效果）",
                            options=step_opts,
                            default=step_opts[0],
                            key=f"prev_step_{rev}_{idx}",
                        )
                        or step_opts[0]
                    )

                    if picked_step == "完整静态页":
                        p_slide = render_base_slide(
                            video_title=st.session_state.video_title,
                            scene=new_sc_obj,
                            scene_idx=idx,
                            total_scenes=total_sc,
                            theme_key=theme_key,
                            aspect_ratio=aspect_ratio,
                        )
                        p_sub = clauses[0]
                    else:
                        c_idx = min(
                            len(clauses) - 1,
                            max(0, step_opts.index(picked_step)),
                        )
                        nb_cnt = max(1, min(4, len(new_bullets)))
                        cur_b = min(
                            nb_cnt - 1, int((c_idx * nb_cnt) / max(1, len(clauses)))
                        )
                        p_slide = render_base_slide(
                            video_title=st.session_state.video_title,
                            scene=new_sc_obj,
                            scene_idx=idx,
                            total_scenes=total_sc,
                            theme_key=theme_key,
                            aspect_ratio=aspect_ratio,
                            visible_bullet_count=cur_b + 1,
                            active_bullet_idx=cur_b,
                        )
                        p_sub = clauses[c_idx]

                    p_arr = add_subtitle_overlay(
                        p_slide, p_sub, aspect_ratio=aspect_ratio
                    )
                    st.image(p_arr, use_container_width=True)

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
            st.caption("全片分镜故事板卡片墙（直观检视全片色调统一性与版面节奏）")
            grid_cols = st.columns(min(3, max(1, len(st.session_state.scenes))))
            for g_i, g_sc in enumerate(st.session_state.scenes):
                with grid_cols[g_i % len(grid_cols)]:
                    g_slide = render_base_slide(
                        video_title=st.session_state.video_title,
                        scene=g_sc,
                        scene_idx=g_i,
                        total_scenes=len(st.session_state.scenes),
                        theme_key=theme_key,
                        aspect_ratio=aspect_ratio,
                    )
                    g_first = split_narration_clauses(g_sc.get("narration", ""))[0]
                    g_arr = add_subtitle_overlay(
                        g_slide, g_first, aspect_ratio=aspect_ratio
                    )
                    st.image(
                        g_arr,
                        caption=f"第 {g_i + 1} 幕：{g_sc.get('title', '')}",
                        use_container_width=True,
                    )

        st.divider()
        b_nav1, b_nav2 = st.columns([1, 2])
        if b_nav1.button("← 返回第一步修改素材", use_container_width=True):
            st.session_state.active_stage = 1
            st.rerun()
        if b_nav2.button(
            "确认分镜无误，前往音视频渲染影院 →",
            type="primary",
            use_container_width=True,
        ):
            st.session_state.active_stage = 3
            st.rerun()


# ====================================================================
# 视图 3：音视频动态渲染影院与成片交付中心
# ====================================================================
elif st.session_state.active_stage == 3 and has_scenes:
    with st.container(border=True):
        st.markdown("#### 第三步：动态音视频合成与多格式导出中心")

        cfg_c1, cfg_c2, cfg_c3 = st.columns(3)
        dynamic_reveal = cfg_c1.toggle(
            "要点随语音逐条发光高亮 + 镜头推近",
            value=True,
        )
        enable_sfx = cfg_c2.toggle(
            "叠加翻页水晶铃音与要点弹出轻音效",
            value=True,
        )
        fps_choice = cfg_c3.selectbox(
            "视频帧率档位",
            options=[15, 24],
            format_func=lambda f: (
                "15 FPS（云端极速合成 · 推荐）"
                if f == 15
                else "24 FPS（本地高流畅电影帧率）"
            ),
            index=0,
        )

        st.info(
            f"待合成项目：**《{st.session_state.video_title}》**（共 {len(st.session_state.scenes)} 幕）  |  "
            f"画幅：**{aspect_ratio}**  |  主题：**{THEMES[theme_key]['label'].split('（')[0]}**  |  "
            f"配音：**{voice_label.split('（')[0]} ({speech_rate})**  |  配乐：**{BGM_OPTIONS[bgm_key].split('（')[0]}**"
        )

        act_c1, act_c2 = st.columns([1, 3])
        if act_c1.button("← 返回调整分镜", use_container_width=True):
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

            prog_bar = st.progress(0.0, text="正在启动多轨音视频合成引擎...")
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
                    progress_callback=lambda p, msg: prog_bar.progress(
                        min(1.0, float(p)), text=msg
                    ),
                )
                st.session_state.last_video_path = result["video_path"]
                st.session_state.last_srt_path = result["srt_path"]
                st.session_state.last_duration = result["duration"]
                st.session_state.last_sub_count = result.get("subtitle_count", "")
                db_service.update_project_status(
                    pid,
                    status="COMPLETED",
                    video_path=result["video_path"],
                    srt_path=result["srt_path"],
                )
                st.success(
                    f"合成成功！全片总时长 {result['duration']} 秒，已混入配音、背景轻音乐与转场音效。"
                )
            except Exception as err:
                db_service.update_project_status(pid, status="FAILED")
                st.error(f"视频合成出现异常：{err}")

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
                st.markdown("##### 成片交付参数与下载")
                with st.container(border=True):
                    st.markdown(f"- **输出文件**：`{v_path.name}`")
                    st.markdown(
                        f"- **编码规格**：`{aspect_ratio} HD · H.264 / AAC ({fps_choice}fps)`"
                    )
                    if st.session_state.last_duration:
                        st.markdown(
                            f"- **精确时长**：`{st.session_state.last_duration} 秒`（含 `{st.session_state.last_sub_count}` 条同步字幕）"
                        )
                    st.markdown(
                        f"- **文件大小**：`{v_path.stat().st_size / 1024 / 1024:.2f} MB`"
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
                        label="下载同步 SRT 时间轴字幕 (.srt)",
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
                    label="导出结构化分镜脚本 (.json)",
                    data=sb_export.encode("utf-8"),
                    file_name=f"storyboard_{v_path.stem}.json",
                    mime="application/json",
                    use_container_width=True,
                )
