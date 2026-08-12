from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List

from ..config import load_json_config
from ..schemas import DocumentContext, ExecutionResult, TestCase, new_id


DEFAULT_COMMAND_CONFIG: Dict[str, Any] = {
    "timeout_seconds": 30,
    "working_dir": ".",
    "default_command": ["python", "-c", "print('case {case_id} passed')"],
    "commands": {},
    "artifact_dir": "artifacts/command_executor/{run_id}",
}


class CommandExecutor:
    """把测试用例映射为本地命令，适合接入 pytest、playwright、接口脚本等真实工具。"""

    def __init__(self, config_path: str | Path | None = None) -> None:
        self.config = load_json_config(config_path, DEFAULT_COMMAND_CONFIG)
        self.run_id = "standalone"

    def start_run(self, run_id: str) -> None:
        # 编排器每次启动流程时都会传入 workflow run_id，用于隔离本次运行的证据文件。
        self.run_id = run_id

    def execute(self, case: TestCase, document: DocumentContext) -> ExecutionResult:
        run_id = new_id("run")
        artifact_path = self._artifact_path(case)
        command = self._resolve_command(case, artifact_path)
        start = time.perf_counter()

        if not case.automatable:
            return ExecutionResult(
                run_id=run_id,
                case_id=case.case_id,
                status="skipped",
                logs=["当前用例标记为不可自动化，执行器跳过。"],
                screenshots=[],
                coverage={"module": case.module, "case_type": case.case_type, "executor": "command"},
                duration_ms=0,
                evidence=[],
                command=command,
                exit_code=None,
            )

        try:
            completed = subprocess.run(
                command,
                cwd=self.config.get("working_dir", "."),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=int(self.config.get("timeout_seconds", 30)),
                check=False,
            )
            duration_ms = int((time.perf_counter() - start) * 1000)
            command_logs = self._build_logs(completed.stdout, completed.stderr)
            artifact = self._load_artifact(artifact_path)
            status = str(artifact.get("status") or ("passed" if completed.returncode == 0 else "failed"))

            return ExecutionResult(
                run_id=run_id,
                case_id=case.case_id,
                status=status,
                logs=self._merge_logs(command_logs, artifact),
                screenshots=list(artifact.get("screenshots", [])),
                coverage=artifact.get("coverage") or {"module": case.module, "case_type": case.case_type, "executor": "command"},
                duration_ms=int(artifact.get("duration_ms") or duration_ms),
                evidence=list(artifact.get("evidence", [])),
                command=command,
                exit_code=completed.returncode,
            )
        except subprocess.TimeoutExpired as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            logs = self._build_logs(exc.stdout or "", exc.stderr or "")
            logs.append("TimeoutError: command execution timed out")
            return ExecutionResult(
                run_id=run_id,
                case_id=case.case_id,
                status="blocked",
                logs=logs,
                screenshots=[],
                coverage={"module": case.module, "case_type": case.case_type, "executor": "command"},
                duration_ms=duration_ms,
                evidence=[str(artifact_path)],
                command=command,
                exit_code=None,
            )

    def _resolve_command(self, case: TestCase, artifact_path: Path) -> List[str]:
        commands = self.config.get("commands", {})
        template = commands.get(case.case_type) or commands.get(case.module) or self.config["default_command"]
        return [self._format_part(str(part), case, artifact_path) for part in template]

    def _format_part(self, part: str, case: TestCase, artifact_path: Path) -> str:
        # 配置里可以使用这些占位符，把 Agent 生成的用例信息传给真实测试脚本。
        return part.format(
            run_id=self.run_id,
            case_id=case.case_id,
            module=case.module,
            case_type=case.case_type,
            title=case.title,
            priority=case.priority,
            artifact_path=str(artifact_path),
        )

    def _artifact_path(self, case: TestCase) -> Path:
        # 每条用例对应一个结构化证据文件，并按 workflow run_id 分目录隔离历史运行。
        artifact_dir_template = str(self.config.get("artifact_dir", "artifacts/command_executor/{run_id}"))
        artifact_dir = Path(artifact_dir_template.format(run_id=self.run_id))
        artifact_dir.mkdir(parents=True, exist_ok=True)
        safe_case_id = case.case_id.replace("/", "_").replace("\\", "_")
        return artifact_dir / f"{safe_case_id}.json"

    def _load_artifact(self, artifact_path: Path) -> Dict[str, Any]:
        # 如果测试脚本输出了 JSON 证据，则优先使用其中的状态、日志和覆盖率。
        if not artifact_path.exists():
            return {}
        try:
            return json.loads(artifact_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError:
            return {"logs": [f"Artifact file is not valid JSON: {artifact_path}"]}

    def _merge_logs(self, command_logs: List[str], artifact: Dict[str, Any]) -> List[str]:
        # 命令行日志和证据文件日志都保留，方便失败分析 Agent 做归因。
        artifact_logs = [str(item) for item in artifact.get("logs", [])]
        return command_logs + [item for item in artifact_logs if item not in command_logs]

    def _build_logs(self, stdout: str, stderr: str) -> List[str]:
        logs: List[str] = []
        if stdout.strip():
            logs.extend(stdout.strip().splitlines())
        if stderr.strip():
            logs.extend(stderr.strip().splitlines())
        if not logs:
            logs.append("Command finished without output.")
        return logs
