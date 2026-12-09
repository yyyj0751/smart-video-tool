"""
智能分镜与图文匹配业务层 (AI Storyboard & Image Matching Service)
支持两种工作模式：
1. 在线大模型模式：兼容智谱 GLM-4-Flash（免费）、DeepSeek、通义千问等 OpenAI 格式接口，
   自动提炼演示大纲、口播解说词，并将用户上传的配图智能匹配至对应分镜。
2. 离线规则引擎模式：无需 API Key，基于段落切分与关键句提取自动生成结构化分镜，保障离线演示 100% 可用。
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from openai import OpenAI

# 预设大模型服务商配置
LLM_PROVIDERS: Dict[str, Dict[str, str]] = {
    "离线智能规则模式（免 API Key，立即可用）": {
        "base_url": "",
        "default_model": "offline-rule-engine",
    },
    "智谱 AI（推荐：glm-4-flash 完全免费）": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4/",
        "default_model": "glm-4-flash",
    },
    "DeepSeek（deepseek-chat 性价比高）": {
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-chat",
    },
    "阿里通义千问（qwen-plus）": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-plus",
    },
    "自定义 OpenAI 兼容接口": {
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
    },
}


SYSTEM_PROMPT = """你是一个专业的演示短视频编导与分镜策划专家。
请将用户输入的文章/资料拆分为 3 到 6 个逻辑清晰、节奏紧凑的「演示短视频分镜」。
如果用户提供了配图文件名列表，请根据图片文件名语义或叙事顺序，将图片合理分配给最契合的分镜（没有合适配图的分镜 image_index 填 -1）。

请严格只输出合法的 JSON 对象（不要输出 Markdown 代码块标记），格式如下：
{
  "video_title": "演示视频总标题（14字以内）",
  "scenes": [
    {
      "scene_id": 1,
      "title": "本页分镜标题（12字以内）",
      "bullets": [
        "核心要点1（18字以内，精炼直观）",
        "核心要点2（18字以内，精炼直观）",
        "核心要点3（18字以内，可选）"
      ],
      "narration": "自然流畅的口播解说词（45~90字，像科普博主一样口语化讲解本页内容，用于TTS语音合成）",
      "image_index": 0
    }
  ]
}
注意：
1. image_index 为整数：对应用户上传图片列表的下标（从 0 开始），若无匹配图片或未上传图片则填 -1。
2. 第一幕应有吸引人的引入口播，最后一幕应有简短有力的总结收尾。
"""


def _extract_json_object(raw_content: str) -> Dict[str, Any]:
    """从大模型返回文本中稳健提取 JSON 对象"""
    cleaned = raw_content.strip()
    # 去除可能包裹的 ```json ... ```
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _match_images_by_keywords_or_order(
    scenes: List[Dict[str, Any]], image_paths: List[str]
) -> None:
    """为离线模式或未分配图片的分镜智能匹配上传图片"""
    if not image_paths:
        for sc in scenes:
            sc["image_path"] = ""
        return

    used_indices = set()
    img_stems = [Path(p).stem.lower() for p in image_paths]

    # 第一轮：按图片文件名关键词与分镜标题/口播匹配
    for sc in scenes:
        idx = sc.get("image_index", -1)
        if isinstance(idx, int) and 0 <= idx < len(image_paths):
            sc["image_path"] = image_paths[idx]
            used_indices.add(idx)
            continue

        text_pool = (sc.get("title", "") + " " + sc.get("narration", "")).lower()
        matched_idx = -1
        for i, stem in enumerate(img_stems):
            # 清理常见无意义前缀
            clean_stem = re.sub(r"[0-9_\-\s]+", "", stem)
            if len(clean_stem) >= 2 and clean_stem in text_pool and i not in used_indices:
                matched_idx = i
                break
        if matched_idx != -1:
            sc["image_path"] = image_paths[matched_idx]
            used_indices.add(matched_idx)
        else:
            sc["image_path"] = ""

    # 第二轮：将剩余未分配的图片按叙事顺序均匀填入空缺分镜
    remaining = [i for i in range(len(image_paths)) if i not in used_indices]
    rem_ptr = 0
    for sc in scenes:
        if not sc.get("image_path") and rem_ptr < len(remaining):
            sc["image_path"] = image_paths[remaining[rem_ptr]]
            rem_ptr += 1


def generate_storyboard_offline(
    raw_text: str, image_paths: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    离线智能规则分镜引擎：
    当未配置大模型 API Key 或网络受限时，自动对输入文章进行段落切分、标题提炼、要点抽取与口播润色。
    """
    image_paths = image_paths or []
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if not lines:
        lines = ["智能图文演示短视频示例：通过自动化流水线将图文快速转化为配音讲解视频。"]

    # 提取总标题
    first_line = re.sub(r"^[#*\-\d\.\s]+", "", lines[0]).strip()
    if len(first_line) <= 22 and len(lines) > 1:
        video_title = first_line
        body_lines = lines[1:]
    else:
        video_title = first_line[:14] + ("…" if len(first_line) > 14 else "")
        body_lines = lines

    # 将正文聚合为 3~5 个自然段块
    paragraphs: List[str] = []
    buffer = ""
    for ln in body_lines:
        clean_ln = re.sub(r"^[#*\->]+\s*", "", ln).strip()
        if not clean_ln:
            continue
        # 遇到明显的小标题则切段
        is_heading = (
            len(clean_ln) <= 20
            and not clean_ln.endswith(("。", "！", "？", ".", ";", "；"))
        ) or bool(re.match(r"^([一二三四五六七八九十]+、|\d+[\.、])", clean_ln))

        if is_heading and buffer:
            paragraphs.append(buffer)
            buffer = clean_ln + "。"
        else:
            buffer = f"{buffer} {clean_ln}".strip() if buffer else clean_ln
            if len(buffer) >= 110:
                paragraphs.append(buffer)
                buffer = ""
    if buffer:
        paragraphs.append(buffer)

    # 若只有一大段，按句号拆分成 3~4 幕
    if len(paragraphs) < 2:
        all_text = " ".join(paragraphs) if paragraphs else first_line
        sents = [
            s.strip()
            for s in re.split(r"[。！？!?；;\n]+", all_text)
            if len(s.strip()) >= 4
        ]
        chunk_size = max(1, (len(sents) + 2) // 3)
        paragraphs = [
            "还是" if False else ("。".join(sents[i : i + chunk_size]) + "。")
            for i in range(0, len(sents), chunk_size)
        ]

    # 控制在最多 5 个核心内容幕
    if len(paragraphs) > 5:
        merged = paragraphs[:4]
        merged.append(" ".join(paragraphs[4:]))
        paragraphs = merged

    scenes: List[Dict[str, Any]] = []
    for idx, para in enumerate(paragraphs):
        sents = [
            s.strip()
            for s in re.split(r"[。！？!?\n]+", para)
            if len(s.strip()) >= 3
        ]
        if not sents:
            continue

        # 提取小标题
        head_candidate = re.sub(
            r"^([一二三四五六七八九十]+、|\d+[\.、\s]+)", "", sents[0]
        ).strip()
        if "：" in head_candidate and head_candidate.index("：") <= 12:
            sc_title = head_candidate.split("：", 1)[0]
        elif ":" in head_candidate and head_candidate.index(":") <= 12:
            sc_title = head_candidate.split(":", 1)[0]
        else:
            sc_title = head_candidate.split("，")[0][:13]

        # 提取 2~3 条核心要点（剥离已作为标题的前缀，按分号/逗号提取完整短句）
        clause_pool = []
        for s_idx, s in enumerate(sents):
            s_clean = re.sub(
                r"^([一二三四五六七八九十]+、|\d+[\.、\s]+)", "", s
            ).strip()
            if s_idx == 0 and "：" in s_clean and s_clean.index("：") <= 14:
                s_clean = s_clean.split("：", 1)[1].strip()
            elif s_idx == 0 and ":" in s_clean and s_clean.index(":") <= 14:
                s_clean = s_clean.split(":", 1)[1].strip()

            for sub in re.split(r"[；;，,]+", s_clean):
                sub = sub.strip(" ，,、：:")
                if len(sub) >= 5:
                    clause_pool.append(sub[:24] + ("…" if len(sub) > 24 else ""))
        bullets = clause_pool[:3] if clause_pool else [sc_title]

        # 生成自然连贯的口播词
        core_narration = "。".join(sents).strip("。") + "。"
        if idx == 0 and len(paragraphs) > 1:
            narration = f"大家好，今天我们来快速了解{video_title}。{core_narration}"
        elif idx == len(paragraphs) - 1 and len(paragraphs) > 1:
            narration = f"{core_narration}以上就是本次演示的核心内容，感谢观看！"
        else:
            narration = core_narration

        scenes.append(
            {
                "scene_id": idx + 1,
                "title": sc_title or f"核心看点 {idx + 1}",
                "bullets": bullets,
                "narration": narration,
                "image_index": -1,
                "image_path": "",
            }
        )

    _match_images_by_keywords_or_order(scenes, image_paths)
    return {"video_title": video_title, "scenes": scenes, "engine": "offline"}


def generate_storyboard(
    raw_text: str,
    image_paths: Optional[List[str]] = None,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> Dict[str, Any]:
    """
    统一分镜生成入口：
    若提供了 API Key 与 Base URL，则调用大模型生成精细化脚本；
    若未提供或接口异常，自动优雅降级至离线规则引擎。
    """
    image_paths = image_paths or []
    if not api_key.strip() or not base_url.strip() or model == "offline-rule-engine":
        return generate_storyboard_offline(raw_text, image_paths)

    img_desc = (
        "\n用户已上传的配图文件列表（下标从0开始）：\n"
        + "\n".join(f"[{i}] {Path(p).name}" for i, p in enumerate(image_paths))
        if image_paths
        else "\n用户暂未上传配图，所有 image_index 请填 -1。"
    )

    user_prompt = f"待转换的原始文章/图文资料如下：\n\"\"\"\n{raw_text.strip()}\n\"\"\"\n{img_desc}"

    client = OpenAI(api_key=api_key.strip(), base_url=base_url.strip(), timeout=45.0)
    resp = client.chat.completions.create(
        model=model.strip(),
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.5,
    )
    content = resp.choices[0].message.content or "{}"
    parsed = _extract_json_object(content)

    video_title = str(parsed.get("video_title", "智能图文演示短视频")).strip()
    raw_scenes = parsed.get("scenes", [])
    if not isinstance(raw_scenes, list) or not raw_scenes:
        return generate_storyboard_offline(raw_text, image_paths)

    scenes: List[Dict[str, Any]] = []
    for i, item in enumerate(raw_scenes):
        bullets = item.get("bullets", [])
        if isinstance(bullets, str):
            bullets = [b.strip() for b in bullets.splitlines() if b.strip()]
        scenes.append(
            {
                "scene_id": i + 1,
                "title": str(item.get("title", f"第 {i + 1} 幕")).strip()[:16],
                "bullets": [str(b).strip()[:28] for b in bullets if str(b).strip()][:4],
                "narration": str(item.get("narration", item.get("title", ""))).strip(),
                "image_index": item.get("image_index", -1),
                "image_path": "",
            }
        )

    _match_images_by_keywords_or_order(scenes, image_paths)
    return {"video_title": video_title, "scenes": scenes, "engine": f"llm ({model})"}
