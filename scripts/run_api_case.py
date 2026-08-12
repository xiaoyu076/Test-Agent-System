from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, List, Tuple


DEFAULT_ENVIRONMENT: Dict[str, Any] = {
    "active_profile": "mock",
    "profiles": {
        "mock": {
            "base_url": "mock://local",
            "timeout_seconds": 5,
            "headers": {"Content-Type": "application/json"},
            "token": "",
            "hooks": {"setup": [], "teardown": []},
        }
    },
    "endpoints": {
        "createOrder": {"method": "POST", "path": "/orders"},
        "submitPayment": {"method": "POST", "path": "/payments"},
        "queryPaymentStatus": {"method": "GET", "path": "/payments/{payment_id}"},
    },
}

DEFAULT_CASE_DATA: Dict[str, Any] = {
    "defaults": {
        "payload": {"amount": 100, "user_token": "valid-token"},
        "assertions": {"expected_status_range": [200, 299]},
    },
    "case_types": {},
    "modules": {},
}

DEFAULT_REQUEST_TEMPLATES: Dict[str, Any] = {
    "defaults": {"headers": {}, "query": {}, "path_params": {}},
    "case_types": {},
    "modules": {},
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one generated API test case and emit structured evidence.")
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--module", required=True)
    parser.add_argument("--case-type", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--artifact", required=True)
    parser.add_argument("--env", default=None, help="API environment JSON. Use mock://local to run without a real server.")
    parser.add_argument("--profile", default=None, help="Environment profile name, such as mock/dev/staging.")
    parser.add_argument("--case-data", default=None, help="Payload and assertion rules JSON.")
    parser.add_argument("--request-templates", default=None, help="Path/query/header templates JSON.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    start = perf_counter()
    environment = load_environment(args.env, args.profile)
    case_data = load_case_data(args.case_data)
    request_templates = load_request_templates(args.request_templates)
    hook_logs: List[str] = []

    try:
        hook_logs.extend(run_hooks(environment, "setup", args))
        status, logs, response = execute_case(args, environment, case_data, request_templates)
    except Exception as exc:
        # 未预期异常通常属于脚本稳定性或环境问题，保留完整错误用于失败分析。
        status = "blocked"
        logs = [f"ScriptError: {type(exc).__name__}: {exc}"]
        response = {"error": str(exc)}
    finally:
        try:
            hook_logs.extend(run_hooks(environment, "teardown", args))
        except Exception as exc:
            status = "blocked"
            logs = locals().get("logs", []) + [f"HookError: teardown failed: {type(exc).__name__}: {exc}"]
            response = locals().get("response", {"error": str(exc)})

    duration_ms = int((perf_counter() - start) * 1000)
    response.setdefault("assertions", resolve_assertions(args, case_data))
    response.setdefault("environment_profile", environment.get("profile_name", "unknown"))
    exit_code = 0 if status == "passed" else 1
    evidence = {
        "case_id": args.case_id,
        "module": args.module,
        "case_type": args.case_type,
        "status": status,
        "logs": hook_logs + logs,
        "response": response,
        "coverage": {
            "module": args.module,
            "case_type": args.case_type,
            "executor": "api_script",
            "profile": environment.get("profile_name", "unknown"),
        },
        "duration_ms": duration_ms,
        "screenshots": [],
        "evidence": [str(Path(args.artifact).as_posix())],
    }

    artifact_path = Path(args.artifact)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")

    for line in evidence["logs"]:
        print(line, file=sys.stderr if exit_code else sys.stdout)
    return exit_code


def load_environment(path: str | None, profile_name: str | None) -> Dict[str, Any]:
    # 支持多环境 profile：mock/dev/staging；token 可通过 ${ENV_NAME} 从环境变量读取。
    data = DEFAULT_ENVIRONMENT if not path else json.loads(Path(path).read_text(encoding="utf-8-sig"))
    profiles = data.get("profiles", {})
    selected_profile = profile_name or data.get("active_profile") or "mock"
    if selected_profile not in profiles:
        raise ValueError(f"Environment profile not found: {selected_profile}")

    profile = deep_merge({}, profiles[selected_profile])
    environment = deep_merge({}, data)
    environment.pop("profiles", None)
    environment.update(profile)
    environment["profile_name"] = selected_profile
    environment["headers"] = resolve_env_vars(environment.get("headers", {}))
    environment["token"] = resolve_env_value(environment.get("token", ""))
    environment["endpoints"] = data.get("endpoints", {})
    return environment


def load_case_data(path: str | None) -> Dict[str, Any]:
    # 用例数据池独立出来，后续新增接口或调整断言时不需要修改脚本代码。
    if not path:
        return DEFAULT_CASE_DATA
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    merged = deep_merge(DEFAULT_CASE_DATA, data)
    return merged


def load_request_templates(path: str | None) -> Dict[str, Any]:
    # 请求模板用于 path 参数、query 参数和 header 覆盖，和 payload 数据池分离管理。
    if not path:
        return DEFAULT_REQUEST_TEMPLATES
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return deep_merge(DEFAULT_REQUEST_TEMPLATES, data)


def execute_case(
    args: argparse.Namespace,
    environment: Dict[str, Any],
    case_data: Dict[str, Any],
    request_templates: Dict[str, Any],
) -> Tuple[str, list[str], Dict[str, Any]]:
    endpoint = environment.get("endpoints", {}).get(args.module, {})
    request_parts = build_request_parts(args, endpoint, environment, case_data, request_templates)
    assertions = resolve_assertions(args, case_data)

    if str(environment.get("base_url", "")).startswith("mock://"):
        return execute_mock_case(args, request_parts, assertions)

    return execute_http_case(args, environment, request_parts, assertions)


def build_request_parts(
    args: argparse.Namespace,
    endpoint: Dict[str, Any],
    environment: Dict[str, Any],
    case_data: Dict[str, Any],
    request_templates: Dict[str, Any],
) -> Dict[str, Any]:
    payload = build_payload(args, case_data)
    template = resolve_request_template(args, request_templates)
    context = deep_merge(payload, {"case_id": args.case_id, "module": args.module, "case_type": args.case_type, "title": args.title})

    path_params = render_mapping(template.get("path_params", {}), context)
    endpoint_path = str(endpoint.get("path", f"/{args.module}"))
    path = render_text(endpoint_path, {**context, **path_params})
    query = render_mapping(deep_merge(endpoint.get("query", {}), template.get("query", {})), context)
    headers = deep_merge(environment.get("headers", {}), render_mapping(template.get("headers", {}), context))
    method = str(endpoint.get("method", "GET")).upper()

    return {"method": method, "path": path, "query": query, "headers": headers, "payload": payload}


def execute_mock_case(
    args: argparse.Namespace,
    request_parts: Dict[str, Any],
    assertions: Dict[str, Any],
) -> Tuple[str, list[str], Dict[str, Any]]:
    # mock 模式不访问网络，但保留真实请求的 method/path/query/headers/payload，便于验证整条 Agent 链路。
    status_code = mock_status_code(args.case_type)
    body = mock_body(args.case_type, status_code)
    response = {
        "request": request_parts,
        "status_code": status_code,
        "body": body,
        "assertions": assertions,
    }
    return assert_response(args, response, assertions, 0)


def execute_http_case(
    args: argparse.Namespace,
    environment: Dict[str, Any],
    request_parts: Dict[str, Any],
    assertions: Dict[str, Any],
) -> Tuple[str, list[str], Dict[str, Any]]:
    # 这里使用 Python 标准库发 HTTP 请求，避免额外依赖；以后可以换成 requests/httpx。
    base_url = str(environment["base_url"]).rstrip("/")
    query_string = urllib.parse.urlencode(request_parts.get("query", {}), doseq=True)
    url = base_url + request_parts["path"] + (f"?{query_string}" if query_string else "")
    headers = dict(request_parts.get("headers", {}))
    token = environment.get("token")
    if token:
        headers.setdefault("Authorization", f"Bearer {token}")

    body = None if request_parts["method"] == "GET" else json.dumps(request_parts["payload"]).encode("utf-8")
    request = urllib.request.Request(url=url, data=body, headers=headers, method=request_parts["method"])
    timeout_seconds = int(environment.get("timeout_seconds", 5))
    start = perf_counter()

    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as result:
            duration_ms = int((perf_counter() - start) * 1000)
            raw_body = result.read().decode("utf-8", errors="replace")
            response = {
                "request": {**request_parts, "url": url},
                "status_code": result.status,
                "body": parse_json_or_text(raw_body),
                "assertions": assertions,
            }
            return assert_response(args, response, assertions, duration_ms)
    except urllib.error.HTTPError as exc:
        duration_ms = int((perf_counter() - start) * 1000)
        raw_body = exc.read().decode("utf-8", errors="replace")
        response = {
            "request": {**request_parts, "url": url},
            "status_code": exc.code,
            "body": parse_json_or_text(raw_body),
            "assertions": assertions,
        }
        return assert_response(args, response, assertions, duration_ms)
    except urllib.error.URLError as exc:
        return "blocked", [f"ConnectionError: {exc.reason}"], {
            "request": {**request_parts, "url": url},
            "error": str(exc.reason),
            "assertions": assertions,
        }


def build_payload(args: argparse.Namespace, case_data: Dict[str, Any]) -> Dict[str, Any]:
    # 合并顺序：默认数据 -> 用例类型数据 -> 模块数据 -> Agent 当前用例信息。
    payload = {}
    payload = deep_merge(payload, case_data.get("defaults", {}).get("payload", {}))
    payload = deep_merge(payload, case_data.get("case_types", {}).get(args.case_type, {}).get("payload", {}))
    payload = deep_merge(payload, case_data.get("modules", {}).get(args.module, {}).get("payload", {}))
    payload = deep_merge(payload, {"case_id": args.case_id, "module": args.module, "title": args.title})
    return payload


def resolve_assertions(args: argparse.Namespace, case_data: Dict[str, Any]) -> Dict[str, Any]:
    # 合并顺序和 payload 一样，模块级断言可以覆盖类型级断言。
    assertions = {}
    assertions = deep_merge(assertions, case_data.get("defaults", {}).get("assertions", {}))
    assertions = deep_merge(assertions, case_data.get("case_types", {}).get(args.case_type, {}).get("assertions", {}))
    assertions = deep_merge(assertions, case_data.get("modules", {}).get(args.module, {}).get("assertions", {}))
    return assertions


def resolve_request_template(args: argparse.Namespace, request_templates: Dict[str, Any]) -> Dict[str, Any]:
    # 请求模板合并顺序：默认模板 -> 用例类型模板 -> 模块模板。
    template = {}
    template = deep_merge(template, request_templates.get("defaults", {}))
    template = deep_merge(template, request_templates.get("case_types", {}).get(args.case_type, {}))
    template = deep_merge(template, request_templates.get("modules", {}).get(args.module, {}))
    return template


def assert_response(
    args: argparse.Namespace,
    response: Dict[str, Any],
    assertions: Dict[str, Any],
    duration_ms: int,
) -> Tuple[str, list[str], Dict[str, Any]]:
    status_code = int(response.get("status_code", 0))
    expected_range = assertions.get("expected_status_range", [200, 299])
    min_status, max_status = int(expected_range[0]), int(expected_range[1])
    if not min_status <= status_code <= max_status:
        category = classify_assertion_failure(status_code)
        return "failed", [f"{category}: expected status {min_status}-{max_status} but got {status_code}"], response

    expected_body = assertions.get("body_contains")
    if expected_body and not body_contains(response.get("body"), expected_body):
        return "failed", [f"AssertionError: response body does not contain expected values for {args.case_id}"], response

    max_duration_ms = assertions.get("max_duration_ms")
    if max_duration_ms is not None and duration_ms > int(max_duration_ms):
        return "failed", [f"PerformanceError: duration {duration_ms}ms exceeded {max_duration_ms}ms"], response

    return "passed", [f"API case {args.case_id} passed with status {status_code}"], response


def run_hooks(environment: Dict[str, Any], hook_name: str, args: argparse.Namespace) -> List[str]:
    # hook 用于真实项目中的测试数据准备和清理；默认没有 hook。
    hooks = environment.get("hooks", {}).get(hook_name, [])
    logs: List[str] = []
    for hook in hooks:
        command = [render_text(str(part), vars(args)) for part in hook]
        completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        logs.append(f"Hook {hook_name}: {' '.join(command)} -> {completed.returncode}")
        if completed.stdout.strip():
            logs.extend(completed.stdout.strip().splitlines())
        if completed.stderr.strip():
            logs.extend(completed.stderr.strip().splitlines())
        if completed.returncode != 0:
            raise RuntimeError(f"hook {hook_name} failed: {' '.join(command)}")
    return logs


def classify_assertion_failure(status_code: int) -> str:
    if status_code in {401, 403}:
        return "AuthError"
    if status_code == 404:
        return "DataError"
    if status_code >= 500:
        return "ServerError"
    return "AssertionError"


def body_contains(body: Any, expected: Any) -> bool:
    # 支持 dict 的浅层/递归匹配，也支持字符串包含判断。
    if isinstance(expected, dict):
        if not isinstance(body, dict):
            return False
        for key, value in expected.items():
            if key not in body:
                return False
            if isinstance(value, dict):
                if not body_contains(body[key], value):
                    return False
            elif body[key] != value:
                return False
        return True
    return str(expected) in str(body)


def mock_status_code(case_type: str) -> int:
    # mock 服务遵循“反向/边界请求应被拒绝”的正确行为，用于验证配置化断言能通过。
    if case_type in {"negative", "boundary"}:
        return 400
    return 200


def mock_body(case_type: str, status_code: int) -> Dict[str, Any]:
    if status_code >= 400:
        return {"ok": False, "error": f"{case_type} input rejected"}
    return {"ok": True}


def render_mapping(data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    return {key: render_value(value, context) for key, value in data.items()}


def render_value(value: Any, context: Dict[str, Any]) -> Any:
    if isinstance(value, str):
        return render_text(value, context)
    if isinstance(value, dict):
        return render_mapping(value, context)
    if isinstance(value, list):
        return [render_value(item, context) for item in value]
    return value


def render_text(text: str, context: Dict[str, Any]) -> str:
    try:
        return text.format(**context)
    except KeyError:
        return text


def resolve_env_vars(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: resolve_env_vars(item) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_env_vars(item) for item in value]
    if isinstance(value, str):
        return resolve_env_value(value)
    return value


def resolve_env_value(value: str) -> str:
    # 支持 ${API_TOKEN} 这种写法，避免把敏感 token 写死在配置文件中。
    if value.startswith("${") and value.endswith("}"):
        return os.environ.get(value[2:-1], "")
    return value


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def parse_json_or_text(raw_body: str) -> Any:
    try:
        return json.loads(raw_body)
    except json.JSONDecodeError:
        return raw_body


if __name__ == "__main__":
    raise SystemExit(main())
