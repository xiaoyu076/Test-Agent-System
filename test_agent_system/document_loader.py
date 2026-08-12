from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree


class DocumentLoader:
    """把不同格式的输入文档统一转换为 UTF-8 文本。"""

    TEXT_SUFFIXES = {".md", ".txt", ".log", ".yaml", ".yml"}

    def load(self, input_path: str | Path) -> str:
        path = Path(input_path)
        suffix = path.suffix.lower()

        if suffix in self.TEXT_SUFFIXES:
            return path.read_text(encoding="utf-8")
        if suffix == ".json":
            return self._load_json(path)
        if suffix == ".csv":
            return self._load_csv(path)
        if suffix == ".docx":
            return self._load_docx(path)

        raise ValueError(
            f"Unsupported document type: {suffix}. "
            "Supported: .md, .txt, .log, .yaml, .yml, .json, .csv, .docx"
        )

    def _load_json(self, path: Path) -> str:
        data = json.loads(path.read_text(encoding="utf-8"))
        return "\n".join(self._flatten_json(data))

    def _flatten_json(self, value: Any, prefix: str = "") -> Iterable[str]:
        # 这里把结构化 JSON 拉平成文本，方便后续规划 Agent 统一处理。
        if isinstance(value, dict):
            for key, item in value.items():
                next_prefix = f"{prefix}.{key}" if prefix else str(key)
                yield from self._flatten_json(item, next_prefix)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                yield from self._flatten_json(item, f"{prefix}[{index}]")
        else:
            yield f"{prefix}: {value}"

    def _load_csv(self, path: Path) -> str:
        with path.open("r", encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            rows = []
            for index, row in enumerate(reader, start=1):
                values = [f"{key}={value}" for key, value in row.items()]
                rows.append(f"row {index}: " + ", ".join(values))
            return "\n".join(rows)

    def _load_docx(self, path: Path) -> str:
        # docx 本质是 zip 包，这里只抽取 word/document.xml 中的正文文本。
        with zipfile.ZipFile(path) as archive:
            xml_bytes = archive.read("word/document.xml")

        root = ElementTree.fromstring(xml_bytes)
        namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paragraphs = []
        for paragraph in root.findall(".//w:p", namespace):
            texts = [node.text or "" for node in paragraph.findall(".//w:t", namespace)]
            line = "".join(texts).strip()
            if line:
                paragraphs.append(line)
        return "\n".join(paragraphs)

