from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List, Set

from ..schemas import QualityIssue, QualityReview, TestCase, TestPlan, new_id


class QualityReviewAgent:
    """评审测试计划和测试用例质量，输出可落盘的结构化质量报告。"""

    REQUIRED_CASE_TYPES = {"functional", "negative", "boundary"}

    def run(self, plan: TestPlan, cases: List[TestCase]) -> QualityReview:
        issues: List[QualityIssue] = []
        passed_checks: List[str] = []

        self._review_plan(plan, issues, passed_checks)
        self._review_cases(cases, issues, passed_checks)
        self._review_coverage(plan, cases, issues, passed_checks)
        self._review_duplicates(cases, issues, passed_checks)

        score = self._score(issues)
        grade = self._grade(score)
        blocking = sum(1 for issue in issues if issue.severity == "blocking")
        warning = sum(1 for issue in issues if issue.severity == "warning")
        return QualityReview(
            score=score,
            grade=grade,
            issue_count=len(issues),
            blocking_issue_count=blocking,
            warning_issue_count=warning,
            passed_checks=passed_checks,
            issues=issues,
        )

    def _review_plan(self, plan: TestPlan, issues: List[QualityIssue], passed_checks: List[str]) -> None:
        # 测试计划必须具备范围、策略、风险和准入/准出标准，否则后续用例生成会失焦。
        required_fields = {
            "scope": plan.scope,
            "strategy": plan.strategy,
            "risk_items": plan.risk_items,
            "entry_criteria": plan.entry_criteria,
            "exit_criteria": plan.exit_criteria,
        }
        missing = [name for name, value in required_fields.items() if not value]
        if missing:
            issues.append(
                self._issue(
                    "blocking",
                    "plan",
                    plan.plan_id,
                    "测试计划存在必填项缺失：" + ", ".join(missing),
                    "补齐测试范围、测试策略、风险项和准入/准出标准。",
                )
            )
        else:
            passed_checks.append("测试计划必填项完整")

        if "regression" not in plan.strategy:
            issues.append(
                self._issue(
                    "warning",
                    "plan",
                    plan.plan_id,
                    "测试策略缺少 regression。",
                    "建议加入回归测试策略，保证缺陷修复后的稳定性。",
                )
            )
        else:
            passed_checks.append("测试计划包含回归策略")

    def _review_cases(self, cases: List[TestCase], issues: List[QualityIssue], passed_checks: List[str]) -> None:
        if not cases:
            issues.append(self._issue("blocking", "case", "all", "没有生成任何测试用例。", "检查测试范围和用例生成规则。"))
            return

        invalid_count = 0
        for case in cases:
            missing = []
            if not case.title.strip():
                missing.append("title")
            if not case.steps:
                missing.append("steps")
            if not case.expected_result.strip():
                missing.append("expected_result")
            if not case.priority.strip():
                missing.append("priority")
            if missing:
                invalid_count += 1
                issues.append(
                    self._issue(
                        "blocking",
                        "case",
                        case.case_id,
                        "用例字段不完整：" + ", ".join(missing),
                        "补齐用例标题、步骤、优先级和预期结果。",
                    )
                )

            if len(case.steps) < 2:
                issues.append(
                    self._issue(
                        "warning",
                        "case",
                        case.case_id,
                        "测试步骤过少，可能不可执行或验证不充分。",
                        "建议拆成准备、执行、断言等明确步骤。",
                    )
                )

        if invalid_count == 0:
            passed_checks.append("所有测试用例关键字段完整")

    def _review_coverage(self, plan: TestPlan, cases: List[TestCase], issues: List[QualityIssue], passed_checks: List[str]) -> None:
        cases_by_module: Dict[str, List[TestCase]] = defaultdict(list)
        for case in cases:
            cases_by_module[case.module].append(case)

        missed_modules = [module for module in plan.scope if module not in cases_by_module]
        if missed_modules:
            issues.append(
                self._issue(
                    "blocking",
                    "coverage",
                    "plan.scope",
                    "存在测试范围未生成用例：" + ", ".join(missed_modules),
                    "为每个测试范围至少生成一条 functional 用例。",
                )
            )
        else:
            passed_checks.append("测试范围均已有用例覆盖")

        for module, module_cases in cases_by_module.items():
            case_types: Set[str] = {case.case_type for case in module_cases}
            missing_types = sorted(self.REQUIRED_CASE_TYPES - case_types)
            if missing_types:
                issues.append(
                    self._issue(
                        "warning",
                        "coverage",
                        module,
                        "模块缺少关键用例类型：" + ", ".join(missing_types),
                        "建议为核心模块补齐 functional、negative、boundary 三类基础用例。",
                    )
                )
        if cases_by_module and all(self.REQUIRED_CASE_TYPES <= {case.case_type for case in module_cases} for module_cases in cases_by_module.values()):
            passed_checks.append("核心模块已覆盖 functional/negative/boundary")

    def _review_duplicates(self, cases: List[TestCase], issues: List[QualityIssue], passed_checks: List[str]) -> None:
        signatures = [f"{case.module}|{case.case_type}|{case.title.lower()}" for case in cases]
        duplicated = [signature for signature, count in Counter(signatures).items() if count > 1]
        if duplicated:
            issues.append(
                self._issue(
                    "warning",
                    "duplication",
                    "cases",
                    f"发现 {len(duplicated)} 组重复或高度相似用例。",
                    "合并重复用例，保留覆盖差异明确的测试数据。",
                )
            )
        else:
            passed_checks.append("未发现重复用例")

    def _score(self, issues: List[QualityIssue]) -> int:
        # 质量分采用扣分制：blocking 扣 25，warning 扣 8，最低为 0。
        score = 100
        for issue in issues:
            if issue.severity == "blocking":
                score -= 25
            elif issue.severity == "warning":
                score -= 8
        return max(score, 0)

    def _grade(self, score: int) -> str:
        if score >= 90:
            return "A"
        if score >= 75:
            return "B"
        if score >= 60:
            return "C"
        return "D"

    def _issue(self, severity: str, category: str, target: str, message: str, suggestion: str) -> QualityIssue:
        return QualityIssue(
            issue_id=new_id("qi"),
            severity=severity,
            category=category,
            target=target,
            message=message,
            suggestion=suggestion,
        )
