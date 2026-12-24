import csv
import logging
import types

import deduplicate


def _fake_get(url, timeout, stream=False):
    assert stream is True
    status = 404 if "dead" in url else 200
    return types.SimpleNamespace(status_code=status, close=lambda: None)


def test_slow_200_url_is_kept_with_warning(tmp_path, monkeypatch, caplog):
    source = tmp_path / "input.csv"
    output = tmp_path / "output.csv"
    source.write_text("https://slow.example.com\n", encoding="utf-8")
    monkeypatch.setattr(deduplicate.requests, "get", _fake_get)
    monkeypatch.setattr(deduplicate, "SLOW_THRESHOLD_SECONDS", -1)

    with caplog.at_level(logging.WARNING, logger="deduplicate"):
        deduplicate.deduplicate_file(str(source), str(output))

    assert output.read_text(encoding="utf-8").strip() == "https://slow.example.com"
    assert "is slow" in caplog.text


def test_output_keeps_original_order_and_deduplicates(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    output = tmp_path / "output.csv"
    source.write_text(
        "https://a.example.com\nhttps://b.example.com\n"
        "https://a.example.com\nhttps://dead.example.com\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(deduplicate.requests, "get", _fake_get)

    deduplicate.deduplicate_file(str(source), str(output))

    assert output.read_text(encoding="utf-8").splitlines() == [
        "https://a.example.com",
        "https://b.example.com",
    ]
    assert not (tmp_path / "output.csv.tmp").exists()


def test_failed_replace_leaves_output_intact_without_temp(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    output = tmp_path / "output.csv"
    source.write_text("https://a.example.com\n", encoding="utf-8")
    output.write_text("original\n", encoding="utf-8")
    monkeypatch.setattr(deduplicate.requests, "get", _fake_get)
    monkeypatch.setattr(deduplicate.os, "replace", lambda src, dst: (_ for _ in ()).throw(OSError("boom")))

    try:
        deduplicate.deduplicate_file(str(source), str(output))
    except OSError:
        pass

    assert output.read_text(encoding="utf-8") == "original\n"
    assert not (tmp_path / "output.csv.tmp").exists()


def test_cli_creates_backup_and_rolls_back_on_failure(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    output = tmp_path / "output.csv"
    source.write_text("https://a.example.com\n", encoding="utf-8")
    monkeypatch.setattr(
        deduplicate, "deduplicate_file",
        lambda *_args: (_ for _ in ()).throw(OSError("boom")),
    )
    args = deduplicate._parse_args([str(source), str(output)])

    try:
        deduplicate._run_cli(args)
    except OSError:
        pass

    assert source.read_text(encoding="utf-8") == "https://a.example.com\n"
    assert not (tmp_path / "input.csv.bak").exists()


def test_csv_quoting_preserved_in_deduplicated_output(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    output = tmp_path / "output.csv"
    rows = [
        ["https://a.example.com/?x=1,y=2", "note, with comma"],
        ['https://b.example.com/?q="quoted"', 'say "hi"'],
    ]
    with source.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    monkeypatch.setattr(deduplicate.requests, "get", _fake_get)

    deduplicate.deduplicate_file(str(source), str(output))

    with output.open(newline="", encoding="utf-8") as f:
        assert list(csv.reader(f)) == rows


def test_deduplicate_output_uses_lf_only_line_endings(tmp_path, monkeypatch):
    source = tmp_path / "input.csv"
    output = tmp_path / "output.csv"
    rows = [
        ["https://a.example.com/?x=1,y=2", "note, with comma"],
        ["https://b.example.com", "second"],
        ["https://dead.example.com", "dropped"],
        ["https://a.example.com/?x=1,y=2", "note, with comma"],
    ]
    with source.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    monkeypatch.setattr(deduplicate.requests, "get", _fake_get)

    deduplicate.deduplicate_file(str(source), str(output))

    raw = output.read_bytes()
    assert b"\r" not in raw
    with output.open(newline="", encoding="utf-8") as f:
        assert list(csv.reader(f)) == rows[:2]
