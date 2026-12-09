import json

from sourcecheck import Options, check_file, fingerprint, stamp_file

SOURCE = "La obra emplea a más de 1.500 trabajadores, con un 80% de mano de obra rionegrina.\n"
GOOD = {
    "id": "c1",
    "text": "More than 1,500 workers.",
    "source": "src",
    "date": "2026-07-01",
    "confidence": "verified",
    "quote": "más de 1.500 trabajadores",
}


def codes(result):
    return {p.code for p in result.problems}


def test_the_example_passes_two_fails_one_and_skips_one(example):
    results = {r.id: r for r in check_file(example)}
    assert results["vmos-workers"].status == "pass"
    assert results["sierra-grande-locals"].status == "pass"
    assert results["vmos-workers-rounded"].status == "fail"
    assert codes(results["vmos-workers-rounded"]) == {"quote_not_found"}
    assert "1.500" in results["vmos-workers-rounded"].closest.text
    assert results["vmos-peak"].status == "skip"


def test_a_complete_claim_with_a_real_quote_passes(write_claims):
    [r] = check_file(write_claims([GOOD], SOURCE))
    assert r.status == "pass" and r.location == "line 1" and not r.stamped


def test_verified_claims_must_be_complete(write_claims):
    claim = {"id": "c1", "text": "x", "confidence": "verified"}
    [r] = check_file(write_claims([claim], SOURCE))
    assert r.status == "fail"
    assert [p.message for p in r.problems] == ["missing source", "missing date", "missing quote"]


def test_other_levels_need_not_be_complete_unless_required(write_claims):
    claim = {"id": "c1", "text": "x", "confidence": "probable"}
    path = write_claims([claim], SOURCE)
    assert check_file(path)[0].status == "skip"
    assert check_file(path, Options(require=frozenset({"probable"})))[0].status == "fail"


def test_a_wrong_quote_fails_at_any_confidence_level(write_claims):
    claim = dict(GOOD, confidence="probable", quote="más de 2.000 trabajadores")
    [r] = check_file(write_claims([claim], SOURCE))
    assert codes(r) == {"quote_not_found"}


def test_a_quote_without_a_source_fails_at_any_level(write_claims):
    claim = {"id": "c1", "text": "x", "confidence": "probable", "quote": "más de 1.500"}
    [r] = check_file(write_claims([claim], SOURCE))
    assert r.status == "fail" and r.problems[0].message == "missing source"


def test_dates_must_be_iso(write_claims):
    bad = [dict(GOOD, id=f"c{i}", date=d) for i, d in enumerate(["01/07/2026", "2026-13-01"])]
    ok = [dict(GOOD, id=f"k{i}", date=d) for i, d in enumerate(["2026", "2026-07"])]
    results = check_file(write_claims(bad + ok, SOURCE))
    assert [r.status for r in results] == ["fail", "fail", "pass", "pass"]


def test_undeclared_source_is_reported(write_claims):
    [r] = check_file(write_claims([dict(GOOD, source="ghost")], SOURCE))
    assert codes(r) == {"unknown_source"}


def test_url_only_source_asks_for_fetch(write_claims):
    path = write_claims([GOOD], SOURCE, sources={"src": {"url": "https://example.org"}})
    [r] = check_file(path)
    assert codes(r) == {"source_error"} and "--fetch" in r.problems[0].message


def test_sources_folder_is_searched_by_id(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "src.txt").write_text(SOURCE, encoding="utf-8")
    path = tmp_path / "claims.json"
    path.write_text(json.dumps([GOOD]), encoding="utf-8")
    [r] = check_file(path, Options(sources_dir=tmp_path / "docs"))
    assert r.status == "pass"


def test_a_claim_edited_after_stamping_fails(write_claims):
    stamped = dict(GOOD, fingerprint=fingerprint(GOOD))
    edited = dict(stamped, text="More than 2,000 workers.")
    results = check_file(write_claims([stamped, dict(edited, id="c2")], SOURCE))
    assert results[0].status == "pass" and results[0].stamped
    assert codes(results[1]) == {"changed_since_verified"}


def test_fingerprint_covers_value_but_not_formatting():
    assert fingerprint({"text": "a  b"}) == fingerprint({"text": "a b"})
    assert fingerprint({"text": "a", "value": 1500}) != fingerprint({"text": "a", "value": 2000})


def test_stamp_records_passing_claims_only(write_claims):
    bad = dict(GOOD, id="c2", quote="más de 2.000 trabajadores")
    path = write_claims([GOOD, bad], SOURCE)
    count, _ = stamp_file(path)
    assert count == 1
    saved = {c["id"]: c for c in json.loads(path.read_text(encoding="utf-8"))["claims"]}
    assert saved["c1"]["fingerprint"] == fingerprint(GOOD)
    assert "fingerprint" not in saved["c2"]
    assert [r.stamped for r in check_file(path)] == [True, False]


def test_stamp_accepts_a_reviewed_change(write_claims):
    edited = dict(GOOD, fingerprint="000000000000")
    path = write_claims([edited], SOURCE)
    assert check_file(path)[0].status == "fail"
    count, results = stamp_file(path)
    assert count == 1 and results[0].status == "pass"


def test_stamp_leaves_the_file_untouched_when_nothing_changes(write_claims):
    path = write_claims([dict(GOOD, quote="no está")], SOURCE)
    before = path.read_bytes()
    assert stamp_file(path)[0] == 0
    assert path.read_bytes() == before
