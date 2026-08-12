from __future__ import annotations

import re
from typing import List

from ..schemas import DocumentContext, new_id, unique


KEYWORD_MAP = {
    "login": "auth",
    "登录": "auth",
    "permission": "auth",
    "权限": "auth",
    "payment": "payment",
    "支付": "payment",
    "order": "order",
    "订单": "order",
    "inventory": "inventory",
    "库存": "inventory",
    "timeout": "environment",
    "超时": "environment",
    "performance": "performance",
    "性能": "performance",
    "security": "security",
    "安全": "security",
    "exception": "negative",
    "异常": "negative",
    "边界": "boundary",
    "boundary": "boundary",
}


class DocumentParserAgent:
    def run(self, source_name: str, raw_text: str) -> DocumentContext:
        # 先按行清洗空白内容，后续的标题、章节和列表都基于这些行解析。
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        title = self._extract_title(lines, source_name)
        modules, rules, risks = self._extract_structured_items(lines, raw_text)
        keywords = self._extract_keywords(raw_text)
        if not modules:
            modules = [title]
        return DocumentContext(
            doc_id=new_id("doc"),
            source_name=source_name,
            title=title,
            raw_text=raw_text,
            modules=modules,
            rules=rules,
            risks=risks,
            keywords=keywords,
        )

    def _extract_title(self, lines: List[str], source_name: str) -> str:
        # Markdown 文档优先使用一级标题；没有标题时退回文件名。
        for line in lines:
            if line.startswith("#"):
                return line.lstrip("#").strip() or source_name
        return source_name

    def _extract_structured_items(self, lines: List[str], raw_text: str) -> tuple[List[str], List[str], List[str]]:
        # 根据常见章节名把列表项归类为接口/模块、规范规则和风险点。
        modules: List[str] = []
        rules = [line for line in lines if any(token in line for token in ["必须", "应当", "需要", "should", "must"])]
        risks: List[str] = []
        current_section = ""
        for line in lines:
            if line.startswith("## "):
                current_section = line[3:].strip()
                continue
            if line.startswith("# "):
                continue
            if not line.startswith("- "):
                continue

            content = line[2:].strip()
            if current_section in {"接口说明", "API", "接口", "接口定义"}:
                modules.append(content)
            elif current_section in {"规范", "要求", "规则"}:
                rules.append(content)
            elif current_section in {"风险", "风险点"}:
                risks.append(content)
            elif current_section in {"功能", "场景"} and any(
                token in content for token in ["接口", "模块", "功能", "场景", "流程"]
            ):
                modules.append(content)

        for keyword, label in KEYWORD_MAP.items():
            if keyword.lower() in raw_text.lower():
                risks.append(label)
        return unique(modules), unique(rules), unique(risks)

    def _extract_keywords(self, raw_text: str) -> List[str]:
        # 关键词用于指导后续测试策略，例如权限、支付、边界、性能等。
        keywords = []
        for keyword in KEYWORD_MAP:
            if keyword.lower() in raw_text.lower():
                keywords.append(keyword)
        return unique(keywords)
