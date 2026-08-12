from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import uuid4


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:8]}"


def unique(items: List[str]) -> List[str]:
    seen = set()
    output: List[str] = []
    for item in items:
        item = item.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        output.append(item)
    return output


def to_dict(obj: Any) -> Dict[str, Any]:
    return asdict(obj)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class DocumentContext:
    doc_id: str
    source_name: str
    title: str
    raw_text: str
    doc_type: str = "requirements"
    modules: List[str] = field(default_factory=list)
    rules: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)


@dataclass
class TestPlan:
    plan_id: str
    title: str
    scope: List[str]
    strategy: List[str]
    risk_items: List[str]
    priority_rules: List[str]
    entry_criteria: List[str]
    exit_criteria: List[str]


@dataclass
class TestCase:
    case_id: str
    module: str
    title: str
    case_type: str
    priority: str
    preconditions: List[str]
    steps: List[str]
    test_data: List[str]
    expected_result: str
    automatable: bool = True


@dataclass
class ExecutionResult:
    run_id: str
    case_id: str
    status: str
    logs: List[str]
    screenshots: List[str]
    coverage: Dict[str, Any]
    duration_ms: int
    evidence: List[str] = field(default_factory=list)
    command: List[str] = field(default_factory=list)
    exit_code: int | None = None


@dataclass
class FailureAnalysis:
    run_id: str
    case_id: str
    root_cause: str
    confidence: float
    defect_attribution: str
    regression_suggestion: str
    summary: str
    similar_defects: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class DefectCandidate:
    candidate_id: str
    title: str
    root_cause: str
    confidence: float
    case_type: str
    modules: List[str]
    affected_case_ids: List[str]
    sample_logs: List[str]
    evidence: List[str]
    trigger_reason: str
    suggested_owner: str
    status: str = "pending_review"
    suggested_history_defect: Dict[str, Any] = field(default_factory=dict)


@dataclass
class QualityIssue:
    issue_id: str
    severity: str
    category: str
    target: str
    message: str
    suggestion: str


@dataclass
class QualityReview:
    score: int
    grade: str
    issue_count: int
    blocking_issue_count: int
    warning_issue_count: int
    passed_checks: List[str]
    issues: List[QualityIssue] = field(default_factory=list)


@dataclass
class WorkflowTraceStep:
    step_id: str
    name: str
    status: str
    started_at: str
    ended_at: str | None = None
    duration_ms: int = 0
    details: Dict[str, Any] = field(default_factory=dict)
    error: str = ""


@dataclass
class WorkflowTrace:
    run_id: str
    status: str
    started_at: str
    ended_at: str | None = None
    duration_ms: int = 0
    steps: List[WorkflowTraceStep] = field(default_factory=list)


@dataclass
class CollectionSummary:
    total: int
    passed: int
    failed: int
    blocked: int
    skipped: int
    pass_rate: float
    failure_results: List[ExecutionResult] = field(default_factory=list)
    all_results: List[ExecutionResult] = field(default_factory=list)


@dataclass
class WorkflowResult:
    run_id: str
    source_name: str
    document: DocumentContext
    plan: TestPlan
    cases: List[TestCase]
    execution_results: List[ExecutionResult]
    analyses: List[FailureAnalysis]
    report_path: str
    artifact_dir: str
    defect_candidates: List[DefectCandidate] = field(default_factory=list)
    quality_review: QualityReview | None = None
    workflow_trace: WorkflowTrace | None = None
