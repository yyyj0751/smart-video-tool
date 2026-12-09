"""
数据持久层 (Data Access Layer)
负责基于 SQLite 存储历史项目、分镜脚本 JSON 及任务状态流转。
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "projects.db"


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """初始化项目数据库表结构"""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                theme TEXT NOT NULL DEFAULT 'tech_blue',
                aspect_ratio TEXT NOT NULL DEFAULT '16:9',
                voice TEXT NOT NULL DEFAULT 'zh-CN-XiaoxiaoNeural',
                storyboard_json TEXT NOT NULL,
                video_path TEXT DEFAULT '',
                srt_path TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'DRAFT',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_project(
    title: str,
    raw_text: str,
    storyboard: List[Dict[str, Any]],
    theme: str = "tech_blue",
    aspect_ratio: str = "16:9",
    voice: str = "zh-CN-XiaoxiaoNeural",
    project_id: Optional[int] = None,
    status: str = "DRAFT",
    video_path: str = "",
    srt_path: str = "",
) -> int:
    """新建或更新演示视频项目，返回 project_id"""
    init_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sb_json = json.dumps(storyboard, ensure_ascii=False, indent=2)

    with get_connection() as conn:
        if project_id is not None:
            conn.execute(
                """
                UPDATE projects
                SET title = ?, raw_text = ?, theme = ?, aspect_ratio = ?,
                    voice = ?, storyboard_json = ?, status = ?,
                    video_path = CASE WHEN ? != '' THEN ? ELSE video_path END,
                    srt_path = CASE WHEN ? != '' THEN ? ELSE srt_path END,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    title,
                    raw_text,
                    theme,
                    aspect_ratio,
                    voice,
                    sb_json,
                    status,
                    video_path,
                    video_path,
                    srt_path,
                    srt_path,
                    now,
                    project_id,
                ),
            )
            conn.commit()
            return project_id
        else:
            cursor = conn.execute(
                """
                INSERT INTO projects (
                    title, raw_text, theme, aspect_ratio, voice,
                    storyboard_json, video_path, srt_path, status,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title,
                    raw_text,
                    theme,
                    aspect_ratio,
                    voice,
                    sb_json,
                    video_path,
                    srt_path,
                    status,
                    now,
                    now,
                ),
            )
            conn.commit()
            return int(cursor.lastrowid)


def update_project_status(
    project_id: int,
    status: str,
    video_path: str = "",
    srt_path: str = "",
) -> None:
    """更新任务状态机（DRAFT -> RENDERING -> COMPLETED / FAILED）"""
    init_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE projects
            SET status = ?,
                video_path = CASE WHEN ? != '' THEN ? ELSE video_path END,
                srt_path = CASE WHEN ? != '' THEN ? ELSE srt_path END,
                updated_at = ?
            WHERE id = ?
            """,
            (status, video_path, video_path, srt_path, srt_path, now, project_id),
        )
        conn.commit()


def list_projects(limit: int = 20) -> List[Dict[str, Any]]:
    """获取最近的历史项目列表"""
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM projects ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["storyboard"] = json.loads(item["storyboard_json"])
            except Exception:
                item["storyboard"] = []
            result.append(item)
        return result


def get_project(project_id: int) -> Optional[Dict[str, Any]]:
    """按 ID 查询单个项目详情"""
    init_db()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if not row:
            return None
        item = dict(row)
        try:
            item["storyboard"] = json.loads(item["storyboard_json"])
        except Exception:
            item["storyboard"] = []
        return item


def delete_project(project_id: int) -> None:
    """删除指定历史项目"""
    init_db()
    with get_connection() as conn:
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
