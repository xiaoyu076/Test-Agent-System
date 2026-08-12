from __future__ import annotations

import re
from typing import Dict, List, Tuple

from ..schemas import DefectCandidate, ExecutionResult, FailureAnalysis, TestCase, new_id, unique


class DefectCandidateGeneratorAgent:
    """把未命中历史缺陷的失败分析沉淀为待人工确认的候选缺陷。"""

    def run(
        self,
        analyses: List[FailureAnalysis],
        results: List[ExecutionResult],
        cases: List[TestCase],
    ) -> List[DefectCandidate]:
        result_map = {item.case_id: item for item in results}
        case_map = {item.case_id: item for item in cases}
        grouped: Dict[Tuple[str, str, str], Dict[str, object]] = {}

        for analysis in analyses:
            # 已经匹配到历史缺陷的问题不再重复沉淀，避免历史库越来越脏。
            if analysis.similar_defects:
                continue

            case = case_map.get(analysis.case_id)
            result = result_map.get(analysis.case_id)
            if not case or not result:
                continue

            signature = self._log_signature(result.logs)
            key = (analysis.root_cause, case.case_type, signature)
            bucket = grouped.setdefault(
                key,
                {
                    "analysis": analysis,
                    "modules": [],
                    "case_ids": [],
                    "logs": [],
                    "evidence": [],
                },
            )
            bucket["modules"].append(case.module)
            bucket["case_ids"].append(case.case_id)
            bucket["logs"].extend(result.logs[:2])
            bucket["evidence"].extend(result.evidence)

        candidates: List[DefectCandidate] = []
        for (root_cause, case_type, signature), bucket in grouped.items():
            analysis = bucket["analysis"]
            modules = unique([str(item) for item in bucket["modules"]])
            case_ids = unique([str(item) for item in bucket["case_ids"]])
            sample_logs = unique([str(item) for item in bucket["logs"]])[:5]
            evidence = unique([str(item) for item in bucket["evidence"]])[:10]
            candidate_id = new_id("cand")
            title = f"待确认失败模式：{case_type} / {root_cause} / {signature}"
            suggested_owner = self._suggest_owner(root_cause, modules)

            candidates.append(
                DefectCandidate(
                    candidate_id=candidate_id,
                    title=title,
                    root_cause=root_cause,
                    confidence=analysis.confidence,
                    case_type=case_type,
                    modules=modules,
                    affected_case_ids=case_ids,
                    sample_logs=sample_logs,
                    evidence=evidence,
                    trigger_reason="失败分析未匹配到历史缺陷，系统自动生成待确认候选。",
                    suggested_owner=suggested_owner,
                    suggested_history_defect={
                        "defect_id": candidate_id,
                        "title": title,
                        "modules": modules,
                        "case_types": [case_type],
                        "root_cause": root_cause,
                        "log_keywords": signature.split(),
                        "status": "candidate",
                        "owner": suggested_owner,
                        "resolution": "待人工确认后补充。",
                        "regression_advice": analysis.regression_suggestion,
                    },
                )
            )

        return candidates

    def _log_signature(self, logs: List[str]) -> str:
        # 从日志里提取稳定关键词，作为失败模式去重的签名。
        text = " ".join(logs).lower()
        words = re.findall(r"[a-zA-Z_]{4,}|[\u4e00-\u9fa5]{2,}", text)
        stop_words = {"case", "with", "failed", "error", "expected", "received"}
        keywords = [word for word in words if word not in stop_words]
        return " ".join(unique(keywords)[:4]) or "unknown"

    def _suggest_owner(self, root_cause: str, modules: List[str]) -> str:
        # 这里先用简单规则推荐负责人，后续可替换为项目组织架构映射。
        if root_cause == "environment":
            return "测试环境维护人"
        if root_cause == "script":
            return "自动化测试负责人"
        if root_cause == "data":
            return "测试数据负责人"
        if any("payment" in module.lower() or "pay" in module.lower() for module in modules):
            return "支付服务负责人"
        if any("order" in module.lower() for module in modules):
            return "订单服务负责人"
        return "待分配"
