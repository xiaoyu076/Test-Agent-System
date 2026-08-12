from __future__ import annotations

from typing import Any, Dict, List

from ..llm import load_prompt
from ..llm.client import LLMClient
from ..llm.schemas import validate_cases_payload

from ..schemas import DocumentContext, TestCase, TestPlan, new_id, unique


CASE_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "cases": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "module": {"type": "string"},
                    "title": {"type": "string"},
                    "case_type": {
                        "type": "string",
                        "enum": ["functional", "negative", "boundary", "performance", "security"],
                    },
                    "priority": {"type": "string", "enum": ["P0", "P1", "P2", "P3"]},
                    "preconditions": {"type": "array", "items": {"type": "string"}},
                    "steps": {"type": "array", "items": {"type": "string"}},
                    "test_data": {"type": "array", "items": {"type": "string"}},
                    "expected_result": {"type": "string"},
                    "automatable": {"type": "boolean"},
                },
                "required": [
                    "module",
                    "title",
                    "case_type",
                    "priority",
                    "preconditions",
                    "steps",
                    "test_data",
                    "expected_result",
                    "automatable",
                ],
            },
        }
    },
    "required": ["cases"],
}


class TestCaseGeneratorAgent:
    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm_client = llm_client

    def run(self, plan: TestPlan, document: DocumentContext) -> List[TestCase]:
        if self.llm_client:
            try:
                return self._run_llm(plan, document)
            except Exception:
                return self._run_rule(plan, document)
        return self._run_rule(plan, document)

    def _run_llm(self, plan: TestPlan, document: DocumentContext) -> List[TestCase]:
        prompt = load_prompt("case_generation.md")
        payload = {
            "plan": {
                "title": plan.title,
                "scope": plan.scope,
                "strategy": plan.strategy,
                "risk_items": plan.risk_items,
                "priority_rules": plan.priority_rules,
                "entry_criteria": plan.entry_criteria,
                "exit_criteria": plan.exit_criteria,
            },
            "document": {
                "source_name": document.source_name,
                "title": document.title,
                "doc_type": document.doc_type,
                "modules": document.modules,
                "rules": document.rules,
                "risks": document.risks,
                "keywords": document.keywords,
                "raw_text": document.raw_text[:10000],
            },
        }
        data = self.llm_client.generate_json(
            prompt=prompt,
            payload=payload,
            schema_name="case_generation",
            schema=CASE_OUTPUT_SCHEMA,
        )
        case_data = validate_cases_payload(data)
        return [
            TestCase(
                case_id=new_id("tc"),
                module=item["module"],
                title=item["title"],
                case_type=item["case_type"],
                priority=item["priority"],
                preconditions=item["preconditions"],
                steps=item["steps"],
                test_data=item["test_data"],
                expected_result=item["expected_result"],
                automatable=item["automatable"],
            )
            for item in case_data
        ]

    def _run_rule(self, plan: TestPlan, document: DocumentContext) -> List[TestCase]:
        # 每个测试范围至少生成一条正常流程用例，再按策略补充反向/边界/性能用例。
        cases: List[TestCase] = []
        for module in plan.scope:
            cases.extend(self._cases_for_module(module, plan, document))
        return cases

    def _cases_for_module(self, module: str, plan: TestPlan, document: DocumentContext) -> List[TestCase]:
        normalized = module.strip() or document.title
        cases: List[TestCase] = []

        # 正常流程用例是所有模块的基础覆盖。
        cases.append(
            TestCase(
                case_id=new_id("tc"),
                module=normalized,
                title=f"Verify normal flow of {normalized}",
                case_type="functional",
                priority=self._priority(document, normalized, base="P1"),
                preconditions=[f"{normalized} is reachable", "Required data is prepared"],
                steps=[f"Open {normalized}", f"Complete the main action for {normalized}"],
                test_data=[f"{normalized} valid data"],
                expected_result=f"{normalized} succeeds with expected output",
                automatable=True,
            )
        )

        if self._needs_negative(plan, document, normalized):
            # 反向用例用于覆盖权限、异常输入、超时等风险场景。
            cases.append(
                TestCase(
                    case_id=new_id("tc"),
                    module=normalized,
                    title=f"Verify invalid input handling for {normalized}",
                    case_type="negative",
                    priority=self._priority(document, normalized, base="P1"),
                    preconditions=[f"{normalized} is reachable"],
                    steps=[f"Send invalid input to {normalized}", "Observe validation result"],
                    test_data=[f"{normalized} invalid data"],
                    expected_result=f"{normalized} rejects invalid input",
                    automatable=True,
                )
            )

        if self._needs_boundary(plan, document, normalized):
            # 边界用例用于覆盖金额、库存、订单状态等容易出问题的边界条件。
            cases.append(
                TestCase(
                    case_id=new_id("tc"),
                    module=normalized,
                    title=f"Verify boundary values for {normalized}",
                    case_type="boundary",
                    priority=self._priority(document, normalized, base="P2"),
                    preconditions=[f"{normalized} is reachable"],
                    steps=[f"Submit boundary data to {normalized}", "Check system response"],
                    test_data=[f"{normalized} boundary data"],
                    expected_result=f"{normalized} handles boundary values safely",
                    automatable=True,
                )
            )

        if any(item in document.keywords for item in ["performance", "性能"]):
            # 性能用例通常需要专门压测工具，默认先标记为不可自动化。
            cases.append(
                TestCase(
                    case_id=new_id("tc"),
                    module=normalized,
                    title=f"Verify performance of {normalized}",
                    case_type="performance",
                    priority="P2",
                    preconditions=[f"{normalized} is reachable"],
                    steps=[f"Run repeated requests against {normalized}", "Observe latency and stability"],
                    test_data=[f"{normalized} load data"],
                    expected_result=f"{normalized} stays within acceptable response time",
                    automatable=False,
                )
            )

        return cases

    def _priority(self, document: DocumentContext, module: str, base: str = "P1") -> str:
        # 登录、支付、订单、权限等核心链路默认提升为 P0。
        combined = f"{document.title} {module} {' '.join(document.keywords)}".lower()
        if any(item in combined for item in ["login", "登录", "payment", "支付", "order", "订单", "auth", "权限"]):
            return "P0"
        return base

    def _needs_negative(self, plan: TestPlan, document: DocumentContext, module: str) -> bool:
        text = f"{module} {' '.join(plan.strategy)} {' '.join(document.keywords)} {' '.join(plan.risk_items)}".lower()
        return any(item in text for item in ["negative", "异常", "timeout", "超时", "security", "权限"])

    def _needs_boundary(self, plan: TestPlan, document: DocumentContext, module: str) -> bool:
        text = f"{module} {' '.join(plan.strategy)} {' '.join(document.keywords)}".lower()
        return any(item in text for item in ["boundary", "边界", "payment", "支付", "order", "订单", "inventory", "库存"])
