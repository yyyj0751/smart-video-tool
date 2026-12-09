"""
语音合成与字幕时间轴业务层 (TTS & Subtitle Timeline Service)
调用微软 Edge 免费神经网络语音库 (edge-tts) 生成自然口播 MP3，
并按语义标点自动切分动态字幕时间轴，支持导出标准 .srt 字幕文件。
内置离线静音音频降级保护，确保无网环境下系统依然可完整合成视频。
"""

import asyncio
import concurrent.futures
import math
import re
import struct
import wave
from pathlib import Path
from typing import Any, Dict, List, Tuple

import edge_tts

VOICE_OPTIONS: Dict[str, str] = {
    "温柔科普女声（晓晓 - 推荐）": "zh-CN-XiaoxiaoNeural",
    "阳光解说男声（云希）": "zh-CN-YunxiNeural",
    "沉稳播音男声（云健）": "zh-CN-YunjianNeural",
    "活泼短视频女声（晓伊）": "zh-CN-XiaoyiNeural",
}


def split_narration_clauses(text: str, max_chars: int = 22) -> List[str]:
    """将一段口播词按标点拆分为适合单行展示的短字幕片段"""
    clean = re.sub(r"\s+", " ", text.strip())
    if not clean:
        return ["演示讲解"]

    raw_parts = [
        p.strip()
        for p in re.split(r"[。！？!?；;，,：:\n]+", clean)
        if p.strip()
    ]
    if not raw_parts:
        raw_parts = [clean]

    clauses: List[str] = []
    buffer = ""
    for part in raw_parts:
        # 超长单句二次切分
        while len(part) > max_chars:
            if buffer:
                clauses.append(buffer)
                buffer = ""
            clauses.append(part[:max_chars])
            part = part[max_chars:]

        if not buffer:
            buffer = part
        elif len(buffer) + 1 + len(part) <= max_chars and len(buffer) < 8:
            buffer = f"{buffer}，{part}"
        else:
            clauses.append(buffer)
            buffer = part

    if buffer:
        clauses.append(buffer)

    return clauses if clauses else [clean[:max_chars]]


async def _edge_tts_save_async(text: str, voice: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(out_path))


def _generate_fallback_wav(out_wav_path: Path, duration_sec: float) -> Path:
    """离线兜底：生成指定时长的轻柔静音 WAV 文件，防止断网答辩时报错"""
    sample_rate = 22050
    num_samples = int(sample_rate * duration_sec)
    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        # 极轻微底噪/静音帧
        silence_chunk = struct.pack("<h", 0) * sample_rate
        full_secs = num_samples // sample_rate
        rem_samples = num_samples % sample_rate
        for _ in range(full_secs):
            wf.writeframesraw(silence_chunk)
        if rem_samples > 0:
            wf.writeframesraw(struct.pack("<h", 0) * rem_samples)
    return out_wav_path


def _read_audio_duration(audio_path: Path) -> float:
    """读取音频文件精确时长（秒），兼容 MoviePy 1.x 与 2.x"""
    try:
        from moviepy import AudioFileClip
    except ImportError:
        from moviepy.editor import AudioFileClip  # type: ignore

    clip = AudioFileClip(str(audio_path))
    dur = float(clip.duration or 3.0)
    clip.close()
    return max(1.5, dur)


def synthesize_scene_audio(
    narration: str,
    voice: str,
    out_dir: Path,
    scene_index: int,
) -> Tuple[Path, float, List[Dict[str, Any]]]:
    """
    为单个分镜生成配音文件并计算逐句字幕时长。
    返回: (音频路径, 总时长秒数, 字幕片段列表 [{'text': ..., 'duration': ...}])
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_text = narration.strip() or f"第 {scene_index + 1} 页演示内容。"
    mp3_path = out_dir / f"scene_{scene_index + 1:02d}.mp3"

    audio_path = mp3_path
    try:
        # 在独立线程执行异步协程，避免与 Streamlit 事件循环冲突
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                asyncio.run, _edge_tts_save_async(clean_text, voice, mp3_path)
            )
            future.result(timeout=30)
        if not mp3_path.exists() or mp3_path.stat().st_size < 200:
            raise RuntimeError("生成的 MP3 文件为空")
        total_duration = _read_audio_duration(mp3_path)
    except Exception:
        # 断网或接口超时自动降级至离线 WAV
        est_duration = max(3.0, round(len(clean_text) / 4.2, 2))
        wav_path = out_dir / f"scene_{scene_index + 1:02d}_fallback.wav"
        audio_path = _generate_fallback_wav(wav_path, est_duration)
        total_duration = est_duration

    clauses = split_narration_clauses(clean_text)
    total_weight = sum(max(1, len(c)) for c in clauses)

    sub_segments: List[Dict[str, Any]] = []
    allocated = 0.0
    for i, clause in enumerate(clauses):
        if i == len(clauses) - 1:
            seg_dur = max(0.4, round(total_duration - allocated, 3))
        else:
            ratio = max(1, len(clause)) / total_weight
            seg_dur = max(0.4, round(total_duration * ratio, 3))
            allocated += seg_dur
        sub_segments.append({"text": clause, "duration": seg_dur})

    return audio_path, total_duration, sub_segments


def _format_srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - math.floor(seconds)) * 1000))
    if millis >= 1000:
        millis = 999
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def export_srt_file(
    timeline_entries: List[Dict[str, Any]], srt_path: Path
) -> Path:
    """根据全局时间轴列表生成标准 .srt 外挂字幕文件"""
    srt_path.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for idx, item in enumerate(timeline_entries, start=1):
        start_str = _format_srt_time(item["start"])
        end_str = _format_srt_time(item["end"])
        blocks.append(f"{idx}\n{start_str} --> {end_str}\n{item['text']}\n")
    srt_path.write_text("\n".join(blocks), encoding="utf-8")
    return srt_path
