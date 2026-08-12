from __future__ import annotations

from pathlib import Path

from .client import LLMClient
from .schemas import (
    validate_cases_payload,
    validate_failure_analysis_payload,
    validate_plan_payload,
    validate_report_payload,
)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")

