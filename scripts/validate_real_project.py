from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


REQUIRED_PROJECT_FIELDS = [
    "project_id",
    "project_name",
    "input",
    "output_dir",
    "executor",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate real project onboarding config.")
    parser.add_argument("--project-config", type=Path, required=True, help="Project config JSON.")
    parser.add_argument("--allow-template", action="store_true", help="Allow placeholder values in template files.")
    return parser


def load_json(path: Path) -> Any:
    # 真实项目文档常见 UTF-8 BOM，这里统一兼容读取。
    return json.loads(path.read_text(encoding="utf-8-sig"))


def add_issue(issues: list[str], message: str) -> None:
    issues.append(f"[ERROR] {message}")


def add_warning(warnings: list[str], message: str) -> None:
    warnings.append(f"[WARN] {message}")


def validate_path(path_text: str, field: str, issues: list[str], warnings: list[str], allow_template: bool) -> Path:
    path = Path(path_text)
    if not path.exists():
        message = f"{field} path not found: {path}"
        if allow_template:
            add_warning(warnings, message)
        else:
            add_issue(issues, message)
    return path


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


def validate_project_config(config_path: Path, allow_template: bool) -> tuple[list[str], list[str]]:
    issues: list[str] = []
    warnings: list[str] = []
    config = load_json(config_path)

    for field in REQUIRED_PROJECT_FIELDS:
        if not config.get(field):
            add_issue(issues, f"project config missing required field: {field}")

    if config.get("input"):
        validate_path(str(config["input"]), "input", issues, warnings, allow_template)
    if config.get("executor_config"):
        executor_config_path = validate_path(str(config["executor_config"]), "executor_config", issues, warnings, allow_template)
        if executor_config_path.exists():
            validate_executor_config(executor_config_path, issues, warnings, allow_template)
    if config.get("failure_rules"):
        validate_path(str(config["failure_rules"]), "failure_rules", issues, warnings, allow_template)
    if config.get("history_defects"):
        history_path = validate_path(str(config["history_defects"]), "history_defects", issues, warnings, allow_template)
        if history_path.exists():
            validate_history_defects(history_path, issues, warnings)
    if config.get("report_profile"):
        validate_path(str(config["report_profile"]), "report_profile", issues, warnings, allow_template)

    archive = config.get("archive", {})
    if archive.get("enabled") and not archive.get("archive_root"):
        add_issue(issues, "archive.enabled is true but archive_root is empty")

    if config.get("executor") not in {"simulated", "command"}:
        add_issue(issues, f"unsupported executor: {config.get('executor')}")

    return issues, warnings


def validate_executor_config(config_path: Path, issues: list[str], warnings: list[str], allow_template: bool) -> None:
    config = load_json(config_path)
    command = config.get("default_command")
    if not isinstance(command, list) or not command:
        add_issue(issues, f"default_command must be a non-empty list: {config_path}")
        return

    command_text = " ".join(str(item) for item in command)
    if "{case_id}" not in command_text:
        add_warning(warnings, f"default_command does not pass case_id placeholder: {config_path}")
    if "{artifact_path}" not in command_text:
        add_warning(warnings, f"default_command does not pass artifact_path placeholder: {config_path}")

    for index, part in enumerate(command):
        if not isinstance(part, str):
            add_issue(issues, f"default_command[{index}] must be string: {config_path}")

    env_path = extract_arg_value(command, "--env")
    if env_path:
        environment_path = validate_path(env_path, "api environment", issues, warnings, allow_template)
        if environment_path.exists():
            validate_api_environment(environment_path, issues, warnings, allow_template, extract_arg_value(command, "--profile"))

    case_data_path = extract_arg_value(command, "--case-data")
    if case_data_path:
        validate_path(case_data_path, "case data", issues, warnings, allow_template)

    request_templates_path = extract_arg_value(command, "--request-templates")
    if request_templates_path:
        validate_path(request_templates_path, "request templates", issues, warnings, allow_template)


def extract_arg_value(command: list[Any], flag: str) -> str | None:
    parts = [str(item) for item in command]
    if flag not in parts:
        return None
    index = parts.index(flag)
    if index + 1 >= len(parts):
        return None
    return parts[index + 1]


def validate_api_environment(
    path: Path,
    issues: list[str],
    warnings: list[str],
    allow_template: bool,
    selected_profile: str | None = None,
) -> None:
    data = load_json(path)
    profiles = data.get("profiles", {})
    if not profiles:
        add_issue(issues, f"api environment profiles is empty: {path}")

    active_profile = selected_profile or data.get("active_profile")
    if active_profile and active_profile not in profiles:
        add_issue(issues, f"active_profile not found in profiles: {active_profile}")

    endpoints = data.get("endpoints", {})
    if not endpoints:
        add_issue(issues, f"api environment endpoints is empty: {path}")

    profiles_to_check = {active_profile: profiles[active_profile]} if active_profile in profiles else profiles
    for profile_name, profile in profiles_to_check.items():
        base_url = str(profile.get("base_url", ""))
        if not base_url:
            add_issue(issues, f"profile {profile_name} missing base_url")
        if "example.com" in base_url:
            message = f"profile {profile_name} still uses example.com base_url"
            if allow_template:
                add_warning(warnings, message)
            else:
                add_issue(issues, message)
        for env_name in find_env_placeholders(profile):
            if not os.environ.get(env_name):
                message = f"profile {profile_name} references unset env var: {env_name}"
                if allow_template:
                    add_warning(warnings, message)
                else:
                    add_issue(issues, message)


def validate_history_defects(path: Path, issues: list[str], warnings: list[str]) -> None:
    data = load_json(path)
    if not isinstance(data, list):
        add_issue(issues, f"history defects must be a list: {path}")
        return

    required = {"defect_id", "title", "module", "root_cause", "log_keywords"}
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            add_issue(issues, f"history defect item must be object at index {index}: {path}")
            continue
        missing = sorted(required - set(item))
        if missing:
            add_warning(warnings, f"history defect {index} missing fields: {', '.join(missing)}")


def main() -> int:
    args = build_parser().parse_args()
    issues, warnings = validate_project_config(args.project_config, args.allow_template)

    for warning in warnings:
        print(warning)
    if issues:
        print("[FAIL] Real project config validation failed:")
        for issue in issues:
            print(issue)
        return 1

    print(f"[OK] Real project config validation passed: {args.project_config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
