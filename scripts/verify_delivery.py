from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REQUIRED_FILES = [
    "document.json",
    "plan.json",
    "cases.json",
    "quality_review.json",
    "dispatch.json",
    "results.json",
    "analyses.json",
    "summary.json",
    "report.md",
    "workflow_trace.json",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Verify the delivery artifacts of a workflow run.")
    parser.add_argument("--artifacts-root", type=Path, default=Path("artifacts"), help="Root directory containing workflow runs.")
    parser.add_argument("--artifact-dir", type=Path, default=None, help="Specific workflow artifact directory to verify.")
    return parser


def find_latest_run_dir(root: Path) -> Path:
    # 自动选择最新的一次运行，方便快速验收。
    candidates = [path for path in root.glob("wf-*") if path.is_dir()]
    if not candidates:
        raise FileNotFoundError(f"No workflow run directory found under: {root}")
    return max(candidates, key=lambda item: item.stat().st_mtime)


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    args = build_parser().parse_args()
    artifact_dir = args.artifact_dir or find_latest_run_dir(args.artifacts_root)

    if not artifact_dir.exists():
        raise FileNotFoundError(f"Artifact directory not found: {artifact_dir}")

    missing = [name for name in REQUIRED_FILES if not (artifact_dir / name).exists()]
    if missing:
        print(f"[FAIL] Missing files: {', '.join(missing)}")
        return 1

    summary_path = artifact_dir / "summary.json"
    report_path = artifact_dir / "report.md"
    trace_path = artifact_dir / "workflow_trace.json"

    summary = load_json(summary_path)
    trace = load_json(trace_path)
    report_text = report_path.read_text(encoding="utf-8")

    issues: list[str] = []
    if summary.get("trace_status") != "passed":
        issues.append(f"trace_status is {summary.get('trace_status')!r}")
    if int(summary.get("trace_steps", 0)) <= 0:
        issues.append("trace_steps is empty")
    if trace.get("status") != "passed":
        issues.append(f"workflow_trace.status is {trace.get('status')!r}")
    if "质量评审" not in report_text:
        issues.append("report.md missing 质量评审 section")
    if "流程追踪" not in report_text:
        issues.append("report.md missing 流程追踪 section")

    report_path_in_summary = summary.get("report_path", "")
    if report_path_in_summary and Path(report_path_in_summary).name != report_path.name:
        issues.append(f"summary.report_path mismatch: {report_path_in_summary}")

    if issues:
        print("[FAIL] Delivery verification failed:")
        for item in issues:
            print(f" - {item}")
        return 1

    print(f"[OK] Verified artifact dir: {artifact_dir}")
    print(f"[OK] Run ID: {summary.get('run_id', '')}")
    print(f"[OK] Trace status: {summary.get('trace_status', '')}")
    print(f"[OK] Report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
