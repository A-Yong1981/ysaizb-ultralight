# -*- coding: utf-8 -*-
"""
统一资产中心与冗余清理模块
- 扫描根目录 `知识库/` 与 `ai-live-hub/kb_data/`、`bg_media/` 的重复文件（基于 SHA256）
- 生成统一的 `assets_manifest.json`，将人设、知识库、横竖屏背景、动作素材一站式关联
- 处理导播台拖拽上传（自动识别 .md/.txt/.docx 进知识库，.mp4 进背景或动作库）
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List


class AssetUnifier:
    """管理项目内知识库、背景视频、动作视频的单一真源。"""

    def __init__(self, project_root: str | Path):
        self.project_root = Path(project_root).resolve()
        self.hub_dir = self.project_root / "ai-live-hub"
        self.legacy_kb_dir = self.project_root / "知识库"
        self.kb_dir = self.hub_dir / "kb_data"
        self.bg_dir = self.hub_dir / "bg_media"
        self.action_dir = self.hub_dir / "action_media"
        self.manifest_path = self.hub_dir / "assets_manifest.json"

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    def scan_duplicates(self) -> Dict[str, Any]:
        """扫描 `知识库/` 与 `ai-live-hub/` 之间的重复资产，默认只读不删除。"""
        hub_hashes: Dict[str, str] = {}
        for folder in (self.kb_dir, self.bg_dir):
            if folder.exists():
                for f in folder.rglob("*"):
                    if f.is_file():
                        hub_hashes[self._sha256(f)] = str(f.relative_to(self.project_root))

        duplicates: List[Dict[str, str]] = []
        unique_legacy: List[str] = []
        total_reclaimable_bytes = 0

        if self.legacy_kb_dir.exists():
            for f in self.legacy_kb_dir.rglob("*"):
                if not f.is_file():
                    continue
                digest = self._sha256(f)
                rel = str(f.relative_to(self.project_root))
                if digest in hub_hashes:
                    duplicates.append({
                        "legacy_file": rel,
                        "canonical_file": hub_hashes[digest],
                        "size_bytes": f.stat().st_size,
                    })
                    total_reclaimable_bytes += f.stat().st_size
                else:
                    unique_legacy.append(rel)

        return {
            "duplicate_count": len(duplicates),
            "reclaimable_kb": round(total_reclaimable_bytes / 1024, 1),
            "duplicates": duplicates,
            "unique_in_legacy": unique_legacy,
        }

    def build_manifest(self, write: bool = False) -> Dict[str, Any]:
        """Build a manifest; writing it to disk must be explicitly requested."""
        kb_files = sorted(
            str(p.relative_to(self.kb_dir)).replace("\\", "/")
            for p in self.kb_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".md", ".txt", ".docx"}
        ) if self.kb_dir.exists() else []

        bg_videos = sorted(
            p.name for p in self.bg_dir.glob("*.mp4")
        ) if self.bg_dir.exists() else []

        avatars: Dict[str, List[str]] = {}
        if self.action_dir.exists():
            for d in sorted(self.action_dir.iterdir()):
                if d.is_dir():
                    avatars[d.name] = sorted(p.stem for p in d.glob("act_*.mp4"))

        manifest = {
            "kb_docs": kb_files,
            "bg_videos": bg_videos,
            "avatar_actions": avatars,
        }
        if write:
            self.write_manifest(manifest)
        return manifest

    def write_manifest(self, manifest: Dict[str, Any] | None = None) -> Path:
        """Atomically persist the manifest when explicitly requested."""
        data = manifest if manifest is not None else self.build_manifest()
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=".assets_manifest.", suffix=".tmp", dir=self.manifest_path.parent
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, self.manifest_path)
        finally:
            temp_path.unlink(missing_ok=True)
        return self.manifest_path

    def kb_target_path(self, filename: str, sub_folder: str = "") -> Path:
        """Resolve an upload destination and reject any path outside kb_data."""
        if not filename or "\x00" in filename:
            raise ValueError("文件名无效")
        if "/" in filename or "\\" in filename:
            raise ValueError("上传文件名不能包含目录路径")
        safe_name = Path(filename).name
        if safe_name in ("", ".", ".."):
            raise ValueError("文件名无效")
        sub_path = Path(sub_folder) if sub_folder else Path()
        if sub_path.is_absolute() or sub_path.drive or any(part == ".." for part in sub_path.parts):
            raise ValueError("知识库子目录不能使用绝对路径或 ..")
        root = self.kb_dir.resolve()
        target = (root / sub_path / safe_name).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError("上传目录必须位于知识库目录内") from exc
        return target

    def route_uploaded_file(
        self,
        filename: str,
        raw_bytes: bytes,
        category: str = "kb",
        sub_folder: str = "",
        confirm_overwrite: bool = False,
        max_upload_bytes: int = 3 * 1024 * 1024,
    ) -> Dict[str, Any]:
        """Validate and atomically save a KB upload; other asset types use existing APIs."""
        if category != "kb":
            raise ValueError("V2 资产上传仅接收知识库文件；背景和动作请使用现有上传接口")
        if Path(filename).suffix.lower() not in {".md", ".markdown", ".txt"}:
            raise ValueError("知识库仅支持 .md、.markdown、.txt")
        if len(raw_bytes) > max_upload_bytes:
            raise ValueError(f"文件超过 {max_upload_bytes} 字节")
        target_path = self.kb_target_path(filename, sub_folder)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        if target_path.exists() and not confirm_overwrite:
            raise FileExistsError(f"同名文件已存在，需明确确认覆盖: {target_path.name}")

        fd, temp_name = tempfile.mkstemp(prefix=".upload.", suffix=".tmp", dir=target_path.parent)
        temp_path = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw_bytes)
                stream.flush()
                os.fsync(stream.fileno())
            if confirm_overwrite:
                os.replace(temp_path, target_path)
            else:
                # Hard-link creation is atomic and refuses to replace an existing target.
                os.link(temp_path, target_path)
        finally:
            temp_path.unlink(missing_ok=True)
        manifest = self.build_manifest()
        return {
            "ok": True,
            "category": "kb",
            "saved_path": str(target_path.relative_to(self.project_root)),
            "size_bytes": len(raw_bytes),
            "manifest_summary": {
                "kb_count": len(manifest["kb_docs"]),
                "bg_count": len(manifest["bg_videos"]),
            },
        }
