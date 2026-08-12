from __future__ import annotations

from ..schemas import CollectionSummary, ExecutionResult, unique


class ResultCollectorAgent:
    def run(self, results: list[ExecutionResult]) -> CollectionSummary:
        total = len(results)
        passed = sum(1 for item in results if item.status == "passed")
        failed = sum(1 for item in results if item.status == "failed")
        blocked = sum(1 for item in results if item.status == "blocked")
        skipped = sum(1 for item in results if item.status == "skipped")
        pass_rate = round(passed / total, 4) if total else 0.0
        failure_results = [item for item in results if item.status in {"failed", "blocked"}]
        return CollectionSummary(
            total=total,
            passed=passed,
            failed=failed,
            blocked=blocked,
            skipped=skipped,
            pass_rate=pass_rate,
            failure_results=failure_results,
            all_results=results,
        )

