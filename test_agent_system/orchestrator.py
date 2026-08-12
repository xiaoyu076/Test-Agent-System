from __future__ import annotations

from pathlib import Path
from time import perf_counter
from typing import List
from uuid import uuid4

from .agents.case_generator import TestCaseGeneratorAgent
from .agents.collector import ResultCollectorAgent
from .agents.defect_candidate_generator import DefectCandidateGeneratorAgent
from .agents.dispatcher import ExecutionDispatcherAgent
from .agents.document_parser import DocumentParserAgent
from .agents.failure_analyzer import FailureAnalyzerAgent
from .agents.plan_generator import TestPlanGeneratorAgent
from .agents.quality_reviewer import QualityReviewAgent
from .agents.report_generator import ReportGeneratorAgent
from .executors.command import CommandExecutor
from .executors.simulated import SimulatedExecutor
from .llm.client import LLMClient
from .schemas import (
    DefectCandidate,
    DocumentContext,
    ExecutionResult,
    FailureAnalysis,
    QualityReview,
    TestCase,
    TestPlan,
    WorkflowResult,
    WorkflowTrace,
    WorkflowTraceStep,
    new_id,
    to_dict,
    utc_now_iso,
)
from .store import ArtifactStore


class TestWorkflowOrchestrator:
    def __init__(
        self,
        artifact_dir: str | Path = "artifacts",
        executor_mode: str = "simulated",
        executor_config: str | Path | None = None,
        failure_rules: str | Path | None = None,
        report_profile: str | Path | None = None,
        history_defects: str | Path | None = None,
        llm_client: LLMClient | None = None,
        llm_agents: set[str] | None = None,
    ) -> None:
        llm_agents = llm_agents or set()
        unsupported_agents = llm_agents - {"plan", "cases", "failure", "report"}
        if unsupported_agents:
            raise ValueError(f"Unsupported LLM agents: {', '.join(sorted(unsupported_agents))}")

        self.store = ArtifactStore(artifact_dir)
        self.parser = DocumentParserAgent()
        self.planner = TestPlanGeneratorAgent(llm_client=llm_client if "plan" in llm_agents else None)
        self.case_generator = TestCaseGeneratorAgent(llm_client=llm_client if "cases" in llm_agents else None)
        self.quality_reviewer = QualityReviewAgent()
        self.dispatcher = ExecutionDispatcherAgent()
        self.executor = self._build_executor(executor_mode, executor_config)
        self.collector = ResultCollectorAgent()
        self.analyzer = FailureAnalyzerAgent(
            failure_rules,
            history_defects,
            llm_client=llm_client if "failure" in llm_agents else None,
        )
        self.candidate_generator = DefectCandidateGeneratorAgent()
        self.reporter = ReportGeneratorAgent(report_profile, llm_client=llm_client if "report" in llm_agents else None)

    def run(self, source_name: str, raw_text: str, batch_size: int = 4) -> WorkflowResult:
        # 生成唯一 workflow id，既作为主产物目录名，也用于隔离执行证据。
        run_id = f"wf-{uuid4().hex[:10]}"
        run_dir = self.store.create_run_dir(run_id)
        self._prepare_executor_run(run_id)

        trace = WorkflowTrace(run_id=run_id, status="running", started_at=utc_now_iso())
        trace_clock = perf_counter()

        try:
            # 解析文档，获得结构化需求、模块、规则和风险信息。
            document = self._trace_step(trace, "文档解析", lambda: self.parser.run(source_name=source_name, raw_text=raw_text))
            # 根据文档结构生成测试计划。
            plan = self._trace_step(trace, "测试计划生成", lambda: self.planner.run(document))
            # 根据测试计划生成测试用例。
            cases = self._trace_step(trace, "测试用例生成", lambda: self.case_generator.run(plan, document))
            # 执行前评审测试计划和用例质量，提前暴露覆盖与可执行性问题。
            quality_review = self._trace_step(trace, "质量评审", lambda: self.quality_reviewer.run(plan, cases))
            # 给用例排序并切分批次。
            dispatch = self._trace_step(trace, "执行调度", lambda: self.dispatcher.run(cases, batch_size=batch_size))

            # 建立 case_id 到用例对象的映射，方便执行结果回溯到原始用例。
            case_map = {case.case_id: case for case in cases}
            # 执行用例并收集执行器返回的结果。
            results = self._trace_step(trace, "用例执行", lambda: self._execute_cases(dispatch.ordered_case_ids, case_map, document))
            # 汇总通过率、失败率、阻塞数等指标。
            summary = self._trace_step(trace, "结果汇总", lambda: self.collector.run(results))
            # 对失败和阻塞用例做规则化归因分析，并匹配历史缺陷。
            analyses = self._trace_step(trace, "失败分析", lambda: self._analyze_failures(summary.failure_results, case_map, document))
            # 对未匹配历史缺陷的失败进行候选沉淀，供人工确认后加入历史缺陷库。
            defect_candidates = self._trace_step(trace, "失败沉淀", lambda: self.candidate_generator.run(analyses, results, cases))

            # 保存每个阶段的结构化产物，便于问题定位和二次加工。
            self.store.save_json(run_dir / "document.json", to_dict(document))
            self.store.save_json(run_dir / "plan.json", to_dict(plan))
            self.store.save_json(run_dir / "cases.json", [to_dict(case) for case in cases])
            self.store.save_json(run_dir / "quality_review.json", to_dict(quality_review))
            self.store.save_json(run_dir / "dispatch.json", to_dict(dispatch))
            self.store.save_json(run_dir / "results.json", [to_dict(result) for result in results])
            self.store.save_json(run_dir / "analyses.json", [to_dict(item) for item in analyses])
            self.store.save_json(run_dir / "defect_candidates.json", [to_dict(item) for item in defect_candidates])

            # 报告生成前先给主流程做一次收口，这样报告里的流程状态不是 running。
            trace.status = "passed"
            self._finalize_trace(trace, trace_clock)

            # 生成最终 Markdown 测试报告。
            report_path = run_dir / "report.md"
            self._trace_step(
                trace,
                "报告生成",
                lambda: self.reporter.run(document, plan, cases, quality_review, trace, summary, analyses, defect_candidates, report_path),
            )

            trace.status = "passed"
            self._finalize_trace(trace, trace_clock)
            self.store.save_json(run_dir / "workflow_trace.json", to_dict(trace))
            self.store.save_json(
                run_dir / "summary.json",
                {
                    "run_id": run_id,
                    "source_name": source_name,
                    "total": summary.total,
                    "passed": summary.passed,
                    "failed": summary.failed,
                    "blocked": summary.blocked,
                    "skipped": summary.skipped,
                    "pass_rate": summary.pass_rate,
                    "quality_score": quality_review.score,
                    "quality_grade": quality_review.grade,
                    "quality_issue_count": quality_review.issue_count,
                    "candidate_count": len(defect_candidates),
                    "trace_steps": len(trace.steps),
                    "trace_status": trace.status,
                    "report_path": str(report_path),
                },
            )

            return WorkflowResult(
                run_id=run_id,
                source_name=source_name,
                document=document,
                plan=plan,
                cases=cases,
                execution_results=results,
                analyses=analyses,
                defect_candidates=defect_candidates,
                quality_review=quality_review,
                workflow_trace=trace,
                report_path=str(report_path),
                artifact_dir=str(run_dir),
            )
        except Exception:
            trace.status = "failed"
            self._finalize_trace(trace, trace_clock)
            self.store.save_json(run_dir / "workflow_trace.json", to_dict(trace))
            raise

    def _trace_step(self, trace: WorkflowTrace, name: str, func):
        started_at = utc_now_iso()
        start = perf_counter()
        step = WorkflowTraceStep(step_id=new_id("step"), name=name, status="running", started_at=started_at)
        trace.steps.append(step)
        try:
            result = func()
            step.status = "passed"
            return result
        except Exception as exc:
            step.status = "failed"
            step.error = str(exc)
            raise
        finally:
            step.ended_at = utc_now_iso()
            step.duration_ms = int((perf_counter() - start) * 1000)

    def _finalize_trace(self, trace: WorkflowTrace, trace_clock: float) -> None:
        trace.ended_at = utc_now_iso()
        trace.duration_ms = int((perf_counter() - trace_clock) * 1000)

    def _prepare_executor_run(self, run_id: str) -> None:
        # 如果执行器需要感知当前 workflow，就在这里把 run_id 传给它。
        start_run = getattr(self.executor, "start_run", None)
        if callable(start_run):
            start_run(run_id)

    def _execute_cases(
        self,
        ordered_case_ids: List[str],
        case_map: dict[str, TestCase],
        document: DocumentContext,
    ) -> List[ExecutionResult]:
        results: List[ExecutionResult] = []
        for case_id in ordered_case_ids:
            case = case_map[case_id]
            results.append(self.executor.execute(case, document))
        return results

    def _analyze_failures(
        self,
        failures: List[ExecutionResult],
        case_map: dict[str, TestCase],
        document: DocumentContext,
    ) -> List[FailureAnalysis]:
        analyses: List[FailureAnalysis] = []
        for failure in failures:
            analyses.append(self.analyzer.analyze(failure, case_map[failure.case_id], document))
        return analyses

    def _build_executor(self, executor_mode: str, executor_config: str | Path | None):
        # 根据命令行参数选择执行器：模拟执行器用于演示，命令执行器用于接真实测试工具。
        if executor_mode == "simulated":
            return SimulatedExecutor()
        if executor_mode == "command":
            return CommandExecutor(executor_config)
        raise ValueError(f"Unsupported executor mode: {executor_mode}")
