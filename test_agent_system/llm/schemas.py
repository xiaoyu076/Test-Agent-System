from __future__ import annotations

from typing import Any, Dict, List

from ..schemas import unique


ALLOWED_ROOT_CAUSES = {
    "assertion",
    "auth",
    "data",
    "server",
    "environment",
    "performance",
    "unknown",
}

ALLOWED_CASE_TYPES = {
    "functional",
    "negative",
    "boundary",
    "performance",
    "security",
}

ALLOWED_PRIORITIES = {"P0", "P1", "P2", "P3"}


def validate_plan_payload(payload: dict) -> Dict[str, Any]:
    data = _ensure_dict(payload, "plan payload")
    title = _normalize_text(data.get("title", "")) or "LLM test plan"
    scope = unique(_ensure_str_list(data.get("scope", []), "scope"))
    strategy = unique(_ensure_str_list(data.get("strategy", []), "strategy"))
    risk_items = unique(_ensure_str_list(data.get("risk_items", []), "risk_items"))
    priority_rules = unique(_ensure_str_list(data.get("priority_rules", []), "priority_rules"))
    entry_criteria = unique(_ensure_str_list(data.get("entry_criteria", []), "entry_criteria"))
    exit_criteria = unique(_ensure_str_list(data.get("exit_criteria", []), "exit_criteria"))

    if not scope:
        raise ValueError("plan payload.scope cannot be empty")

    return {
        "title": title,
        "scope": scope,
        "strategy": strategy,
        "risk_items": risk_items,
        "priority_rules": priority_rules,
        "entry_criteria": entry_criteria,
        "exit_criteria": exit_criteria,
    }


def validate_cases_payload(payload: dict) -> List[Dict[str, Any]]:
    data = _ensure_dict(payload, "cases payload")
    raw_cases = data.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("cases payload.cases must be a non-empty list")

    cases: List[Dict[str, Any]] = []
    for index, item in enumerate(raw_cases):
        case = _ensure_dict(item, f"cases[{index}]")
        module = _normalize_text(case.get("module", "")) or "unknown"
        title = _normalize_text(case.get("title", "")) or f"Generated case for {module}"
        case_type = _normalize_text(case.get("case_type", "functional")).lower()
        if case_type not in ALLOWED_CASE_TYPES:
            case_type = "functional"
        priority = _normalize_text(case.get("priority", "P2")).upper()
        if priority not in ALLOWED_PRIORITIES:
            priority = "P2"

        cases.append(
            {
                "module": module,
                "title": title,
                "case_type": case_type,
                "priority": priority,
                "preconditions": unique(_ensure_str_list(case.get("preconditions", []), f"cases[{index}].preconditions")),
                "steps": unique(_ensure_str_list(case.get("steps", []), f"cases[{index}].steps")),
                "test_data": unique(_ensure_str_list(case.get("test_data", []), f"cases[{index}].test_data")),
                "expected_result": _normalize_text(case.get("expected_result", "")) or f"{module} behaves as expected",
                "automatable": bool(case.get("automatable", True)),
            }
        )

    return cases


def validate_failure_analysis_payload(payload: dict) -> Dict[str, Any]:
    data = _ensure_dict(payload, "failure analysis payload")
    root_cause = _normalize_text(data.get("root_cause", "unknown")).lower()
    if root_cause not in ALLOWED_ROOT_CAUSES:
        root_cause = "unknown"

    confidence = _normalize_float(data.get("confidence", 0.0), "confidence")
    confidence = max(0.0, min(1.0, confidence))

    return {
        "root_cause": root_cause,
        "confidence": confidence,
        "defect_attribution": _normalize_text(data.get("defect_attribution", "")),
        "regression_suggestion": _normalize_text(data.get("regression_suggestion", "")),
        "summary": _normalize_text(data.get("summary", "")),
    }


def validate_report_payload(payload: dict) -> Dict[str, Any]:
    data = _ensure_dict(payload, "report payload")
    return {
        "executive_summary": _normalize_text(data.get("executive_summary", "")),
        "risk_summary": _normalize_text(data.get("risk_summary", "")),
        "quality_summary": _normalize_text(data.get("quality_summary", "")),
        "failure_summary": _normalize_text(data.get("failure_summary", "")),
        "next_steps": unique(_ensure_str_list(data.get("next_steps", []), "next_steps")),
    }


def _ensure_dict(value: Any, field_name: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field_name} must be a dict")
    return value


def _ensure_str_list(value: Any, field_name: str) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list")
    items: List[str] = []
    for index, item in enumerate(value):
        if item is None:
            continue
        if isinstance(item, str):
            items.append(item.strip())
        else:
            items.append(_normalize_text(item))
    return [item for item in items if item]


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_float(value: Any, field_name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be numeric") from exc

