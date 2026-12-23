"""
表现层 (Presentation Layer - Modern SaaS Studio Web UI v2.0)
智能图文转演示短视频生成工坊：
1. 支持「免费 API / 付费旗舰 API / 免 Key 离线引擎」双轨切换、一键连通性测试与 AI 自动配图；
2. 现代化渐变 Hero 看板、三步式流程导航条、标签化分镜精修工作台与故事板总览墙；
3. 支持要点随语音逐条弹出高亮、镜头推进动效及轻柔环境 BGM 双轨混音导出。
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

import db_service
from demo_assets import DEMO_TEMPLATES, get_demo_bundle
from llm_service import (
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
    page_title="智能图文转演示短视频工坊 v2.0",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==================== 现代化 SaaS 界面定制样式 ====================
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.5rem;
        max-width: 1320px;
    }
    .hero-card {
        background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 52%, #312e81 100%);
        border: 1px solid rgba(96, 165, 250, 0.32);
        border-radius: 18px;
        padding: 1.45rem 1.8rem;
        color: #f8fafc;
        box-shadow: 0 12px 28px rgba(15, 23, 42, 0.16);
        margin-bottom: 1.1rem;
    }
    .hero-title {
        font-size: 1.75rem;
        font-weight: 800;
        letter-spacing: 0.4px;
        margin: 0 0 0.35rem 0;
        color: #ffffff;
    }
    .hero-sub {
        font-size: 0.95rem;
        color: #cbd5e1;
        margin-bottom: 0.9rem;
    }
    .chip-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.55rem;
    }
    .hero-chip {
        background: rgba(255, 255, 255, 0.13);
        border: 1px solid rgba(255, 255, 255, 0.22);
        padding: 0.25rem 0.75rem;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 600;
        color: #f1f5f9;
    }
    .chip-free {
        background: rgba(16, 185, 129, 0.24);
        border-color: rgba(52, 211, 153, 0.55);
        color: #a7f3d0;
    }
    .chip-paid {
        background: rgba(168, 85, 247, 0.26);
        border-color: rgba(216, 180, 254, 0.55);
        color: #f3e8ff;
    }
    .stepper-wrap {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 0.8rem;
        margin-bottom: 1.15rem;
    }
    .step-box {
        border-radius: 12px;
        padding: 0.7rem 1rem;
        border: 1px solid #e2e8f0;
        background: #f8fafc;
        color: #64748b;
        font-size: 0.88rem;
        font-weight: 600;
    }
    .step-active {
        background: #eff6ff;
        border-color: #3b82f6;
        color: #1d4ed8;
        box-shadow: 0 3px 10px rgba(59, 130, 246, 0.10);
    }
    .step-done {
        background: #ecfdf5;
        border-color: #10b981;
        color: #047857;
    }
    .api-info-card {
        border-radius: 12px;
        padding: 0.75rem 0.9rem;
        font-size: 0.83rem;
        line-height: 1.45;
        margin-bottom: 0.65rem;
    }
    .api-free {
        background: #ecfdf5;
        border: 1px solid #6ee7b7;
        color: #065f46;
    }
    .api-paid {
        background: #faf5ff;
        border: 1px solid #d8b4fe;
        color: #581c87;
    }
    .api-offline {
        background: #f1f5f9;
        border: 1px solid #cbd5e1;
        color: #334155;
    }
    .kpi-card {
        border-radius: 12px;
        padding: 0.75rem 1rem;
        background: #ffffff;
        border: 1px solid #e2e8f0;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
        text-align: center;
    }
    .kpi-val {
        font-size: 1.32rem;
        font-weight: 800;
        color: #0f172a;
    }
    .kpi-lbl {
        font-size: 0.78rem;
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
    "raw_text": "",
    "uploaded_image_paths": [],
    "video_title": "智能图文演示短视频",
    "scenes": [],
    "current_project_id": None,
    "last_video_path": "",
    "last_srt_path": "",
    "last_duration": "",
    "last_sub_count": "",
    "engine_used": "尚未生成",
    "api_keys_map": {},
    "sb_rev": 0,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ==================== 左侧边栏：双轨 API 网关与音画配置 ====================
with st.sidebar:
    st.markdown("### 🔌 AI 模型网关（免费 / 付费）")

    tier_filter = st.radio(
        "快速筛选 API 档位",
        ["全部通道", "🟢 免费 / 免Key", "🟣 付费商业旗舰"],
        horizontal=True,
        index=0,
    )

    filtered_keys = []
    for pk, pcfg in LLM_PROVIDERS.items():
        if tier_filter.startswith("🟢") and pcfg["tier"] not in ("free", "offline"):
            continue
        if tier_filter.startswith("🟣") and pcfg["tier"] != "paid":
            continue
        filtered_keys.append(pk)

    provider_key = st.selectbox(
        "选择大模型服务商",
        options=filtered_keys,
        format_func=lambda k: LLM_PROVIDERS[k]["label"],
        index=0,
    )
    provider_cfg = LLM_PROVIDERS[provider_key]
    p_tier = provider_cfg["tier"]

    card_cls = (
        "api-free"
        if p_tier == "free"
        else ("api-paid" if p_tier == "paid" else "api-offline")
    )
    key_link_html = (
        f'<br/><a href="{provider_cfg["key_url"]}" target="_blank" style="font-weight:600;">👉 前往官方控制台获取 API Key</a>'
        if provider_cfg.get("key_url")
        else ""
    )
    st.markdown(
        f'<div class="api-info-card {card_cls}">'
        f'<b>[{provider_cfg["tier_badge"]}]</b> {provider_cfg["desc"]}'
        f"{key_link_html}</div>",
        unsafe_allow_html=True,
    )

    api_key = ""
    base_url = provider_cfg["base_url"]
    model_name = provider_cfg["default_model"]
    image_model = provider_cfg.get("image_model", "")

    if p_tier != "offline":
        saved_key = st.session_state.api_keys_map.get(provider_key, "")
        api_key = st.text_input(
            "API Key（密钥仅保存在当前会话）",
            value=saved_key,
            type="password",
            placeholder="粘贴 API Key（留空将自动降级为离线引擎）",
            key=f"apikey_input_{provider_key}",
        )
        st.session_state.api_keys_map[provider_key] = api_key

        preset_models = list(provider_cfg["models"]) + ["✍️ 手动输入自定义模型名..."]
        picked_model = st.selectbox("选择模型规格", options=preset_models, index=0)
        if picked_model.startswith("✍️"):
            model_name = st.text_input(
                "输入自定义模型标识", value=provider_cfg["default_model"]
            )
        else:
            model_name = picked_model

        with st.expander("⚙️ 高级网关参数（中转地址 / 生图模型）"):
            base_url = st.text_input("API Base URL", value=base_url)
            image_model = st.text_input(
                "文生图模型名称（可选）",
                value=image_model,
                placeholder="如 cogview-3-flash / dall-e-3",
            )

        if st.button("⚡ 一键测试 API 连通性", use_container_width=True):
            with st.spinner("正在握手检测模型网关延迟..."):
                ok, msg = test_api_connection(api_key, base_url, model_name)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

    auto_ai_image = st.toggle(
        "🎨 缺图分镜自动 AI 绘图补全",
        value=(p_tier in ("free", "paid") and bool(api_key.strip())),
        help="开启后，未上传本地图片的页面将自动调用免费/付费文生图接口绘制专属高清插画。",
    )

    st.divider()
    st.markdown("### 🎨 视觉主题与配音配乐")

    aspect_label = st.radio(
        "视频画面比例",
        ["16:9 横屏（科普汇报 / 发布会）", "9:16 竖屏（抖音 / 小红书短视频）"],
        index=0,
    )
    aspect_ratio = "16:9" if aspect_label.startswith("16:9") else "9:16"

    theme_options = {k: v["label"] for k, v in THEMES.items()}
    theme_key = st.selectbox(
        "卡片视觉主题",
        options=list(theme_options.keys()),
        format_func=lambda k: theme_options[k],
        index=0,
    )

    voice_label = st.selectbox(
        "神经网络解说音色", list(VOICE_OPTIONS.keys()), index=0
    )
    voice_code = VOICE_OPTIONS[voice_label]

    rate_label = st.selectbox("口播语速节奏", list(SPEECH_RATES.keys()), index=0)
    speech_rate = SPEECH_RATES[rate_label]

    bgm_key = st.selectbox(
        "环境背景音乐 (Ambient BGM)",
        options=list(BGM_OPTIONS.keys()),
        format_func=lambda k: BGM_OPTIONS[k],
        index=0,
    )

    st.divider()
    st.markdown("### 🗂️ 历史项目库 (SQLite)")
    history_list = db_service.list_projects(limit=8)
    if not history_list:
        st.caption("暂无保存的历史项目")
    else:
        for proj in history_list:
            status_tag = {
                "COMPLETED": "✅ 已出片",
                "RENDERING": "⏳ 渲染中",
                "FAILED": "❌ 失败",
            }.get(proj["status"], "📝 草稿")
            with st.container(border=True):
                st.markdown(f"**#{proj['id']} {proj['title']}** `{status_tag}`")
                st.caption(f"🕒 {proj['updated_at']}")
                hc1, hc2 = st.columns(2)
                if hc1.button(
                    "📂 加载", key=f"load_{proj['id']}", use_container_width=True
                ):
                    st.session_state.current_project_id = proj["id"]
                    st.session_state.video_title = proj["title"]
                    st.session_state.raw_text = proj["raw_text"]
                    st.session_state.scenes = proj["storyboard"]
                    st.session_state.last_video_path = proj.get("video_path", "")
                    st.session_state.last_srt_path = proj.get("srt_path", "")
                    st.session_state.engine_used = "历史存档加载"
                    hist_imgs = [
                        sc.get("image_path", "")
                        for sc in proj["storyboard"]
                        if sc.get("image_path") and Path(sc["image_path"]).exists()
                    ]
                    st.session_state.uploaded_image_paths = list(
                        dict.fromkeys(hist_imgs)
                    )
                    st.session_state.sb_rev += 1
                    st.rerun()
                if hc2.button(
                    "🗑️ 删除", key=f"del_{proj['id']}", use_container_width=True
                ):
                    db_service.delete_project(proj["id"])
                    if st.session_state.current_project_id == proj["id"]:
                        st.session_state.current_project_id = None
                    st.rerun()


# ==================== 主页面顶部 Hero 看板与流程导航 ====================
active_tier_chip_cls = (
    "chip-free"
    if (p_tier == "free" and api_key.strip())
    else ("chip-paid" if (p_tier == "paid" and api_key.strip()) else "")
)
active_engine_display = (
    f"{provider_cfg['tier_badge']} · {model_name}"
    if (p_tier != "offline" and api_key.strip())
    else "免 Key 离线规则引擎（左侧可配置免费/付费 API）"
)

st.markdown(
    f"""
    <div class="hero-card">
        <div class="hero-title">🎬 智能图文转演示短视频生成工坊 <span style="font-size:0.95rem;font-weight:600;opacity:0.85;">v2.0 Studio</span></div>
        <div class="hero-sub">支持免费与付费商业大模型双轨驱动 · 可视化分镜故事板精修 · 要点逐条动态高亮与环境配乐合成</div>
        <div class="chip-row">
            <span class="hero-chip {active_tier_chip_cls}">🤖 当前引擎：{active_engine_display}</span>
            <span class="hero-chip">📐 画幅：{aspect_ratio}</span>
            <span class="hero-chip">🎨 主题：{THEMES[theme_key]['label'].split('（')[0]}</span>
            <span class="hero-chip">🎙️ 音色：{voice_label.split('（')[0]} ({speech_rate})</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

has_scenes = len(st.session_state.scenes) > 0
has_video = bool(
    st.session_state.last_video_path
    and Path(st.session_state.last_video_path).exists()
)
s1_cls = "step-done" if has_scenes else "step-active"
s2_cls = "step-done" if has_video else ("step-active" if has_scenes else "")
s3_cls = "step-done" if has_video else ""

st.markdown(
    f"""
    <div class="stepper-wrap">
        <div class="step-box {s1_cls}">① 素材导入与 AI 脚本策划 {'✓' if has_scenes else '（当前步骤）'}</div>
        <div class="step-box {s2_cls}">② 分镜精修与故事板预览 {'✓' if has_video else ('（当前步骤）' if has_scenes else '')}</div>
        <div class="step-box {s3_cls}">③ 动态渲染与多格式导出 {'✓' if has_video else ''}</div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ==================== 第一步：素材输入与策划参数 ====================
with st.container(border=True):
    st.subheader("📝 第一步：导入图文素材与脚本策划")

    # 快捷示例模板栏
    tpl_cols = st.columns([2, 2, 2, 1])
    for t_idx, (t_key, t_info) in enumerate(DEMO_TEMPLATES.items()):
        if tpl_cols[t_idx].button(
            str(t_info["name"]), key=f"tpl_btn_{t_key}", use_container_width=True
        ):
            bundle = get_demo_bundle(BASE_DIR, template_key=t_key)
            st.session_state.raw_text = str(bundle["text"])
            st.session_state.uploaded_image_paths = list(bundle["images"])  # type: ignore
            st.toast(f"已载入示例模板：{t_info['name']}", icon="✨")
            st.rerun()

    if tpl_cols[3].button("🧹 清空", use_container_width=True):
        st.session_state.raw_text = ""
        st.session_state.uploaded_image_paths = []
        st.rerun()

    in_left, in_right = st.columns([3, 2])
    with in_left:
        raw_text_val = st.text_area(
            "输入文章、技术方案、科普文稿或产品介绍：",
            value=st.session_state.raw_text,
            height=195,
            placeholder="在此粘贴需要转成短视频的文字内容（或点击上方三个示例按钮一键体验）...",
        )
        st.session_state.raw_text = raw_text_val

        opt_c1, opt_c2 = st.columns([2, 1])
        style_key = opt_c1.selectbox(
            "🎙️ 口播解说词风格",
            options=list(SCRIPT_STYLES.keys()),
            format_func=lambda k: SCRIPT_STYLES[k],
            index=0,
        )
        target_scenes = opt_c2.slider(
            "🎞️ 期望分镜幕数", min_value=3, max_value=6, value=4
        )

    with in_right:
        uploaded_files = st.file_uploader(
            "上传本地配图（可选，支持多选 PNG/JPG；不传图亦可自动配图）：",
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
            cap_c1.caption(f"🖼️ 已就绪本地配图（{len(valid_uploads)} 张）：")
            if cap_c2.button("移除配图", key="clear_imgs"):
                st.session_state.uploaded_image_paths = []
                st.rerun()
            g_cols = st.columns(min(3, len(valid_uploads)))
            for i, p in enumerate(valid_uploads[:3]):
                g_cols[i].image(
                    p, caption=Path(p).name[:12], use_container_width=True
                )
        else:
            st.info(
                "💡 当前未上传本地图片：分镜生成后可使用「AI 自动绘图」或系统内置的「动态几何信息卡」。"
            )

    if st.button(
        "✨ 智能解析图文并生成分镜故事板",
        type="primary",
        use_container_width=True,
    ):
        if not st.session_state.raw_text.strip():
            st.warning("请先输入文字素材，或点击上方示例模板按钮！")
        else:
            status_box = st.status(
                "🚀 正在启动 AI 编导策划流水线...", expanded=True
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
                    image_model=image_model,
                    image_save_dir=AI_IMG_DIR,
                    progress_cb=lambda msg: status_box.write(f"⏳ {msg}"),
                )
            except Exception as exc:
                status_box.write(
                    f"⚠️ 在线 API 调用异常（{exc}），已平滑切换至免 Key 离线规则引擎..."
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
            status_box.update(
                label=f"✅ 成功生成 {len(st.session_state.scenes)} 幕演示分镜！",
                state="complete",
                expanded=False,
            )
            st.rerun()


# ==================== 第二步：标签化分镜精修工作台与故事板总览 ====================
if st.session_state.scenes:
    total_sc = len(st.session_state.scenes)
    total_chars = sum(len(sc.get("narration", "")) for sc in st.session_state.scenes)
    est_seconds = max(5, int(total_chars / 4.5))
    img_covered = sum(
        1
        for sc in st.session_state.scenes
        if sc.get("image_path") and Path(sc["image_path"]).exists()
    )

    # 顶部关键数据指标条
    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="kpi-card"><div class="kpi-val">{total_sc} 幕</div><div class="kpi-lbl">当前分镜总数</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="kpi-card"><div class="kpi-val">≈ {est_seconds} 秒</div><div class="kpi-lbl">预估成片时长（共 {total_chars} 字）</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="kpi-card"><div class="kpi-val">{img_covered} / {total_sc}</div><div class="kpi-lbl">实景/AI 配图覆盖幕数</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="kpi-card"><div class="kpi-val" style="font-size:1.0rem;line-height:1.55rem;">{st.session_state.engine_used}</div><div class="kpi-lbl">本次脚本生成引擎</div></div>',
        unsafe_allow_html=True,
    )
    st.write("")

    with st.container(border=True):
        tb1, tb2, tb3 = st.columns([3, 1, 1])
        tb1.subheader("🎞️ 第二步：可视化分镜工作台（标签切换精修）")
        if tb2.button("➕ 新增一幕分镜", use_container_width=True):
            next_id = total_sc + 1
            st.session_state.scenes.append(
                {
                    "scene_id": next_id,
                    "title": f"补充看点 {next_id}",
                    "bullets": ["核心补充说明要点一", "核心补充说明要点二"],
                    "narration": "这里输入本幕补充讲解的口播解说词。",
                    "image_path": "",
                    "image_prompt": "Modern clean tech presentation illustration, vector style, no text",
                }
            )
            st.session_state.sb_rev += 1
            st.rerun()

        if tb3.button("💾 保存修改草稿", use_container_width=True):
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
            st.toast("当前分镜草稿已保存至 SQLite 数据库！", icon="💾")

        st.session_state.video_title = st.text_input(
            "📌 演示短视频总标题：", value=st.session_state.video_title
        )

        # 收集所有可选图片池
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
        ] + ["📋 故事板总览墙"]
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
                        "◀",
                        key=f"up_{rev}_{idx}",
                        disabled=(idx == 0),
                        help="前移本幕",
                    ):
                        action_cmd = ("move_up", idx)
                    if hdr_c3.button(
                        "▶",
                        key=f"dn_{rev}_{idx}",
                        disabled=(idx == total_sc - 1),
                        help="后移本幕",
                    ):
                        action_cmd = ("move_down", idx)
                    if hdr_c4.button(
                        "🗑️",
                        key=f"del_sc_{rev}_{idx}",
                        disabled=(total_sc <= 1),
                        help="删除本幕",
                    ):
                        action_cmd = ("delete", idx)

                    bullets_str = "\n".join(sc.get("bullets", []))
                    new_bullets_raw = st.text_area(
                        "画面动态要点（每行一条，视频中将随语音逐条弹出并高亮）",
                        value=bullets_str,
                        height=92,
                        key=f"sc_bul_{rev}_{idx}",
                    )
                    new_bullets = [
                        b.strip()
                        for b in new_bullets_raw.splitlines()
                        if b.strip()
                    ]

                    new_narration = st.text_area(
                        f"口播解说词（共 {len(sc.get('narration', ''))} 字，预计约 {max(2, int(len(sc.get('narration', '')) / 4.5))} 秒）",
                        value=sc.get("narration", ""),
                        height=92,
                        key=f"sc_nar_{rev}_{idx}",
                    )

                    img_c1, img_c2 = st.columns([3, 2])
                    cur_img = sc.get("image_path", "")
                    sel_idx = (
                        available_imgs.index(cur_img)
                        if cur_img in available_imgs
                        else 0
                    )
                    chosen_img = img_c1.selectbox(
                        "本幕配图来源",
                        options=available_imgs,
                        index=sel_idx,
                        format_func=lambda p: (
                            "💠 动态几何信息可视化卡（无外部图）"
                            if not p
                            else f"🖼️ {Path(p).name}"
                        ),
                        key=f"sc_img_{rev}_{idx}",
                    )

                    new_prompt = sc.get(
                        "image_prompt",
                        f"Modern clean tech illustration of {new_title}, vector style, no text",
                    )
                    with st.expander("🎨 AI 绘图提示词微调（可选）"):
                        new_prompt = st.text_input(
                            "画面描述 Prompt",
                            value=new_prompt,
                            key=f"sc_prm_{rev}_{idx}",
                        )

                    img_c2.write("")
                    if img_c2.button(
                        "🎨 AI 生成本幕配图",
                        key=f"gen_img_{rev}_{idx}",
                        use_container_width=True,
                    ):
                        with st.spinner("正在调用免费/付费文生图接口绘制插画..."):
                            gen_file = generate_ai_illustration(
                                prompt=new_prompt,
                                save_dir=AI_IMG_DIR,
                                filename_prefix=f"scene_{idx + 1:02d}",
                                api_key=api_key,
                                base_url=base_url,
                                image_model=image_model,
                                allow_free_fallback=True,
                            )
                            if gen_file:
                                chosen_img = gen_file
                                st.session_state.scenes[idx]["image_path"] = gen_file
                                st.session_state.scenes[idx]["image_prompt"] = new_prompt
                                st.session_state.sb_rev += 1
                                st.toast("AI 插画生成成功并已自动绑定！", icon="🎨")
                                st.rerun()
                            else:
                                st.warning(
                                    "当前网络或接口暂未返回图像，请检查 API Key 或稍后重试。"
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
                    step_opts = [f"动态第 {ci + 1} 句" for ci in range(len(clauses))] + [
                        "静态完整页"
                    ]
                    picked_step = st.segmented_control(
                        "📺 实时画面与字幕节点预览",
                        options=step_opts,
                        default=step_opts[0],
                        key=f"prev_step_{rev}_{idx}",
                    ) or step_opts[0]

                    if picked_step == "静态完整页":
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

        # 处理分镜顺序移动或删除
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

        # 最后一个标签页：故事板卡片总览墙
        with tabs[-1]:
            st.caption("🎬 全片分镜故事板卡片墙（一眼检视全片视觉连贯性与节奏）")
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

    # ==================== 第三步：动态音视频渲染与交付中心 ====================
    with st.container(border=True):
        st.subheader("🚀 第三步：动态音视频合成与多格式交付")

        syn_c1, syn_c2 = st.columns([2, 3])
        dynamic_reveal = syn_c1.toggle(
            "✨ 启用「要点逐条弹出高亮 + 配图镜头推进」动效",
            value=True,
        )
        syn_c2.info(
            f"📌 合成规格：**{aspect_ratio}** · **{THEMES[theme_key]['label'].split('（')[0]}** · "
            f"**{voice_label.split('（')[0]} ({speech_rate})** · **{BGM_OPTIONS[bgm_key].split('（')[0]}**"
        )

        if st.button(
            "🎬 一键合成高清配音演示短视频 (.mp4)",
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

            prog_bar = st.progress(0.0, text="正在初始化音视频合成管线...")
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
                    f"🎉 演示短视频合成完毕！全片总时长 {result['duration']} 秒，支持在线预览与一键下载。"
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
                st.markdown("#### 📦 成片规格与交付下载")
                with st.container(border=True):
                    st.markdown(f"- **成片文件名**：`{v_path.name}`")
                    st.markdown(
                        f"- **画幅与编码**：`{aspect_ratio} HD (H.264 + AAC)`"
                    )
                    if st.session_state.last_duration:
                        st.markdown(
                            f"- **视频总时长**：`{st.session_state.last_duration} 秒`（共 `{st.session_state.last_sub_count}` 条同步字幕）"
                        )
                    st.markdown(
                        f"- **文件体积**：`{v_path.stat().st_size / 1024 / 1024:.2f} MB`"
                    )

                st.download_button(
                    label="📥 下载高清 MP4 演示短视频",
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
                        label="📝 下载时间轴同步 SRT 字幕文件",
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
                    label="📄 导出结构化分镜脚本 (.json)",
                    data=sb_export.encode("utf-8"),
                    file_name=f"storyboard_{v_path.stem}.json",
                    mime="application/json",
                    use_container_width=True,
                )
