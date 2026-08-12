from __future__ import annotations

from typing import Protocol

from ..schemas import DocumentContext, ExecutionResult, TestCase


class TestExecutor(Protocol):
    """执行器协议：真实执行器和模拟执行器都遵循这个接口。"""

    def execute(self, case: TestCase, document: DocumentContext) -> ExecutionResult:
        ...

