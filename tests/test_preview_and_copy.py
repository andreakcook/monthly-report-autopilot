"""The HTML preview shows current figures, and every text file follows the copy rules."""

import json
import re

import build_preview
from rules import ROOT

TEXT_SUFFIXES = {".md", ".html", ".py", ".json", ".tmdl", ".yml", ".js", ".csv", ".txt", ".pq"}
SKIP_DIRS = {".git", ".pytest_cache", "__pycache__", ".venv"}
BANNED = [
    (r"\u2014", "em dash"),
    (r"\binsights?\b", "insights"),
    (r"\bleverag", "leverage"),
    (r"\beas(y|ily|ier)\b", "easy"),
    (r"\bdata-driven\b", "data-driven"),
    (r"\bactionable\b", "actionable"),
    (r"\bbest-in-class\b", "best-in-class"),
    (r"\bunlock", "unlock"),
    (r"\bseamless", "seamless"),
]
PHONE = re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b")


def text_files():
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES and not SKIP_DIRS & set(path.parts):
            if path.name != "test_preview_and_copy.py":
                yield path


def test_preview_data_is_current():
    text = (ROOT / "data" / "report-data.js").read_text(encoding="utf-8")
    committed = json.loads(text.split("window.REPORT = ", 1)[1].rstrip().rstrip(";"))
    fresh = json.loads(json.dumps(build_preview.build(), default=str))
    assert committed == fresh


def test_preview_has_every_element_it_renders_into():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for element_id in re.findall(r'getElementById\("([\w-]+)"\)', html):
        assert f'id="{element_id}"' in html, element_id
    assert "data/report-data.js" in html


def test_copy_rules():
    problems = []
    for path in text_files():
        text = path.read_text(encoding="utf-8")
        for pattern, label in BANNED:
            for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                problems.append(f"{path.relative_to(ROOT)}:{text.count(chr(10), 0, match.start()) + 1} {label}")
    assert problems == []


def test_no_phone_numbers():
    for path in text_files():
        if path.name == "report-data.js":
            continue
        assert not PHONE.search(path.read_text(encoding="utf-8")), path


def test_credit_is_andrea_only():
    assert "Built by Andrea K. Cook" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Copyright (c) 2026 Andrea K. Cook" in (ROOT / "LICENSE").read_text(encoding="utf-8")
