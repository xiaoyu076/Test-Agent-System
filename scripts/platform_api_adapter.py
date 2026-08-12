from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SENSITIVE_KEYS = {"authorization", "auth_token", "password", "token", "webhook"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build dry-run request specs for real platform integrations.")
    parser.add_argument("--integration-config", type=Path, required=True, help="Platform integration config JSON.")
    parser.add_argument("--run-id", type=str, required=True, help="Workflow run id to integrate.")
    parser.add_argument("--allow-template", action="store_true", help="Allow example URLs and unset env vars in templates.")
    parser.add_argument("--emit-curl", action="store_true", help="Emit curl command templates for HTTP connectors.")
    return parser


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_env_value(value: str) -> tuple[str, bool]:
    # dry-run 只保留占位符，不把真实环境变量值写入任何产物。
    if value.startswith("${") and value.endswith("}"):
        env_name = value[2:-1]
        resolved = os.environ.get(env_name, "")
        return value, bool(resolved)
    return value, True


def mask_value(key: str, value: Any) -> Any:
    key_lower = key.lower()
    if any(name in key_lower for name in SENSITIVE_KEYS):
        if isinstance(value, str) and value:
            return "***"
    if key_lower == "url" and isinstance(value, str) and "webhook" in value.lower():
        return "***"
    if isinstance(value, dict):
        return {item_key: mask_value(item_key, item_value) for item_key, item_value in value.items()}
    if isinstance(value, list):
        return [mask_value(key, item) for item in value]
    return value


def render_template(value: Any, context: dict[str, Any]) -> Any:
    if isinstance(value, str):
        try:
            return value.format(**context)
        except KeyError:
            return value
    if isinstance(value, list):
        return [render_template(item, context) for item in value]
    if isinstance(value, dict):
        return {key: render_template(item, context) for key, item in value.items()}
    return value


def validate_config(config: dict[str, Any], allow_template: bool) -> tuple[list[str], list[str]]:
    issues: list[str] = []
    warnings: list[str] = []
    connectors = config.get("connectors", {})
    if not connectors:
        issues.append("connectors is empty")

    for name, connector in connectors.items():
        if not connector.get("enabled", False):
            continue
        for field in ["base_url", "endpoint", "webhook"]:
            value = str(connector.get(field, ""))
            if value and "example.com" in value:
                message = f"{name}.{field} still uses example.com"
                if allow_template:
                    warnings.append(message)
                else:
                    issues.append(message)
        for env_name in find_env_placeholders(connector):
            if not os.environ.get(env_name):
                message = f"{name} references unset env var: {env_name}"
                if allow_template:
                    warnings.append(message)
                else:
                    issues.append(message)
    return issues, warnings


def find_env_placeholders(value: Any) -> set[str]:
    placeholders: set[str] = set()
    if isinstance(value, dict):
        for item in value.values():
            placeholders.update(find_env_placeholders(item))
    elif isinstance(value, list):
        for item in value:
            placeholders.update(find_env_placeholders(item))
    elif isinstance(value, str):
        placeholders.update(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", value))
    return placeholders


def load_platform_payloads(config: dict[str, Any], run_id: str) -> dict[str, Any]:
    project_id = str(config.get("project_id", "default"))
    platform_root = Path(str(config.get("platform_output_root", "artifacts/platform"))) / project_id
    return {
        "issues": load_json(platform_root / f"{run_id}_issues.json"),
        "report_push": load_json(platform_root / f"{run_id}_report_push.json"),
        "trend": load_json(platform_root / "trend_dashboard.json"),
        "platform_root": platform_root,
    }


def issue_context(issue: dict[str, Any]) -> dict[str, Any]:
    context = dict(issue)
    context.setdefault("source", "")
    context.setdefault("root_cause", "")
    return context


def build_jira_requests(connector: dict[str, Any], issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    token, token_ready = resolve_env_value(str(connector.get("auth_token", "")))
    requests: list[dict[str, Any]] = []
    for issue in issues:
        mapping = connector.get("field_mapping", {})
        context = issue_context(issue)
        fields = {
            "project": {"key": connector.get("project_key", "")},
            "summary": issue.get(str(mapping.get("summary", "title")), issue.get("title", "")),
            "description": issue.get(str(mapping.get("description", "description")), ""),
            "issuetype": {"name": issue.get(str(mapping.get("issuetype", "issue_type")), "Bug")},
            "priority": {"name": issue.get(str(mapping.get("priority", "priority")), "medium")},
            "labels": render_template(mapping.get("labels", ["test-agent"]), context),
        }
        requests.append(
            build_http_request(
                name="jira",
                method="POST",
                url=str(connector.get("base_url", "")).rstrip("/") + str(connector.get("issue_endpoint", "/rest/api/2/issue")),
                headers={"Authorization": f"Bearer {token}" if token_ready else "${JIRA_TOKEN}", "Content-Type": "application/json"},
                body={"fields": fields},
            )
        )
    return requests


def build_zentao_requests(connector: dict[str, Any], issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    token, token_ready = resolve_env_value(str(connector.get("auth_token", "")))
    requests: list[dict[str, Any]] = []
    for issue in issues:
        mapping = connector.get("field_mapping", {})
        body = {
            "product": connector.get("product_id", ""),
            "title": issue.get(str(mapping.get("title", "title")), ""),
            "steps": issue.get(str(mapping.get("steps", "description")), ""),
            "severity": issue.get(str(mapping.get("severity", "priority")), "medium"),
            "openedBuild": issue.get(str(mapping.get("openedBuild", "run_id")), ""),
            "keywords": [issue.get("case_id", ""), issue.get("root_cause", "")],
        }
        requests.append(
            build_http_request(
                name="zentao",
                method="POST",
                url=str(connector.get("base_url", "")).rstrip("/") + str(connector.get("bug_endpoint", "/api.php/v1/bugs")),
                headers={"Token": token if token_ready else "${ZENTAO_TOKEN}", "Content-Type": "application/json"},
                body=body,
            )
        )
    return requests


def build_tapd_requests(connector: dict[str, Any], issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    token, token_ready = resolve_env_value(str(connector.get("auth_token", "")))
    requests: list[dict[str, Any]] = []
    for issue in issues:
        mapping = connector.get("field_mapping", {})
        body = {
            "workspace_id": connector.get("workspace_id", ""),
            "title": issue.get(str(mapping.get("title", "title")), ""),
            "description": issue.get(str(mapping.get("description", "description")), ""),
            "priority": issue.get(str(mapping.get("priority", "priority")), "medium"),
            "status": issue.get(str(mapping.get("status", "status")), "open"),
            "custom_field": {
                "case_id": issue.get("case_id", ""),
                "run_id": issue.get("run_id", ""),
                "root_cause": issue.get("root_cause", ""),
            },
        }
        requests.append(
            build_http_request(
                name="tapd",
                method="POST",
                url=str(connector.get("base_url", "")).rstrip("/") + str(connector.get("bug_endpoint", "/bugs")),
                headers={"Authorization": f"Bearer {token}" if token_ready else "${TAPD_TOKEN}", "Content-Type": "application/json"},
                body=body,
            )
        )
    return requests


def build_wecom_request(connector: dict[str, Any], report_push: dict[str, Any]) -> dict[str, Any]:
    webhook, ready = resolve_env_value(str(connector.get("webhook", "")))
    message = report_push.get("message", {})
    summary = message.get("summary", {})
    content = (
        f"### {message.get('title', '测试报告')}\n"
        f"> 运行: {report_push.get('run_id', '')}\n"
        f"> 通过率: {float(summary.get('pass_rate', 0)):.2%}\n"
        f"> 质量评分: {summary.get('quality_score', 'n/a')}\n"
        f"> 失败: {summary.get('failed', 0)}，阻塞: {summary.get('blocked', 0)}"
    )
    return build_http_request(
        name="wecom",
        method="POST",
        url=webhook if ready else "${WECOM_WEBHOOK}",
        headers={"Content-Type": "application/json"},
        body={"msgtype": "markdown", "markdown": {"content": content}},
    )


def build_feishu_request(connector: dict[str, Any], report_push: dict[str, Any]) -> dict[str, Any]:
    webhook, ready = resolve_env_value(str(connector.get("webhook", "")))
    message = report_push.get("message", {})
    summary = message.get("summary", {})
    body = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": message.get("title", "测试报告")}},
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": f"运行：{report_push.get('run_id', '')}"}},
                {"tag": "div", "text": {"tag": "lark_md", "content": f"通过率：{float(summary.get('pass_rate', 0)):.2%}"}},
                {"tag": "div", "text": {"tag": "lark_md", "content": f"质量评分：{summary.get('quality_score', 'n/a')}"}},
            ],
        },
    }
    return build_http_request(
        name="feishu",
        method="POST",
        url=webhook if ready else "${FEISHU_WEBHOOK}",
        headers={"Content-Type": "application/json"},
        body=body,
    )


def build_dashboard_request(connector: dict[str, Any], trend: dict[str, Any]) -> dict[str, Any]:
    token, token_ready = resolve_env_value(str(connector.get("auth_token", "")))
    return build_http_request(
        name="dashboard",
        method="POST",
        url=str(connector.get("endpoint", "")),
        headers={"Authorization": f"Bearer {token}" if token_ready else "${DASHBOARD_TOKEN}", "Content-Type": "application/json"},
        body=trend,
    )


def build_email_spec(connector: dict[str, Any], report_push: dict[str, Any]) -> dict[str, Any]:
    username, user_ready = resolve_env_value(str(connector.get("username", "")))
    password, password_ready = resolve_env_value(str(connector.get("password", "")))
    message = report_push.get("message", {})
    summary = message.get("summary", {})
    return {
        "connector": "email",
        "protocol": "smtp",
        "smtp_host": connector.get("smtp_host", ""),
        "smtp_port": connector.get("smtp_port", 465),
        "username": username if user_ready else "${SMTP_USER}",
        "password": password if password_ready else "${SMTP_PASSWORD}",
        "from": connector.get("from", ""),
        "to": connector.get("to", []),
        "subject": message.get("title", "测试报告"),
        "body": (
            f"运行: {report_push.get('run_id', '')}\n"
            f"通过率: {float(summary.get('pass_rate', 0)):.2%}\n"
            f"质量评分: {summary.get('quality_score', 'n/a')}\n"
            f"报告: {report_push.get('source_report', '')}\n"
        ),
    }


def build_http_request(name: str, method: str, url: str, headers: dict[str, Any], body: Any) -> dict[str, Any]:
    return {
        "connector": name,
        "method": method,
        "url": url,
        "headers": headers,
        "body": body,
    }


def build_curl(request: dict[str, Any]) -> str:
    parts = ["curl", "-X", request.get("method", "POST")]
    for key, value in request.get("headers", {}).items():
        parts.extend(["-H", f"{key}: {value}"])
    parts.extend(["-d", json.dumps(request.get("body", {}), ensure_ascii=False)])
    parts.append(request.get("url", ""))
    return " ".join(f"'{part}'" if " " in str(part) else str(part) for part in parts)


def build_specs(config: dict[str, Any], payloads: dict[str, Any], emit_curl: bool) -> dict[str, Any]:
    connectors = config.get("connectors", {})
    issues = payloads["issues"]
    report_push = payloads["report_push"]
    trend = payloads["trend"]
    specs: dict[str, Any] = {
        "project_id": config.get("project_id", "default"),
        "run_id": report_push.get("run_id", ""),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "requests": defaultdict_list(),
        "email": [],
    }

    if connectors.get("jira", {}).get("enabled", False):
        specs["requests"]["jira"] = build_jira_requests(connectors["jira"], issues)
    if connectors.get("zentao", {}).get("enabled", False):
        specs["requests"]["zentao"] = build_zentao_requests(connectors["zentao"], issues)
    if connectors.get("tapd", {}).get("enabled", False):
        specs["requests"]["tapd"] = build_tapd_requests(connectors["tapd"], issues)
    if connectors.get("wecom", {}).get("enabled", False):
        specs["requests"]["wecom"] = [build_wecom_request(connectors["wecom"], report_push)]
    if connectors.get("feishu", {}).get("enabled", False):
        specs["requests"]["feishu"] = [build_feishu_request(connectors["feishu"], report_push)]
    if connectors.get("dashboard", {}).get("enabled", False):
        specs["requests"]["dashboard"] = [build_dashboard_request(connectors["dashboard"], trend)]
    if connectors.get("email", {}).get("enabled", False):
        specs["email"].append(build_email_spec(connectors["email"], report_push))

    if emit_curl:
        specs["curl"] = {
            name: [build_curl(item) for item in requests]
            for name, requests in specs["requests"].items()
        }
    return specs


def defaultdict_list() -> dict[str, list[dict[str, Any]]]:
    return {}


def sanitize_specs(specs: dict[str, Any]) -> dict[str, Any]:
    return mask_value("root", specs)


def main() -> int:
    args = build_parser().parse_args()
    config = load_json(args.integration_config)
    issues, warnings = validate_config(config, args.allow_template)
    for warning in warnings:
        print(f"[WARN] {warning}")
    if issues:
        print("[FAIL] Platform integration config validation failed:")
        for issue in issues:
            print(f" - {issue}")
        return 1

    payloads = load_platform_payloads(config, args.run_id)
    specs = build_specs(config, payloads, args.emit_curl)
    output_root = Path(str(config.get("integration_output_root", "artifacts/platform_integrations"))) / str(config.get("project_id", "default"))
    output_root.mkdir(parents=True, exist_ok=True)

    safe_path = output_root / f"{args.run_id}_request_specs.json"
    manifest_path = output_root / f"{args.run_id}_integration_manifest.json"
    write_json(safe_path, sanitize_specs(specs))

    request_count = sum(len(items) for items in specs.get("requests", {}).values())
    manifest = {
        "project_id": config.get("project_id", "default"),
        "run_id": args.run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "request_spec": str(safe_path),
        "request_count": request_count,
        "email_spec_count": len(specs.get("email", [])),
        "connectors": sorted(specs.get("requests", {}).keys()) + (["email"] if specs.get("email") else []),
        "dry_run": True,
        "note": "当前只生成脱敏后的真实平台请求规格，不直接发送请求，也不落真实 token。",
    }
    write_json(manifest_path, manifest)

    print(f"[OK] Platform integration request specs generated: {safe_path}")
    print(f"[OK] Request count: {request_count}")
    print(f"[OK] Email specs: {len(specs.get('email', []))}")
    print(f"[OK] Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
