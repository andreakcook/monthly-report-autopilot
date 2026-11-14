"""The deploy script's local parts: what it would send, and what it would compare against."""

import json

import build_pbip
import publish_to_service as pub
from clean_exports import clean_folder


def test_parts_cover_every_project_file_and_skip_local_cache(tmp_path):
    project = build_pbip.build(tmp_path, pq_out=tmp_path / "pq")
    model = project / f"{build_pbip.PROJECT}.SemanticModel"
    (model / ".pbi").mkdir()
    (model / ".pbi" / "cache.abf").write_bytes(b"x")
    paths = {p["path"] for p in pub.parts(model)}
    assert "definition.pbism" in paths and "definition/model.tmdl" in paths
    assert not any(p.startswith(".pbi/") for p in paths)


def test_report_points_at_the_model_by_id():
    pbir = pub.report_pbir("abc-123")
    assert pbir["datasetReference"]["byConnection"]["pbiModelDatabaseName"] == "abc-123"
    json.dumps(pbir)


def test_expected_figures_cover_every_month_and_program():
    by_key, totals = pub.expected_figures()
    rows, audits = clean_folder()
    assert sum(v["Services"] for v in by_key.values()) == len(rows) == totals["Kept"]
    assert totals["Files"] == totals["Tied"] == len(audits)


def test_the_script_holds_no_secret_or_tenant():
    text = (pub.ROOT / "scripts" / "publish_to_service.py").read_text(encoding="utf-8")
    for marker in ("client_secret", "password", "2n2", ".onmicrosoft.com"):
        assert marker not in text.lower()
