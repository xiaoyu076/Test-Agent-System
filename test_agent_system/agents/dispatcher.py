from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from ..schemas import TestCase


@dataclass
class DispatchPlan:
    ordered_case_ids: List[str]
    batches: List[List[str]] = field(default_factory=list)
    skipped_case_ids: List[str] = field(default_factory=list)


class ExecutionDispatcherAgent:
    PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

    def run(self, cases: List[TestCase], batch_size: int = 4) -> DispatchPlan:
        # 调度策略：先按优先级排序，再按 batch_size 切成多个执行批次。
        ordered = sorted(cases, key=lambda item: (self.PRIORITY_ORDER.get(item.priority, 9), item.module, item.case_id))
        executable = [case.case_id for case in ordered if case.automatable]
        skipped = [case.case_id for case in ordered if not case.automatable]
        batches: List[List[str]] = []
        for index in range(0, len(executable), batch_size):
            batches.append(executable[index : index + batch_size])
        return DispatchPlan(ordered_case_ids=[case.case_id for case in ordered], batches=batches, skipped_case_ids=skipped)
