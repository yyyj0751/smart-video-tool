"""
内置示例图文生成器 (Demo Sample Generator)
用于一键生成测试文章与 3 张高清示意图，方便无素材时快速体验全链路效果。
"""

from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw

from render_service import _load_chinese_font

SAMPLE_ARTICLE = """智能嵌入式温控监测系统设计方案
一、系统感知采集层：系统采用高精度温湿度传感器与光照采集模块，通过标准总线实时获取环境多维物理参数，具备抗干扰能力强、采样功耗低的特点。
二、MCU核心控制层：主控芯片基于高性能32位微控制器构建，内置实时滤波算法与阈值状态机，能够毫秒级完成异常判断与PWM调速控制策略计算。
三、多端联动与可视化输出：设备通过无线通信模块将运行日志实时同步至监控看板，在超限场景下自动触发蜂鸣报警与散热风机联动，实现闭环无人值守监控。"""


def ensure_demo_images(target_dir: Path) -> List[str]:
    """自动绘制 3 张干净的工程示意图 PNG，供测试图文智能匹配使用"""
    target_dir.mkdir(parents=True, exist_ok=True)
    specs: List[Tuple[str, Tuple[int, int, int], str, str, List[str]]] = [
        (
            "01_传感器采集层.png",
            (14, 116, 144),
            "SENSOR LAYER",
            "多维传感器数据采集",
            ["温湿度实时采样", "I2C / ADC 总线通信", "低功耗硬件抗干扰"],
        ),
        (
            "02_MCU核心控制层.png",
            (67, 56, 202),
            "MCU CORE",
            "32位微控制器处理核心",
            ["滑动均值数字滤波", "多级阈值状态机", "PWM 闭环调速输出"],
        ),
        (
            "03_可视化监控联动.png",
            (15, 118, 110),
            "IOT DASHBOARD",
            "无线上传与终端告警联动",
            ["Wi-Fi / 串口遥测同步", "声光报警自动触发", "全天候无人值守运行"],
        ),
    ]

    paths: List[str] = []
    for filename, bg_rgb, badge, heading, tags in specs:
        fp = target_dir / filename
        if not fp.exists():
            img = Image.new("RGB", (800, 600), bg_rgb)
            draw = ImageDraw.Draw(img)
            # 装饰网格框
            draw.rounded_rectangle(
                (36, 36, 764, 564), radius=24, outline=(255, 255, 255), width=3
            )
            f_badge = _load_chinese_font(22, bold=True)
            f_head = _load_chinese_font(38, bold=True)
            f_tag = _load_chinese_font(26, bold=False)

            draw.rounded_rectangle((72, 76, 310, 122), radius=12, fill=(255, 255, 255))
            draw.text((92, 84), badge, font=f_badge, fill=bg_rgb)
            draw.text((72, 156), heading, font=f_head, fill=(255, 255, 255))

            y = 250
            for t in tags:
                draw.rounded_rectangle(
                    (72, y, 728, y + 68),
                    radius=14,
                    fill=(255, 255, 255),
                )
                draw.text((102, y + 16), f"●  {t}", font=f_tag, fill=(15, 23, 42))
                y += 92
            img.save(fp)
        paths.append(str(fp))
    return paths


def get_demo_bundle(base_dir: Path) -> Dict[str, object]:
    demo_dir = base_dir / "data" / "demo_images"
    imgs = ensure_demo_images(demo_dir)
    return {"text": SAMPLE_ARTICLE, "images": imgs}
