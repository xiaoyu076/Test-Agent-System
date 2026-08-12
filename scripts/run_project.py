from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from archive_run import archive_run
from verify_delivery import REQUIRED_FILES, find_latest_run_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a configured test-agent project.")
    parser.add_argument("--project-config", type=Path, required=True, help="Path to project config JSON.")
    parser.add_argument("--dry-run", action="store_true", help="Only print resolved command and config summary.")
    return parser


def load_project_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Project config not found: {path}")
    # 项目配置统一按 UTF-8-SIG 读取，兼容真实项目里常见的 BOM 文件。
    return json.loads(path.read_text(encoding="utf-8-sig"))


def optional_arg(command: list[str], flag: str, value: str | None) -> None:
    if value:
        command.extend([flag, value])


def build_run_command(config: dict[str, Any]) -> list[str]:
    command = [
        sys.executable,
        "run.py",
        "--input",
        str(config.get("input", "samples/requirements.md")),
        "--output-dir",
        str(config.get("output_dir", "artifacts")),
        "--batch-size",
        str(config.get("batch_size", 4)),
        "--executor",
        str(config.get("executor", "simulated")),
    ]
    optional_arg(command, "--executor-config", config.get("executor_config"))
    optional_arg(command, "--failure-rules", config.get("failure_rules"))
    optional_arg(command, "--history-defects", config.get("history_defects"))
    optional_arg(command, "--report-profile", config.get("report_profile"))
    return command


def resolve_artifact_dir(config: dict[str, Any]) -> Path:
    output_dir = Path(str(config.get("output_dir", "artifacts")))
    return find_latest_run_dir(output_dir)


def verify_artifact_dir(artifact_dir: Path) -> list[str]:
    issues: list[str] = []
    missing = [name for name in REQUIRED_FILES if not (artifact_dir / name).exists()]
    if missing:
        issues.append(f"缺少核心产物: {', '.join(missing)}")

    summary_path = artifact_dir / "summary.json"
    trace_path = artifact_dir / "workflow_trace.json"
    report_path = artifact_dir / "report.md"
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
        if summary.get("trace_status") != "passed":
            issues.append(f"流程状态不是 passed: {summary.get('trace_status')}")
    if trace_path.exists():
        trace = json.loads(trace_path.read_text(encoding="utf-8-sig"))
        if trace.get("status") != "passed":
            issues.append(f"追踪文件状态不是 passed: {trace.get('status')}")
    if report_path.exists():
        report_text = report_path.read_text(encoding="utf-8")
        if "质量评审" not in report_text:
            issues.append("报告缺少质量评审章节")
        if "流程追踪" not in report_text:
            issues.append("报告缺少流程追踪章节")
    return issues


def main() -> int:
    args = build_parser().parse_args()
    config = load_project_config(args.project_config)
    command = build_run_command(config)

    print(f"[INFO] Project: {config.get('project_name', config.get('project_id', 'unknown'))}", flush=True)
    print(f"[INFO] Command: {' '.join(command)}", flush=True)
    if args.dry_run:
        return 0

    # 统一入口负责启动主流程，让 CI、本地和定时任务使用同一套参数模板。
    completed = subprocess.run(command, check=False, text=True, encoding="utf-8")
    if completed.returncode != 0:
        return completed.returncode

    artifact_dir = resolve_artifact_dir(config)
    print(f"[INFO] Latest artifact dir: {artifact_dir}")

    if config.get("verify_after_run", True):
        issues = verify_artifact_dir(artifact_dir)
        if issues:
            print("[FAIL] Project verification failed:")
            for issue in issues:
                print(f" - {issue}")
            return 1
        print("[OK] Project verification passed")

    archive_config = config.get("archive", {})
    if archive_config.get("enabled", False):
        archive_dir = archive_run(
            artifact_dir=artifact_dir,
            archive_root=Path(str(archive_config.get("archive_root", "artifacts/archive"))),
            project_id=str(config.get("project_id", "default")),
            keep_files=list(archive_config.get("keep_files", [])) or None,
        )
        print(f"[OK] Archived run to: {archive_dir}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
