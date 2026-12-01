# -*- coding: utf-8 -*-
"""
观众长期记忆与直播复盘分析引擎 (SQLite)
- 记录老粉画像、互动频次、打赏等级、近期关注话题
- 为 LLM 实时生成精简的记忆注入 Prompt
- 下播自动生成高频提问、互动活跃度与未命中知识建议报告
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ViewerProfile:
    user_key: str
    platform: str
    user_id: str
    nickname: str
    visit_count: int = 1
    message_count: int = 0
    total_gift_value: float = 0.0
    vip_level: int = 0
    tags: List[str] = None
    last_topics: List[str] = None
    first_seen: float = 0.0
    last_seen: float = 0.0

    def __post_init__(self):
        if self.tags is None:
            self.tags = []
        if self.last_topics is None:
            self.last_topics = []


class ViewerMemoryStore:
    """线程安全的本地 SQLite 观众记忆与复盘存储。"""

    def __init__(self, db_path: str | Path = "data/viewer_memory.db", retention_days: int = 180):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.retention_days = max(1, int(retention_days))
        self._init_db()
        self.purge_expired()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=5.0)
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS viewers (
                    user_key TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    nickname TEXT NOT NULL,
                    visit_count INTEGER DEFAULT 1,
                    message_count INTEGER DEFAULT 0,
                    total_gift_value REAL DEFAULT 0.0,
                    vip_level INTEGER DEFAULT 0,
                    tags_json TEXT DEFAULT '[]',
                    last_topics_json TEXT DEFAULT '[]',
                    first_seen REAL NOT NULL,
                    last_seen REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    user_key TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    nickname TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    content TEXT DEFAULT '',
                    reply_text TEXT DEFAULT '',
                    emotion TEXT DEFAULT 'neutral',
                    action_triggered TEXT DEFAULT '',
                    gift_value REAL DEFAULT 0.0,
                    kb_hit INTEGER DEFAULT 0,
                    latency_ms INTEGER DEFAULT 0,
                    created_at REAL NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_interactions_session
                    ON interactions(session_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_interactions_user
                    ON interactions(user_key, created_at);
                """
            )

    def purge_expired(self, retention_days: Optional[int] = None) -> Dict[str, int]:
        """Delete old interaction records and profiles not seen within the retention window."""
        days = max(1, int(retention_days if retention_days is not None else self.retention_days))
        cutoff = time.time() - days * 24 * 60 * 60
        with self._lock, self._connect() as conn:
            interaction_count = conn.execute(
                "DELETE FROM interactions WHERE created_at < ?", (cutoff,)
            ).rowcount
            viewer_count = conn.execute(
                "DELETE FROM viewers WHERE last_seen < ?", (cutoff,)
            ).rowcount
        return {"interactions_deleted": interaction_count, "viewers_deleted": viewer_count}

    def delete_viewer(self, platform: str, user_id: str) -> Dict[str, int]:
        user_key = self.make_key(platform, user_id)
        with self._lock, self._connect() as conn:
            interaction_count = conn.execute(
                "DELETE FROM interactions WHERE user_key = ?", (user_key,)
            ).rowcount
            viewer_count = conn.execute(
                "DELETE FROM viewers WHERE user_key = ?", (user_key,)
            ).rowcount
        return {"interactions_deleted": interaction_count, "viewers_deleted": viewer_count}

    def clear(self) -> Dict[str, int]:
        with self._lock, self._connect() as conn:
            interaction_count = conn.execute("DELETE FROM interactions").rowcount
            viewer_count = conn.execute("DELETE FROM viewers").rowcount
        return {"interactions_deleted": interaction_count, "viewers_deleted": viewer_count}

    @staticmethod
    def make_key(platform: str, user_id: str) -> str:
        return f"{platform.lower().strip()}:{user_id.strip()}"

    @staticmethod
    def _calc_vip_level(gift_value: float, msg_count: int) -> int:
        if gift_value >= 500:
            return 3
        if gift_value >= 100 or msg_count >= 50:
            return 2
        if gift_value >= 10 or msg_count >= 10:
            return 1
        return 0

    def upsert_viewer(
        self,
        platform: str,
        user_id: str,
        nickname: str,
        is_enter: bool = False,
        is_message: bool = False,
        gift_value: float = 0.0,
        topic: Optional[str] = None,
        add_tags: Optional[List[str]] = None,
    ) -> ViewerProfile:
        now = time.time()
        user_key = self.make_key(platform, user_id)

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM viewers WHERE user_key = ?", (user_key,)
            ).fetchone()

            if row is None:
                tags = list(dict.fromkeys(add_tags or []))
                topics = [topic] if topic else []
                msg_cnt = 1 if is_message else 0
                vip = self._calc_vip_level(gift_value, msg_cnt)
                conn.execute(
                    """
                    INSERT INTO viewers (
                        user_key, platform, user_id, nickname,
                        visit_count, message_count, total_gift_value, vip_level,
                        tags_json, last_topics_json, first_seen, last_seen
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_key, platform, user_id, nickname,
                        1, msg_cnt, gift_value, vip,
                        json.dumps(tags, ensure_ascii=False),
                        json.dumps(topics, ensure_ascii=False),
                        now, now,
                    ),
                )
                return ViewerProfile(
                    user_key=user_key, platform=platform, user_id=user_id,
                    nickname=nickname, visit_count=1, message_count=msg_cnt,
                    total_gift_value=gift_value, vip_level=vip,
                    tags=tags, last_topics=topics, first_seen=now, last_seen=now,
                )

            visit_count = row["visit_count"] + (1 if is_enter and (now - row["last_seen"] > 600) else 0)
            msg_count = row["message_count"] + (1 if is_message else 0)
            total_gift = float(row["total_gift_value"]) + float(gift_value)
            vip = self._calc_vip_level(total_gift, msg_count)

            tags = json.loads(row["tags_json"] or "[]")
            if add_tags:
                for t in add_tags:
                    if t and t not in tags:
                        tags.append(t)
                tags = tags[-8:]

            topics = json.loads(row["last_topics_json"] or "[]")
            if topic:
                topics = [t for t in topics if t != topic]
                topics.append(topic[:40])
                topics = topics[-5:]

            conn.execute(
                """
                UPDATE viewers
                SET nickname = ?, visit_count = ?, message_count = ?,
                    total_gift_value = ?, vip_level = ?,
                    tags_json = ?, last_topics_json = ?, last_seen = ?
                WHERE user_key = ?
                """,
                (
                    nickname or row["nickname"], visit_count, msg_count,
                    total_gift, vip,
                    json.dumps(tags, ensure_ascii=False),
                    json.dumps(topics, ensure_ascii=False),
                    now, user_key,
                ),
            )
            return ViewerProfile(
                user_key=user_key, platform=platform, user_id=user_id,
                nickname=nickname or row["nickname"], visit_count=visit_count,
                message_count=msg_count, total_gift_value=total_gift,
                vip_level=vip, tags=tags, last_topics=topics,
                first_seen=row["first_seen"], last_seen=now,
            )

    def log_interaction(
        self,
        session_id: str,
        platform: str,
        user_id: str,
        nickname: str,
        event_type: str,
        content: str = "",
        reply_text: str = "",
        emotion: str = "neutral",
        action_triggered: str = "",
        gift_value: float = 0.0,
        kb_hit: bool = False,
        latency_ms: int = 0,
    ) -> None:
        user_key = self.make_key(platform, user_id)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO interactions (
                    session_id, user_key, platform, nickname, event_type,
                    content, reply_text, emotion, action_triggered,
                    gift_value, kb_hit, latency_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id, user_key, platform, nickname, event_type,
                    content, reply_text, emotion, action_triggered,
                    gift_value, 1 if kb_hit else 0, latency_ms, time.time(),
                ),
            )

    def get_viewer(self, platform: str, user_id: str) -> Optional[ViewerProfile]:
        user_key = self.make_key(platform, user_id)
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM viewers WHERE user_key = ?", (user_key,)
            ).fetchone()
            if not row:
                return None
            return ViewerProfile(
                user_key=row["user_key"],
                platform=row["platform"],
                user_id=row["user_id"],
                nickname=row["nickname"],
                visit_count=row["visit_count"],
                message_count=row["message_count"],
                total_gift_value=row["total_gift_value"],
                vip_level=row["vip_level"],
                tags=json.loads(row["tags_json"] or "[]"),
                last_topics=json.loads(row["last_topics_json"] or "[]"),
                first_seen=row["first_seen"],
                last_seen=row["last_seen"],
            )

    def build_memory_prompt(self, platform: str, user_id: str) -> str:
        """为 LLM 构造简洁的老粉上下文记忆片段，控制 Token 开销。"""
        profile = self.get_viewer(platform, user_id)
        if not profile:
            return "【观众画像】首次互动新朋友，请热情自然地欢迎并解答。"

        vip_names = {0: "普通观众", 1: "活跃老粉", 2: "铁杆VIP", 3: "榜一大哥/核心贵宾"}
        parts = [
            f"【观众画像】昵称：{profile.nickname}（{vip_names.get(profile.vip_level, '观众')}，"
            f"累计到访{profile.visit_count}次，发言{profile.message_count}条）"
        ]
        if profile.last_topics:
            parts.append(f"近期关注过：{'、'.join(profile.last_topics[-3:])}")
        if profile.tags:
            parts.append(f"特征标签：{'、'.join(profile.tags)}")
        parts.append("提示：自然衔接上次话题会显得更亲切，但不要生硬背诵数据。")
        return "；".join(parts)

    def list_top_viewers(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM viewers
                ORDER BY vip_level DESC, total_gift_value DESC, message_count DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["tags"] = json.loads(d.pop("tags_json", "[]") or "[]")
                d["last_topics"] = json.loads(d.pop("last_topics_json", "[]") or "[]")
                result.append(d)
            return result

    def generate_session_report(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """生成直播复盘报告（互动统计、平均响应耗时、知识库命中率、高频问题）。"""
        with self._lock, self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT * FROM interactions WHERE session_id = ?", (session_id,)
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM interactions ORDER BY created_at DESC LIMIT 1000"
                ).fetchall()

        total = len(rows)
        if total == 0:
            return {
                "session_id": session_id or "all_recent",
                "total_events": 0,
                "unique_viewers": 0,
                "total_gift_value": 0.0,
                "avg_latency_ms": 0,
                "kb_hit_rate": 0.0,
                "emotion_distribution": {},
                "top_questions": [],
                "kb_gap_suggestions": [],
            }

        unique_users = {r["user_key"] for r in rows}
        total_gift = sum(float(r["gift_value"] or 0.0) for r in rows)
        latencies = [int(r["latency_ms"]) for r in rows if r["latency_ms"]]
        danmaku_rows = [r for r in rows if r["event_type"] == "danmaku" and r["content"]]
        kb_hits = sum(1 for r in danmaku_rows if r["kb_hit"])

        emotions = Counter(r["emotion"] or "neutral" for r in rows)
        question_counter = Counter(r["content"].strip()[:40] for r in danmaku_rows)
        missed_questions = Counter(
            r["content"].strip()[:40] for r in danmaku_rows if not r["kb_hit"]
        )

        return {
            "session_id": session_id or "all_recent",
            "total_events": total,
            "unique_viewers": len(unique_users),
            "total_gift_value": round(total_gift, 2),
            "avg_latency_ms": round(sum(latencies) / len(latencies)) if latencies else 0,
            "kb_hit_rate": round(kb_hits / len(danmaku_rows), 3) if danmaku_rows else 0.0,
            "emotion_distribution": dict(emotions),
            "top_questions": [
                {"question": q, "count": c} for q, c in question_counter.most_common(10)
            ],
            "kb_gap_suggestions": [
                {"question": q, "count": c} for q, c in missed_questions.most_common(8)
            ],
        }
