"""
Seedance 动态视频生成业务层 (ByteDance Volcengine Ark Seedance Video Service - v3.0)
对接字节跳动火山方舟 (ark.cn-beijing.volces.com) Seedance 系列视频生成大模型异步接口：
1. 支持最新 Seedance 2.6 / 2.5 / 2.0 / 1.0 Pro & Lite 模型名及自定义推理接入点 (ep-xxxx)；
2. 同时支持「文生视频 (T2V)」与「首帧图生视频 (I2V，本地图片自动转 Base64 Data URI 驱动静态配图动起来)」；
3. 自动兼容新版 JSON 顶层参数 (resolution/ratio/duration) 与旧版文本内联指令 (--rs/--rt/--dur) 双协议格式；
4. 异步提交任务并实时轮询状态 (queued -> running -> succeeded)，自动将生成的 MP4 视频流缓存至本地。
"""

import base64
import io
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
from PIL import Image

SEEDANCE_PROVIDERS: Dict[str, Dict[str, Any]] = {
    "volc_seedance": {
        "label": "[火山方舟官方] 字节跳动 Doubao-Seedance 视频生成大模型",
        "tier_badge": "T2V / I2V 动态视频旗舰",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": [
            "doubao-seedance-2-6-261215",
            "doubao-seedance-2-5-260628",
            "doubao-seedance-2-0",
            "doubao-seedance-2-0-fast",
            "doubao-seedance-1-0-pro-250528",
            "doubao-seedance-1-0-lite-t2v-250428",
            "doubao-seedance-1-0-lite-i2v-250428",
        ],
        "default_model": "doubao-seedance-1-0-pro-250528",
        "key_url": "https://console.volcengine.com/ark/region:ark+cn-beijing/apikey",
        "desc": "接入火山方舟 Seedance 系列模型（亦支持手动填入 ep-xxxx 推理接入点 ID），可将每幕文字或静态配图直接转化为真实动态视频片段！",
    },
    "custom_seedance": {
        "label": "[商业中转] 第三方火山方舟 Seedance 兼容异步网关",
        "tier_badge": "自定义中转网关",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "models": [
            "doubao-seedance-2-6-261215",
            "doubao-seedance-2-0",
            "doubao-seedance-1-0-pro-250528",
        ],
        "default_model": "doubao-seedance-2-0",
        "key_url": "",
        "desc": "兼容遵循火山方舟 /contents/generations/tasks 异步协议的聚合 API 网关。",
    },
    "disabled": {
        "label": "[暂不启用] 仅使用图文动态高亮卡片渲染",
        "tier_badge": "静态图文模式",
        "base_url": "",
        "models": ["none"],
        "default_model": "none",
        "key_url": "",
        "desc": "不调用视频生成大模型，直接基于图片与动态要点合成演示视频。",
    },
}

VIDEO_DISPLAY_MODES: Dict[str, str] = {
    "fullscreen_broll": "全屏影视混剪（动态视频铺满全屏 + 毛玻璃悬浮角标与字幕 · 推荐）",
    "card_pip": "演示卡片画中画（左侧动态发光要点 + 右侧动态视频窗口）",
}

# 一句话直出模式内置精选电影级运镜提示词
SEEDANCE_PROMPT_PRESETS: Dict[str, Dict[str, str]] = {
    "chip_macro": {
        "title": "芯片流光微距",
        "prompt": "微距电影级特写镜头缓慢向前推进，一块精密的32位微控制器芯片镶嵌在深蓝色电路板上，青色光脉冲沿电路走线高速流动，景深虚化，真实工作室体积光效，4K超清细节",
    },
    "future_city": {
        "title": "未来城市航拍",
        "prompt": "无人机航拍一镜到底平稳穿过黄昏下的未来科技智慧城市，流线型玻璃摩天大楼折射温暖夕阳余晖，空中全息数据流柔和闪烁，电影级宽画幅光影质感",
    },
    "drone_flight": {
        "title": "四旋翼飞控悬停",
        "prompt": "工业级碳纤维四旋翼无人机在山谷晨雾中平稳悬停并轻微调整姿态，螺旋桨高速旋转带动周围薄雾气流翻涌，阳光穿透云层形成丁达尔光束，写实高速摄影",
    },
    "ocean_datacenter": {
        "title": "极光数据中心",
        "prompt": "镜头沿现代化液冷AI超算机房通道平稳滑行，成排深色服务器机柜内泛出柔和极光绿与冰蓝色呼吸灯效，地面玻璃倒影清晰，满满未来硬核科技氛围",
    },
}


def _encode_image_to_data_uri(image_path: str, max_side: int = 1280) -> Optional[str]:
    """将本地配图压缩编码为符合火山方舟规范的小写 data:image/jpeg;base64,... 字符串"""
    p = Path(image_path)
    if not image_path or not p.exists():
        return None
    try:
        img = Image.open(p).convert("RGB")
        if max(img.width, img.height) > max_side:
            scale = max_side / max(img.width, img.height)
            img = img.resize(
                (max(1, int(img.width * scale)), max(1, int(img.height * scale))),
                Image.Resampling.LANCZOS,
            )
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88)
        b64_str = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64_str}"
    except Exception:
        return None


def _extract_video_url_from_task(task_json: Dict[str, Any]) -> str:
    """从轮询响应 JSON 中稳健提取生成的视频下载链接（兼容多种版本结构）"""
    content = task_json.get("content")
    if isinstance(content, dict):
        url = content.get("video_url") or content.get("url") or ""
        if url:
            return str(url)
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, dict):
                url = (
                    item.get("video_url")
                    or (item.get("video_url", {}) if isinstance(item.get("video_url"), dict) else {}).get("url")
                    or item.get("url")
                )
                if isinstance(url, str) and url.startswith("http"):
                    return url

    output = task_json.get("output")
    if isinstance(output, dict):
        url = output.get("video_url") or output.get("url") or ""
        if url:
            return str(url)

    return str(task_json.get("video_url", ""))


def generate_seedance_video_clip(
    prompt: str,
    save_dir: Path,
    api_key: str,
    base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
    model: str = "doubao-seedance-1-0-pro-250528",
    aspect_ratio: str = "16:9",
    duration_sec: int = 5,
    resolution: str = "720p",
    ref_image_path: str = "",
    use_i2v: bool = True,
    filename_prefix: str = "seedance",
    progress_cb: Optional[Callable[[str], None]] = None,
) -> Tuple[Optional[str], str]:
    """
    调用火山方舟 Seedance 异步接口生成单幕动态 MP4 视频片段：
    - 若 use_i2v=True 且提供了有效 ref_image_path（且模型非纯 t2v），自动以首帧图生视频模式让静态图动起来；
    - 否则以纯文生视频 (T2V) 模式生成动态实景画面。
    返回: (本地保存的 MP4 路径或 None, 状态或错误详情)
    """
    if not api_key.strip():
        return None, "请先填写火山方舟 (Volcengine Ark) API Key"

    clean_base = base_url.strip().rstrip("/")
    tasks_url = f"{clean_base}/contents/generations/tasks"
    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }

    clean_prompt = (
        prompt.strip()
        or "Cinematic smooth camera motion, futuristic technology scene, soft volumetric lighting, high detail"
    )
    # 去除可能已附带的重复命令行后缀
    base_text = clean_prompt.split("--rs")[0].split("--rt")[0].strip()

    content_items: List[Dict[str, Any]] = [{"type": "text", "text": base_text}]

    is_pure_t2v_model = "-t2v" in model.lower()
    data_uri = (
        _encode_image_to_data_uri(ref_image_path)
        if (use_i2v and ref_image_path and not is_pure_t2v_model)
        else None
    )
    if data_uri:
        img_item: Dict[str, Any] = {
            "type": "image_url",
            "image_url": {"url": data_uri},
        }
        # Seedance 2.x 支持显式声明 first_frame 角色
        if any(v in model.lower() for v in ("seedance-2", "seedance-1-5")):
            img_item["role"] = "first_frame"
        content_items.append(img_item)

    # 优先采用火山方舟标准 JSON 顶层参数结构提交
    payload_v2: Dict[str, Any] = {
        "model": model.strip(),
        "content": content_items,
        "resolution": resolution,
        "ratio": aspect_ratio,
        "duration": int(duration_sec),
    }

    if progress_cb:
        mode_tag = "图生视频 (I2V)" if data_uri else "文生视频 (T2V)"
        progress_cb(f"正在向火山方舟提交 Seedance {mode_tag} 异步任务 (`{model}`)...")

    try:
        resp = requests.post(tasks_url, headers=headers, json=payload_v2, timeout=25)

        # 兼容回退：部分早期 Seedance 1.0 接入点要求使用文本末尾 "--rs 720p --rt 16:9 --dur 5" 参数格式
        if resp.status_code == 400:
            inline_text = f"{base_text} --rs {resolution} --rt {aspect_ratio} --dur {int(duration_sec)}"
            fallback_items: List[Dict[str, Any]] = [{"type": "text", "text": inline_text}]
            if data_uri:
                fallback_items.append(
                    {"type": "image_url", "image_url": {"url": data_uri}}
                )
            payload_v1 = {
                "model": model.strip(),
                "content": fallback_items,
            }
            resp = requests.post(tasks_url, headers=headers, json=payload_v1, timeout=25)

        if resp.status_code not in (200, 201):
            raw_err = resp.text[:240]
            if "NotFound" in raw_err or "ModelNotOpen" in raw_err or resp.status_code == 404:
                return (
                    None,
                    f"模型未开通或型号不匹配 (`{model}`)：请在火山方舟「开通管理」确认已开通该模型，并在左侧选择「手动输入模型号」粘贴火山后台显示的准确模型 ID 或 ep-xxxx 接入点。（原始返回：{raw_err}）",
                )
            if resp.status_code == 401:
                return None, f"火山方舟 API Key 鉴权失败 (401)：请检查复制的 ARK API Key 是否完整正确。"
            return (
                None,
                f"Seedance 任务提交失败 (HTTP {resp.status_code}): {raw_err}",
            )

        resp_data = resp.json()
        task_id = str(resp_data.get("id") or resp_data.get("task_id") or "").strip()
        if not task_id:
            return None, f"未获取到任务 ID：{resp.text[:200]}"
    except Exception as exc:
        return None, f"请求火山方舟网关异常：{exc}"

    # 轮询异步生成进度（Seedance 生成一段 5 秒视频通常约 25~90 秒）
    poll_url = f"{tasks_url}/{task_id}"
    poll_headers = {"Authorization": f"Bearer {api_key.strip()}"}
    t_start = time.time()

    for attempt in range(75):
        time.sleep(2.5)
        elapsed = int(time.time() - t_start)
        try:
            pr = requests.get(poll_url, headers=poll_headers, timeout=18)
            if pr.status_code != 200:
                continue
            tdata = pr.json()
            status = str(tdata.get("status", "")).lower()

            if progress_cb and attempt % 2 == 0:
                state_cn = {
                    "queued": "排队调度中",
                    "running": "GPU 渲染生成中",
                    "processing": "渲染处理中",
                }.get(status, status)
                progress_cb(f"Seedance 任务 `{task_id[-8:]}` {state_cn}（已等待 {elapsed}s）...")

            if status == "succeeded":
                video_url = _extract_video_url_from_task(tdata)
                if not video_url:
                    return None, f"任务已完成但未解析到 video_url: {str(tdata)[:200]}"

                if progress_cb:
                    progress_cb("Seedance 视频生成完毕，正在下载高清 MP4 片段至本地...")
                vr = requests.get(video_url, timeout=45)
                if vr.status_code == 200 and len(vr.content) > 10000:
                    save_dir.mkdir(parents=True, exist_ok=True)
                    stamp = datetime.now().strftime("%H%M%S_%f")[:10]
                    out_mp4 = save_dir / f"{filename_prefix}_{stamp}.mp4"
                    out_mp4.write_bytes(vr.content)
                    return (
                        str(out_mp4),
                        f"Seedance 生成成功（耗时 {elapsed}s，模型 `{model}`）",
                    )
                return None, f"下载生成的视频文件失败 (HTTP {vr.status_code})"

            if status in ("failed", "canceled", "cancelled", "expired"):
                err_obj = tdata.get("error") or {}
                err_msg = (
                    err_obj.get("message", str(err_obj))
                    if isinstance(err_obj, dict)
                    else str(err_obj)
                )
                return None, f"Seedance 生成失败 ({status}): {err_msg}"
        except Exception:
            continue

    return None, "Seedance 异步生成等待超时（超过 185 秒），请稍后重试或选用 fast/lite 模型"
