from __future__ import annotations

import argparse
import os
from pathlib import Path

from .document_loader import DocumentLoader
from .llm.client import LLMClient
from .orchestrator import TestWorkflowOrchestrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the multi-agent test workflow prototype.")
    # --input 是输入文档路径，支持 md/txt/json/csv/docx 等格式。
    parser.add_argument("--input", type=str, default="samples/requirements.md", help="Path to the source document.")
    parser.add_argument("--output-dir", type=str, default="artifacts", help="Directory for workflow artifacts.")
    parser.add_argument("--batch-size", type=int, default=4, help="Execution batch size.")
    parser.add_argument(
        "--executor",
        choices=["simulated", "command"],
        default="simulated",
        help="Executor mode. simulated is for demo; command connects local test commands.",
    )
    parser.add_argument("--executor-config", type=str, default=None, help="JSON config for command executor.")
    parser.add_argument("--failure-rules", type=str, default=None, help="JSON rules for failure attribution.")
    parser.add_argument("--history-defects", type=str, default=None, help="JSON history defect library for similarity matching.")
    parser.add_argument("--report-profile", type=str, default=None, help="JSON profile for report sections and advice.")
    parser.add_argument("--llm-provider", choices=["none", "openai", "azure", "local"], default="none", help="LLM provider.")
    parser.add_argument("--llm-model", type=str, default="", help="LLM model or deployment name.")
    parser.add_argument("--llm-base-url", type=str, default=None, help="LLM base URL.")
    parser.add_argument("--llm-api-key-env", type=str, default="OPENAI_API_KEY", help="Environment variable that stores the API key.")
    parser.add_argument("--llm-agents", type=str, default="", help="Comma-separated LLM-enabled agents: plan,cases,failure,report.")
    parser.add_argument("--llm-timeout", type=int, default=60, help="LLM timeout in seconds.")
    parser.add_argument("--llm-max-retries", type=int, default=1, help="LLM retry count for request errors.")
    parser.add_argument("--llm-api-version", type=str, default="2024-02-15-preview", help="Azure API version.")
    return parser


def main() -> int:
    parser = build_parser()
    # 获取所有命令行参数，如 input、executor、output-dir、batch-size 等。
    args = parser.parse_args()

    # 如果没有输入需求文档就报异常。
    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    # 文档加载器会统一按 UTF-8 读取，并把结构化文件转换成普通文本。
    raw_text = DocumentLoader().load(input_path)

    # 初始化流程编排器，按参数选择执行器，并接入失败规则/历史缺陷库。
    llm_client = None
    llm_agents = {item.strip() for item in args.llm_agents.split(",") if item.strip()}
    if args.llm_provider != "none":
        api_key = os.getenv(args.llm_api_key_env, "")
        llm_client = LLMClient(
            provider=args.llm_provider,
            model=args.llm_model,
            api_key=api_key,
            base_url=args.llm_base_url,
            timeout_seconds=args.llm_timeout,
            max_retries=args.llm_max_retries,
            api_version=args.llm_api_version,
        )

    orchestrator = TestWorkflowOrchestrator(
        artifact_dir=args.output_dir,
        executor_mode=args.executor,
        executor_config=args.executor_config,
        failure_rules=args.failure_rules,
        history_defects=args.history_defects,
        report_profile=args.report_profile,
        llm_client=llm_client,
        llm_agents=llm_agents,
    )

    # 传入输入文件名、文档正文内容和执行批次，启动整条 Agent 流程。
    result = orchestrator.run(source_name=input_path.name, raw_text=raw_text, batch_size=args.batch_size)

    # 输出流程结果，完整产物会保存在 Artifact Dir 中。
    print(f"Run ID: {result.run_id}")
    print(f"Artifact Dir: {result.artifact_dir}")
    print(f"Report: {result.report_path}")
    print(f"Cases: {len(result.cases)}")
    print(f"Failures analyzed: {len(result.analyses)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
