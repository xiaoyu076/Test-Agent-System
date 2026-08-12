from __future__ import annotations

from hashlib import md5

from ..schemas import DocumentContext, ExecutionResult, TestCase, new_id


class SimulatedExecutor:
    def execute(self, case: TestCase, document: DocumentContext) -> ExecutionResult:
        # 模拟执行器不调用真实系统，只根据用例类型构造稳定的执行结果。
        run_id = new_id("run")
        fingerprint = md5(f"{case.case_id}:{case.title}:{document.doc_id}".encode("utf-8")).hexdigest()
        duration_ms = 80 + int(fingerprint[:4], 16) % 420

        if not case.automatable:
            return ExecutionResult(
                run_id=run_id,
                case_id=case.case_id,
                status="skipped",
                logs=["Case is marked as non-automatable."],
                screenshots=[],
                coverage={"module": case.module, "case_type": case.case_type},
                duration_ms=0,
                evidence=[],
            )

        status, logs = self._decide_status(case, document)
        screenshots = []
        evidence = []
        if status != "passed":
            screenshots.append(f"evidence/{case.case_id}.png")
            evidence.append(f"trace/{case.case_id}.log")

        return ExecutionResult(
            run_id=run_id,
            case_id=case.case_id,
            status=status,
            logs=logs,
            screenshots=screenshots,
            coverage={"module": case.module, "case_type": case.case_type},
            duration_ms=duration_ms,
            evidence=evidence,
        )

    def _decide_status(self, case: TestCase, document: DocumentContext) -> tuple[str, list[str]]:
        # 这里故意让反向/边界用例产生失败，用来演示结果采集和失败分析链路。
        if case.case_type == "negative":
            return "failed", ["AssertionError: expected validation failure but received success response"]
        if case.case_type == "boundary":
            if any(token in f"{case.module} {case.title} {document.title}".lower() for token in ["payment", "支付", "order", "订单", "inventory", "库存"]):
                return "failed", ["AssertionError: boundary input was accepted unexpectedly"]
            return "passed", ["Boundary input handled correctly."]
        if case.case_type == "performance":
            if any(token in document.raw_text.lower() for token in ["timeout", "超时", "performance", "性能"]):
                return "blocked", ["TimeoutError: performance probe exceeded configured threshold"]
            return "passed", ["Performance probe completed within threshold."]
        return "passed", ["Case passed with expected output."]
