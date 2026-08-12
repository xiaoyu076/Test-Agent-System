from __future__ import annotations

from typing import Any, Dict

from ..llm import load_prompt
from ..llm.client import LLMClient
from ..llm.schemas import validate_plan_payload
from ..schemas import DocumentContext, TestPlan, new_id, unique


PLAN_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "title": {"type": "string"},
        "scope": {"type": "array", "items": {"type": "string"}},
        "strategy": {"type": "array", "items": {"type": "string"}},
        "risk_items": {"type": "array", "items": {"type": "string"}},
        "priority_rules": {"type": "array", "items": {"type": "string"}},
        "entry_criteria": {"type": "array", "items": {"type": "string"}},
        "exit_criteria": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "title",
        "scope",
        "strategy",
        "risk_items",
        "priority_rules",
        "entry_criteria",
        "exit_criteria",
    ],
}


class TestPlanGeneratorAgent:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    def run(self, document: DocumentContext) -> TestPlan:
        if self.llm_client:
            try:
                return self._run_llm(document)
            except Exception:
                return self._run_rule(document)
        return self._run_rule(document)

    def _run_llm(self, document: DocumentContext) -> TestPlan:
        prompt = load_prompt("plan_generation.md")
        payload = {
            "source_name": document.source_name,
            "title": document.title,
            "doc_type": document.doc_type,
            "modules": document.modules,
            "rules": document.rules,
            "risks": document.risks,
            "keywords": document.keywords,
            "raw_text": document.raw_text[:10000],
        }
        data = self.llm_client.generate_json(
            prompt=prompt,
            payload=payload,
            schema_name="plan_generation",
            schema=PLAN_OUTPUT_SCHEMA,
        )
        plan_data = validate_plan_payload(data)
        return TestPlan(
            plan_id=new_id("plan"),
            title=plan_data["title"],
            scope=plan_data["scope"],
            strategy=plan_data["strategy"] or ["functional"],
            risk_items=plan_data["risk_items"] or ["unknown"],
            priority_rules=plan_data["priority_rules"] or ["P0 for core flows"],
            entry_criteria=plan_data["entry_criteria"] or ["requirements are readable"],
            exit_criteria=plan_data["exit_criteria"] or ["report is generated"],
        )

    def _run_rule(self, document: DocumentContext) -> TestPlan:
        # 测试范围优先来自文档解析出的接口/模块；没有解析到时使用文档标题兜底。
        scope = unique(document.modules or [document.title])
        strategy = ["smoke", "functional", "regression"]
        priority_rules = ["P0 for auth/payment/order core flows"]
        risk_items = list(document.risks or [])

        # 根据关键词动态补充测试策略，使计划能随输入文档变化。
        if any(item in document.keywords for item in ["security", "权限", "login", "登录"]):
            strategy.append("security")
            priority_rules.append("Raise auth and permission scenarios to P0")
        if any(item in document.keywords for item in ["boundary", "边界", "payment", "支付", "order", "订单"]):
            strategy.append("boundary")
            priority_rules.append("Promote value and state boundary cases to P1")
        if any(item in document.keywords for item in ["negative", "异常", "timeout", "超时"]):
            strategy.append("negative")
            priority_rules.append("Add validation and exception scenarios")
        if any(item in document.keywords for item in ["performance", "性能"]):
            strategy.append("performance")
            priority_rules.append("Reserve performance checks for critical paths")

        if not risk_items:
            risk_items = ["unknown"]

        # 这里返回结构化测试计划，供用例生成 Agent 和报告 Agent 继续消费。
        return TestPlan(
            plan_id=new_id("plan"),
            title=f"Test plan for {document.title}",
            scope=scope,
            strategy=unique(strategy),
            risk_items=unique(risk_items),
            priority_rules=unique(priority_rules),
            entry_criteria=[
                "requirements are readable",
                "test environment is available",
                "core references are confirmed",
            ],
            exit_criteria=[
                "critical cases are executed",
                "blockers are analyzed",
                "report is generated",
            ],
        )
