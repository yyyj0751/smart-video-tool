"""
智能分镜与多模态配图业务层 (AI Storyboard & Multi-Tier API Gateway Service - v2.0)
支持三档位平滑切换与容错降级：
1. 【免费 API 通道】：智谱 AI 免费模型族 (GLM-4-Flash + CogView-3-Flash 免费生图)、
   硅基流动 SiliconFlow 免费开源模型池 (Qwen2.5-7B / GLM-4-9B + Kolors 免费生图)；
2. 【付费商业 API 通道】：DeepSeek 官方旗舰 (DeepSeek-V3 / R1)、阿里云百炼 (Qwen-Plus / Qwen-Max)、
   智谱旗舰 (GLM-4-Plus)、Moonshot Kimi、OpenAI 及任意第三方商业中转接口；
3. 【离线免 Key 兜底引擎】：无需 API Key，基于规则切分与口语化模板自动生成分镜。
"""

import json
import re
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
from openai import OpenAI

# ==================== 免费与付费双轨 API 服务商配置中心 ====================
LLM_PROVIDERS: Dict[str, Dict[str, Any]] = {
    "free_zhipu": {
        "label": "🟢 [免费 API] 智谱 AI 开放平台（GLM-4-Flash + 免费 AI 生图）",
        "tier": "free",
        "tier_badge": "免费推荐",
        "base_url": "https://open.bigmodel.cn/api/paas/v4/",
        "models": ["glm-4-flash", "glm-4-air", "glm-4-plus"],
        "default_model": "glm-4-flash",
        "image_model": "cogview-3-flash",
        "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "desc": "注册即享 glm-4-flash 文本分镜与 cogview-3-flash 自动配图双免费额度，也可切换付费模型 glm-4-plus。",
    },
    "free_siliconflow": {
        "label": "🟢 [免费 API] 硅基流动 SiliconFlow（Qwen2.5 / GLM-4 免费开源池）",
        "tier": "free",
        "tier_badge": "免费开源池",
        "base_url": "https://api.siliconflow.cn/v1",
        "models": [
            "Qwen/Qwen2.5-7B-Instruct",
            "THUDM/glm-4-9b-chat",
            "deepseek-ai/DeepSeek-V3",
            "Qwen/Qwen2.5-72B-Instruct",
        ],
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "image_model": "Kwai-Kolors/Kolors",
        "key_url": "https://cloud.siliconflow.cn/account/ak",
        "desc": "提供多款 7B/9B 永久免费开源模型及 Kolors 免费文生图；余额充足时亦可直接切换满血 DeepSeek-V3。",
    },
    "paid_deepseek": {
        "label": "🟣 [付费旗舰] DeepSeek 官方接口（DeepSeek-V3 / R1 深度推理）",
        "tier": "paid",
        "tier_badge": "高性价比付费",
        "base_url": "https://api.deepseek.com",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "default_model": "deepseek-chat",
        "image_model": "",
        "key_url": "https://platform.deepseek.com/api_keys",
        "desc": "中文逻辑与口播文案质量极高，按量计费价格低廉（几毛钱可生成上百条视频脚本）。",
    },
    "paid_qwen": {
        "label": "🟣 [付费旗舰] 阿里云百炼 · 通义千问（Qwen-Plus / Qwen-Max）",
        "tier": "paid",
        "tier_badge": "商用企业级",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo"],
        "default_model": "qwen-plus",
        "image_model": "",
        "key_url": "https://bailian.console.aliyun.com/",
        "desc": "阿里云企业级大模型接口，新用户含免费赠送 Token，稳定高速，适合高频生产。",
    },
    "paid_kimi": {
        "label": "🟣 [付费旗舰] 月之暗面 Moonshot（Kimi 长文本大模型）",
        "tier": "paid",
        "tier_badge": "长文理解强",
        "base_url": "https://api.moonshot.cn/v1",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k"],
        "default_model": "moonshot-v1-8k",
        "image_model": "",
        "key_url": "https://platform.moonshot.cn/console/api-keys",
        "desc": "擅长提炼超长论文、课程报告与复杂技术文档，口语化总结自然流畅。",
    },
    "paid_custom": {
        "label": "🟣 [付费/自建] OpenAI 官方或第三方聚合中转 API（GPT-4o / Claude 等）",
        "tier": "paid",
        "tier_badge": "自定义网关",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o-mini", "gpt-4o", "claude-3-5-sonnet-latest"],
        "default_model": "gpt-4o-mini",
        "image_model": "dall-e-3",
        "key_url": "https://platform.openai.com/api-keys",
        "desc": "兼容所有标准 OpenAI 格式的商业官方接口、OneAPI / NewAPI 中转站或本地 Ollama 服务。",
    },
    "offline_local": {
        "label": "⚪ [免 Key 离线] 本地智能规则分镜引擎（零成本应急保底）",
        "tier": "offline",
        "tier_badge": "免配置离线",
        "base_url": "",
        "models": ["offline-rule-engine"],
        "default_model": "offline-rule-engine",
        "image_model": "",
        "key_url": "",
        "desc": "无需注册任何账号或填写 API Key，本地毫秒级切分段落并匹配配图，断网环境 100% 可用。",
    },
}

# 解说词风格预设
SCRIPT_STYLES: Dict[str, str] = {
    "vivid_blogger": "科普博主风（开头设问抓人、口语化接地气、节奏轻快不死板）",
    "academic_report": "学术答辩风（逻辑严密、用词专业清晰、突出架构与技术亮点）",
    "product_pitch": "产品路演风（突出痛点与核心价值、感染力强、简明有力）",
}


def build_system_prompt(style_key: str = "vivid_blogger", target_scenes: int = 4) -> str:
    style_desc = SCRIPT_STYLES.get(style_key, SCRIPT_STYLES["vivid_blogger"])
    return f"""你是一个顶尖的短视频编导与知识可视化专家。
请将用户输入的资料提炼并拆分为 {target_scenes} 个左右（3~6 个）逻辑递进、画面感强的「演示短视频分镜」。
解说词整体风格要求：【{style_desc}】，绝不能生硬照搬原文念说明书，要像真人在镜头前生动讲解！

如果用户提供了已上传的配图文件名列表，请根据语义或叙事顺序把图片分配给最契合的分镜（image_index 填对应下标，从0开始；无合适上传图则填 -1）。
同时，请为每一个分镜编写一句高质量的英文或中文 AI 绘图提示词（image_prompt，描述具象的科技插画/场景构图，声明扁平矢量或现代数字艺术风，画面中不要出现文字），以便在缺少用户配图时自动调用文生图模型配图。

请严格只输出合法的 JSON 对象（禁止输出 Markdown 代码块标记），结构如下：
{{
  "video_title": "吸引人的视频总标题（14字以内）",
  "scenes": [
    {{
      "scene_id": 1,
      "title": "本幕吸睛小标题（12字以内）",
      "bullets": [
        "精炼核心看点1（18字以内）",
        "精炼核心看点2（18字以内）",
        "精炼核心看点3（18字以内）"
      ],
      "narration": "生动自然的口播解说词（50~95字，口语化连贯讲解，与上面3条看点逐句呼应）",
      "image_index": -1,
      "image_prompt": "Modern isometric digital illustration of smart AI workflow automation, glowing cyan and deep blue palette, clean minimalist tech aesthetic, high detail, no text"
    }}
  ]
}}"""


def test_api_connection(api_key: str, base_url: str, model: str) -> Tuple[bool, str]:
    """一键检测用户填写的免费/付费 API 连通性与响应延迟"""
    if not base_url.strip() or model == "offline-rule-engine":
        return True, "当前为免 Key 离线规则引擎，本地随时可用！"
    if not api_key.strip():
        return False, "请先粘贴对应平台的 API Key 后再点击测试。"

    t0 = time.time()
    try:
        client = OpenAI(api_key=api_key.strip(), base_url=base_url.strip(), timeout=15.0)
        resp = client.chat.completions.create(
            model=model.strip(),
            messages=[{"role": "user", "content": "请仅回复OK两个字母"}],
            max_tokens=10,
            temperature=0.1,
        )
        reply = (resp.choices[0].message.content or "").strip()
        ms = int((time.time() - t0) * 1000)
        return True, f"连接成功！模型 `{model}` 响应正常（耗时 {ms} ms，返回：{reply[:12]}）"
    except Exception as exc:
        return False, f"连接失败：{exc}"


def _extract_json_object(raw_content: str) -> Dict[str, Any]:
    """从大模型输出中稳健提取 JSON（兼容 DeepSeek-R1 <think> 标签及代码块包裹）"""
    cleaned = raw_content.strip()
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", cleaned, flags=re.IGNORECASE).strip()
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
    """将用户上传的本地图片匹配绑定至分镜"""
    if not image_paths:
        for sc in scenes:
            sc.setdefault("image_path", "")
        return

    used_indices = set()
    img_stems = [Path(p).stem.lower() for p in image_paths]

    for sc in scenes:
        idx = sc.get("image_index", -1)
        if isinstance(idx, int) and 0 <= idx < len(image_paths):
            sc["image_path"] = image_paths[idx]
            used_indices.add(idx)
            continue

        text_pool = (sc.get("title", "") + " " + sc.get("narration", "")).lower()
        matched_idx = -1
        for i, stem in enumerate(img_stems):
            clean_stem = re.sub(r"[0-9_\-\s]+", "", stem)
            if len(clean_stem) >= 2 and clean_stem in text_pool and i not in used_indices:
                matched_idx = i
                break
        if matched_idx != -1:
            sc["image_path"] = image_paths[matched_idx]
            used_indices.add(matched_idx)
        else:
            sc["image_path"] = ""

    remaining = [i for i in range(len(image_paths)) if i not in used_indices]
    rem_ptr = 0
    for sc in scenes:
        if not sc.get("image_path") and rem_ptr < len(remaining):
            sc["image_path"] = image_paths[remaining[rem_ptr]]
            rem_ptr += 1


def generate_ai_illustration(
    prompt: str,
    save_dir: Path,
    filename_prefix: str = "ai_img",
    api_key: str = "",
    base_url: str = "",
    image_model: str = "",
    allow_free_fallback: bool = True,
) -> Optional[str]:
    """
    智能文生图配图服务（支持免费 & 付费双通道）：
    1. 若配置了支持生图的免费/付费 API（如智谱免费 cogview-3-flash、硅基流动免费 Kolors、OpenAI dall-e-3），优先调用官方接口；
    2. 若当前文本 API 无生图端点（如 DeepSeek）且开启了免 Key 云端生图兜底，自动尝试 Pollinations 免费生图接口。
    """
    save_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%H%M%S_%f")[:10]
    out_file = save_dir / f"{filename_prefix}_{stamp}.png"
    clean_prompt = (prompt or "Modern technology presentation illustration, clean vector style, no text").strip()

    # 通道 1：使用用户已配置的免费/付费 API 原生文生图端点
    if api_key.strip() and base_url.strip() and image_model.strip():
        try:
            endpoint = base_url.rstrip("/") + "/images/generations"
            headers = {
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json",
            }
            payload: Dict[str, Any] = {
                "model": image_model.strip(),
                "prompt": clean_prompt,
            }
            # 智谱与 OpenAI 均兼容 size 参数
            if "siliconflow" in base_url.lower():
                payload["image_size"] = "1024x1024"
            else:
                payload["size"] = "1024x1024"

            resp = requests.post(endpoint, headers=headers, json=payload, timeout=28)
            if resp.status_code == 200:
                data = resp.json()
                img_url = data.get("data", [{}])[0].get("url", "")
                if img_url:
                    img_resp = requests.get(img_url, timeout=20)
                    if img_resp.status_code == 200 and len(img_resp.content) > 1000:
                        out_file.write_bytes(img_resp.content)
                        return str(out_file)
        except Exception:
            pass

    # 通道 2：免 Key 公共免费 AI 生图兜底 (Pollinations)
    if allow_free_fallback:
        try:
            encoded = urllib.parse.quote(
                f"{clean_prompt}, modern digital illustration, clean composition, vibrant lighting, no text, no watermark"
            )
            seed = int(time.time() * 1000) % 99999
            free_url = f"https://image.pollinations.ai/prompt/{encoded}?width=960&height=720&seed={seed}&nologo=true"
            img_resp = requests.get(free_url, timeout=18)
            if img_resp.status_code == 200 and len(img_resp.content) > 2000:
                out_file.write_bytes(img_resp.content)
                return str(out_file)
        except Exception:
            pass

    return None


def generate_storyboard_offline(
    raw_text: str,
    image_paths: Optional[List[str]] = None,
    style_key: str = "vivid_blogger",
    target_scenes: int = 4,
) -> Dict[str, Any]:
    """离线智能规则分镜引擎（免 API Key 随时可用）"""
    image_paths = image_paths or []
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if not lines:
        lines = ["智能图文演示短视频示例：通过自动化流水线将图文快速转化为配音讲解视频。"]

    first_line = re.sub(r"^[#*\-\d\.\s]+", "", lines[0]).strip()
    if len(first_line) <= 22 and len(lines) > 1:
        video_title = first_line
        body_lines = lines[1:]
    else:
        video_title = first_line[:14] + ("…" if len(first_line) > 14 else "")
        body_lines = lines

    paragraphs: List[str] = []
    buffer = ""
    for ln in body_lines:
        clean_ln = re.sub(r"^[#*\->]+\s*", "", ln).strip()
        if not clean_ln:
            continue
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

    if len(paragraphs) < 2:
        all_text = " ".join(paragraphs) if paragraphs else first_line
        sents = [
            s.strip()
            for s in re.split(r"[。！？!?；;\n]+", all_text)
            if len(s.strip()) >= 4
        ]
        chunk_size = max(1, (len(sents) + target_scenes - 2) // max(2, target_scenes - 1))
        paragraphs = [
            "。".join(sents[i : i + chunk_size]) + "。"
            for i in range(0, len(sents), chunk_size)
        ]

    max_sc = max(2, min(6, target_scenes))
    if len(paragraphs) > max_sc:
        merged = paragraphs[: max_sc - 1]
        merged.append(" ".join(paragraphs[max_sc - 1 :]))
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

        head_candidate = re.sub(
            r"^([一二三四五六七八九十]+、|\d+[\.、\s]+)", "", sents[0]
        ).strip()
        if "：" in head_candidate and head_candidate.index("：") <= 12:
            sc_title = head_candidate.split("：", 1)[0]
        elif ":" in head_candidate and head_candidate.index(":") <= 12:
            sc_title = head_candidate.split(":", 1)[0]
        else:
            sc_title = head_candidate.split("，")[0][:13]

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

        # 根据所选风格润色首尾过渡语
        body_clean = re.sub(r"^([一二三四五六七八九十]+、|\d+[\.、\s]+)", "", "。".join(sents)).strip("。")
        if style_key == "academic_report":
            open_line = f"本课题围绕{video_title}展开阐述。首先来看，"
            close_line = "。综上所述，该方案实现了完整的技术闭环，汇报完毕。"
        elif style_key == "product_pitch":
            open_line = f"为什么{video_title}值得关注？核心亮点就在这里："
            close_line = "。高效、智能、易落地，这就是我们的核心竞争力！"
        else:
            open_line = f"一分钟带你读懂{video_title}！先看第一个关键点："
            close_line = "。搞懂这几点，你就掌握了它的核心逻辑，觉得有用记得收藏！"

        if idx == 0 and len(paragraphs) > 1:
            narration = f"{open_line}{body_clean}。"
        elif idx == len(paragraphs) - 1 and len(paragraphs) > 1:
            narration = f"最后我们来看，{body_clean}{close_line}"
        else:
            narration = f"接下来看第{idx + 1}个重点，{body_clean}。"

        scenes.append(
            {
                "scene_id": idx + 1,
                "title": sc_title or f"核心看点 {idx + 1}",
                "bullets": bullets,
                "narration": narration,
                "image_index": -1,
                "image_path": "",
                "image_prompt": f"Modern clean 3D tech illustration about {sc_title}, futuristic glowing elements, soft gradient lighting, minimalist presentation style, no text",
            }
        )

    _match_images_by_keywords_or_order(scenes, image_paths)
    return {"video_title": video_title, "scenes": scenes, "engine": "免 Key 离线规则引擎"}


def generate_storyboard(
    raw_text: str,
    image_paths: Optional[List[str]] = None,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
    style_key: str = "vivid_blogger",
    target_scenes: int = 4,
    auto_ai_image: bool = False,
    image_model: str = "",
    image_save_dir: Optional[Path] = None,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    统一分镜与智能配图入口：
    1. 优先通过所选免费/付费大模型 API 生成生动分镜脚本；未填 Key 时自动走离线引擎；
    2. 自动将用户上传的图片匹配至分镜；
    3. 若开启 auto_ai_image，自动为缺图分镜调用免费/付费文生图接口补齐高清插画。
    """
    image_paths = image_paths or []
    use_online = bool(api_key.strip() and base_url.strip() and model != "offline-rule-engine")

    if not use_online:
        result = generate_storyboard_offline(
            raw_text, image_paths, style_key=style_key, target_scenes=target_scenes
        )
    else:
        if progress_cb:
            progress_cb(f"正在调用大模型 `{model}` 策划分镜与口播台词...")

        img_desc = (
            "\n用户已上传的配图文件列表（下标从0开始）：\n"
            + "\n".join(f"[{i}] {Path(p).name}" for i, p in enumerate(image_paths))
            if image_paths
            else "\n用户暂未上传本地配图，所有 image_index 请填 -1，并务必写好每幕的 image_prompt。"
        )
        user_prompt = f"待转换的原始资料如下：\n\"\"\"\n{raw_text.strip()}\n\"\"\"\n{img_desc}"

        client = OpenAI(api_key=api_key.strip(), base_url=base_url.strip(), timeout=55.0)
        resp = client.chat.completions.create(
            model=model.strip(),
            messages=[
                {
                    "role": "system",
                    "content": build_system_prompt(style_key=style_key, target_scenes=target_scenes),
                },
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.65,
        )
        content = resp.choices[0].message.content or "{}"
        parsed = _extract_json_object(content)

        video_title = str(parsed.get("video_title", "智能图文演示短视频")).strip()
        raw_scenes = parsed.get("scenes", [])
        if not isinstance(raw_scenes, list) or not raw_scenes:
            result = generate_storyboard_offline(
                raw_text, image_paths, style_key=style_key, target_scenes=target_scenes
            )
        else:
            scenes: List[Dict[str, Any]] = []
            for i, item in enumerate(raw_scenes):
                bullets = item.get("bullets", [])
                if isinstance(bullets, str):
                    bullets = [b.strip() for b in bullets.splitlines() if b.strip()]
                sc_title = str(item.get("title", f"第 {i + 1} 幕")).strip()[:16]
                scenes.append(
                    {
                        "scene_id": i + 1,
                        "title": sc_title,
                        "bullets": [str(b).strip()[:28] for b in bullets if str(b).strip()][:4],
                        "narration": str(item.get("narration", sc_title)).strip(),
                        "image_index": item.get("image_index", -1),
                        "image_path": "",
                        "image_prompt": str(
                            item.get(
                                "image_prompt",
                                f"Modern digital tech illustration of {sc_title}, clean style, no text",
                            )
                        ).strip(),
                    }
                )
            _match_images_by_keywords_or_order(scenes, image_paths)
            result = {
                "video_title": video_title,
                "scenes": scenes,
                "engine": f"AI 大模型 ({model})",
            }

    # 若启用了缺图自动 AI 生图补全，为没有本地配图的分镜生成专属插图
    if auto_ai_image and image_save_dir is not None:
        scenes_list = result["scenes"]
        for idx, sc in enumerate(scenes_list):
            if not sc.get("image_path"):
                if progress_cb:
                    progress_cb(f"正在为第 {idx + 1}/{len(scenes_list)} 幕自动绘制 AI 插图...")
                gen_path = generate_ai_illustration(
                    prompt=sc.get("image_prompt", sc.get("title", "")),
                    save_dir=image_save_dir,
                    filename_prefix=f"scene_{idx + 1:02d}",
                    api_key=api_key,
                    base_url=base_url,
                    image_model=image_model,
                    allow_free_fallback=True,
                )
                if gen_path:
                    sc["image_path"] = gen_path

    return result
