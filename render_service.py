"""
多主题幻灯片绘制与短视频合成引擎 (Slide & Video Rendering Engine)
采用策略配置实现多套视觉主题与横竖屏自适应排版（16:9 横屏演示 / 9:16 竖屏短视频），
基于 Pillow 进行高清抗锯齿卡片、毛玻璃背景填充配图与动态逐句字幕绘制，
再通过 MoviePy 合成配音与淡入淡出转场输出标准 H.264 MP4 视频。
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from tts_service import export_srt_file, synthesize_scene_audio

# 视觉主题策略配置表
THEMES: Dict[str, Dict[str, Any]] = {
    "tech_blue": {
        "label": "科技深蓝（发布会/理工汇报推荐）",
        "bg_top": (13, 23, 48),
        "bg_bottom": (25, 45, 88),
        "card_bg": (24, 38, 72, 235),
        "card_border": (62, 104, 178),
        "accent": (56, 189, 248),
        "accent_soft": (30, 68, 122),
        "title_color": (248, 250, 252),
        "text_color": (218, 228, 242),
        "muted_color": (148, 163, 184),
        "badge_text": (11, 21, 40),
    },
    "clean_light": {
        "label": "简约学术白（答辩/科普通用）",
        "bg_top": (241, 245, 249),
        "bg_bottom": (223, 232, 244),
        "card_bg": (255, 255, 255, 248),
        "card_border": (203, 213, 225),
        "accent": (79, 70, 229),
        "accent_soft": (224, 231, 255),
        "title_color": (15, 23, 42),
        "text_color": (51, 65, 85),
        "muted_color": (100, 116, 139),
        "badge_text": (255, 255, 255),
    },
    "warm_coral": {
        "label": "活力暖橙（新媒体/短视频风）",
        "bg_top": (255, 247, 237),
        "bg_bottom": (254, 228, 214),
        "card_bg": (255, 255, 255, 246),
        "card_border": (253, 186, 140),
        "accent": (234, 88, 12),
        "accent_soft": (255, 237, 213),
        "title_color": (41, 24, 16),
        "text_color": (87, 56, 40),
        "muted_color": (154, 110, 86),
        "badge_text": (255, 255, 255),
    },
}


_LINUX_FONT_CACHE: Dict[bool, Optional[str]] = {}


def _find_linux_cjk_font(bold: bool = False) -> Optional[str]:
    """在 Linux 云服务器（如 Streamlit Cloud）上自动检索已安装的中文字体"""
    if bold in _LINUX_FONT_CACHE:
        return _LINUX_FONT_CACHE[bold]
    font_root = Path("/usr/share/fonts")
    if not font_root.exists():
        _LINUX_FONT_CACHE[bold] = None
        return None

    kw = "Bold" if bold else "Regular"
    all_fonts = list(font_root.rglob("*.ttc")) + list(font_root.rglob("*.ttf")) + list(font_root.rglob("*.otf"))
    # 优先匹配 NotoSansCJK 对应字重
    for f in all_fonts:
        if ("CJK" in f.name or "NotoSansSC" in f.name) and kw.lower() in f.name.lower():
            _LINUX_FONT_CACHE[bold] = str(f)
            return str(f)
    for f in all_fonts:
        if any(tag in f.name.lower() for tag in ("cjk", "noto", "wqy", "droid", "zenhei", "microhei")):
            _LINUX_FONT_CACHE[bold] = str(f)
            return str(f)
    _LINUX_FONT_CACHE[bold] = None
    return None


def _load_chinese_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """加载中文字体（自动兼容 Windows 本地微软雅黑与 Linux 云端思源黑体）"""
    candidates = (
        [
            "C:/Windows/Fonts/msyhbd.ttc",
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        ]
        if bold
        else [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/simsun.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        ]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue

    linux_fallback = _find_linux_cjk_font(bold=bold)
    if linux_fallback:
        try:
            return ImageFont.truetype(linux_fallback, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def _wrap_text_by_pixel(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    max_lines: int = 3,
) -> List[str]:
    """按像素宽度精准自动折行（兼容中英文混排）"""
    lines: List[str] = []
    current = ""
    for ch in text.strip():
        if ch == "\n":
            if current:
                lines.append(current)
                current = ""
            continue
        test = current + ch
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = ch
            if len(lines) >= max_lines:
                break

    if current and len(lines) < max_lines:
        lines.append(current)
    elif current and lines:
        lines[-1] = lines[-1][:-1] + "…"
    return lines if lines else [""]


def _create_gradient_background(
    width: int, height: int, top_rgb: Tuple[int, int, int], bot_rgb: Tuple[int, int, int]
) -> Image.Image:
    """使用 NumPy 向量化快速生成平滑渐变背景"""
    ratios = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top_arr = np.array(top_rgb, dtype=np.float32)[None, None, :]
    bot_arr = np.array(bot_rgb, dtype=np.float32)[None, None, :]
    grad = np.clip(top_arr * (1.0 - ratios) + bot_arr * ratios, 0, 255).astype(np.uint8)
    full = np.broadcast_to(grad, (height, width, 3)).copy()
    return Image.fromarray(full, mode="RGB").convert("RGBA")


def _render_fitted_image_card(
    image_path: str, box_w: int, box_h: int, border_color: Tuple[int, int, int]
) -> Optional[Image.Image]:
    """
    将用户上传的任意比例配图渲染为圆角卡片：
    底层采用高斯模糊铺满消除黑边，上层完整保留原图比例居中展示。
    """
    p = Path(image_path)
    if not image_path or not p.exists():
        return None
    try:
        src = Image.open(p).convert("RGB")
    except Exception:
        return None

    # 1. 底层毛玻璃背景铺满
    bg_scale = max(box_w / src.width, box_h / src.height)
    bg_w = max(1, int(src.width * bg_scale))
    bg_h = max(1, int(src.height * bg_scale))
    bg = src.resize((bg_w, bg_h), Image.Resampling.BILINEAR)
    left = (bg_w - box_w) // 2
    top = (bg_h - box_h) // 2
    bg = bg.crop((left, top, left + box_w, top + box_h)).filter(
        ImageFilter.GaussianBlur(radius=18)
    )
    # 稍微压暗毛玻璃层突出主体
    dark_overlay = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 75))
    canvas = Image.alpha_composite(bg.convert("RGBA"), dark_overlay)

    # 2. 上层原图完整等比缩放居中
    pad = 14
    fg_scale = min((box_w - pad * 2) / src.width, (box_h - pad * 2) / src.height)
    fg_w = max(1, int(src.width * fg_scale))
    fg_h = max(1, int(src.height * fg_scale))
    fg = src.resize((fg_w, fg_h), Image.Resampling.LANCZOS).convert("RGBA")
    canvas.paste(fg, ((box_w - fg_w) // 2, (box_h - fg_h) // 2), fg)

    # 3. 圆角遮罩与精致边框
    mask = Image.new("L", (box_w, box_h), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle((0, 0, box_w - 1, box_h - 1), radius=20, fill=255)

    out = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    out.paste(canvas, (0, 0), mask)
    border_draw = ImageDraw.Draw(out)
    border_draw.rounded_rectangle(
        (0, 0, box_w - 1, box_h - 1), radius=20, outline=border_color, width=2
    )
    return out


def _draw_placeholder_concept_card(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    scene_idx: int,
    total_scenes: int,
    title: str,
    theme: Dict[str, Any],
) -> None:
    """当某页分镜未上传配图时，自动绘制几何科技感概念插画卡片，保持版面美观平衡"""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    cx, cy = x1 + w // 2, y1 + h // 2

    draw.rounded_rectangle(
        box,
        radius=20,
        fill=theme["accent_soft"],
        outline=theme["card_border"],
        width=2,
    )
    # 装饰同心圆环
    for r in (min(w, h) // 2 - 20, min(w, h) // 3, min(w, h) // 5):
        if r > 15:
            draw.ellipse(
                (cx - r, cy - r, cx + r, cy + r),
                outline=theme["accent"],
                width=2,
            )

    big_font = _load_chinese_font(54, bold=True)
    tag_text = f"0{scene_idx + 1}"
    tb = draw.textbbox((0, 0), tag_text, font=big_font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    draw.text(
        (cx - tw // 2, cy - th // 2 - 22),
        tag_text,
        font=big_font,
        fill=theme["accent"],
    )

    sub_font = _load_chinese_font(20, bold=True)
    short_label = title[:10]
    sb = draw.textbbox((0, 0), short_label, font=sub_font)
    sw = sb[2] - sb[0]
    draw.text(
        (cx - sw // 2, cy + 28),
        short_label,
        font=sub_font,
        fill=theme["title_color"],
    )

    foot_font = _load_chinese_font(15, bold=False)
    foot_txt = f"SECTION {scene_idx + 1} OF {total_scenes}"
    fb = draw.textbbox((0, 0), foot_txt, font=foot_font)
    draw.text(
        (cx - (fb[2] - fb[0]) // 2, y2 - 36),
        foot_txt,
        font=foot_font,
        fill=theme["muted_color"],
    )


def render_base_slide(
    video_title: str,
    scene: Dict[str, Any],
    scene_idx: int,
    total_scenes: int,
    theme_key: str = "tech_blue",
    aspect_ratio: str = "16:9",
) -> Image.Image:
    """渲染单页分镜静态底图（不含底部动态逐句字幕）"""
    theme = THEMES.get(theme_key, THEMES["tech_blue"])
    is_vertical = aspect_ratio == "9:16"
    width, height = (720, 1280) if is_vertical else (1280, 720)

    base = _create_gradient_background(width, height, theme["bg_top"], theme["bg_bottom"])
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 顶部全局播放进度指示条
    prog_w = int(width * ((scene_idx + 1) / max(1, total_scenes)))
    draw.rectangle((0, 0, prog_w, 6), fill=theme["accent"])

    title_text = str(scene.get("title", f"核心要点 {scene_idx + 1}"))
    bullets = list(scene.get("bullets", []))
    img_path = str(scene.get("image_path", ""))

    if not is_vertical:
        # ================= 16:9 横屏演示卡片布局 =================
        card_box = (48, 38, width - 48, height - 112)
        draw.rounded_rectangle(
            card_box,
            radius=24,
            fill=theme["card_bg"],
            outline=theme["card_border"],
            width=2,
        )

        # 顶部栏：分镜序号胶囊 + 项目总标题水印
        pill_font = _load_chinese_font(16, bold=True)
        pill_txt = f"PART {scene_idx + 1:02d} / {total_scenes:02d}"
        draw.rounded_rectangle((88, 68, 226, 102), radius=17, fill=theme["accent"])
        pb = draw.textbbox((0, 0), pill_txt, font=pill_font)
        draw.text(
            (157 - (pb[2] - pb[0]) // 2, 74),
            pill_txt,
            font=pill_font,
            fill=theme["badge_text"],
        )

        wm_font = _load_chinese_font(16, bold=False)
        wm_txt = f"《{video_title[:18]}》"
        wb = draw.textbbox((0, 0), wm_txt, font=wm_font)
        draw.text(
            (width - 88 - (wb[2] - wb[0]), 74),
            wm_txt,
            font=wm_font,
            fill=theme["muted_color"],
        )

        # 左栏：主标题 + 装饰分割线 + 核心要点列表
        left_x = 88
        left_max_w = 575
        title_font = _load_chinese_font(36, bold=True)
        t_lines = _wrap_text_by_pixel(draw, title_text, title_font, left_max_w, max_lines=2)
        cur_y = 126
        for ln in t_lines:
            draw.text((left_x, cur_y), ln, font=title_font, fill=theme["title_color"])
            cur_y += 48

        cur_y += 10
        draw.rounded_rectangle(
            (left_x, cur_y, left_x + 76, cur_y + 5), radius=3, fill=theme["accent"]
        )
        cur_y += 28

        bullet_font = _load_chinese_font(23, bold=False)
        num_font = _load_chinese_font(17, bold=True)
        for b_idx, b_text in enumerate(bullets[:4]):
            if cur_y > height - 185:
                break
            # 序号圆角方块
            draw.rounded_rectangle(
                (left_x, cur_y + 4, left_x + 30, cur_y + 34),
                radius=8,
                fill=theme["accent"],
            )
            num_str = str(b_idx + 1)
            nb = draw.textbbox((0, 0), num_str, font=num_font)
            draw.text(
                (left_x + 15 - (nb[2] - nb[0]) // 2, cur_y + 7),
                num_str,
                font=num_font,
                fill=theme["badge_text"],
            )
            b_lines = _wrap_text_by_pixel(
                draw, str(b_text), bullet_font, left_max_w - 48, max_lines=2
            )
            for bl in b_lines:
                draw.text(
                    (left_x + 44, cur_y + 2),
                    bl,
                    font=bullet_font,
                    fill=theme["text_color"],
                )
                cur_y += 34
            cur_y += 18

        # 右栏：用户配图卡片（若无配图则绘制科技感概念插画卡）
        img_box = (706, 120, 1192, 566)
        fitted = _render_fitted_image_card(
            img_path,
            img_box[2] - img_box[0],
            img_box[3] - img_box[1],
            theme["card_border"],
        )
        if fitted is None:
            _draw_placeholder_concept_card(
                draw, img_box, scene_idx, total_scenes, title_text, theme
            )
        base = Image.alpha_composite(base, overlay)
        if fitted is not None:
            base.paste(fitted, (img_box[0], img_box[1]), fitted)

    else:
        # ================= 9:16 竖屏短视频卡片布局 =================
        card_box = (36, 44, width - 36, height - 170)
        draw.rounded_rectangle(
            card_box,
            radius=26,
            fill=theme["card_bg"],
            outline=theme["card_border"],
            width=2,
        )

        pill_font = _load_chinese_font(17, bold=True)
        pill_txt = f"PART {scene_idx + 1:02d} / {total_scenes:02d}  ·  {video_title[:10]}"
        pb = draw.textbbox((0, 0), pill_txt, font=pill_font)
        pw = (pb[2] - pb[0]) + 36
        draw.rounded_rectangle((68, 76, 68 + pw, 112), radius=18, fill=theme["accent"])
        draw.text((86, 82), pill_txt, font=pill_font, fill=theme["badge_text"])

        title_font = _load_chinese_font(36, bold=True)
        t_lines = _wrap_text_by_pixel(draw, title_text, title_font, width - 136, max_lines=2)
        cur_y = 132
        for ln in t_lines:
            draw.text((68, cur_y), ln, font=title_font, fill=theme["title_color"])
            cur_y += 48

        # 中部配图区
        img_top = max(242, cur_y + 14)
        img_box = (68, img_top, width - 68, img_top + 380)
        fitted = _render_fitted_image_card(
            img_path,
            img_box[2] - img_box[0],
            img_box[3] - img_box[1],
            theme["card_border"],
        )
        if fitted is None:
            _draw_placeholder_concept_card(
                draw, img_box, scene_idx, total_scenes, title_text, theme
            )

        # 下部要点列表区
        cur_y = img_box[3] + 34
        bullet_font = _load_chinese_font(24, bold=False)
        num_font = _load_chinese_font(17, bold=True)
        for b_idx, b_text in enumerate(bullets[:4]):
            if cur_y > height - 235:
                break
            draw.rounded_rectangle(
                (68, cur_y + 4, 98, cur_y + 34), radius=8, fill=theme["accent"]
            )
            num_str = str(b_idx + 1)
            nb = draw.textbbox((0, 0), num_str, font=num_font)
            draw.text(
                (83 - (nb[2] - nb[0]) // 2, cur_y + 7),
                num_str,
                font=num_font,
                fill=theme["badge_text"],
            )
            b_lines = _wrap_text_by_pixel(
                draw, str(b_text), bullet_font, width - 186, max_lines=2
            )
            for bl in b_lines:
                draw.text(
                    (112, cur_y + 2), bl, font=bullet_font, fill=theme["text_color"]
                )
                cur_y += 35
            cur_y += 18

        base = Image.alpha_composite(base, overlay)
        if fitted is not None:
            base.paste(fitted, (img_box[0], img_box[1]), fitted)

    return base


def add_subtitle_overlay(
    base_slide: Image.Image, subtitle_text: str, aspect_ratio: str = "16:9"
) -> np.ndarray:
    """在底图底部叠加半透明磨砂感字幕条，返回供 MoviePy 使用的 RGB NumPy 数组"""
    frame = base_slide.copy()
    width, height = frame.size
    is_vertical = aspect_ratio == "9:16"

    sub_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sub_layer)

    sub_font = _load_chinese_font(25 if not is_vertical else 26, bold=True)
    lines = _wrap_text_by_pixel(
        draw, subtitle_text, sub_font, int(width * 0.84), max_lines=2
    )
    text_str = "\n".join(lines)
    tb = draw.multiline_textbbox((0, 0), text_str, font=sub_font, align="center", spacing=6)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]

    pad_x, pad_y = 28, 13
    cy = height - 56 if not is_vertical else height - 96
    cx = width // 2

    pill_box = (
        cx - tw // 2 - pad_x,
        cy - th // 2 - pad_y,
        cx + tw // 2 + pad_x,
        cy + th // 2 + pad_y,
    )
    draw.rounded_rectangle(pill_box, radius=16, fill=(15, 23, 42, 218))
    draw.multiline_text(
        (cx - tw // 2, cy - th // 2 - 2),
        text_str,
        font=sub_font,
        fill=(255, 255, 255, 255),
        align="center",
        spacing=6,
    )

    merged = Image.alpha_composite(frame, sub_layer).convert("RGB")
    return np.array(merged)


def _set_clip_duration(clip: Any, duration: float) -> Any:
    return clip.with_duration(duration) if hasattr(clip, "with_duration") else clip.set_duration(duration)


def _set_clip_audio(clip: Any, audio: Any) -> Any:
    return clip.with_audio(audio) if hasattr(clip, "with_audio") else clip.set_audio(audio)


def _apply_fade_effects(clip: Any, fade_sec: float = 0.25) -> Any:
    """兼容 MoviePy 2.x 与 1.x 的淡入淡出转场效果"""
    try:
        from moviepy import vfx

        if hasattr(clip, "with_effects"):
            return clip.with_effects([vfx.FadeIn(fade_sec), vfx.FadeOut(fade_sec)])
    except Exception:
        pass
    try:
        from moviepy.video.fx.all import fadein, fadeout  # type: ignore

        return fadeout(fadein(clip, fade_sec), fade_sec)
    except Exception:
        return clip


def render_presentation_video(
    video_title: str,
    scenes: List[Dict[str, Any]],
    output_dir: Path,
    theme_key: str = "tech_blue",
    aspect_ratio: str = "16:9",
    voice: str = "zh-CN-XiaoxiaoNeural",
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, str]:
    """
    核心合成流水线：
    1. 逐幕调用 edge-tts 生成口播音频与逐句字幕时长
    2. Pillow 渲染主题演示卡片与逐句同步字幕画面
    3. MoviePy 添加转场并编码输出 H.264 MP4 与外挂 SRT 字幕文件
    """
    try:
        from moviepy import AudioFileClip, ImageClip, concatenate_videoclips
    except ImportError:
        from moviepy.editor import AudioFileClip, ImageClip, concatenate_videoclips  # type: ignore

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_audio_dir = output_dir / f"temp_audio_{stamp}"

    total_scenes = len(scenes)
    scene_video_clips = []
    audio_clips_to_close = []
    srt_timeline: List[Dict[str, Any]] = []
    global_cursor = 0.0

    for idx, scene in enumerate(scenes):
        if progress_callback:
            progress_callback(
                0.1 + 0.55 * (idx / max(1, total_scenes)),
                f"正在合成第 {idx + 1}/{total_scenes} 幕配音与动态字幕画面...",
            )

        narration = str(scene.get("narration", "")).strip() or str(scene.get("title", ""))
        audio_path, audio_dur, sub_segments = synthesize_scene_audio(
            narration=narration,
            voice=voice,
            out_dir=work_audio_dir,
            scene_index=idx,
        )

        base_slide = render_base_slide(
            video_title=video_title,
            scene=scene,
            scene_idx=idx,
            total_scenes=total_scenes,
            theme_key=theme_key,
            aspect_ratio=aspect_ratio,
        )

        # 为该分镜内的每一句口播生成同步切换字幕的子片段
        sub_clips = []
        for seg in sub_segments:
            frame_arr = add_subtitle_overlay(
                base_slide, seg["text"], aspect_ratio=aspect_ratio
            )
            ic = _set_clip_duration(ImageClip(frame_arr), seg["duration"])
            sub_clips.append(ic)
            srt_timeline.append(
                {
                    "start": global_cursor,
                    "end": global_cursor + seg["duration"],
                    "text": seg["text"],
                }
            )
            global_cursor += seg["duration"]

        scene_visual = (
            concatenate_videoclips(sub_clips, method="chain")
            if len(sub_clips) > 1
            else sub_clips[0]
        )

        audio_clip = AudioFileClip(str(audio_path))
        audio_clips_to_close.append(audio_clip)
        # 对齐音画精确时长并施加柔和淡入淡出转场
        safe_dur = min(float(scene_visual.duration), float(audio_clip.duration))
        if abs(float(scene_visual.duration) - float(audio_clip.duration)) > 0.05:
            scene_visual = _set_clip_duration(scene_visual, float(audio_clip.duration))

        scene_visual = _set_clip_audio(scene_visual, audio_clip)
        if safe_dur > 0.8:
            scene_visual = _apply_fade_effects(scene_visual, fade_sec=0.22)

        scene_video_clips.append(scene_visual)

    if progress_callback:
        progress_callback(0.75, "正在编码导出高清 MP4 短视频，请稍候...")

    final_video = concatenate_videoclips(scene_video_clips, method="compose")
    mp4_path = output_dir / f"video_{stamp}.mp4"
    srt_path = output_dir / f"video_{stamp}.srt"

    export_srt_file(srt_timeline, srt_path)

    final_video.write_videofile(
        str(mp4_path),
        fps=15,
        codec="libx264",
        audio_codec="aac",
        preset="ultrafast",
        threads=4,
        logger=None,
    )

    # 释放文件句柄
    try:
        final_video.close()
        for ac in audio_clips_to_close:
            ac.close()
    except Exception:
        pass

    if progress_callback:
        progress_callback(1.0, "演示短视频合成完毕！")

    return {
        "video_path": str(mp4_path),
        "srt_path": str(srt_path),
        "duration": f"{global_cursor:.1f}",
    }
