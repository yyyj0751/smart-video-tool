"""
语音合成、字幕时间轴与背景配乐业务层 (TTS, Subtitle & Ambient BGM Service - v2.0)
1. 调用微软 Edge 神经网络语音库 (edge-tts) 生成多音色、可调语速的自然口播 MP3；
2. 按语义标点切分动态字幕时间轴，导出标准 .srt 字幕文件；
3. 内置基于 NumPy 的无版权环境轻音乐 (Ambient BGM) 合成器，混音后彻底告别干瘪朗读感。
"""

import asyncio
import concurrent.futures
import math
import re
import struct
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
import numpy as np

VOICE_OPTIONS: Dict[str, str] = {
    "温柔科普女声（晓晓 · 推荐）": "zh-CN-XiaoxiaoNeural",
    "阳光解说男声（云希 · 活力）": "zh-CN-YunxiNeural",
    "沉稳播音男声（云健 · 汇报）": "zh-CN-YunjianNeural",
    "俏皮短视频女声（晓伊 · 轻快）": "zh-CN-XiaoyiNeural",
}

SPEECH_RATES: Dict[str, str] = {
    "轻快短视频语速 (+10% · 推荐)": "+10%",
    "标准自然语速 (+0%)": "+0%",
    "高能快节奏 (+18%)": "+18%",
    "沉稳汇报慢速 (-8%)": "-8%",
}

BGM_OPTIONS: Dict[str, str] = {
    "tech_pulse": "轻柔科技律动（推荐 · 自动压低不抢人声）",
    "warm_ambient": "温暖舒缓和弦（适合学术汇报 / 科普）",
    "none": "纯净人声（不加背景音乐）",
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


async def _edge_tts_save_async(
    text: str, voice: str, rate: str, out_path: Path
) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_path))


def _generate_fallback_wav(out_wav_path: Path, duration_sec: float) -> Path:
    """离线兜底：生成指定时长的静音 WAV 文件，防止断网答辩时报错"""
    sample_rate = 22050
    num_samples = int(sample_rate * duration_sec)
    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        silence_chunk = struct.pack("<h", 0) * sample_rate
        full_secs = num_samples // sample_rate
        rem_samples = num_samples % sample_rate
        for _ in range(full_secs):
            wf.writeframesraw(silence_chunk)
        if rem_samples > 0:
            wf.writeframesraw(struct.pack("<h", 0) * rem_samples)
    return out_wav_path


def generate_ambient_bgm_wav(
    out_wav_path: Path,
    duration_sec: float,
    style_key: str = "tech_pulse",
    enable_sfx: bool = True,
    transition_times: Optional[List[float]] = None,
    pop_times: Optional[List[float]] = None,
) -> Optional[Path]:
    """
    使用 NumPy 向量化合成无版权环境背景音乐 (Ambient BGM) 与精准对齐的转场/弹出轻音效 (SFX)：
    自动控制低音量包络与首尾淡入淡出，彻底提升短视频精致度且绝不抢夺人声。
    """
    if style_key == "none" and not enable_sfx:
        return None
    if duration_sec <= 0.5:
        return None

    sample_rate = 22050
    total_samples = int(sample_rate * duration_sec)
    out_wav_path.parent.mkdir(parents=True, exist_ok=True)
    signal = np.zeros(total_samples, dtype=np.float32)

    if style_key != "none":
        chords = [
            [220.00, 261.63, 329.63, 392.00],
            [174.61, 220.00, 261.63, 329.63],
            [130.81, 196.00, 261.63, 329.63],
            [196.00, 246.94, 293.66, 392.00],
        ]
        bar_sec = 3.2 if style_key == "tech_pulse" else 4.5
        bar_samples = int(sample_rate * bar_sec)

        cursor = 0
        chord_idx = 0
        while cursor < total_samples:
            seg_len = min(bar_samples, total_samples - cursor)
            t = np.arange(seg_len, dtype=np.float32) / sample_rate
            freqs = chords[chord_idx % len(chords)]

            chord_wave = np.zeros(seg_len, dtype=np.float32)
            for f in freqs:
                chord_wave += np.sin(2.0 * np.pi * f * t) + 0.25 * np.sin(
                    2.0 * np.pi * (f * 2.0) * t
                )
            chord_wave /= len(freqs) * 1.25

            env = np.ones(seg_len, dtype=np.float32)
            fade_n = min(int(0.35 * sample_rate), seg_len // 3)
            if fade_n > 1:
                ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
                env[:fade_n] *= ramp
                env[-fade_n:] *= ramp[::-1]

            if style_key == "tech_pulse":
                pulse = 0.78 + 0.22 * np.sin(2.0 * np.pi * 1.5 * t)
                chord_wave *= pulse
                arp_freq = freqs[(chord_idx + 1) % len(freqs)] * 2.0
                arp_env = np.exp(-3.5 * (t % 0.8))
                chord_wave += 0.14 * np.sin(2.0 * np.pi * arp_freq * t) * arp_env

            signal[cursor : cursor + seg_len] = chord_wave * env * 0.072
            cursor += seg_len
            chord_idx += 1

        g_fade = min(int(1.2 * sample_rate), total_samples // 4)
        if g_fade > 1:
            signal[:g_fade] *= np.linspace(0.0, 1.0, g_fade, dtype=np.float32)
            signal[-g_fade:] *= np.linspace(1.0, 0.0, g_fade, dtype=np.float32)

    # 叠加清脆柔和的翻页水晶铃音与要点弹出气泡轻音效
    if enable_sfx:
        chime_len = int(0.42 * sample_rate)
        ct = np.arange(chime_len, dtype=np.float32) / sample_rate
        chime_wave = (
            0.6 * np.sin(2.0 * np.pi * 587.33 * ct)
            + 0.4 * np.sin(2.0 * np.pi * 880.00 * ct)
        ) * np.exp(-8.5 * ct)
        attack_n = min(int(0.012 * sample_rate), chime_len)
        if attack_n > 1:
            chime_wave[:attack_n] *= np.linspace(0.0, 1.0, attack_n, dtype=np.float32)

        for ts in transition_times or []:
            pos = int(ts * sample_rate)
            if 0 <= pos < total_samples - 10:
                end_p = min(total_samples, pos + chime_len)
                signal[pos:end_p] += chime_wave[: end_p - pos] * 0.095

        pop_len = int(0.11 * sample_rate)
        pt = np.arange(pop_len, dtype=np.float32) / sample_rate
        pop_freq = np.linspace(660.0, 990.0, pop_len, dtype=np.float32)
        pop_wave = np.sin(2.0 * np.pi * np.cumsum(pop_freq) / sample_rate) * np.exp(
            -26.0 * pt
        )
        for ps in pop_times or []:
            pos = int(ps * sample_rate)
            if 0 <= pos < total_samples - 10:
                end_p = min(total_samples, pos + pop_len)
                signal[pos:end_p] += pop_wave[: end_p - pos] * 0.055

    pcm = np.clip(signal * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(out_wav_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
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
    speech_rate: str = "+10%",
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
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                asyncio.run,
                _edge_tts_save_async(clean_text, voice, speech_rate, mp3_path),
            )
            future.result(timeout=32)
        if not mp3_path.exists() or mp3_path.stat().st_size < 200:
            raise RuntimeError("生成的 MP3 文件为空")
        total_duration = _read_audio_duration(mp3_path)
    except Exception:
        est_duration = max(3.0, round(len(clean_text) / 4.4, 2))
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
