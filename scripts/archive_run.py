from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_KEEP_FILES = [
    "summary.json",
    "report.md",
    "workflow_trace.json",
    "quality_review.json",
    "defect_candidates.json",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Archive selected workflow artifacts for long-term retention.")
    parser.add_argument("--artifact-dir", type=Path, required=True, help="Workflow artifact directory to archive.")
    parser.add_argument("--archive-root", type=Path, default=Path("artifacts/archive"), help="Root directory for archived runs.")
    parser.add_argument("--project-id", type=str, default="default", help="Project id used as archive namespace.")
    parser.add_argument("--keep-file", action="append", default=None, help="Artifact file to archive. Can be repeated.")
    return parser


def load_summary(artifact_dir: Path) -> dict[str, Any]:
    summary_path = artifact_dir / "summary.json"
    if not summary_path.exists():
        return {}
    # 归档脚本统一按 UTF-8-SIG 读取，兼容带 BOM 的 JSON。
    return json.loads(summary_path.read_text(encoding="utf-8-sig"))


def archive_run(artifact_dir: Path, archive_root: Path, project_id: str, keep_files: list[str] | None = None) -> Path:
    if not artifact_dir.exists():
        raise FileNotFoundError(f"Artifact directory not found: {artifact_dir}")

    summary = load_summary(artifact_dir)
    run_id = str(summary.get("run_id") or artifact_dir.name)
    archive_dir = archive_root / project_id / run_id
    archive_dir.mkdir(parents=True, exist_ok=True)

    copied_files: list[str] = []
    for file_name in keep_files or DEFAULT_KEEP_FILES:
        source = artifact_dir / file_name
        if source.exists() and source.is_file():
            shutil.copy2(source, archive_dir / file_name)
            copied_files.append(file_name)

    manifest = {
        "project_id": project_id,
        "run_id": run_id,
        "source_artifact_dir": str(artifact_dir),
        "archive_dir": str(archive_dir),
        "archived_at": datetime.now(timezone.utc).isoformat(),
        "copied_files": copied_files,
        "summary": {
            "source_name": summary.get("source_name", ""),
            "total": summary.get("total", 0),
            "passed": summary.get("passed", 0),
            "failed": summary.get("failed", 0),
            "blocked": summary.get("blocked", 0),
            "pass_rate": summary.get("pass_rate", 0),
            "trace_status": summary.get("trace_status", ""),
        },
    }
    (archive_dir / "archive_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return archive_dir


def main() -> int:
    args = build_parser().parse_args()
    keep_files = args.keep_file or DEFAULT_KEEP_FILES
    archive_dir = archive_run(args.artifact_dir, args.archive_root, args.project_id, keep_files)
    print(f"[OK] Archived run to: {archive_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
