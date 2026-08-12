from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from ..config import load_json_config
from ..llm import load_prompt
from ..llm.client import LLMClient
from ..llm.schemas import validate_failure_analysis_payload
from ..schemas import DocumentContext, ExecutionResult, FailureAnalysis, TestCase


DEFAULT_RULES_PATH = Path(__file__).resolve().parents[1] / "rules" / "failure_rules.json"
DEFAULT_HISTORY_DEFECTS_PATH = Path(__file__).resolve().parents[1] / "rules" / "history_defects.json"
FAILURE_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "root_cause": {
            "type": "string",
            "enum": ["assertion", "auth", "data", "server", "environment", "performance", "unknown"],
        },
        "confidence": {"type": "number"},
        "defect_attribution": {"type": "string"},
        "regression_suggestion": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["root_cause", "confidence", "defect_attribution", "regression_suggestion", "summary"],
}


class FailureAnalyzerAgent:
    def __init__(
        self,
        rules_path: str | Path | None = DEFAULT_RULES_PATH,
        history_defects_path: str | Path | None = DEFAULT_HISTORY_DEFECTS_PATH,
        llm_client: LLMClient | None = None,
    ) -> None:
        # 失败归因规则和历史缺陷库都外置，便于项目落地后持续维护。
        if rules_path is None:
            rules_path = DEFAULT_RULES_PATH
        self.rules: List[Dict[str, Any]] = load_json_config(rules_path, [])

        if history_defects_path is None:
            history_defects_path = DEFAULT_HISTORY_DEFECTS_PATH
        self.history_defects: List[Dict[str, Any]] = load_json_config(history_defects_path, [])
        self.llm_client = llm_client

    def analyze(self, result: ExecutionResult, case: TestCase, document: DocumentContext) -> FailureAnalysis:
        matched_rule = self._match_rule(result, case)
        if matched_rule:
            root_cause = str(matched_rule["root_cause"])
            confidence = float(matched_rule["confidence"])
            attribution = str(matched_rule["attribution"])
            suggestion = str(matched_rule["suggestion"])
        else:
            root_cause = "unknown"
            confidence = 0.6
            attribution = "当前日志特征不足，无法稳定判断失败归因。"
            suggestion = "补充更完整的执行日志、环境信息和测试数据后重新分析。"

        similar_defects = self._match_history_defects(result, case, root_cause)
        if similar_defects:
            # 如果匹配到历史缺陷，把最高相似度缺陷的回归建议拼进当前建议中。
            top_defect = similar_defects[0]
            advice = top_defect.get("regression_advice")
            if advice:
                suggestion = f"{suggestion} 历史缺陷参考：{advice}"

        llm_payload = self._run_llm_enrichment(
            result=result,
            case=case,
            document=document,
            root_cause=root_cause,
            confidence=confidence,
            attribution=attribution,
            suggestion=suggestion,
            similar_defects=similar_defects,
        )
        if llm_payload:
            if root_cause == "unknown" and llm_payload["root_cause"] != "unknown":
                root_cause = llm_payload["root_cause"]
            confidence = max(confidence, llm_payload["confidence"])
            if llm_payload["defect_attribution"]:
                attribution = llm_payload["defect_attribution"]
            if llm_payload["regression_suggestion"]:
                suggestion = llm_payload["regression_suggestion"]

        summary = f"{case.case_id} / {case.title} classified as {root_cause} with confidence {confidence:.2f}"
        return FailureAnalysis(
            run_id=result.run_id,
            case_id=case.case_id,
            root_cause=root_cause,
            confidence=confidence,
            defect_attribution=attribution,
            regression_suggestion=suggestion,
            summary=(llm_payload.get("summary") or summary) if llm_payload else summary,
            similar_defects=similar_defects,
        )

    def _run_llm_enrichment(
        self,
        result: ExecutionResult,
        case: TestCase,
        document: DocumentContext,
        root_cause: str,
        confidence: float,
        attribution: str,
        suggestion: str,
        similar_defects: List[Dict[str, Any]],
    ) -> Dict[str, Any] | None:
        if not self.llm_client:
            return None

        try:
            prompt = load_prompt("failure_analysis.md")
            payload = {
                "document": {
                    "source_name": document.source_name,
                    "title": document.title,
                    "modules": document.modules,
                    "rules": document.rules,
                    "risks": document.risks,
                    "keywords": document.keywords,
                },
                "case": {
                    "case_id": case.case_id,
                    "module": case.module,
                    "title": case.title,
                    "case_type": case.case_type,
                    "priority": case.priority,
                    "expected_result": case.expected_result,
                },
                "result": {
                    "status": result.status,
                    "duration_ms": result.duration_ms,
                    "logs": result.logs[:20],
                    "command": result.command,
                    "exit_code": result.exit_code,
                    "coverage": result.coverage,
                },
                "baseline": {
                    "root_cause": root_cause,
                    "confidence": confidence,
                    "defect_attribution": attribution,
                    "regression_suggestion": suggestion,
                },
                "similar_defects": similar_defects[:3],
            }
            data = self.llm_client.generate_json(
                prompt=prompt,
                payload=payload,
                schema_name="failure_analysis",
                schema=FAILURE_OUTPUT_SCHEMA,
            )
            return validate_failure_analysis_payload(data)
        except Exception:
            return None

    def _match_rule(self, result: ExecutionResult, case: TestCase) -> Dict[str, Any] | None:
        combined_logs = " ".join(result.logs).lower()
        for rule in self.rules:
            case_types = rule.get("case_types", [])
            if case_types and case.case_type not in case_types:
                continue

            keywords = [str(item).lower() for item in rule.get("log_contains", [])]
            if any(keyword in combined_logs for keyword in keywords):
                return rule
        return None

    def _match_history_defects(
        self,
        result: ExecutionResult,
        case: TestCase,
        root_cause: str,
    ) -> List[Dict[str, Any]]:
        # 历史缺陷匹配采用轻量打分：模块、用例类型、根因、日志关键词共同决定相似度。
        matches: List[Dict[str, Any]] = []
        for defect in self.history_defects:
            score, reasons = self._score_defect(defect, result, case, root_cause)
            if score < 0.35:
                continue

            matches.append(
                {
                    "defect_id": defect.get("defect_id", ""),
                    "title": defect.get("title", ""),
                    "score": round(min(score, 1.0), 2),
                    "matched_reasons": reasons,
                    "root_cause": defect.get("root_cause", "unknown"),
                    "status": defect.get("status", "unknown"),
                    "owner": defect.get("owner", ""),
                    "resolution": defect.get("resolution", ""),
                    "regression_advice": defect.get("regression_advice", ""),
                }
            )

        matches.sort(key=lambda item: item["score"], reverse=True)
        return matches[:3]

    def _score_defect(
        self,
        defect: Dict[str, Any],
        result: ExecutionResult,
        case: TestCase,
        root_cause: str,
    ) -> tuple[float, List[str]]:
        score = 0.0
        reasons: List[str] = []
        logs = " ".join(result.logs).lower()
        module = case.module.lower()
        case_type = case.case_type.lower()

        defect_modules = [str(item).lower() for item in defect.get("modules", [])]
        if module in defect_modules:
            score += 0.35
            reasons.append("模块相同")

        defect_case_types = [str(item).lower() for item in defect.get("case_types", [])]
        if not defect_case_types or case_type in defect_case_types:
            score += 0.25
            reasons.append("用例类型匹配")

        if str(defect.get("root_cause", "")).lower() == root_cause.lower():
            score += 0.2
            reasons.append("归因类型一致")

        keywords = [str(item).lower() for item in defect.get("log_keywords", [])]
        keyword_hits = [keyword for keyword in keywords if keyword in logs]
        if keyword_hits:
            score += min(0.3, 0.1 * len(keyword_hits))
            reasons.append("日志关键词匹配：" + ", ".join(keyword_hits[:3]))

        return score, reasons
