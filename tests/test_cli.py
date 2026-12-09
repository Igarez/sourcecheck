import io
import json

from sourcecheck.cli import _style, main


def test_exit_codes(example, write_claims, tmp_path, capsys):
    good = write_claims(
        [
            {
                "id": "c1",
                "text": "t",
                "source": "src",
                "date": "2026",
                "confidence": "verified",
                "quote": "hola",
            }
        ],
        "hola mundo",
    )
    assert main(["check", str(good), "--no-color"]) == 0
    assert main([str(example), "--no-color"]) == 1
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert main([str(bad)]) == 2
    assert main([str(tmp_path / "missing.json")]) == 2


def test_report_shows_the_closest_passage(example, capsys):
    main([str(example), "--no-color"])
    out = capsys.readouterr().out
    assert "vmos-workers-rounded" in out
    assert "closest:" in out and "1.500" in out
    assert "12 of 14 words match, in order" in out
    assert "2 of 3 passed" in out and "1 without a quote" in out


def test_json_output(example, capsys):
    main([str(example), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["summary"] == {"pass": 2, "fail": 1, "skip": 1}
    rounded = next(r for r in data["results"] if r["id"] == "vmos-workers-rounded")
    assert rounded["problems"][0]["code"] == "quote_not_found"


def test_stamp_command(write_claims, capsys):
    claim = {"id": "c1", "text": "t", "source": "src", "date": "2026", "confidence": "verified",
             "quote": "hola"}  # fmt: skip
    path = write_claims([claim], "hola mundo")
    assert main(["stamp", str(path), "--no-color"]) == 0
    assert "1 stamped" in capsys.readouterr().out
    main(["check", str(path), "--no-color"])
    assert "unchanged since verified" in capsys.readouterr().out


def test_plain_symbols_on_consoles_without_unicode():
    stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    s = _style(stream, no_color=True)
    assert (s.ok, s.bad, s.lq) == ("OK", "FAIL", '"')
