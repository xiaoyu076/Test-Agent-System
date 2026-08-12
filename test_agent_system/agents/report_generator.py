from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from ..config import load_json_config
from ..llm import load_prompt
from ..llm.client import LLMClient
from ..llm.schemas import validate_report_payload
from ..schemas import CollectionSummary, DefectCandidate, DocumentContext, FailureAnalysis, QualityReview, TestCase, TestPlan, WorkflowTrace


DEFAULT_REPORT_PROFILE_PATH = Path(__file__).resolve().parents[1] / "rules" / "report_profile.json"
DEFAULT_REPORT_PROFILE: Dict[str, Any] = {
    "title_prefix": "测试报告",
    "sections": {
        "overview": "执行概览",
        "plan": "测试计划",
        "cases": "用例明细",
        "quality": "质量评审",
        "trace": "流程追踪",
        "failures": "失败分析",
        "defect_candidates": "待沉淀失败模式",
        "next_steps": "下一步建议",
    },
    "risk_thresholds": {"high_failure_rate": 0.3, "medium_failure_rate": 0.1},
    "next_steps": ["确认失败分类是否准确。", "修复后重新执行关键路径。"],
}

REPORT_OUTPUT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "executive_summary": {"type": "string"},
        "risk_summary": {"type": "string"},
        "quality_summary": {"type": "string"},
        "failure_summary": {"type": "string"},
        "next_steps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["executive_summary", "risk_summary", "quality_summary", "failure_summary", "next_steps"],
}


class ReportGeneratorAgent:
    def __init__(
        self,
        profile_path: str | Path | None = DEFAULT_REPORT_PROFILE_PATH,
        llm_client: LLMClient | None = None,
    ) -> None:
        # 报告标题、章节名和下一步建议外置，方便后续做不同项目模板。
        if profile_path is None:
            profile_path = DEFAULT_REPORT_PROFILE_PATH
        self.profile = load_json_config(profile_path, DEFAULT_REPORT_PROFILE)
        self.llm_client = llm_client

    def run(
        self,
        document: DocumentContext,
        plan: TestPlan,
        cases: List[TestCase],
        quality_review: QualityReview,
        trace: WorkflowTrace,
        summary: CollectionSummary,
        analyses: List[FailureAnalysis],
        defect_candidates: List[DefectCandidate],
        output_path: Path,
    ) -> str:
        sections = self.profile.get("sections", {})
        llm_sections = self._run_llm_summary(
            document=document,
            plan=plan,
            cases=cases,
            quality_review=quality_review,
            trace=trace,
            summary=summary,
            analyses=analyses,
            defect_candidates=defect_candidates,
        )
        lines: List[str] = []
        lines.append(f"# {self.profile.get('title_prefix', '测试报告')} - {document.title}")
        lines.append("")
        lines.append(f"## {sections.get('overview', '执行概览')}")
        lines.append(f"- 来源文档：`{document.source_name}`")
        lines.append(f"- 用例总数：`{summary.total}`")
        lines.append(f"- 通过：`{summary.passed}`")
        lines.append(f"- 失败：`{summary.failed}`")
        lines.append(f"- 阻塞：`{summary.blocked}`")
        lines.append(f"- 跳过：`{summary.skipped}`")
        lines.append(f"- 通过率：`{summary.pass_rate:.2%}`")
        lines.append(f"- 风险等级：`{self._risk_level(summary)}`")
        lines.append(f"- 质量评分：`{quality_review.score}` / `{quality_review.grade}`")
        lines.append(f"- 质量问题数：`{quality_review.issue_count}`")
        lines.append(f"- 流程状态：`{trace.status}`")
        lines.append(f"- 待沉淀失败模式：`{len(defect_candidates)}`")
        if llm_sections:
            if llm_sections.get("executive_summary"):
                lines.append(f"- 执行摘要：{llm_sections['executive_summary']}")
            if llm_sections.get("risk_summary"):
                lines.append(f"- 风险摘要：{llm_sections['risk_summary']}")
            if llm_sections.get("quality_summary"):
                lines.append(f"- 质量摘要：{llm_sections['quality_summary']}")
            if llm_sections.get("failure_summary"):
                lines.append(f"- 失败摘要：{llm_sections['failure_summary']}")
        lines.append("")
        lines.append(f"## {sections.get('plan', '测试计划')}")
        lines.append(f"- 测试范围：{', '.join(plan.scope)}")
        lines.append(f"- 测试策略：{', '.join(plan.strategy)}")
        lines.append(f"- 风险点：{', '.join(plan.risk_items)}")
        lines.append(f"- 准入标准：{'; '.join(plan.entry_criteria)}")
        lines.append(f"- 准出标准：{'; '.join(plan.exit_criteria)}")
        lines.append("")
        lines.append(f"## {sections.get('cases', '用例明细')}")
        lines.append("| 用例 ID | 模块 | 类型 | 优先级 | 状态 | 耗时(ms) |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        result_map = {item.case_id: item for item in summary.all_results}
        for case in cases:
            result = result_map.get(case.case_id)
            status = result.status if result else "unknown"
            duration = result.duration_ms if result else "-"
            lines.append(f"| {case.case_id} | {case.module} | {case.case_type} | {case.priority} | {status} | {duration} |")
        lines.append("")

        lines.append(f"## {sections.get('quality', '质量评审')}")
        self._append_quality_review(lines, quality_review)
        lines.append("")

        lines.append(f"## {sections.get('trace', '流程追踪')}")
        self._append_trace(lines, trace)
        lines.append("")

        lines.append(f"## {sections.get('failures', '失败分析')}")
        if analyses:
            for item in analyses:
                lines.append(f"### {item.case_id}")
                lines.append(f"- 归因类型：`{item.root_cause}`")
                lines.append(f"- 置信度：`{item.confidence:.2f}`")
                lines.append(f"- 归因说明：{item.defect_attribution}")
                lines.append(f"- 回归建议：{item.regression_suggestion}")
                self._append_similar_defects(lines, item)
                lines.append("")
        else:
            lines.append("- 未发现失败或阻塞用例。")
            lines.append("")

        lines.append(f"## {sections.get('defect_candidates', '待沉淀失败模式')}")
        self._append_defect_candidates(lines, defect_candidates)
        lines.append("")

        lines.append(f"## {sections.get('next_steps', '下一步建议')}")
        for item in self.profile.get("next_steps", []):
            lines.append(f"- {item}")
        if llm_sections:
            for item in llm_sections.get("next_steps", []):
                lines.append(f"- {item}")
        lines.append("")
        content = "\n".join(lines)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
        return content

    def _append_quality_review(self, lines: List[str], review: QualityReview) -> None:
        # 质量评审面向执行前检查，帮助用户知道计划和用例是否值得继续执行。
        lines.append(f"- 评分：`{review.score}`")
        lines.append(f"- 等级：`{review.grade}`")
        lines.append(f"- 阻塞问题：`{review.blocking_issue_count}`")
        lines.append(f"- 警告问题：`{review.warning_issue_count}`")
        if review.passed_checks:
            lines.append("- 通过检查：" + "；".join(review.passed_checks))
        if not review.issues:
            lines.append("- 未发现质量问题。")
            return

        lines.append("")
        lines.append("| 等级 | 分类 | 对象 | 问题 | 建议 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for issue in review.issues:
            lines.append(f"| {issue.severity} | {issue.category} | {issue.target} | {issue.message} | {issue.suggestion} |")

    def _append_trace(self, lines: List[str], trace: WorkflowTrace) -> None:
        # 流程追踪只展示已完成阶段，避免把当前“报告生成”阶段写成半成品状态。
        lines.append(f"- 流程 ID：`{trace.run_id}`")
        lines.append(f"- 开始时间：`{trace.started_at}`")
        lines.append(f"- 结束时间：`{trace.ended_at or ''}`")
        lines.append(f"- 总耗时：`{trace.duration_ms} ms`")
        if not trace.steps:
            lines.append("- 未记录流程步骤。")
            return

        lines.append("")
        lines.append("| 步骤 | 状态 | 开始时间 | 结束时间 | 耗时(ms) | 说明 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for step in trace.steps:
            if step.name == "报告生成":
                continue
            lines.append(
                f"| {step.name} | {step.status} | {step.started_at} | {step.ended_at or ''} | {step.duration_ms} | {step.error or ''} |"
            )

    def _append_similar_defects(self, lines: List[str], analysis: FailureAnalysis) -> None:
        # 将历史缺陷匹配结果直接写进失败分析段，方便测试和研发快速定位相似问题。
        if not analysis.similar_defects:
            lines.append("- 相似历史缺陷：未匹配到")
            return

        lines.append("- 相似历史缺陷：")
        for defect in analysis.similar_defects:
            reasons = ", ".join(defect.get("matched_reasons", [])) or "无"
            lines.append(
                f"  - `{defect.get('defect_id', '')}` {defect.get('title', '')} "
                f"相似度 `{defect.get('score', 0)}`，状态 `{defect.get('status', 'unknown')}`，"
                f"负责人：{defect.get('owner', '')}，匹配原因：{reasons}"
            )
            if defect.get("regression_advice"):
                lines.append(f"    回归参考：{defect.get('regression_advice')}")

    def _append_defect_candidates(self, lines: List[str], candidates: List[DefectCandidate]) -> None:
        # 候选失败模式是“尚未进入历史缺陷库”的新问题，需要人工确认。
        if not candidates:
            lines.append("- 无待沉淀失败模式。")
            return

        for candidate in candidates:
            lines.append(f"### {candidate.candidate_id}")
            lines.append(f"- 标题：{candidate.title}")
            lines.append(f"- 状态：`{candidate.status}`")
            lines.append(f"- 归因类型：`{candidate.root_cause}`")
            lines.append(f"- 用例类型：`{candidate.case_type}`")
            lines.append(f"- 涉及模块：{', '.join(candidate.modules)}")
            lines.append(f"- 影响用例：{', '.join(candidate.affected_case_ids)}")
            lines.append(f"- 建议负责人：{candidate.suggested_owner}")
            lines.append(f"- 触发原因：{candidate.trigger_reason}")
            if candidate.sample_logs:
                lines.append(f"- 样例日志：{'; '.join(candidate.sample_logs)}")
            if candidate.evidence:
                lines.append(f"- 证据文件：{', '.join(candidate.evidence)}")
            lines.append("")

    def _risk_level(self, summary: CollectionSummary) -> str:
        thresholds = self.profile.get("risk_thresholds", {})
        failure_rate = (summary.failed + summary.blocked) / summary.total if summary.total else 0
        if failure_rate >= float(thresholds.get("high_failure_rate", 0.3)):
            return "高"
        if failure_rate >= float(thresholds.get("medium_failure_rate", 0.1)):
            return "中"
        return "低"

    def _run_llm_summary(
        self,
        document: DocumentContext,
        plan: TestPlan,
        cases: List[TestCase],
        quality_review: QualityReview,
        trace: WorkflowTrace,
        summary: CollectionSummary,
        analyses: List[FailureAnalysis],
        defect_candidates: List[DefectCandidate],
    ) -> Dict[str, Any] | None:
        if not self.llm_client:
            return None

        try:
            prompt = load_prompt("report_generation.md")
            payload = {
                "document": {
                    "source_name": document.source_name,
                    "title": document.title,
                    "modules": document.modules,
                    "rules": document.rules,
                    "risks": document.risks,
                    "keywords": document.keywords,
                },
                "plan": {
                    "title": plan.title,
                    "scope": plan.scope,
                    "strategy": plan.strategy,
                    "risk_items": plan.risk_items,
                    "priority_rules": plan.priority_rules,
                    "entry_criteria": plan.entry_criteria,
                    "exit_criteria": plan.exit_criteria,
                },
                "case_count": len(cases),
                "summary": {
                    "total": summary.total,
                    "passed": summary.passed,
                    "failed": summary.failed,
                    "blocked": summary.blocked,
                    "skipped": summary.skipped,
                    "pass_rate": summary.pass_rate,
                },
                "quality_review": {
                    "score": quality_review.score,
                    "grade": quality_review.grade,
                    "issue_count": quality_review.issue_count,
                    "blocking_issue_count": quality_review.blocking_issue_count,
                    "warning_issue_count": quality_review.warning_issue_count,
                },
                "trace": {
                    "run_id": trace.run_id,
                    "status": trace.status,
                    "step_count": len(trace.steps),
                },
                "failures": [
                    {
                        "case_id": item.case_id,
                        "root_cause": item.root_cause,
                        "confidence": item.confidence,
                        "summary": item.summary,
                    }
                    for item in analyses[:5]
                ],
                "defect_candidates": [
                    {
                        "candidate_id": item.candidate_id,
                        "title": item.title,
                        "root_cause": item.root_cause,
                        "status": item.status,
                    }
                    for item in defect_candidates[:5]
                ],
            }
            data = self.llm_client.generate_json(
                prompt=prompt,
                payload=payload,
                schema_name="report_generation",
                schema=REPORT_OUTPUT_SCHEMA,
            )
            return validate_report_payload(data)
        except Exception:
            return None
