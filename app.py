"""
表现层 (Presentation Layer - Streamlit Web UI)
智能图文转演示短视频生成工具主界面：
涵盖「图文输入与参数配置 -> AI 智能分镜与可视化精修 -> 实时幻灯片预览 -> 一键配音合成导出」完整闭环。
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

import db_service
from demo_assets import get_demo_bundle
from llm_service import LLM_PROVIDERS, generate_storyboard
from render_service import (
    THEMES,
    add_subtitle_overlay,
    render_base_slide,
    render_presentation_video,
)
from tts_service import VOICE_OPTIONS, split_narration_clauses

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "data" / "uploads"
OUTPUT_DIR = BASE_DIR / "data" / "outputs"

st.set_page_config(
    page_title="智能图文转演示短视频生成工具",
    page_icon="🎬",
    layout="wide",
)

# 初始化数据库与会话状态
db_service.init_db()

if "raw_text" not in st.session_state:
    st.session_state.raw_text = ""
if "uploaded_image_paths" not in st.session_state:
    st.session_state.uploaded_image_paths = []
if "video_title" not in st.session_state:
    st.session_state.video_title = "智能图文演示短视频"
if "scenes" not in st.session_state:
    st.session_state.scenes = []
if "current_project_id" not in st.session_state:
    st.session_state.current_project_id = None
if "last_video_path" not in st.session_state:
    st.session_state.last_video_path = ""
if "last_srt_path" not in st.session_state:
    st.session_state.last_srt_path = ""
if "engine_used" not in st.session_state:
    st.session_state.engine_used = ""


# ==================== 左侧配置与历史项目栏 ====================
with st.sidebar:
    st.header("⚙️ 引擎与样式配置")

    st.subheader("1. AI 分镜解析引擎")
    provider_label = st.selectbox("选择分镜服务模式", list(LLM_PROVIDERS.keys()), index=0)
    provider_cfg = LLM_PROVIDERS[provider_label]

    api_key = ""
    base_url = provider_cfg["base_url"]
    model_name = provider_cfg["default_model"]

    if base_url:
        api_key = st.text_input(
            "API Key",
            type="password",
            placeholder="粘贴对应平台的 API Key（留空自动切换离线引擎）",
        )
        with st.expander("高级接口参数"):
            base_url = st.text_input("Base URL", value=base_url)
            model_name = st.text_input("模型名称", value=model_name)

    st.subheader("2. 视频主题与配音")
    aspect_label = st.radio(
        "画面比例",
        ["16:9（横屏演示/科普汇报）", "9:16（竖屏短视频/新媒体）"],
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

    voice_label = st.selectbox("神经网络配音音色", list(VOICE_OPTIONS.keys()), index=0)
    voice_code = VOICE_OPTIONS[voice_label]

    st.divider()
    st.subheader("🗂️ 历史项目记录 (SQLite)")
    history_list = db_service.list_projects(limit=10)
    if not history_list:
        st.caption("暂无保存的项目记录")
    else:
        for proj in history_list:
            status_tag = {
                "COMPLETED": "✅ 已出片",
                "RENDERING": "⏳ 渲染中",
                "FAILED": "❌ 失败",
            }.get(proj["status"], "📝 草稿")
            with st.container(border=True):
                st.markdown(f"**#{proj['id']} {proj['title']}**  `{status_tag}`")
                st.caption(f"更新于 {proj['updated_at']}")
                c1, c2 = st.columns(2)
                if c1.button("加载", key=f"load_{proj['id']}", use_container_width=True):
                    st.session_state.current_project_id = proj["id"]
                    st.session_state.video_title = proj["title"]
                    st.session_state.raw_text = proj["raw_text"]
                    st.session_state.scenes = proj["storyboard"]
                    st.session_state.last_video_path = proj.get("video_path", "")
                    st.session_state.last_srt_path = proj.get("srt_path", "")
                    # 收集历史分镜关联图片
                    hist_imgs = [
                        sc.get("image_path", "")
                        for sc in proj["storyboard"]
                        if sc.get("image_path") and Path(sc["image_path"]).exists()
                    ]
                    st.session_state.uploaded_image_paths = list(dict.fromkeys(hist_imgs))
                    st.rerun()
                if c2.button("删除", key=f"del_{proj['id']}", use_container_width=True):
                    db_service.delete_project(proj["id"])
                    if st.session_state.current_project_id == proj["id"]:
                        st.session_state.current_project_id = None
                    st.rerun()


# ==================== 主页面主体工作流 ====================
st.title("🎬 智能图文转演示短视频生成系统")
st.caption(
    "全流程流水线：图文智能解析与配图匹配 ➔ 可视化分镜精修与实时画面预览 ➔ 神经网络语音字幕对齐与 MP4 视频合成"
)

# -------------------- 步骤一：图文素材输入 --------------------
with st.container(border=True):
    head_col1, head_col2 = st.columns([3, 1])
    head_col1.subheader("第一步：输入文章与配图素材")
    if head_col2.button("⚡ 一键载入示例图文（快速体验）", use_container_width=True):
        demo = get_demo_bundle(BASE_DIR)
        st.session_state.raw_text = str(demo["text"])
        st.session_state.uploaded_image_paths = list(demo["images"])  # type: ignore
        st.toast("已载入嵌入式系统示例文章与 3 张配图！", icon="✨")
        st.rerun()

    in_col1, in_col2 = st.columns([3, 2])
    with in_col1:
        raw_text_input = st.text_area(
            "粘贴文章、产品说明、科普文稿或课程报告段落：",
            value=st.session_state.raw_text,
            height=190,
            placeholder="请输入需要转化为演示短视频的文字内容（支持多段落或带小标题文本）...",
        )
        st.session_state.raw_text = raw_text_input

    with in_col2:
        uploaded_files = st.file_uploader(
            "上传演示配图（可选，支持多选 PNG/JPG，系统将自动匹配至对应分镜）：",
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

        if st.session_state.uploaded_image_paths:
            st.caption(
                f"当前已就绪配图（共 {len(st.session_state.uploaded_image_paths)} 张）："
            )
            thumb_cols = st.columns(min(4, len(st.session_state.uploaded_image_paths)))
            for i, p in enumerate(st.session_state.uploaded_image_paths[:4]):
                if Path(p).exists():
                    thumb_cols[i].image(p, caption=Path(p).name[:12], use_container_width=True)

    if st.button(
        "✨ 第一步：AI 智能解析图文并生成分镜脚本",
        type="primary",
        use_container_width=True,
    ):
        if not st.session_state.raw_text.strip():
            st.warning("请先输入一段文字内容，或点击右上角「一键载入示例图文」！")
        else:
            with st.spinner("正在智能提炼演示大纲、撰写口播解说词并匹配配图..."):
                try:
                    res = generate_storyboard(
                        raw_text=st.session_state.raw_text,
                        image_paths=st.session_state.uploaded_image_paths,
                        api_key=api_key,
                        base_url=base_url,
                        model=model_name,
                    )
                except Exception as exc:
                    st.warning(f"在线大模型调用异常（{exc}），已自动切换至离线智能规则引擎。")
                    res = generate_storyboard(
                        raw_text=st.session_state.raw_text,
                        image_paths=st.session_state.uploaded_image_paths,
                    )

                st.session_state.video_title = res["video_title"]
                st.session_state.scenes = res["scenes"]
                st.session_state.engine_used = res.get("engine", "offline")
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
                st.toast(f"成功生成 {len(st.session_state.scenes)} 幕演示分镜！", icon="🎬")
                st.rerun()


# -------------------- 步骤二：可视化分镜编辑与实时预览 --------------------
if st.session_state.scenes:
    with st.container(border=True):
        bar1, bar2, bar3 = st.columns([3, 1, 1])
        bar1.subheader("第二步：可视化分镜微调与实时画面预览")
        if bar2.button("➕ 新增一幕分镜", use_container_width=True):
            next_id = len(st.session_state.scenes) + 1
            st.session_state.scenes.append(
                {
                    "scene_id": next_id,
                    "title": f"补充看点 {next_id}",
                    "bullets": ["核心补充说明要点一", "核心补充说明要点二"],
                    "narration": "这里可以输入本页补充讲解的口播台词。",
                    "image_path": "",
                }
            )
            st.rerun()

        if bar3.button("💾 保存分镜草稿", use_container_width=True):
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
            st.toast("分镜修改已保存至 SQLite 数据库！", icon="💾")

        st.session_state.video_title = st.text_input(
            "演示短视频总标题：", value=st.session_state.video_title
        )

        # 构建可选配图下拉菜单
        available_imgs = [""] + [
            p for p in st.session_state.uploaded_image_paths if Path(p).exists()
        ]
        for sc in st.session_state.scenes:
            ip = sc.get("image_path", "")
            if ip and Path(ip).exists() and ip not in available_imgs:
                available_imgs.append(ip)

        updated_scenes: List[Dict[str, Any]] = []
        delete_target = -1
        total_sc = len(st.session_state.scenes)

        for idx, sc in enumerate(st.session_state.scenes):
            with st.container(border=True):
                edit_col, prev_col = st.columns([3, 2])
                with edit_col:
                    top_c1, top_c2 = st.columns([4, 1])
                    new_title = top_c1.text_input(
                        f"第 {idx + 1} 幕标题",
                        value=sc.get("title", ""),
                        key=f"sc_title_{idx}",
                    )
                    if total_sc > 1 and top_c2.button("🗑️ 删除", key=f"sc_del_{idx}"):
                        delete_target = idx

                    bullets_str = "\n".join(sc.get("bullets", []))
                    new_bullets_raw = st.text_area(
                        "画面要点列表（每行一条，建议 2~3 条）",
                        value=bullets_str,
                        height=88,
                        key=f"sc_bullets_{idx}",
                    )
                    new_bullets = [
                        b.strip() for b in new_bullets_raw.splitlines() if b.strip()
                    ]

                    new_narration = st.text_area(
                        "口播解说词（将自动转化为语音与底部逐句同步字幕）",
                        value=sc.get("narration", ""),
                        height=88,
                        key=f"sc_narr_{idx}",
                    )

                    cur_img = sc.get("image_path", "")
                    sel_idx = (
                        available_imgs.index(cur_img)
                        if cur_img in available_imgs
                        else 0
                    )
                    chosen_img = st.selectbox(
                        "本幕绑定配图",
                        options=available_imgs,
                        index=sel_idx,
                        format_func=lambda p: (
                            "🎨 自动生成科技概念插画卡（无外部配图）"
                            if not p
                            else f"🖼️ {Path(p).name}"
                        ),
                        key=f"sc_img_{idx}",
                    )

                new_sc_obj = {
                    "scene_id": idx + 1,
                    "title": new_title,
                    "bullets": new_bullets,
                    "narration": new_narration,
                    "image_path": chosen_img,
                }
                updated_scenes.append(new_sc_obj)

                with prev_col:
                    st.caption(f"📺 第 {idx + 1} 幕实时渲染预览（{aspect_ratio}）")
                    preview_base = render_base_slide(
                        video_title=st.session_state.video_title,
                        scene=new_sc_obj,
                        scene_idx=idx,
                        total_scenes=total_sc,
                        theme_key=theme_key,
                        aspect_ratio=aspect_ratio,
                    )
                    first_clause = split_narration_clauses(new_narration)[0]
                    preview_arr = add_subtitle_overlay(
                        preview_base, first_clause, aspect_ratio=aspect_ratio
                    )
                    st.image(preview_arr, use_container_width=True)

        if delete_target != -1:
            updated_scenes.pop(delete_target)
            st.session_state.scenes = updated_scenes
            st.rerun()
        else:
            st.session_state.scenes = updated_scenes

    # -------------------- 步骤三：一键合成与导出 --------------------
    with st.container(border=True):
        st.subheader("第三步：合成配音演示短视频")
        if st.button(
            "🚀 一键合成带配音与动态字幕的 MP4 短视频",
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

            prog_bar = st.progress(0.0, text="准备启动合成流水线...")
            try:
                result = render_presentation_video(
                    video_title=st.session_state.video_title,
                    scenes=st.session_state.scenes,
                    output_dir=OUTPUT_DIR,
                    theme_key=theme_key,
                    aspect_ratio=aspect_ratio,
                    voice=voice_code,
                    progress_callback=lambda p, msg: prog_bar.progress(
                        min(1.0, float(p)), text=msg
                    ),
                )
                st.session_state.last_video_path = result["video_path"]
                st.session_state.last_srt_path = result["srt_path"]
                db_service.update_project_status(
                    pid,
                    status="COMPLETED",
                    video_path=result["video_path"],
                    srt_path=result["srt_path"],
                )
                st.success(
                    f"🎉 合成成功！总时长约 {result['duration']} 秒，可在下方直接播放或下载。"
                )
            except Exception as err:
                db_service.update_project_status(pid, status="FAILED")
                st.error(f"视频合成过程中出现异常：{err}")

        if (
            st.session_state.last_video_path
            and Path(st.session_state.last_video_path).exists()
        ):
            v_path = Path(st.session_state.last_video_path)
            vid_col, dl_col = st.columns([3, 2])
            with vid_col:
                st.video(str(v_path))
            with dl_col:
                st.markdown("#### 📦 成品导出信息")
                st.write(f"- **视频文件**：`{v_path.name}`")
                st.write(
                    f"- **文件大小**：`{v_path.stat().st_size / 1024 / 1024:.2f} MB`"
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
                        label="📝 下载同步 SRT 字幕文件",
                        data=s_path.read_bytes(),
                        file_name=s_path.name,
                        mime="text/plain",
                        use_container_width=True,
                    )
