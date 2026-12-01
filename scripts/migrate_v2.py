# -*- coding: utf-8 -*-
"""Read-only V2 compatibility check; writes require explicit flags."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HUB_DIR = PROJECT_ROOT / "ai-live-hub"
ENV_LOCAL = PROJECT_ROOT / "env.local.bat"


def _set_studio_flag(enabled: bool) -> None:
    if not ENV_LOCAL.is_file():
        raise FileNotFoundError(
            f"{ENV_LOCAL} is missing; create the user-local settings file before enabling V2 Studio"
        )
    raw = ENV_LOCAL.read_bytes()
    text = raw.decode("utf-8-sig")
    newline = "\r\n" if b"\r\n" in raw else "\n"
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    setting = f'set "UL_ENABLE_STUDIO_V2={1 if enabled else 0}"'
    pattern = re.compile(r'^\s*set\s+"?UL_ENABLE_STUDIO_V2=', re.IGNORECASE)
    matches = [index for index, line in enumerate(lines) if pattern.match(line)]
    if matches:
        lines[matches[0]] = setting
        for index in reversed(matches[1:]):
            del lines[index]
    else:
        if lines and not lines[-1]:
            lines.pop()
        lines.append(setting)
    content = newline.join(lines) + newline
    ENV_LOCAL.write_bytes(content.encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="V2 Studio read-only check; enable writes explicitly"
    )
    parser.add_argument(
        "--build-manifest",
        action="store_true",
        help="write ai-live-hub/assets_manifest.json",
    )
    mount = parser.add_mutually_exclusive_group()
    mount.add_argument(
        "--mount-studio",
        action="store_true",
        help="set UL_ENABLE_STUDIO_V2=1 in env.local.bat",
    )
    mount.add_argument(
        "--unmount-studio",
        action="store_true",
        help="set UL_ENABLE_STUDIO_V2=0 in env.local.bat",
    )
    args = parser.parse_args()

    if not HUB_DIR.is_dir():
        raise FileNotFoundError(f"Hub directory not found: {HUB_DIR}")
    if args.mount_studio and not (HUB_DIR / "static" / "studio_v2.html").is_file():
        raise FileNotFoundError("V2 Studio page is missing; mount configuration was not changed")
    if (args.mount_studio or args.unmount_studio) and not ENV_LOCAL.is_file():
        raise FileNotFoundError(
            f"{ENV_LOCAL} is missing; create the user-local settings file before changing the mount"
        )
    previous_dont_write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        sys.path.insert(0, str(HUB_DIR))
        from core.asset_unifier import AssetUnifier
    finally:
        sys.dont_write_bytecode = previous_dont_write_bytecode

    assets = AssetUnifier(PROJECT_ROOT)
    duplicates = assets.scan_duplicates()
    manifest = assets.build_manifest()
    print("=== V2 只读体检 ===")
    print(f"知识库文档: {len(manifest['kb_docs'])}，背景视频: {len(manifest['bg_videos'])}")
    print(
        f"重复文件: {duplicates['duplicate_count']}，"
        f"可释放空间: {duplicates['reclaimable_kb']} KB"
    )
    if args.build_manifest:
        print(f"清单已写入: {assets.write_manifest(manifest)}")
    else:
        print("清单未写入；如需生成请显式传入 --build-manifest。")
    if args.mount_studio:
        _set_studio_flag(True)
        print(f"V2 Studio 已启用；重启 Hub 后访问 http://127.0.0.1:28910/studio")
    elif args.unmount_studio:
        _set_studio_flag(False)
        print("V2 Studio 已停用；重启 Hub 后生效。")
    else:
        print("未修改挂载配置；如需启用请显式传入 --mount-studio。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
