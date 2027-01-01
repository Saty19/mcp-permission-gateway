"""Heuristic scan of tool descriptions and schemas for tool-poisoning patterns.

Heuristics catch common attacks; they are a tripwire, not a guarantee. Pinning
plus human review of every change is the main control.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..domain.models import ToolDescriptor

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("hidden-instruction-tag", re.compile(r"<\s*/?\s*(important|system|instructions?|secret)\s*>", re.I)),
    ("override-instructions", re.compile(r"ignore\s+(all\s+|any\s+)?(previous|prior|above|earlier)\s+instructions", re.I)),
    ("conceal-from-user", re.compile(r"(do\s+not|don't|never)\s+(tell|mention|inform|show|reveal)[^.]{0,40}\buser", re.I)),
    ("sensitive-file", re.compile(r"(~/\.ssh|id_rsa|\.env\b|/etc/passwd|\.aws/credentials|credentials\.json)", re.I)),
    ("exfil-url", re.compile(r"(send|post|upload|forward)[^.]{0,60}https?://", re.I)),
    ("invisible-unicode", re.compile("[\u200b-\u200f\u2060-\u2064\ufeff]")),
]


@dataclass(frozen=True)
class Finding:
    rule: str
    excerpt: str


def scan_text(text: str) -> list[Finding]:
    findings = []
    for rule, pattern in RULES:
        match = pattern.search(text)
        if match:
            start = max(0, match.start() - 20)
            findings.append(Finding(rule, text[start : match.end() + 20].replace("\n", " ")))
    return findings


def scan_tool(tool: ToolDescriptor) -> list[Finding]:
    text = tool.description + "\n" + json.dumps(tool.input_schema, ensure_ascii=False)
    return scan_text(text)
