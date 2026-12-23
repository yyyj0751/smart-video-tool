"""
多主题动态幻灯片绘制与短视频合成引擎 (Dynamic Slide & Video Rendering Engine - v2.0)
升级特性：
1. 四套高颜值视觉主题（科技深蓝 / 极光暗夜绿 / 简约学术白 / 活力暖橙）及横竖屏自适应；
2. 动态渐进式要点弹出与当前讲解项发光高亮（随语音进度逐条点亮，告别死板静态画面）；
3. 配图递进推近镜头感（Step-Zoom 聚焦）与毛玻璃无黑边自适应衬底；
4. 支持人声解说与环境轻音乐 (Ambient BGM) 双轨混音合成 H.264 MP4。
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from tts_service import (
    export_srt_file,
    generate_ambient_bgm_wav,
    synthesize_scene_audio,
)

# 视觉主题策略配置表
THEMES: Dict[str, Dict[str, Any]] = {
    "tech_blue": {
        "label": "科技深蓝（发布会 / 理工汇报）",
        "bg_top": (11, 20, 44),
        "bg_bottom": (24, 46, 92),
        "card_bg": (22, 36, 70, 238),
        "card_border": (64, 110, 190),
        "accent": (56, 189, 248),
        "accent_soft": (30, 66, 122),
        "highlight_bg": (32, 72, 132, 220),
        "title_color": (248, 250, 252),
        "text_color": (222, 232, 245),
        "muted_color": (148, 163, 184),
        "badge_text": (10, 20, 38),
    },
    "cyber_emerald": {
        "label": "极光暗夜绿（AI 前沿 / 极客风）",
        "bg_top": (9, 24, 29),
        "bg_bottom": (16, 48, 54),
        "card_bg": (17, 38, 44, 238),
        "card_border": (45, 135, 125),
        "accent": (52, 211, 153),
        "accent_soft": (22, 78, 72),
        "highlight_bg": (24, 88, 80, 220),
        "title_color": (240, 253, 244),
        "text_color": (209, 250, 229),
        "muted_color": (134, 179, 168),
        "badge_text": (6, 28, 24),
    },
    "clean_light": {
        "label": "简约学术白（课程答辩 / 通用科普）",
        "bg_top": (241, 245, 249),
        "bg_bottom": (221, 231, 245),
        "card_bg": (255, 255, 255, 248),
        "card_border": (198, 210, 226),
        "accent": (79, 70, 229),
        "accent_soft": (224, 231, 255),
        "highlight_bg": (232, 237, 255, 245),
        "title_color": (15, 23, 42),
        "text_color": (51, 65, 85),
        "muted_color": (100, 116, 139),
        "badge_text": (255, 255, 255),
    },
    "warm_coral": {
        "label": "活力暖橙（新媒体 / 种草短视频）",
        "bg_top": (255, 247, 237),
        "bg_bottom": (254, 226, 210),
        "card_bg": (255, 255, 255, 246),
        "card_border": (251, 182, 134),
        "accent": (234, 88, 12),
        "accent_soft": (255, 237, 213),
        "highlight_bg": (255, 239, 220, 245),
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
    all_fonts = (
        list(font_root.rglob("*.ttc"))
        + list(font_root.rglob("*.ttf"))
        + list(font_root.rglob("*.otf"))
    )
    for f in all_fonts:
        if ("CJK" in f.name or "NotoSansSC" in f.name) and kw.lower() in f.name.lower():
            _LINUX_FONT_CACHE[bold] = str(f)
            return str(f)
    for f in all_fonts:
        if any(
            tag in f.name.lower()
            for tag in ("cjk", "noto", "wqy", "droid", "zenhei", "microhei")
        ):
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
    """按像素宽度精准自动折行"""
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
    width: int,
    height: int,
    top_rgb: Tuple[int, int, int],
    bot_rgb: Tuple[int, int, int],
    accent_rgb: Optional[Tuple[int, int, int]] = None,
) -> Image.Image:
    """使用 NumPy 向量化生成带柔和环境光晕的渐变背景"""
    ratios = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    top_arr = np.array(top_rgb, dtype=np.float32)[None, None, :]
    bot_arr = np.array(bot_rgb, dtype=np.float32)[None, None, :]
    grad = np.clip(top_arr * (1.0 - ratios) + bot_arr * ratios, 0, 255).astype(np.uint8)
    full = np.broadcast_to(grad, (height, width, 3)).copy()
    bg_img = Image.fromarray(full, mode="RGB").convert("RGBA")

    if accent_rgb:
        glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        g_draw = ImageDraw.Draw(glow)
        g_draw.ellipse(
            (width - 360, -140, width + 140, 340),
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 24),
        )
        g_draw.ellipse(
            (-160, height - 300, 300, height + 140),
            fill=(accent_rgb[0], accent_rgb[1], accent_rgb[2], 18),
        )
        bg_img = Image.alpha_composite(bg_img, glow)
    return bg_img


def _render_fitted_image_card(
    image_path: str,
    box_w: int,
    box_h: int,
    border_color: Tuple[int, int, int],
    zoom: float = 1.0,
) -> Optional[Image.Image]:
    """
    将配图渲染为圆角卡片，支持镜头递进缩放聚焦 (zoom >= 1.0)
    """
    p = Path(image_path)
    if not image_path or not p.exists():
        return None
    try:
        src = Image.open(p).convert("RGB")
    except Exception:
        return None

    # 1. 底层毛玻璃背景铺满
    bg_scale = max(box_w / src.width, box_h / src.height) * max(1.0, zoom)
    bg_w = max(1, int(src.width * bg_scale))
    bg_h = max(1, int(src.height * bg_scale))
    bg = src.resize((bg_w, bg_h), Image.Resampling.BILINEAR)
    left = (bg_w - box_w) // 2
    top = (bg_h - box_h) // 2
    bg = bg.crop((left, top, left + box_w, top + box_h)).filter(
        ImageFilter.GaussianBlur(radius=18)
    )
    dark_overlay = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 70))
    canvas = Image.alpha_composite(bg.convert("RGBA"), dark_overlay)

    # 2. 上层主体图像（带轻微镜头推进动效）
    pad = 12
    fg_scale = (
        min((box_w - pad * 2) / src.width, (box_h - pad * 2) / src.height)
        * max(1.0, min(1.12, zoom))
    )
    fg_w = max(1, int(src.width * fg_scale))
    fg_h = max(1, int(src.height * fg_scale))
    fg = src.resize((fg_w, fg_h), Image.Resampling.LANCZOS)

    # 若放大后超出内框则居中裁剪
    if fg_w > box_w - pad * 2 or fg_h > box_h - pad * 2:
         target_w = min(fg_w, box_w - pad * 2)
         target_h = min(fg_h, box_h - pad * 2)
         c_left = (fg_w - target_w) // 2
         c_top = (fg_h - target_h) // 2
         fg = fg.crop((c_left, c_top, c_left + target_w, c_top + target_h))
         fg_w, fg_h = fg.size

    fg_rgba = fg.convert("RGBA")
    canvas.paste(fg_rgba, ((box_w - fg_w) // 2, (box_h - fg_h) // 2), fg_rgba)

    # 3. 圆角遮罩与边框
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
    bullets: List[str],
    theme: Dict[str, Any],
    active_step: int = 0,
) -> None:
    """当未提供外部配图时，绘制富有层次感的动态几何信息可视化卡"""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    cx, cy = x1 + w // 2, y1 + h // 2 - 14

    draw.rounded_rectangle(
        box,
        radius=20,
        fill=theme["accent_soft"],
        outline=theme["card_border"],
        width=2,
    )

    # 随步骤微微变化的动态装饰波纹环
    pulse_offset = (active_step % 4) * 6
    for idx_r, r in enumerate((min(w, h) // 2 - 22 + pulse_offset, min(w, h) // 3 + pulse_offset // 2, min(w, h) // 5)):
        if r > 15:
            draw.ellipse(
                (cx - r, cy - r, cx + r, cy + r),
                outline=theme["accent"],
                width=3 if idx_r == 1 else 2,
            )

    # 角落装饰十字准星点
    for px, py in ((x1 + 24, y1 + 24), (x2 - 24, y1 + 24), (x1 + 24, y2 - 24), (x2 - 24, y2 - 24)):
        draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=theme["accent"])

    big_font = _load_chinese_font(52, bold=True)
    tag_text = f"0{scene_idx + 1}"
    tb = draw.textbbox((0, 0), tag_text, font=big_font)
    tw, th = tb[2] - tb[0], tb[3] - tb[1]
    draw.text(
        (cx - tw // 2, cy - th // 2 - 16),
        tag_text,
        font=big_font,
        fill=theme["accent"],
    )

    sub_font = _load_chinese_font(21, bold=True)
    short_label = title[:11]
    sb = draw.textbbox((0, 0), short_label, font=sub_font)
    sw = sb[2] - sb[0]
    draw.text(
        (cx - sw // 2, cy + 32),
        short_label,
        font=sub_font,
        fill=theme["title_color"],
    )

    # 底部聚焦关键词胶囊
    if bullets:
        focus_b = str(bullets[min(active_step, len(bullets) - 1)])[:14]
        tag_font = _load_chinese_font(15, bold=True)
        fb = draw.textbbox((0, 0), focus_b, font=tag_font)
        fw = (fb[2] - fb[0]) + 28
        pill_y = y2 - 54
        draw.rounded_rectangle(
            (cx - fw // 2, pill_y, cx + fw // 2, pill_y + 32),
            radius=16,
            fill=theme["accent"],
        )
        draw.text(
            (cx - (fb[2] - fb[0]) // 2, pill_y + 6),
            focus_b,
            font=tag_font,
            fill=theme["badge_text"],
        )


def _draw_bullet_items(
    draw: ImageDraw.ImageDraw,
    bullets: List[str],
    start_x: int,
    start_y: int,
    max_w: int,
    max_bottom_y: int,
    theme: Dict[str, Any],
    visible_count: Optional[int] = None,
    active_idx: Optional[int] = None,
) -> None:
    """绘制支持渐进式弹出与当前讲解项发光高亮的要点列表"""
    bullet_font = _load_chinese_font(22, bold=False)
    bullet_bold = _load_chinese_font(22, bold=True)
    num_font = _load_chinese_font(16, bold=True)

    shown_bullets = bullets[:4]
    if visible_count is not None:
        shown_bullets = shown_bullets[: max(1, visible_count)]

    cur_y = start_y
    for b_idx, b_text in enumerate(shown_bullets):
        is_active = active_idx is not None and b_idx == active_idx
        use_font = bullet_bold if is_active else bullet_font
        b_lines = _wrap_text_by_pixel(
            draw, str(b_text), use_font, max_w - 64, max_lines=2
        )
        block_h = len(b_lines) * 33 + 16
        if cur_y + block_h > max_bottom_y:
            break

        if is_active:
            # 当前讲解项高亮发光底卡与左侧强调竖条
            draw.rounded_rectangle(
                (start_x - 10, cur_y - 6, start_x + max_w - 4, cur_y + block_h - 6),
                radius=12,
                fill=theme["highlight_bg"],
                outline=theme["accent"],
                width=2,
            )
        # 序号徽章
        badge_fill = theme["accent"] if (active_idx is None or b_idx <= active_idx) else theme["accent_soft"]
        draw.rounded_rectangle(
            (start_x + 2, cur_y + 3, start_x + 32, cur_y + 33),
            radius=8,
            fill=badge_fill,
        )
        num_str = str(b_idx + 1)
        nb = draw.textbbox((0, 0), num_str, font=num_font)
        draw.text(
            (start_x + 17 - (nb[2] - nb[0]) // 2, cur_y + 6),
            num_str,
            font=num_font,
            fill=theme["badge_text"],
        )

        line_y = cur_y + 2
        txt_fill = theme["title_color"] if is_active else theme["text_color"]
        for bl in b_lines:
            draw.text((start_x + 46, line_y), bl, font=use_font, fill=txt_fill)
            line_y += 33

        cur_y += block_h + 10


def render_base_slide(
    video_title: str,
    scene: Dict[str, Any],
    scene_idx: int,
    total_scenes: int,
    theme_key: str = "tech_blue",
    aspect_ratio: str = "16:9",
    visible_bullet_count: Optional[int] = None,
    active_bullet_idx: Optional[int] = None,
    image_zoom: float = 1.0,
) -> Image.Image:
    """渲染单页分镜画面（支持静态全览与动态逐条递进高亮模式）"""
    theme = THEMES.get(theme_key, THEMES["tech_blue"])
    is_vertical = aspect_ratio == "9:16"
    width, height = (720, 1280) if is_vertical else (1280, 720)

    base = _create_gradient_background(
        width, height, theme["bg_top"], theme["bg_bottom"], theme["accent"]
    )
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 顶部全局播放进度条
    prog_w = int(width * ((scene_idx + 1) / max(1, total_scenes)))
    draw.rectangle((0, 0, width, 6), fill=theme["accent_soft"])
    draw.rectangle((0, 0, prog_w, 6), fill=theme["accent"])

    title_text = str(scene.get("title", f"核心要点 {scene_idx + 1}"))
    bullets = list(scene.get("bullets", []))
    img_path = str(scene.get("image_path", ""))
    step_num = active_bullet_idx if active_bullet_idx is not None else 0

    if not is_vertical:
        # ================= 16:9 横屏演示卡片布局 =================
        card_box = (46, 36, width - 46, height - 110)
        draw.rounded_rectangle(
            card_box,
            radius=24,
            fill=theme["card_bg"],
            outline=theme["card_border"],
            width=2,
        )

        pill_font = _load_chinese_font(16, bold=True)
        pill_txt = f"SCENE {scene_idx + 1:02d} / {total_scenes:02d}"
        draw.rounded_rectangle((86, 66, 232, 100), radius=17, fill=theme["accent"])
        pb = draw.textbbox((0, 0), pill_txt, font=pill_font)
        draw.text(
            (159 - (pb[2] - pb[0]) // 2, 72),
            pill_txt,
            font=pill_font,
            fill=theme["badge_text"],
        )

        wm_font = _load_chinese_font(16, bold=False)
        wm_txt = f"《{video_title[:20]}》"
        wb = draw.textbbox((0, 0), wm_txt, font=wm_font)
        draw.text(
            (width - 86 - (wb[2] - wb[0]), 72),
            wm_txt,
            font=wm_font,
            fill=theme["muted_color"],
        )

        left_x = 86
        left_max_w = 578
        title_font = _load_chinese_font(35, bold=True)
        t_lines = _wrap_text_by_pixel(
            draw, title_text, title_font, left_max_w, max_lines=2
        )
        cur_y = 122
        for ln in t_lines:
            draw.text((left_x, cur_y), ln, font=title_font, fill=theme["title_color"])
            cur_y += 46

        cur_y += 8
        draw.rounded_rectangle(
            (left_x, cur_y, left_x + 84, cur_y + 5), radius=3, fill=theme["accent"]
        )
        cur_y += 26

        _draw_bullet_items(
            draw=draw,
            bullets=bullets,
            start_x=left_x,
            start_y=cur_y,
            max_w=left_max_w,
            max_bottom_y=height - 132,
            theme=theme,
            visible_count=visible_bullet_count,
            active_idx=active_bullet_idx,
        )

        img_box = (706, 116, 1194, 570)
        fitted = _render_fitted_image_card(
            img_path,
            img_box[2] - img_box[0],
            img_box[3] - img_box[1],
            theme["card_border"],
            zoom=image_zoom,
        )
        if fitted is None:
            _draw_placeholder_concept_card(
                draw,
                img_box,
                scene_idx,
                total_scenes,
                title_text,
                bullets,
                theme,
                active_step=step_num,
            )
        base = Image.alpha_composite(base, overlay)
        if fitted is not None:
            base.paste(fitted, (img_box[0], img_box[1]), fitted)

    else:
        # ================= 9:16 竖屏短视频卡片布局 =================
        card_box = (36, 42, width - 36, height - 166)
        draw.rounded_rectangle(
            card_box,
            radius=26,
            fill=theme["card_bg"],
            outline=theme["card_border"],
            width=2,
        )

        pill_font = _load_chinese_font(17, bold=True)
        pill_txt = f"SCENE {scene_idx + 1:02d}/{total_scenes:02d} · {video_title[:11]}"
        pb = draw.textbbox((0, 0), pill_txt, font=pill_font)
        pw = (pb[2] - pb[0]) + 36
        draw.rounded_rectangle((68, 74, 68 + pw, 110), radius=18, fill=theme["accent"])
        draw.text((86, 80), pill_txt, font=pill_font, fill=theme["badge_text"])

        title_font = _load_chinese_font(35, bold=True)
        t_lines = _wrap_text_by_pixel(
            draw, title_text, title_font, width - 136, max_lines=2
        )
        cur_y = 128
        for ln in t_lines:
            draw.text((68, cur_y), ln, font=title_font, fill=theme["title_color"])
            cur_y += 46

        img_top = max(236, cur_y + 12)
        img_box = (68, img_top, width - 68, img_top + 368)
        fitted = _render_fitted_image_card(
            img_path,
            img_box[2] - img_box[0],
            img_box[3] - img_box[1],
            theme["card_border"],
            zoom=image_zoom,
        )
        if fitted is None:
            _draw_placeholder_concept_card(
                draw,
                img_box,
                scene_idx,
                total_scenes,
                title_text,
                bullets,
                theme,
                active_step=step_num,
            )

        cur_y = img_box[3] + 28
        _draw_bullet_items(
            draw=draw,
            bullets=bullets,
            start_x=68,
            start_y=cur_y,
            max_w=width - 136,
            max_bottom_y=height - 190,
            theme=theme,
            visible_count=visible_bullet_count,
            active_idx=active_bullet_idx,
        )

        base = Image.alpha_composite(base, overlay)
        if fitted is not None:
            base.paste(fitted, (img_box[0], img_box[1]), fitted)

    return base


def add_subtitle_overlay(
    base_slide: Image.Image, subtitle_text: str, aspect_ratio: str = "16:9"
) -> np.ndarray:
    """在底图底部叠加精致磨砂感字幕胶囊，返回 RGB NumPy 数组"""
    frame = base_slide.copy()
    width, height = frame.size
    sub_layer = _build_subtitle_rgba_layer(width, height, subtitle_text, aspect_ratio)
    merged = Image.alpha_composite(frame, sub_layer).convert("RGB")
    return np.array(merged)


def _build_subtitle_rgba_layer(
    width: int, height: int, subtitle_text: str, aspect_ratio: str = "16:9"
) -> Image.Image:
    """构建独立透明底的底部磨砂字幕层"""
    is_vertical = aspect_ratio == "9:16"
    sub_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sub_layer)

    sub_font = _load_chinese_font(25 if not is_vertical else 26, bold=True)
    lines = _wrap_text_by_pixel(
        draw, subtitle_text, sub_font, int(width * 0.84), max_lines=2
    )
    text_str = "\n".join(lines)
    tb = draw.multiline_textbbox(
        (0, 0), text_str, font=sub_font, align="center", spacing=6
    )
    tw, th = tb[2] - tb[0], tb[3] - tb[1]

    pad_x, pad_y = 30, 13
    cy = height - 55 if not is_vertical else height - 94
    cx = width // 2

    pill_box = (
        cx - tw // 2 - pad_x,
        cy - th // 2 - pad_y,
        cx + tw // 2 + pad_x,
        cy + th // 2 + pad_y,
    )
    draw.rounded_rectangle(
        pill_box,
        radius=18,
        fill=(15, 23, 42, 224),
        outline=(148, 163, 184, 95),
        width=1,
    )
    draw.multiline_text(
        (cx - tw // 2, cy - th // 2 - 2),
        text_str,
        font=sub_font,
        fill=(255, 255, 255, 255),
        align="center",
        spacing=6,
    )
    return sub_layer


def build_fullscreen_broll_hud(
    video_title: str,
    scene: Dict[str, Any],
    scene_idx: int,
    total_scenes: int,
    subtitle_text: str,
    theme_key: str = "tech_blue",
    aspect_ratio: str = "16:9",
    active_bullet_idx: int = 0,
) -> Image.Image:
    """
    为 Seedance 全屏影视混剪模式构建透明 HUD 叠加图层：
    包含上下电影感暗角渐变、顶部进度条、左上角毛玻璃章节角标、左下角当前高亮看点浮窗及底部同步字幕。
    """
    theme = THEMES.get(theme_key, THEMES["tech_blue"])
    is_vertical = aspect_ratio == "9:16"
    width, height = (720, 1280) if is_vertical else (1280, 720)

    # 1. 上下柔和暗角遮罩提升动态视频上的文字可读性
    vignette = np.zeros((height, width, 4), dtype=np.uint8)
    top_h = 135
    bot_h = 220 if not is_vertical else 280
    vignette[:top_h, :, 3] = np.linspace(155, 0, top_h, dtype=np.uint8)[:, None]
    vignette[height - bot_h :, :, 3] = np.linspace(0, 185, bot_h, dtype=np.uint8)[:, None]
    hud = Image.fromarray(vignette, mode="RGBA")

    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # 顶部进度条
    prog_w = int(width * ((scene_idx + 1) / max(1, total_scenes)))
    draw.rectangle((0, 0, width, 6), fill=(255, 255, 255, 55))
    draw.rectangle((0, 0, prog_w, 6), fill=theme["accent"])

    # 左上角毛玻璃章节与分镜标题胶囊
    title_text = str(scene.get("title", f"第 {scene_idx + 1} 幕"))
    pill_font = _load_chinese_font(16, bold=True)
    head_font = _load_chinese_font(26 if not is_vertical else 28, bold=True)

    tag_str = f"0{scene_idx + 1}/{total_scenes:02d}"
    tb_tag = draw.textbbox((0, 0), tag_str, font=pill_font)
    tb_head = draw.textbbox((0, 0), title_text[:15], font=head_font)
    tag_w = (tb_tag[2] - tb_tag[0]) + 24
    box_w = tag_w + (tb_head[2] - tb_head[0]) + 42

    draw.rounded_rectangle(
        (36, 26, 36 + box_w, 78),
        radius=16,
        fill=(15, 23, 42, 196),
        outline=(255, 255, 255, 70),
        width=1,
    )
    draw.rounded_rectangle(
        (46, 36, 46 + tag_w, 68),
        radius=10,
        fill=theme["accent"],
    )
    draw.text((58, 41), tag_str, font=pill_font, fill=theme["badge_text"])
    draw.text(
        (58 + tag_w, 34),
        title_text[:15],
        font=head_font,
        fill=(255, 255, 255, 255),
    )

    # 右上角项目水印（横屏展示）
    if not is_vertical:
        wm_font = _load_chinese_font(15, bold=True)
        wm_txt = f"《{video_title[:16]}》"
        wb = draw.textbbox((0, 0), wm_txt, font=wm_font)
        ww = wb[2] - wb[0]
        draw.rounded_rectangle(
            (width - 56 - ww, 32, width - 32, 68),
            radius=12,
            fill=(15, 23, 42, 155),
        )
        draw.text((width - 44 - ww, 39), wm_txt, font=wm_font, fill=(226, 232, 240, 235))

    # 左下角当前看点悬浮条（位于底部字幕上方）
    bullets = list(scene.get("bullets", []))
    if bullets:
        cur_b_txt = str(bullets[min(max(0, active_bullet_idx), len(bullets) - 1)])
        b_font = _load_chinese_font(20, bold=True)
        b_lines = _wrap_text_by_pixel(
            draw, cur_b_txt, b_font, int(width * 0.72), max_lines=1
        )
        disp_b = f"核心看点 {min(active_bullet_idx + 1, len(bullets))}  |  {b_lines[0]}"
        bb = draw.textbbox((0, 0), disp_b, font=b_font)
        bw = (bb[2] - bb[0]) + 40
        by = (height - 142) if not is_vertical else (height - 196)
        bx = 36
        draw.rounded_rectangle(
            (bx, by, bx + bw, by + 44),
            radius=12,
            fill=(15, 23, 42, 200),
            outline=theme["accent"],
            width=2,
        )
        draw.rounded_rectangle((bx, by, bx + 8, by + 44), radius=4, fill=theme["accent"])
        draw.text((bx + 22, by + 9), disp_b, font=b_font, fill=(248, 250, 252, 255))

    hud = Image.alpha_composite(hud, layer)
    sub_rgba = _build_subtitle_rgba_layer(width, height, subtitle_text, aspect_ratio)
    return Image.alpha_composite(hud, sub_rgba)


def _fit_rgb_frame_to_box(
    frame_rgb: np.ndarray, target_w: int, target_h: int
) -> np.ndarray:
    """将任意尺寸的视频帧无变形居中裁剪铺满至目标宽高"""
    fh, fw = frame_rgb.shape[:2]
    if fw == target_w and fh == target_h:
        return frame_rgb
    src_img = Image.fromarray(frame_rgb)
    scale = max(target_w / max(1, fw), target_h / max(1, fh))
    nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))
    resized = src_img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = (nw - target_w) // 2
    top = (nh - target_h) // 2
    cropped = resized.crop((left, top, left + target_w, top + target_h))
    return np.array(cropped)


def _get_pip_box_coords(
    scene: Dict[str, Any], aspect_ratio: str = "16:9"
) -> Tuple[int, int, int, int]:
    """获取卡片画中画模式下配图/视频窗口的精确像素坐标 (x1, y1, x2, y2)"""
    if aspect_ratio != "9:16":
        return (706, 116, 1194, 570)
    width = 720
    dummy = Image.new("RGBA", (32, 32))
    d_draw = ImageDraw.Draw(dummy)
    t_font = _load_chinese_font(35, bold=True)
    t_lines = _wrap_text_by_pixel(
        d_draw, str(scene.get("title", "")), t_font, width - 136, max_lines=2
    )
    cur_y = 128 + len(t_lines) * 46
    img_top = max(236, cur_y + 12)
    return (68, img_top, width - 68, img_top + 368)


def render_scene_preview_frame(
    video_title: str,
    scene: Dict[str, Any],
    scene_idx: int,
    total_scenes: int,
    subtitle_text: str,
    theme_key: str = "tech_blue",
    aspect_ratio: str = "16:9",
    visible_bullet_count: Optional[int] = None,
    active_bullet_idx: Optional[int] = None,
    video_display_mode: str = "fullscreen_broll",
) -> np.ndarray:
    """
    网页端统一实时预览帧生成器：
    若该分镜已绑定 Seedance 动态视频片段，自动抽帧合成全屏影视混剪 HUD 或画中画预览图！
    """
    v_clip_str = str(scene.get("video_clip_path", ""))
    v_path = Path(v_clip_str) if v_clip_str else None
    is_vertical = aspect_ratio == "9:16"
    width, height = (720, 1280) if is_vertical else (1280, 720)

    sample_frame: Optional[np.ndarray] = None
    if v_path and v_path.exists():
        try:
            try:
                from moviepy import VideoFileClip
            except ImportError:
                from moviepy.editor import VideoFileClip  # type: ignore
            vc = VideoFileClip(str(v_path))
            sample_t = min(0.5, max(0.0, float(vc.duration or 1.0) * 0.25))
            sample_frame = vc.get_frame(sample_t)
            vc.close()
        except Exception:
            sample_frame = None

    if sample_frame is not None and video_display_mode == "fullscreen_broll":
        bg_rgb = _fit_rgb_frame_to_box(sample_frame, width, height)
        hud_rgba = build_fullscreen_broll_hud(
            video_title=video_title,
            scene=scene,
            scene_idx=scene_idx,
            total_scenes=total_scenes,
            subtitle_text=subtitle_text,
            theme_key=theme_key,
            aspect_ratio=aspect_ratio,
            active_bullet_idx=active_bullet_idx or 0,
        )
        comp = Image.alpha_composite(
            Image.fromarray(bg_rgb).convert("RGBA"), hud_rgba
        ).convert("RGB")
        return np.array(comp)

    p_slide = render_base_slide(
        video_title=video_title,
        scene=scene,
        scene_idx=scene_idx,
        total_scenes=total_scenes,
        theme_key=theme_key,
        aspect_ratio=aspect_ratio,
        visible_bullet_count=visible_bullet_count,
        active_bullet_idx=active_bullet_idx,
    )
    card_rgb = add_subtitle_overlay(p_slide, subtitle_text, aspect_ratio=aspect_ratio)

    if sample_frame is not None and video_display_mode == "card_pip":
        x1, y1, x2, y2 = _get_pip_box_coords(scene, aspect_ratio)
        bw, bh = x2 - x1, y2 - y1
        pip_rgb = _fit_rgb_frame_to_box(sample_frame, bw, bh)
        mask = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), radius=20, fill=255)
        mask_f = np.array(mask, dtype=np.float32)[:, :, None] / 255.0
        roi = card_rgb[y1:y2, x1:x2].astype(np.float32)
        card_rgb[y1:y2, x1:x2] = (pip_rgb * mask_f + roi * (1.0 - mask_f)).astype(np.uint8)

    return card_rgb


def _set_clip_duration(clip: Any, duration: float) -> Any:
    return (
        clip.with_duration(duration)
        if hasattr(clip, "with_duration")
        else clip.set_duration(duration)
    )


def _set_clip_audio(clip: Any, audio: Any) -> Any:
    return (
        clip.with_audio(audio)
        if hasattr(clip, "with_audio")
        else clip.set_audio(audio)
    )


def _apply_fade_effects(clip: Any, fade_sec: float = 0.25) -> Any:
    """兼容 MoviePy 2.x 与 1.x 的淡入淡出转场"""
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


def _pingpong_video_time(t: float, clip_dur: float) -> float:
    """将任意秒数平滑映射为正反乒乓循环时间点，彻底消除 5 秒短片段循环跳帧感"""
    cycle = max(0.25, clip_dur - 0.08)
    phase = (max(0.0, t) / cycle) % 2.0
    return (phase * cycle) if phase <= 1.0 else ((2.0 - phase) * cycle)


def render_presentation_video(
    video_title: str,
    scenes: List[Dict[str, Any]],
    output_dir: Path,
    theme_key: str = "tech_blue",
    aspect_ratio: str = "16:9",
    voice: str = "zh-CN-XiaoxiaoNeural",
    speech_rate: str = "+10%",
    bgm_style: str = "tech_pulse",
    dynamic_reveal: bool = True,
    enable_sfx: bool = True,
    fps: int = 18,
    video_display_mode: str = "fullscreen_broll",
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, str]:
    """
    2.0 核心合成流水线：
    1. 逐幕生成可调语速口播音频与逐句字幕时间轴；
    2. 按口播分句动态渲染「要点逐条弹出高亮 + 配图镜头推近」画面帧；
    3. 自动合成无版权环境背景音乐 (Ambient BGM) 并与人声双轨混音；
    4. 导出高清 H.264 MP4 与 SRT 外挂字幕。
    """
    try:
        from moviepy import (
            AudioFileClip,
            CompositeAudioClip,
            ImageClip,
            VideoClip,
            VideoFileClip,
            concatenate_videoclips,
        )
    except ImportError:
        from moviepy.editor import (  # type: ignore
            AudioFileClip,
            CompositeAudioClip,
            ImageClip,
            VideoClip,
            VideoFileClip,
            concatenate_videoclips,
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    work_audio_dir = output_dir / f"temp_audio_{stamp}"
    is_vertical = aspect_ratio == "9:16"
    canvas_w, canvas_h = (720, 1280) if is_vertical else (1280, 720)

    total_scenes = len(scenes)
    scene_video_clips = []
    audio_clips_to_close = []
    video_clips_to_close = []
    srt_timeline: List[Dict[str, Any]] = []
    transition_timestamps: List[float] = []
    pop_timestamps: List[float] = []
    global_cursor = 0.0

    for idx, scene in enumerate(scenes):
        transition_timestamps.append(global_cursor)
        if progress_callback:
            progress_callback(
                0.08 + 0.56 * (idx / max(1, total_scenes)),
                f"正在合成第 {idx + 1}/{total_scenes} 幕配音与动态递进画面...",
            )

        narration = str(scene.get("narration", "")).strip() or str(
            scene.get("title", "")
        )
        audio_path, audio_dur, sub_segments = synthesize_scene_audio(
            narration=narration,
            voice=voice,
            out_dir=work_audio_dir,
            scene_index=idx,
            speech_rate=speech_rate,
        )

        num_bullets = max(1, min(4, len(scene.get("bullets", []))))
        num_segs = max(1, len(sub_segments))
        prev_bullet = -1

        # 检测本幕是否绑定了有效的 Seedance 动态视频片段
        v_clip_str = str(scene.get("video_clip_path", "")).strip()
        raw_vclip = None
        raw_vdur = 5.0
        if v_clip_str and Path(v_clip_str).exists():
            try:
                raw_vclip = VideoFileClip(v_clip_str)
                raw_vdur = float(raw_vclip.duration or 5.0)
                video_clips_to_close.append(raw_vclip)
            except Exception:
                raw_vclip = None

        sub_clips = []
        scene_offset = 0.0
        for seg_idx, seg in enumerate(sub_segments):
            cur_b = (
                min(num_bullets - 1, int((seg_idx * num_bullets) / num_segs))
                if dynamic_reveal
                else 0
            )
            if dynamic_reveal and cur_b > prev_bullet and seg_idx > 0:
                pop_timestamps.append(global_cursor)
            prev_bullet = cur_b

            seg_dur = float(seg["duration"])

            if raw_vclip is not None and video_display_mode == "fullscreen_broll":
                # ======== 模式 A：Seedance 动态视频全屏混剪 + 毛玻璃 HUD 字幕 ========
                hud_rgba = build_fullscreen_broll_hud(
                    video_title=video_title,
                    scene=scene,
                    scene_idx=idx,
                    total_scenes=total_scenes,
                    subtitle_text=seg["text"],
                    theme_key=theme_key,
                    aspect_ratio=aspect_ratio,
                    active_bullet_idx=cur_b,
                )
                hud_np = np.array(hud_rgba)
                alpha_f = hud_np[:, :, 3:4].astype(np.float32) / 255.0
                inv_alpha = 1.0 - alpha_f
                fg_premult = hud_np[:, :, :3].astype(np.float32) * alpha_f
                start_off = scene_offset

                def _make_broll_frame(
                    local_t: float,
                    _vc: Any = raw_vclip,
                    _vd: float = raw_vdur,
                    _off: float = start_off,
                    _inv: np.ndarray = inv_alpha,
                    _fg: np.ndarray = fg_premult,
                ) -> np.ndarray:
                    st_t = _pingpong_video_time(_off + local_t, _vd)
                    v_rgb = _fit_rgb_frame_to_box(_vc.get_frame(st_t), canvas_w, canvas_h)
                    return (v_rgb * _inv + _fg).astype(np.uint8)

                vc_sub = VideoClip(_make_broll_frame, duration=seg_dur)
                sub_clips.append(vc_sub)

            elif raw_vclip is not None and video_display_mode == "card_pip":
                # ======== 模式 B：左侧动态卡片要点 + 右侧圆角框播放 Seedance 动态视频 ========
                step_slide = render_base_slide(
                    video_title=video_title,
                    scene=scene,
                    scene_idx=idx,
                    total_scenes=total_scenes,
                    theme_key=theme_key,
                    aspect_ratio=aspect_ratio,
                    visible_bullet_count=(cur_b + 1) if dynamic_reveal else None,
                    active_bullet_idx=cur_b if dynamic_reveal else None,
                )
                base_card_rgb = add_subtitle_overlay(
                    step_slide, seg["text"], aspect_ratio=aspect_ratio
                )
                px1, py1, px2, py2 = _get_pip_box_coords(scene, aspect_ratio)
                pbw, pbh = px2 - px1, py2 - py1
                pmask = Image.new("L", (pbw, pbh), 0)
                ImageDraw.Draw(pmask).rounded_rectangle(
                    (0, 0, pbw - 1, pbh - 1), radius=20, fill=255
                )
                pmask_f = np.array(pmask, dtype=np.float32)[:, :, None] / 255.0
                pinv_f = 1.0 - pmask_f
                roi_bg = base_card_rgb[py1:py2, px1:px2].astype(np.float32) * pinv_f
                start_off = scene_offset

                def _make_pip_frame(
                    local_t: float,
                    _vc: Any = raw_vclip,
                    _vd: float = raw_vdur,
                    _off: float = start_off,
                    _base: np.ndarray = base_card_rgb,
                    _m: np.ndarray = pmask_f,
                    _rbg: np.ndarray = roi_bg,
                    _box: Tuple[int, int, int, int] = (px1, py1, px2, py2),
                ) -> np.ndarray:
                    out = _base.copy()
                    bx1, by1, bx2, by2 = _box
                    st_t = _pingpong_video_time(_off + local_t, _vd)
                    pip_rgb = _fit_rgb_frame_to_box(
                        _vc.get_frame(st_t), bx2 - bx1, by2 - by1
                    )
                    out[by1:by2, bx1:bx2] = (pip_rgb * _m + _rbg).astype(np.uint8)
                    return out

                vc_sub = VideoClip(_make_pip_frame, duration=seg_dur)
                sub_clips.append(vc_sub)

            else:
                # ======== 模式 C：标准图文动态递进卡片 ========
                if dynamic_reveal:
                    zoom_factor = (
                        1.0 + 0.07 * (seg_idx / max(1, num_segs - 1))
                        if num_segs > 1
                        else 1.0
                    )
                    step_slide = render_base_slide(
                        video_title=video_title,
                        scene=scene,
                        scene_idx=idx,
                        total_scenes=total_scenes,
                        theme_key=theme_key,
                        aspect_ratio=aspect_ratio,
                        visible_bullet_count=cur_b + 1,
                        active_bullet_idx=cur_b,
                        image_zoom=zoom_factor,
                    )
                else:
                    step_slide = render_base_slide(
                        video_title=video_title,
                        scene=scene,
                        scene_idx=idx,
                        total_scenes=total_scenes,
                        theme_key=theme_key,
                        aspect_ratio=aspect_ratio,
                    )

                frame_arr = add_subtitle_overlay(
                    step_slide, seg["text"], aspect_ratio=aspect_ratio
                )
                ic = _set_clip_duration(ImageClip(frame_arr), seg_dur)
                sub_clips.append(ic)

            srt_timeline.append(
                {
                    "start": global_cursor,
                    "end": global_cursor + seg_dur,
                    "text": seg["text"],
                }
            )
            global_cursor += seg_dur
            scene_offset += seg_dur

        scene_visual = (
            concatenate_videoclips(sub_clips, method="chain")
            if len(sub_clips) > 1
            else sub_clips[0]
        )

        audio_clip = AudioFileClip(str(audio_path))
        audio_clips_to_close.append(audio_clip)

        safe_dur = min(float(scene_visual.duration), float(audio_clip.duration))
        if abs(float(scene_visual.duration) - float(audio_clip.duration)) > 0.05:
            scene_visual = _set_clip_duration(scene_visual, float(audio_clip.duration))

        scene_visual = _set_clip_audio(scene_visual, audio_clip)
        if safe_dur > 0.8:
            scene_visual = _apply_fade_effects(scene_visual, fade_sec=0.22)

        scene_video_clips.append(scene_visual)

    final_video = concatenate_videoclips(scene_video_clips, method="compose")

    # 合成并混入轻柔背景音乐 (Ambient BGM) 及翻页/弹出轻音效 (SFX)
    if (bgm_style != "none" or enable_sfx) and float(final_video.duration or 0) > 1.0:
        if progress_callback:
            progress_callback(0.70, "正在合成环境背景配乐与转场轻音效...")
        bgm_wav = generate_ambient_bgm_wav(
            work_audio_dir / "ambient_bgm.wav",
            duration_sec=float(final_video.duration),
            style_key=bgm_style,
            enable_sfx=enable_sfx,
            transition_times=transition_timestamps,
            pop_times=pop_timestamps,
        )
        if bgm_wav and bgm_wav.exists():
            bgm_clip = AudioFileClip(str(bgm_wav))
            audio_clips_to_close.append(bgm_clip)
            if final_video.audio is not None:
                mixed_audio = CompositeAudioClip([final_video.audio, bgm_clip])
                mixed_audio = _set_clip_duration(mixed_audio, float(final_video.duration))
                final_video = _set_clip_audio(final_video, mixed_audio)

    if progress_callback:
        progress_callback(0.78, "正在高速编码导出高清 MP4 短视频，请稍候...")

    mp4_path = output_dir / f"video_{stamp}.mp4"
    srt_path = output_dir / f"video_{stamp}.srt"
    export_srt_file(srt_timeline, srt_path)

    final_video.write_videofile(
        str(mp4_path),
        fps=max(12, min(30, int(fps))),
        codec="libx264",
        audio_codec="aac",
        preset="ultrafast",
        threads=4,
        logger=None,
    )

    try:
        final_video.close()
        for ac in audio_clips_to_close:
            ac.close()
        for vc in video_clips_to_close:
            vc.close()
    except Exception:
        pass

    if progress_callback:
        progress_callback(1.0, "演示短视频合成完毕！")

    return {
        "video_path": str(mp4_path),
        "srt_path": str(srt_path),
        "duration": f"{global_cursor:.1f}",
        "subtitle_count": str(len(srt_timeline)),
    }
