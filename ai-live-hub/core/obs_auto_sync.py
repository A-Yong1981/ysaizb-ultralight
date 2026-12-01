# -*- coding: utf-8 -*-
"""Preset metadata that maps V2 choices to the existing OBS profile manager."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict


@dataclass(frozen=True)
class PlatformVideoPreset:
    key: str
    label: str
    width: int
    height: int
    obs_profile: str
    obs_scene: str
    orientation: str
    fps: int = 25


PLATFORM_PRESETS: Dict[str, PlatformVideoPreset] = {
    "douyin_portrait": PlatformVideoPreset(
        "douyin_portrait", "抖音竖屏 (720×1280)", 720, 1280,
        "Douyin_720x1280", "抖音竖屏", "portrait",
    ),
    "douyin_landscape": PlatformVideoPreset(
        "douyin_landscape", "抖音横屏 (1296×1080)", 1296, 1080,
        "Douyin_1296x1080", "抖音横屏", "landscape",
    ),
    "bilibili_landscape": PlatformVideoPreset(
        "bilibili_landscape", "B站横屏 (1920×1080)", 1920, 1080,
        "Bilibili_1920x1080", "B站横屏", "landscape",
    ),
    "bilibili_portrait": PlatformVideoPreset(
        "bilibili_portrait", "B站竖屏 (720×1280)", 720, 1280,
        "Bilibili_720x1280", "B站竖屏", "portrait",
    ),
    "channels_portrait": PlatformVideoPreset(
        "channels_portrait", "视频号竖屏 (720×1280)", 720, 1280,
        "WeChat_720x1280", "视频号竖屏", "portrait",
    ),
    "channels_landscape": PlatformVideoPreset(
        "channels_landscape", "视频号横屏 (1280×720)", 1280, 720,
        "WeChat_1280x720", "视频号横屏", "landscape",
    ),
    "tiktok_portrait": PlatformVideoPreset(
        "tiktok_portrait", "TikTok竖屏 (720×1280)", 720, 1280,
        "TikTok_720x1280", "TikTok竖屏", "portrait",
    ),
    "tiktok_landscape": PlatformVideoPreset(
        "tiktok_landscape", "TikTok横屏 (1280×720)", 1280, 720,
        "TikTok_1280x720", "TikTok横屏", "landscape",
    ),
    "youtube_landscape": PlatformVideoPreset(
        "youtube_landscape", "YouTube横屏 (1280×720)", 1280, 720,
        "YouTube_1280x720", "YouTube横屏", "landscape",
    ),
    "youtube_portrait": PlatformVideoPreset(
        "youtube_portrait", "YouTube竖屏 (720×1280)", 720, 1280,
        "YouTube_720x1280", "YouTube竖屏", "portrait",
    ),
}


def preset_payload(preset: PlatformVideoPreset) -> Dict[str, object]:
    return asdict(preset)
