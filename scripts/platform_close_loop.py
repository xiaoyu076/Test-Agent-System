from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare platform closure artifacts from workflow runs.")
    parser.add_argument("--platform-config", type=Path, required=True, help="Platform config JSON.")
    parser.add_argument("--artifact-dir", type=Path, default=None, help="Specific workflow artifact dir to sync.")
    parser.add_argument("--run-id", type=str, default=None, help="Specific run id to sync if artifact-dir is omitted.")
    parser.add_argument("--include-history", action="store_true", help="Scan historical summaries for trend data.")
    return parser


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Platform config not found: {path}")
    return load_json(path)


def resolve_latest_artifact_dir(project_id: str, artifacts_root: Path) -> Path:
    project_root = artifacts_root / "projects" / project_id
    candidates = [path for path in project_root.glob("wf-*") if path.is_dir()]
    if not candidates:
        candidates = [path for path in artifacts_root.glob("wf-*") if path.is_dir()]
    if not candidates:
        raise FileNotFoundError(f"No workflow artifact dir found under: {artifacts_root}")
    return max(candidates, key=lambda item: item.stat().st_mtime)


def load_run_bundle(artifact_dir: Path) -> dict[str, Any]:
    summary = load_json(artifact_dir / "summary.json")
    report_path = artifact_dir / "report.md"
    report_text = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
    analyses = load_json(artifact_dir / "analyses.json") if (artifact_dir / "analyses.json").exists() else []
    candidates = load_json(artifact_dir / "defect_candidates.json") if (artifact_dir / "defect_candidates.json").exists() else []
    trace = load_json(artifact_dir / "workflow_trace.json") if (artifact_dir / "workflow_trace.json").exists() else {}
    quality_review = load_json(artifact_dir / "quality_review.json") if (artifact_dir / "quality_review.json").exists() else {}
    return {
        "summary": summary,
        "report_text": report_text,
        "analyses": analyses,
        "candidates": candidates,
        "trace": trace,
        "quality_review": quality_review,
    }


def build_issue_payloads(bundle: dict[str, Any], config: dict[str, Any], artifact_dir: Path) -> list[dict[str, Any]]:
    summary = bundle["summary"]
    analyses = bundle["analyses"]
    candidates = bundle["candidates"]
    issue_cfg = config.get("issue_tracker", {})
    issue_type = issue_cfg.get("issue_type", "bug")
    default_priority = issue_cfg.get("default_priority", "medium")
    default_status = issue_cfg.get("default_status", "open")

    payloads: list[dict[str, Any]] = []
    for item in analyses:
        payloads.append(
            {
                "project_id": config.get("project_id", "default"),
                "run_id": summary.get("run_id", artifact_dir.name),
                "source": "analysis",
                "tracker": issue_cfg.get("name", "local_issue_queue"),
                "issue_type": issue_type,
                "priority": default_priority,
                "status": default_status,
                "title": item.get("summary") or f"{item.get('case_id', '')} failure",
                "description": item.get("defect_attribution", ""),
                "regression_suggestion": item.get("regression_suggestion", ""),
                "case_id": item.get("case_id", ""),
                "root_cause": item.get("root_cause", ""),
                "confidence": item.get("confidence", 0),
                "evidence": item.get("similar_defects", []),
            }
        )

    for item in candidates:
        payloads.append(
            {
                "project_id": config.get("project_id", "default"),
                "run_id": summary.get("run_id", artifact_dir.name),
                "source": "candidate",
                "tracker": issue_cfg.get("name", "local_issue_queue"),
                "issue_type": issue_type,
                "priority": default_priority,
                "status": "candidate",
                "title": item.get("title", ""),
                "description": item.get("trigger_reason", ""),
                "regression_suggestion": item.get("suggested_history_defect", {}).get("regression_advice", ""),
                "case_id": ",".join(item.get("affected_case_ids", [])),
                "root_cause": item.get("root_cause", ""),
                "confidence": item.get("confidence", 0),
                "evidence": item.get("sample_logs", []),
            }
        )

    return payloads


def build_report_push(bundle: dict[str, Any], config: dict[str, Any], artifact_dir: Path) -> dict[str, Any]:
    summary = bundle["summary"]
    trace = bundle["trace"]
    report_text = bundle["report_text"]
    channels = config.get("report_channels", [])
    return {
        "project_id": config.get("project_id", "default"),
        "run_id": summary.get("run_id", artifact_dir.name),
        "source_report": str(artifact_dir / "report.md"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "channels": channels,
        "message": {
            "title": f"{config.get('project_name', config.get('project_id', 'default'))} 测试报告",
            "summary": {
                "total": summary.get("total", 0),
                "passed": summary.get("passed", 0),
                "failed": summary.get("failed", 0),
                "blocked": summary.get("blocked", 0),
                "pass_rate": summary.get("pass_rate", 0),
                "quality_score": summary.get("quality_score", "n/a"),
                "quality_grade": summary.get("quality_grade", "n/a"),
                "candidate_count": summary.get("candidate_count", len(bundle["candidates"])),
                "trace_status": summary.get("trace_status", trace.get("status", "")),
            },
            "highlights": [
                f"质量评分: {summary.get('quality_score', 'n/a')}",
                f"质量等级: {summary.get('quality_grade', 'n/a')}",
                f"候选缺陷数: {summary.get('candidate_count', len(bundle['candidates']))}",
                f"追踪状态: {trace.get('status', summary.get('trace_status', 'unknown'))}",
            ],
            "report_excerpt": report_text[:1200],
        },
    }


def collect_summaries(root: Path) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for summary_path in root.rglob("summary.json"):
        try:
            summary = load_json(summary_path)
            summary["__path"] = str(summary_path)
            summaries.append(summary)
        except Exception:
            continue
    return summaries


def build_trend_data(summaries: list[dict[str, Any]], config: dict[str, Any], current_run_id: str) -> dict[str, Any]:
    summaries = deduplicate_summaries([item for item in summaries if str(item.get("run_id", ""))])
    summaries.sort(key=lambda item: item.get("run_id", ""))

    total_runs = len(summaries)
    pass_rates = [float(item.get("pass_rate", 0)) for item in summaries]
    quality_scores = [float(item.get("quality_score", 0)) for item in summaries if item.get("quality_score") is not None]
    trace_status_counter = Counter(str(item.get("trace_status", "unknown")) for item in summaries)
    candidate_total = sum(int(item.get("candidate_count", 0)) for item in summaries)
    failure_total = sum(int(item.get("failed", 0)) + int(item.get("blocked", 0)) for item in summaries)
    recent_runs = summaries[-10:]

    trend_by_run = []
    for item in recent_runs:
        trend_by_run.append(
            {
                "run_id": item.get("run_id", ""),
                "pass_rate": item.get("pass_rate", 0),
                "quality_score": item.get("quality_score", 0),
                "candidate_count": item.get("candidate_count", 0),
                "trace_status": item.get("trace_status", ""),
                "total": item.get("total", 0),
                "failed": item.get("failed", 0),
                "blocked": item.get("blocked", 0),
            }
        )

    by_source = Counter(str(item.get("source_name", "unknown")) for item in summaries)
    return {
        "project_id": config.get("project_id", "default"),
        "current_run_id": current_run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_count": total_runs,
        "pass_rate_avg": round(sum(pass_rates) / len(pass_rates), 4) if pass_rates else 0,
        "quality_score_avg": round(sum(quality_scores) / len(quality_scores), 2) if quality_scores else 0,
        "failure_total": failure_total,
        "candidate_total": candidate_total,
        "trace_status_counter": dict(trace_status_counter),
        "source_counter": dict(by_source),
        "trend_by_run": trend_by_run,
    }


def deduplicate_summaries(summaries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # 同一次运行可能同时存在于活动目录和归档目录，趋势统计按 run_id 去重。
    by_run_id: dict[str, dict[str, Any]] = {}
    for item in summaries:
        run_id = str(item.get("run_id", ""))
        existing = by_run_id.get(run_id)
        if existing is None or summary_completeness_score(item) >= summary_completeness_score(existing):
            by_run_id[run_id] = item
    return list(by_run_id.values())


def summary_completeness_score(item: dict[str, Any]) -> int:
    score = 0
    for field in ["quality_score", "quality_grade", "candidate_count", "trace_status", "report_path"]:
        if item.get(field) not in {None, ""}:
            score += 1
    return score


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = sorted({key for row in rows for key in row.keys()})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_markdown(path: Path, payloads: list[dict[str, Any]], report_push: dict[str, Any], trend_data: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("# 平台闭环结果")
    lines.append("")
    lines.append(f"- 项目：`{report_push['project_id']}`")
    lines.append(f"- 当前运行：`{report_push['run_id']}`")
    lines.append(f"- 总运行数：`{trend_data['run_count']}`")
    lines.append(f"- 平均通过率：`{trend_data['pass_rate_avg']:.2%}`")
    lines.append(f"- 平均质量评分：`{trend_data['quality_score_avg']}`")
    lines.append(f"- 失败总数：`{trend_data['failure_total']}`")
    lines.append(f"- 候选缺陷总数：`{trend_data['candidate_total']}`")
    lines.append("")
    lines.append("## 缺陷同步清单")
    if not payloads:
        lines.append("- 无待同步缺陷。")
    else:
        for item in payloads:
            lines.append(f"- [{item['source']}] {item['title']} -> {item['tracker']} / {item['issue_type']} / {item['status']}")
    lines.append("")
    lines.append("## 报告推送")
    for channel in report_push.get("channels", []):
        lines.append(f"- {channel.get('name', 'unknown')} ({channel.get('type', 'file')}): {channel.get('path', '')}")
    lines.append("")
    lines.append("## 趋势摘要")
    lines.append("| run_id | pass_rate | quality_score | candidate_count | trace_status |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in trend_data.get("trend_by_run", []):
        lines.append(
            f"| {item['run_id']} | {item['pass_rate']} | {item['quality_score']} | {item['candidate_count']} | {item['trace_status']} |"
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def write_report_channel(channel: dict[str, Any], report_push: dict[str, Any], trend_data: dict[str, Any], payloads: list[dict[str, Any]]) -> None:
    path = Path(channel.get("path", ""))
    if not path:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "report_push": report_push,
        "trend": trend_data,
        "issue_payload_count": len(payloads),
    }
    if path.suffix.lower() == ".md":
        lines = [
            f"# {report_push['message']['title']}",
            "",
            f"- 项目：`{report_push['project_id']}`",
            f"- 运行：`{report_push['run_id']}`",
            f"- 通过率：`{report_push['message']['summary']['pass_rate']:.2%}`",
            f"- 质量评分：`{report_push['message']['summary'].get('quality_score', 'n/a')}`",
            f"- 候选缺陷数：`{report_push['message']['summary'].get('candidate_count', 0)}`",
            f"- 追踪状态：`{report_push['message']['summary'].get('trace_status', '')}`",
            "",
            "## 重点摘要",
        ]
        for line in report_push["message"]["highlights"]:
            lines.append(f"- {line}")
        lines.append("")
        lines.append("## 趋势摘要")
        for item in trend_data.get("trend_by_run", [])[-5:]:
            lines.append(
                f"- {item['run_id']}: pass_rate={item['pass_rate']}, quality_score={item['quality_score']}, candidates={item['candidate_count']}"
            )
        path.write_text("\n".join(lines), encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def build_timeline(rows: list[dict[str, Any]], trend_data: dict[str, Any]) -> list[dict[str, Any]]:
    timeline: list[dict[str, Any]] = []
    for row in deduplicate_summaries(rows):
        timeline.append(
            {
                "run_id": row.get("run_id", ""),
                "source_name": row.get("source_name", ""),
                "pass_rate": row.get("pass_rate", 0),
                "quality_score": row.get("quality_score", 0),
                "candidate_count": row.get("candidate_count", 0),
                "trace_status": row.get("trace_status", ""),
            }
        )
    trend_data["timeline"] = timeline
    return timeline


def main() -> int:
    args = build_parser().parse_args()
    config = load_config(args.platform_config)
    artifacts_root = Path(config.get("artifacts_root", "artifacts"))
    output_root = Path(config.get("platform_output_root", "artifacts/platform"))
    output_root.mkdir(parents=True, exist_ok=True)

    artifact_dir = args.artifact_dir or resolve_latest_artifact_dir(str(config.get("project_id", "default")), artifacts_root)
    bundle = load_run_bundle(artifact_dir)
    payloads = build_issue_payloads(bundle, config, artifact_dir)
    report_push = build_report_push(bundle, config, artifact_dir)

    if args.include_history or config.get("trend", {}).get("include_active_runs", True):
        summaries = collect_summaries(artifacts_root)
    else:
        summaries = [bundle["summary"]]
    trend_data = build_trend_data(summaries, config, str(bundle["summary"].get("run_id", artifact_dir.name)))
    build_timeline(summaries, trend_data)

    current_output = output_root / str(config.get("project_id", "default"))
    current_output.mkdir(parents=True, exist_ok=True)

    issue_json = current_output / f"{bundle['summary'].get('run_id', artifact_dir.name)}_issues.json"
    report_json = current_output / f"{bundle['summary'].get('run_id', artifact_dir.name)}_report_push.json"
    trend_json = current_output / "trend_dashboard.json"
    trend_csv = current_output / "trend_dashboard.csv"
    trend_md = current_output / "trend_dashboard.md"
    write_csv(trend_csv, trend_data.get("trend_by_run", []))
    issue_json.write_text(json.dumps(payloads, ensure_ascii=False, indent=2), encoding="utf-8")
    report_json.write_text(json.dumps(report_push, ensure_ascii=False, indent=2), encoding="utf-8")
    trend_json.write_text(json.dumps(trend_data, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(trend_md, payloads, report_push, trend_data)
    for channel in config.get("report_channels", []):
        write_report_channel(channel, report_push, trend_data, payloads)

    manifest = {
        "project_id": config.get("project_id", "default"),
        "run_id": bundle["summary"].get("run_id", artifact_dir.name),
        "artifact_dir": str(artifact_dir),
        "output_dir": str(current_output),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files": {
            "issues": str(issue_json),
            "report_push": str(report_json),
            "trend_json": str(trend_json),
            "trend_csv": str(trend_csv),
            "trend_md": str(trend_md),
        },
        "counts": {
            "issue_payload_count": len(payloads),
            "run_count": trend_data.get("run_count", 0),
            "candidate_total": trend_data.get("candidate_total", 0),
            "failure_total": trend_data.get("failure_total", 0),
        },
    }
    (current_output / f"{bundle['summary'].get('run_id', artifact_dir.name)}_platform_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"[OK] Platform closure prepared for run: {bundle['summary'].get('run_id', artifact_dir.name)}")
    print(f"[OK] Issue payloads: {issue_json}")
    print(f"[OK] Report push manifest: {report_json}")
    print(f"[OK] Trend dashboard: {trend_json}")
    print(f"[OK] Trend markdown: {trend_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
