# -*- coding: utf-8 -*-
"""
多平台弹幕/礼物/进房统一插件架构
- 将抖音、B站、视频号、TikTok、YouTube 抽象为统一 PlatformAdapter
- 所有事件标准化为 LiveEvent，交给中枢聚合调度
- 内置 MockPlatformAdapter，便于离线压测与演示
"""
from __future__ import annotations

import asyncio
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
from typing import Any, Awaitable, Callable, Dict, List, Optional


@dataclass
class LiveEvent:
    platform: str
    event_type: str  # danmaku | gift | enter | like | follow
    user_id: str
    nickname: str
    content: str = ""
    gift_name: str = ""
    gift_value: float = 0.0
    gift_num: int = 1
    timestamp: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


EventCallback = Callable[[LiveEvent], Awaitable[None]]


class PlatformAdapter(ABC):
    platform_name: str = "base"

    def __init__(self, room_id: str, on_event: EventCallback):
        self.room_id = room_id
        self.on_event = on_event
        self.running = False

    @abstractmethod
    async def start(self) -> None:
        ...

    @abstractmethod
    async def stop(self) -> None:
        ...


class MockPlatformAdapter(PlatformAdapter):
    """离线演示与压力测试适配器：周期性生成逼真的弹幕/进房/礼物事件。"""

    platform_name = "mock"

    SAMPLE_EVENTS = [
        ("enter", "u1001", "荆州老张", "", "", 0.0),
        ("danmaku", "u1001", "荆州老张", "主播晚上好，4060Ti配什么CPU性价比高？", "", 0.0),
        ("gift", "u2002", "楚风铁粉", "送出 墨镜×1", "墨镜", 19.9),
        ("danmaku", "u3003", "爱听三国的王叔", "今天讲诸葛亮还是讲AI防骗呀？", "", 0.0),
        ("danmaku", "u1001", "荆州老张", "上次你推荐的装机单我配好了，真稳！", "", 0.0),
    ]

    def __init__(self, room_id: str, on_event: EventCallback, interval_sec: float = 6.0):
        super().__init__(room_id, on_event)
        self.interval_sec = interval_sec
        self._task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        if self.running:
            return
        self.running = True
        self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        idx = 0
        while self.running:
            ev_type, uid, nick, content, gift_name, gift_val = self.SAMPLE_EVENTS[
                idx % len(self.SAMPLE_EVENTS)
            ]
            idx += 1
            await self.on_event(
                LiveEvent(
                    platform="mock",
                    event_type=ev_type,
                    user_id=uid,
                    nickname=nick,
                    content=content,
                    gift_name=gift_name,
                    gift_value=gift_val,
                )
            )
            await asyncio.sleep(self.interval_sec + random.uniform(-1.0, 1.5))

    async def stop(self) -> None:
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


class PlatformHub:
    """多平台适配器注册与生命周期总控。"""

    def __init__(self):
        self._adapters: Dict[str, PlatformAdapter] = {}

    def register(self, key: str, adapter: PlatformAdapter) -> None:
        self._adapters[key] = adapter

    async def start_adapter(self, key: str) -> None:
        if key in self._adapters:
            await self._adapters[key].start()

    async def stop_adapter(self, key: str) -> None:
        if key in self._adapters:
            await self._adapters[key].stop()

    def status(self) -> List[Dict[str, Any]]:
        return [
            {
                "key": key,
                "platform": ad.platform_name,
                "room_id": ad.room_id,
                "running": ad.running,
            }
            for key, ad in self._adapters.items()
        ]
