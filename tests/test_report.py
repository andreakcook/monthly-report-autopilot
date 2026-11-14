"""The report figures (the Python twins of the DAX measures) match the truth file and lead with wins."""

import json

import pytest

from report import build_report
from rules import ROOT

TRUTH = json.loads((ROOT / "sample-data" / "truth.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def october():
    return build_report()


def test_report_month_is_the_latest_month_with_data(october):
    assert october["report_month"] == "2026-10-01"
    assert october["prior_month_label"] == "September 2026"


def test_totals_match_the_truth(october):
    for key in ("households", "services", "new_households"):
        assert october["totals"][key]["now"] == TRUTH["months"]["2026-10"][key]
        assert october["totals"][key]["prior"] == TRUTH["months"]["2026-09"][key]


def test_wins_come_first(october):
    met = [p for p in october["programs"] if p["target_met"]]
    assert october["programs_at_target"] == len(met) == 3
    assert october["wins_headline"].startswith("3 of 4 programs at or above")
    assert october["movers"][0]["households"]["change"] == max(m["households"]["change"] for m in october["movers"])


def test_each_program_matches_the_truth(october):
    for program in october["programs"]:
        truth = TRUTH["months"]["2026-10"]["programs"][program["program_id"]]
        assert program["households"]["now"] == truth["households"]
        assert program["target"] == truth["target"]


def test_the_why_comes_from_the_notes_sheet(october):
    assert len(october["notes"]) == 4
    assert any("Saturday pantry hours" in n["note"] for n in october["notes"])
