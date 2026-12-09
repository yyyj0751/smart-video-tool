# 智能图文转演示短视频生成工具 (Smart Image-Text to Presentation Video Generator)

本项目为《软件工程》课程设计实现，采用 **Python 分层模块化架构**，实现了从「图文素材智能解析与配图匹配」到「可视化分镜微调与实时画面预览」，再到「神经网络语音合成、逐句动态字幕对齐及 H.264 MP4 短视频导出」的完整工程闭环。

---

## 一、 快速启动方法（零环境变量配置）

本项目已配置好独立 Python 虚拟环境（`.venv`）及内置音视频编码器，**双击项目根目录下的 `run.bat`** 即可自动启动网页端系统并在浏览器打开（默认地址：`http://localhost:8501`）。

### 三步出片体验：
1. **输入图文**：粘贴一段文章并上传几张配图（或直接点击右上角 **「⚡ 一键载入示例图文」**）。
2. **分镜微调**：点击「AI 智能解析图文并生成分镜脚本」，在下方可视化编辑器中可自由增删分镜、修改标题/要点/解说词、切换 **16:9 横屏 / 9:16 竖屏** 与 **3 套视觉主题**，右侧提供实时画面预览。
3. **合成导出**：点击「🚀 一键合成带配音与动态字幕的 MP4 短视频」，等待约 10~20 秒即可在线播放并下载 `.mp4` 视频与 `.srt` 字幕文件。

> **关于大模型 API Key（可选）**：
> - 系统默认开启 **「离线智能规则模式」**，不填任何 Key 也能解析任意文章并合成完整配音视频。
> - 如需接入云端大模型润色口播，可在左侧边栏切换为 **「智谱 AI (glm-4-flash)」**（前往 [智谱开放平台](https://open.bigmodel.cn/) 注册即可免费使用 `glm-4-flash` 模型）或 **DeepSeek / 通义千问**，填入 API Key 即可。

---

## 二、 软件工程分层架构说明（可直接用于课程报告）

系统遵循高内聚、低耦合的分层架构设计原则，划分为表现层、业务逻辑层与数据持久层：

| 层次 | 对应源码文件 | 核心职责与设计模式说明 |
| :--- | :--- | :--- |
| **表现层 (UI Layer)** | `app.py` | 基于 Streamlit 实现响应式 Web 工作台，管理用户会话状态、交互表单、实时预览及任务进度反馈 |
| **业务层 - 智能分镜** | `llm_service.py` | 封装多模型兼容客户端与 JSON 结构化解析器；采用**降级容错策略**（在线 LLM 异常时平滑切换离线规则分镜引擎）及图文关键词/时序智能匹配算法 |
| **业务层 - 语音时间轴** | `tts_service.py` | 异步调用 `edge-tts` 神经网络语音接口生成 MP3 口播，按语义标点切分动态字幕时间轴并导出标准 `.srt` 文件；内置无网静音 WAV 兜底保护 |
| **业务层 - 视频渲染引擎** | `render_service.py` | 采用**策略模式**配置多套视觉主题（`tech_blue` / `clean_light` / `warm_coral`）与横竖屏自适应版式，结合 Pillow 毛玻璃配图排版与 MoviePy 淡入淡出转场合成 MP4 |
| **数据层 (DAO Layer)** | `db_service.py` | 基于 SQLite 关系型数据库持久化项目草稿、分镜 JSON、视频路径及任务状态机（`DRAFT` $\rightarrow$ `RENDERING` $\rightarrow$ `COMPLETED` / `FAILED`） |
| **测试与示例辅助** | `demo_assets.py` | 自动构建测试文本与多维高清示意图，支持端到端回归测试与一键演示 |

---

## 三、 核心流程图与数据库表结构（报告绘图参考）

### 1. 系统业务时序图 (Mermaid)
```mermaid
sequenceDiagram
    actor User as 用户
    participant UI as Web表现层 (app.py)
    participant LLM as 智能分镜服务 (llm_service)
    participant DB as SQLite数据层 (db_service)
    participant TTS as 语音字幕服务 (tts_service)
    participant Render as 视频渲染引擎 (render_service)

    User->>UI: 输入图文素材 & 选择主题/音色
    UI->>LLM: 请求解析图文并自动匹配配图
    LLM-->>UI: 返回结构化分镜脚本 JSON
    UI->>DB: 保存项目草稿 (状态: DRAFT)
    User->>UI: 微调分镜文案/配图 & 实时预览画面
    User->>UI: 点击“一键合成短视频”
    UI->>DB: 更新任务状态为 RENDERING
    UI->>Render: 启动多幕视频合成流水线
    loop 遍历每一幕分镜
        Render->>TTS: 合成口播音频并计算逐句字幕时长
        TTS-->>Render: 返回 MP3 音频与分句时间轴
        Render->>Render: Pillow 绘制主题卡片与同步字幕帧
    end
    Render->>Render: MoviePy 拼接音轨、转场并编码 H.264 MP4
    Render-->>UI: 返回 MP4 视频与 SRT 字幕路径
    UI->>DB: 更新任务状态为 COMPLETED
    UI-->>User: 在线播放视频并提供一键下载
```

### 2. SQLite 数据库 `projects` 表结构
| 字段名 | 类型 | 约束 | 说明 |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | 项目唯一主键 ID |
| `title` | `TEXT` | `NOT NULL` | 演示短视频总标题 |
| `raw_text` | `TEXT` | `NOT NULL` | 用户输入的原始文章内容 |
| `theme` | `TEXT` | `NOT NULL` | 选用的视觉主题标识 |
| `aspect_ratio` | `TEXT` | `NOT NULL` | 视频画面比例 (`16:9` 或 `9:16`) |
| `voice` | `TEXT` | `NOT NULL` | TTS 配音音色编码 |
| `storyboard_json` | `TEXT` | `NOT NULL` | 结构化分镜脚本 JSON 字符串 |
| `video_path` | `TEXT` | `DEFAULT ''` | 生成的 MP4 视频文件存储路径 |
| `srt_path` | `TEXT` | `DEFAULT ''` | 生成的 SRT 字幕文件存储路径 |
| `status` | `TEXT` | `NOT NULL` | 任务状态 (`DRAFT` / `RENDERING` / `COMPLETED` / `FAILED`) |
| `created_at` | `TEXT` | `NOT NULL` | 项目创建时间 |
| `updated_at` | `TEXT` | `NOT NULL` | 最后更新时间 |
