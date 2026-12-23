"""
智能分镜与独立多模态生图网关业务层 (AI Storyboard & Decoupled Image Generation Gateway - v2.5)
核心架构特性：
1. 【文本分镜 API 与生图 API 独立解耦】：支持“付费 DeepSeek 写脚本 + 付费通义万相 / DALL·E 3 / 免费 FLUX.1 画插图”任意混搭；
2. 【付费 + 免费双轨文本模型网关】：覆盖智谱、硅基流动、DeepSeek、阿里云百炼、Moonshot Kimi、OpenAI 及第三方商业中转；
3. 【付费 + 免费双轨文生图网关】：原生适配阿里云百炼通义万相 (Wanx 2.1 异步任务协议)、OpenAI DALL·E 3 / 中转 (兼容 URL 与 Base64)、
   智谱 CogView-3-Plus / Flash、硅基流动 FLUX.1-schnell / dev 及免 Key 云端生图通道；
4. 【全片统一艺术画风引擎】：内置 4 套视觉美学提示词后缀，确保多幕生成的 AI 插画色调与画风高度统一。
"""

import base64
import json
import re
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
from openai import OpenAI

# ==================== 1. 文本分镜大模型网关配置 ====================
LLM_PROVIDERS: Dict[str, Dict[str, Any]] = {
    "free_zhipu": {
        "label": "[免费] 智谱 AI 开放平台 (GLM-4-Flash / 可切 Plus)",
        "tier": "free",
        "tier_badge": "免费推荐",
        "base_url": "https://open.bigmodel.cn/api/paas/v4/",
        "models": ["glm-4-flash", "glm-4-air", "glm-4-plus"],
        "default_model": "glm-4-flash",
        "default_img_provider": "zhipu_cogview",
        "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "desc": "注册即享 glm-4-flash 免费调用，亦可直接切换付费旗舰 glm-4-plus。",
    },
    "free_siliconflow": {
        "label": "[免费] 硅基流动 SiliconFlow (Qwen2.5 / DeepSeek)",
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
        "default_img_provider": "siliconflow_flux",
        "key_url": "https://cloud.siliconflow.cn/account/ak",
        "desc": "内置多款永久免费 7B/9B 模型；账户有余额时可直接选满血 DeepSeek-V3。",
    },
    "paid_volc_ark": {
        "label": "[付费/送额度] 火山方舟 · 豆包大模型 (与 Seedance 共用 Key)",
        "tier": "paid",
        "tier_badge": "字节火山方舟",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": [
            "doubao-seed-1-6-250615",
            "doubao-1-5-pro-32k-250115",
            "doubao-1-5-lite-32k-250115",
        ],
        "default_model": "doubao-1-5-pro-32k-250115",
        "default_img_provider": "paid_volc_seedream",
        "key_url": "https://console.volcengine.com/ark/region:ark+cn-beijing/apikey",
        "desc": "字节跳动火山方舟官方接口（新号赠送体验额度），同一个 ARK API Key 可直接驱动下方 Seedream 生图与 Seedance 动态视频！",
    },
    "paid_deepseek": {
        "label": "[付费] DeepSeek 官方旗舰 (DeepSeek-V3 / R1)",
        "tier": "paid",
        "tier_badge": "高性价比付费",
        "base_url": "https://api.deepseek.com",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "default_model": "deepseek-chat",
        "default_img_provider": "siliconflow_flux",
        "key_url": "https://platform.deepseek.com/api_keys",
        "desc": "中文口播编排与逻辑表现极佳（官方无生图接口，可在下方搭配任意付费/免费生图模型）。",
    },
    "paid_qwen": {
        "label": "[付费] 阿里云百炼 · 通义千问 (Qwen-Plus / Max)",
        "tier": "paid",
        "tier_badge": "企业级商用",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo"],
        "default_model": "qwen-plus",
        "default_img_provider": "paid_aliyun_wanx",
        "key_url": "https://bailian.console.aliyun.com/",
        "desc": "阿里云百炼商用接口，同一个 API Key 可直接联动下方「通义万相 2.1」付费高清生图。",
    },
    "paid_kimi": {
        "label": "[付费] 月之暗面 Moonshot (Kimi 长文本模型)",
        "tier": "paid",
        "tier_badge": "长文提炼",
        "base_url": "https://api.moonshot.cn/v1",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k"],
        "default_model": "moonshot-v1-8k",
        "default_img_provider": "siliconflow_flux",
        "key_url": "https://platform.moonshot.cn/console/api-keys",
        "desc": "擅长拆解长篇论文、技术报告与复杂产品文档，总结精准自然。",
    },
    "paid_custom": {
        "label": "[付费] OpenAI 官方或第三方商业聚合中转 (GPT-4o / Claude)",
        "tier": "paid",
        "tier_badge": "商业中转兼容",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o-mini", "gpt-4o", "claude-3-5-sonnet-latest"],
        "default_model": "gpt-4o-mini",
        "default_img_provider": "paid_openai_dalle",
        "key_url": "https://platform.openai.com/api-keys",
        "desc": "兼容所有标准 OpenAI 协议的官方接口及各类商业 OneAPI / NewAPI 聚合中转站。",
    },
    "offline_local": {
        "label": "[免 Key] 本地智能规则分镜引擎 (离线应急保底)",
        "tier": "offline",
        "tier_badge": "零配置可用",
        "base_url": "",
        "models": ["offline-rule-engine"],
        "default_model": "offline-rule-engine",
        "default_img_provider": "none_card",
        "key_url": "",
        "desc": "无需填写任何 API Key，本地按段落与标点自动拆解分镜，保障断网环境 100% 出片。",
    },
}


# ==================== 2. 独立解耦的 AI 文生图模型网关配置 ====================
IMAGE_PROVIDERS: Dict[str, Dict[str, Any]] = {
    "siliconflow_flux": {
        "label": "[免费+付费] 硅基流动 FLUX.1 / Kolors 高清生图",
        "tier": "free_or_paid",
        "tier_badge": "画质首选 · 含免费 FLUX",
        "protocol": "openai_images",
        "base_url": "https://api.siliconflow.cn/v1",
        "models": [
            "black-forest-labs/FLUX.1-schnell",
            "Kwai-Kolors/Kolors",
            "Pro/black-forest-labs/FLUX.1-schnell",
            "black-forest-labs/FLUX.1-dev",
        ],
        "default_model": "black-forest-labs/FLUX.1-schnell",
        "same_key_llm": "free_siliconflow",
        "key_url": "https://cloud.siliconflow.cn/account/ak",
        "desc": "FLUX.1-schnell 与 Kolors 可免费调用；Pro 版与 FLUX.1-dev 为付费高并发商业通道，光影质感极佳。",
    },
    "paid_volc_seedream": {
        "label": "[付费/送额度] 火山方舟 · 豆包 Seedream 3.0 高清生图",
        "tier": "paid",
        "tier_badge": "与 Seedance 共用 Key",
        "protocol": "openai_images",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": [
            "doubao-seedream-3-0-t2i-250415",
        ],
        "default_model": "doubao-seedream-3-0-t2i-250415",
        "same_key_llm": "paid_volc_ark",
        "key_url": "https://console.volcengine.com/ark/region:ark+cn-beijing/apikey",
        "desc": "字节跳动火山方舟文生图模型，与豆包文本及 Seedance 视频大模型共用同一个火山方舟 API Key。",
    },
    "paid_aliyun_wanx": {
        "label": "[付费商业] 阿里云百炼 · 通义万相 2.1 (Wanx2.1 商用生图)",
        "tier": "paid",
        "tier_badge": "阿里付费旗舰",
        "protocol": "dashscope_async",
        "base_url": "https://dashscope.aliyuncs.com/api/v1",
        "models": [
            "wanx2.1-t2i-turbo",
            "wanx2.1-t2i-plus",
            "wanx-v1",
        ],
        "default_model": "wanx2.1-t2i-turbo",
        "same_key_llm": "paid_qwen",
        "key_url": "https://bailian.console.aliyun.com/",
        "desc": "中文美学理解顶级，支持与阿里云百炼通义千问共用同一个付费 API Key。",
    },
    "zhipu_cogview": {
        "label": "[付费+免费] 智谱 CogView-3 系列 (Plus 付费旗舰 / Flash 免费)",
        "tier": "free_or_paid",
        "tier_badge": "一码通用",
        "protocol": "openai_images",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": [
            "cogview-3-flash",
            "cogview-3-plus",
        ],
        "default_model": "cogview-3-flash",
        "same_key_llm": "free_zhipu",
        "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
        "desc": "cogview-3-flash 完全免费；追求更高商业细节精度可切换付费版 cogview-3-plus。",
    },
    "paid_openai_dalle": {
        "label": "[付费商业] OpenAI DALL·E 3 / 商业中转生图网关",
        "tier": "paid",
        "tier_badge": "国际旗舰 / 中转",
        "protocol": "openai_images",
        "base_url": "https://api.openai.com/v1",
        "models": [
            "dall-e-3",
            "gpt-image-1",
            "flux-pro",
            "midjourney",
        ],
        "default_model": "dall-e-3",
        "same_key_llm": "paid_custom",
        "key_url": "https://platform.openai.com/api-keys",
        "desc": "支持官方 DALL·E 3 及所有兼容 /v1/images/generations 的第三方付费中转站（自动兼容 URL 与 Base64 返回）。",
    },
    "free_pollinations": {
        "label": "[免 Key] Pollinations 公共云端免费生图",
        "tier": "free",
        "tier_badge": "免注册直连",
        "protocol": "pollinations",
        "base_url": "https://image.pollinations.ai",
        "models": ["flux"],
        "default_model": "flux",
        "same_key_llm": "",
        "key_url": "",
        "desc": "无需填写 API Key 的海外公共免费通道（受跨境网络波动影响，追求稳定推荐使用上方国内 API）。",
    },
    "none_card": {
        "label": "[关闭 AI 生图] 仅使用本地上传配图或动态几何信息卡",
        "tier": "offline",
        "tier_badge": "极速渲染",
        "protocol": "none",
        "base_url": "",
        "models": ["built-in-vector-card"],
        "default_model": "built-in-vector-card",
        "same_key_llm": "",
        "key_url": "",
        "desc": "不发起外部生图请求，缺图页面自动绘制与主题色匹配的动态几何信息可视化卡，出片速度最快。",
    },
}

# ==================== 3. 全片统一视觉艺术画风配置 ====================
IMAGE_ART_STYLES: Dict[str, Dict[str, str]] = {
    "3d_tech": {
        "label": "立体微缩 3D 科技渲染",
        "prompt_suffix": "3D isometric tech render, Octane render, sleek glass and brushed metal materials, studio soft volumetric lighting, clean composition, ultra-detailed, no text, no watermark",
    },
    "flat_vector": {
        "label": "现代商业扁平矢量插画",
        "prompt_suffix": "Modern corporate flat vector illustration, clean geometric shapes, harmonious vibrant color palette, minimalist UI editorial art style, high resolution, no text, no letters",
    },
    "cinematic_real": {
        "label": "电影级写实光影摄影",
        "prompt_suffix": "Cinematic photorealistic photography, shallow depth of field, dramatic rim lighting, crisp focus, 8k professional commercial shot, no text, no watermark",
    },
    "cyber_neon": {
        "label": "未来赛博流光数字艺术",
        "prompt_suffix": "Futuristic sleek digital concept art, glowing cyan and indigo data light trails, dark high-tech environment, Unreal Engine 5 aesthetic, sharp detail, no text",
    },
}

# 口播风格预设（短标签防止界面按钮截断）
SCRIPT_STYLES: Dict[str, str] = {
    "vivid_blogger": "科普博主风（设问抓人 · 口语接地气）",
    "academic_report": "学术答辩风（逻辑严密 · 专业清晰）",
    "product_pitch": "产品路演风（直击痛点 · 节奏明快）",
}


def build_system_prompt(style_key: str = "vivid_blogger", target_scenes: int = 4) -> str:
    style_desc = SCRIPT_STYLES.get(style_key, SCRIPT_STYLES["vivid_blogger"])
    return f"""你是一个顶尖的短视频编导与知识可视化专家。
请将用户输入的资料提炼并拆分为 {target_scenes} 个左右（3~6 个）逻辑递进、画面感强的「演示短视频分镜」。
解说词整体风格要求：【{style_desc}】，绝不能生硬照搬原文念说明书，要像真人在镜头前生动讲解！

如果用户提供了已上传的配图文件名列表，请根据语义或叙事顺序把图片分配给最契合的分镜（image_index 填对应下标，从0开始；无合适上传图则填 -1）。
同时，请为每一个分镜编写一句高质量英文 AI 绘图主体描述（image_prompt，具体描绘该页主题对应的视觉物体、场景与构图，严禁要求在图中写字）。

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
      "image_prompt": "A futuristic microcontroller chip mounted on a glowing circuit board surrounded by floating temperature and humidity sensor holograms",
      "video_prompt": "Smooth slow push-in camera shot of a futuristic glowing microcontroller chip on a high-tech circuit board, pulsing cyan data light streams, cinematic lighting, 4k realistic motion"
    }}
  ]
}}"""


def test_api_connection(api_key: str, base_url: str, model: str) -> Tuple[bool, str]:
    """一键检测文本分镜大模型 API 连通性与响应延迟"""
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
        return True, f"文本网关连接成功！模型 `{model}` 耗时 {ms} ms（返回：{reply[:12]}）"
    except Exception as exc:
        return False, f"连接失败：{exc}"


def _call_dashscope_wanx(
    api_key: str, base_url: str, model: str, prompt: str, out_file: Path
) -> Tuple[bool, str]:
    """原生调用阿里云百炼通义万相 2.1 异步文生图接口并轮询结果"""
    root = base_url.rstrip("/")
    if root.endswith("/compatible-mode/v1"):
        root = "https://dashscope.aliyuncs.com/api/v1"
    submit_url = f"{root}/services/aigc/text2image/image-synthesis"
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
        "X-DashScope-Async": "enable",
    }
    payload = {
        "model": model.strip(),
        "input": {"prompt": prompt},
        "parameters": {"size": "1024*1024", "n": 1},
    }
    resp = requests.post(submit_url, headers=headers, json=payload, timeout=20)
    if resp.status_code != 200:
        return False, f"通义万相提交失败 ({resp.status_code}): {resp.text[:160]}"

    task_id = resp.json().get("output", {}).get("task_id", "")
    if not task_id:
        return False, f"未获取到 task_id: {resp.text[:160]}"

    poll_url = f"{root}/tasks/{task_id}"
    poll_headers = {"Authorization": f"Bearer {api_key.strip()}"}
    for _ in range(18):
        time.sleep(1.6)
        pr = requests.get(poll_url, headers=poll_headers, timeout=15)
        if pr.status_code != 200:
            continue
        out_obj = pr.json().get("output", {})
        status = out_obj.get("task_status", "")
        if status == "SUCCEEDED":
            results = out_obj.get("results", [])
            img_url = results[0].get("url", "") if results else ""
            if img_url:
                ir = requests.get(img_url, timeout=20)
                if ir.status_code == 200 and len(ir.content) > 1000:
                    out_file.write_bytes(ir.content)
                    return True, str(out_file)
            return False, "通义万相任务成功但未返回图像 URL"
        if status in ("FAILED", "CANCELED"):
            return False, f"通义万相任务失败: {out_obj.get('message', status)}"
    return False, "通义万相生图轮询超时"


def _call_openai_compatible_images(
    api_key: str, base_url: str, model: str, prompt: str, out_file: Path
) -> Tuple[bool, str]:
    """调用标准 OpenAI / 智谱 / 硅基流动 / 商业中转文生图接口（兼容 URL 与 Base64）"""
    endpoint = base_url.rstrip("/") + "/images/generations"
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": model.strip(),
        "prompt": prompt,
    }
    if "siliconflow" in base_url.lower():
        payload["image_size"] = "1024x768" if "flux" in model.lower() else "1024x1024"
    else:
        payload["size"] = "1024x1024"

    resp = requests.post(endpoint, headers=headers, json=payload, timeout=38)
    if resp.status_code != 200:
        return False, f"HTTP {resp.status_code}: {resp.text[:180]}"

    data = resp.json()
    first_item = (data.get("data") or [{}])[0]
    b64_data = first_item.get("b64_json", "")
    if b64_data:
        raw_bytes = base64.b64decode(b64_data)
        if len(raw_bytes) > 1000:
            out_file.write_bytes(raw_bytes)
            return True, str(out_file)

    img_url = first_item.get("url", "")
    if img_url:
        img_resp = requests.get(img_url, timeout=25)
        if img_resp.status_code == 200 and len(img_resp.content) > 1000:
            out_file.write_bytes(img_resp.content)
            return True, str(out_file)

    return False, "接口返回成功但未解析到有效图像数据"


def generate_ai_illustration(
    prompt: str,
    save_dir: Path,
    filename_prefix: str = "ai_img",
    img_provider_key: str = "siliconflow_flux",
    api_key: str = "",
    base_url: str = "",
    image_model: str = "",
    art_style_key: str = "3d_tech",
    allow_free_fallback: bool = False,
) -> Tuple[Optional[str], str]:
    """
    统一独立文生图执行器（支持付费商业模型与免费模型）：
    返回: (生成的本地图片路径或 None, 状态说明信息)
    """
    if img_provider_key == "none_card":
        return None, "当前已设置为不使用 AI 生图"

    save_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%H%M%S_%f")[:10]
    out_file = save_dir / f"{filename_prefix}_{stamp}.png"

    style_suffix = IMAGE_ART_STYLES.get(
        art_style_key, IMAGE_ART_STYLES["3d_tech"]
    )["prompt_suffix"]
    base_prompt = (prompt or "Modern technology concept illustration").strip().rstrip(",.")
    full_prompt = f"{base_prompt}, {style_suffix}"

    provider_info = IMAGE_PROVIDERS.get(img_provider_key, {})
    protocol = provider_info.get("protocol", "openai_images")
    use_url = base_url.strip() or str(provider_info.get("base_url", ""))
    use_model = image_model.strip() or str(provider_info.get("default_model", ""))

    last_err = ""
    if protocol == "dashscope_async":
        if not api_key.strip():
            last_err = "未填写阿里云百炼 API Key"
        else:
            try:
                ok, info = _call_dashscope_wanx(
                    api_key, use_url, use_model, full_prompt, out_file
                )
                if ok:
                    return info, f"通义万相 ({use_model}) 生成成功"
                last_err = info
            except Exception as exc:
                last_err = str(exc)

    elif protocol == "openai_images":
        if not api_key.strip():
            last_err = "未填写当前生图服务商的 API Key"
        else:
            try:
                ok, info = _call_openai_compatible_images(
                    api_key, use_url, use_model, full_prompt, out_file
                )
                if ok:
                    return info, f"{use_model} 生成成功"
                last_err = info
            except Exception as exc:
                last_err = str(exc)

    elif protocol == "pollinations":
        allow_free_fallback = True

    if allow_free_fallback:
        try:
            encoded = urllib.parse.quote(full_prompt)
            seed = int(time.time() * 1000) % 99999
            free_url = f"https://image.pollinations.ai/prompt/{encoded}?width=960&height=720&seed={seed}&nologo=true"
            img_resp = requests.get(free_url, timeout=20)
            if img_resp.status_code == 200 and len(img_resp.content) > 2000:
                out_file.write_bytes(img_resp.content)
                return str(out_file), "公共云端免费通道生成成功"
            last_err = f"公共通道响应状态 {img_resp.status_code}"
        except Exception as exc:
            last_err = f"公共通道连接超时 ({exc})"

    return None, last_err or "未能生成图像"


def _extract_json_object(raw_content: str) -> Dict[str, Any]:
    """从大模型输出中稳健提取 JSON"""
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


def generate_storyboard_offline(
    raw_text: str,
    image_paths: Optional[List[str]] = None,
    style_key: str = "vivid_blogger",
    target_scenes: int = 4,
) -> Dict[str, Any]:
    """离线智能规则分镜引擎"""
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

        body_clean = re.sub(
            r"^([一二三四五六七八九十]+、|\d+[\.、\s]+)", "", "。".join(sents)
        ).strip("。")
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
                "image_prompt": f"Conceptual technology illustration representing {sc_title} in {video_title}, modern sleek hardware and glowing digital interface elements",
                "video_prompt": f"Cinematic slow camera push-in shot showcasing {sc_title}, futuristic glowing tech environment, smooth particle flow, realistic studio lighting",
                "video_clip_path": "",
            }
        )

    _match_images_by_keywords_or_order(scenes, image_paths)
    return {"video_title": video_title, "scenes": scenes, "engine": "免 Key 离线引擎"}


def generate_storyboard(
    raw_text: str,
    image_paths: Optional[List[str]] = None,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
    style_key: str = "vivid_blogger",
    target_scenes: int = 4,
    auto_ai_image: bool = False,
    img_provider_key: str = "none_card",
    img_api_key: str = "",
    img_base_url: str = "",
    image_model: str = "",
    art_style_key: str = "3d_tech",
    image_save_dir: Optional[Path] = None,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    统一分镜策划与独立生图补全流水线：
    支持文本大模型与生图大模型分别使用不同平台的付费/免费 API Key 协同工作。
    """
    image_paths = image_paths or []
    use_online = bool(
        api_key.strip() and base_url.strip() and model != "offline-rule-engine"
    )

    if not use_online:
        result = generate_storyboard_offline(
            raw_text, image_paths, style_key=style_key, target_scenes=target_scenes
        )
    else:
        if progress_cb:
            progress_cb(f"正在调用文本大模型 `{model}` 策划分镜与口播台词...")

        img_desc = (
            "\n用户已上传的配图文件列表（下标从0开始）：\n"
            + "\n".join(f"[{i}] {Path(p).name}" for i, p in enumerate(image_paths))
            if image_paths
            else "\n用户暂未上传本地配图，所有 image_index 请填 -1，并务必写好每幕英文 image_prompt。"
        )
        user_prompt = f"待转换的原始资料如下：\n\"\"\"\n{raw_text.strip()}\n\"\"\"\n{img_desc}"

        client = OpenAI(api_key=api_key.strip(), base_url=base_url.strip(), timeout=55.0)
        resp = client.chat.completions.create(
            model=model.strip(),
            messages=[
                {
                    "role": "system",
                    "content": build_system_prompt(
                        style_key=style_key, target_scenes=target_scenes
                    ),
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
                                f"Modern tech concept illustration of {sc_title}",
                            )
                        ).strip(),
                        "video_prompt": str(
                            item.get(
                                "video_prompt",
                                item.get(
                                    "image_prompt",
                                    f"Cinematic smooth camera motion showcasing {sc_title}, modern high-tech atmosphere",
                                ),
                            )
                        ).strip(),
                        "video_clip_path": "",
                    }
                )
            _match_images_by_keywords_or_order(scenes, image_paths)
            result = {
                "video_title": video_title,
                "scenes": scenes,
                "engine": f"AI ({model.split('/')[-1]})",
            }

    # 调用独立配置的生图引擎自动为缺图分镜生成统一画风插图
    if auto_ai_image and img_provider_key != "none_card" and image_save_dir is not None:
        scenes_list = result["scenes"]
        for idx, sc in enumerate(scenes_list):
            if not sc.get("image_path"):
                if progress_cb:
                    progress_cb(
                        f"正在调用生图模型 `{image_model}` 绘制第 {idx + 1}/{len(scenes_list)} 幕插图..."
                    )
                gen_path, _ = generate_ai_illustration(
                    prompt=sc.get("image_prompt", sc.get("title", "")),
                    save_dir=image_save_dir,
                    filename_prefix=f"scene_{idx + 1:02d}",
                    img_provider_key=img_provider_key,
                    api_key=img_api_key,
                    base_url=img_base_url,
                    image_model=image_model,
                    art_style_key=art_style_key,
                    allow_free_fallback=(img_provider_key == "free_pollinations"),
                )
                if gen_path:
                    sc["image_path"] = gen_path

    return result
