"""
内置多领域示例图文模板库 (Multi-Topic Demo Templates - v2.0)
提供 3 套不同场景的测试文稿与高清工程示意图，支持网页端一键切换体验。
"""

from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw

from render_service import _load_chinese_font

SAMPLE_EMBEDDED = """智能嵌入式温控监测系统设计方案
一、系统感知采集层：系统采用高精度温湿度传感器与光照采集模块，通过标准总线实时获取环境多维物理参数，具备抗干扰能力强、采样功耗低的特点。
二、MCU核心控制层：主控芯片基于高性能32位微控制器构建，内置实时滤波算法与阈值状态机，能够毫秒级完成异常判断与PWM调速控制策略计算。
三、多端联动与可视化输出：设备通过无线通信模块将运行日志实时同步至监控看板，在超限场景下自动触发蜂鸣报警与散热风机联动，实现闭环无人值守监控。"""

SAMPLE_AI_AGENT = """大模型智能体技术演进与应用
一、从对话走向自主行动：传统大模型仅限于被动文本问答交互，智能体具备目标拆解与环境感知能力，能够独立规划完成复杂多步软件工程任务。
二、记忆与规划核心架构：依托短期上下文与长期向量知识库，自动将复杂任务拆分为可执行子步骤，并在受阻时动态反思修正执行策略。
三、外部工具链协同调用：支持无缝接入代码解释器与网页检索接口，实时获取最新外部动态数据，打通从意图理解到真实系统操作的完整闭环。
四、重塑软件工程生产力：显著降低自动化办公与全栈原型开发门槛，赋能个人开发者高效构建智能应用，引领新一代人机协同开发范式。"""

SAMPLE_CAMPUS_PRODUCT = """校园智能错题本与学习规划助手
一、拍照秒级识别归档：支持手机拍照自动框选试卷错题并抹除手写笔迹，精准识别数学公式与图文排版，告别繁琐低效的手抄整理过程。
二、知识图谱薄弱点诊断：结合大模型深度分析错因与关联考点，自动定位高频易错知识盲区，为每位学生生成可视化的学科能力雷达图。
三、个性化举一反三推送：基于艾宾浩斯遗忘曲线定时推送同类变式巩固题，考前一键导出专属定制复习讲义，让期末备考复习事半功倍。"""

DEMO_TEMPLATES: Dict[str, Dict[str, object]] = {
    "embedded": {
        "name": "🔧 嵌入式温控系统（附 3 张架构配图）",
        "text": SAMPLE_EMBEDDED,
        "with_images": True,
    },
    "ai_agent": {
        "name": "🤖 AI 智能体前沿科普（4 幕科技风）",
        "text": SAMPLE_AI_AGENT,
        "with_images": False,
    },
    "product": {
        "name": "🚀 校园创新产品路演（3 幕种草风）",
        "text": SAMPLE_CAMPUS_PRODUCT,
        "with_images": False,
    },
}


def ensure_demo_images(target_dir: Path) -> List[str]:
    """自动绘制 3 张高清工程示意图 PNG，供测试图文智能匹配使用"""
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


def get_demo_bundle(base_dir: Path, template_key: str = "embedded") -> Dict[str, object]:
    tpl = DEMO_TEMPLATES.get(template_key, DEMO_TEMPLATES["embedded"])
    imgs: List[str] = []
    if tpl.get("with_images"):
        imgs = ensure_demo_images(base_dir / "data" / "demo_images")
    return {"text": tpl["text"], "images": imgs}
