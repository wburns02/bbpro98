"""arccodec: DCL implode/explode round trips, the AR96 container checks, and unpack/pack, on bytes built here."""
import json
import os
import random
import re
import sys
import zlib
from pathlib import Path

import pytest

WORK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORK))
import arccodec as ac  # noqa: E402  (imported after the sys.path insert above)

TITLE = "1997 MLBPA Opening Day"
TITLE_FIELD = TITLE.encode("latin1").ljust(32, b"\0")
PLAIN = {"A.ASN": b"Colorado Rockies 1997 roster\n" * 30, "B.PYR": bytes(range(200))}
SAMPLES = {
    "empty": b"",
    "one-byte": b"A",
    "random-5000": bytes(random.Random(7).randrange(256) for _ in range(5000)),
    "repetitive-text": b"Colorado defeat Texas (4-3) pitcher Smith 2.31 ERA\n" * 120,
}


def _arc_bytes():
    entries = [{"name": n, "stream": ac.implode(d), "crc": zlib.crc32(d)} for n, d in PLAIN.items()]
    return ac.write_arc(TITLE, entries)


# ---- DCL codec -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("db", [4, 5, 6])
@pytest.mark.parametrize("lit", [0, 1])
@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_implode_explode_round_trip(name, lit, db):
    data = SAMPLES[name]
    assert ac.explode(ac.implode(data, lit, db)) == data


def test_repetitive_sample_really_uses_back_references():
    data = SAMPLES["repetitive-text"]
    assert len(ac.implode(data)) < len(data) // 4


def test_known_vector_explodes_to_aiai():
    assert ac.explode(bytes.fromhex("00048224258f807f")) == b"AIAIAIAIAIAIA"


@pytest.mark.parametrize("stream", [b"", b"\x00", bytes.fromhex("0004")], ids=["empty", "one-byte", "short-header"])
def test_explode_short_stream_raises_value_error(stream):
    with pytest.raises(ValueError):
        ac.explode(stream)


# ---- AR96 container --------------------------------------------------------------------------------------------------
def test_write_then_read_keeps_title_names_crcs_and_streams():
    entries = [{"name": n, "stream": ac.implode(d), "crc": zlib.crc32(d)} for n, d in PLAIN.items()]
    raw = ac.write_arc(TITLE, entries)
    title, got = ac.read_arc(raw)
    assert title == TITLE
    assert [e["name"] for e in got] == ["A.ASN", "B.PYR"]
    assert [e["crc"] for e in got] == [e["crc"] for e in entries]
    assert [e["stream"] for e in got] == [e["stream"] for e in entries]
    assert [e["last"] for e in got] == [0, 1]
    assert ac.write_arc(*ac.read_arc(raw)) == raw


def test_header_only_archive_is_an_empty_league():
    assert ac.read_arc(b"AR96" + TITLE_FIELD) == (TITLE, [])


@pytest.mark.parametrize("raw, message", [
    pytest.param(b"", "not an AR96 archive", id="empty"),
    pytest.param(b"AR95" + _arc_bytes()[4:], "not an AR96 archive", id="wrong-magic"),
    pytest.param(b"AR96" + TITLE_FIELD + bytes(25), "truncated entry header", id="header-plus-25"),
    pytest.param(b"AR96" + TITLE_FIELD + bytes(10), "truncated entry header", id="header-plus-10"),
    pytest.param(_arc_bytes()[:-1], "truncated entry '", id="csize-exceeds-remaining"),
    pytest.param(_arc_bytes() + b"\x01\x02\x03", "trailing bytes", id="trailing-after-last"),
])
def test_read_arc_rejects_malformed_archives_with_value_error(raw, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        ac.read_arc(raw)


def test_write_arc_rejects_a_14_byte_name():
    with pytest.raises(ValueError, match="too long"):
        ac.write_arc(TITLE, [{"name": "A" * 14, "stream": b"", "crc": 0}])


@pytest.mark.parametrize("name", ["", ".", "..", "../x", "a/b"])
def test_safe_path_rejects_names_that_are_not_a_plain_file_name(name):
    with pytest.raises(ValueError):
        ac._safe_path("out", name)


def test_safe_path_joins_a_plain_name():
    assert ac._safe_path("out", "A.ASN") == os.path.join("out", "A.ASN")


# ---- unpack / pack ---------------------------------------------------------------------------------------------------
def test_unpack_then_pack_reproduces_the_archive_byte_for_byte(tmp_path):
    arc = tmp_path / "league.arc"
    arc.write_bytes(_arc_bytes())
    out = tmp_path / "unpacked"
    ac.unpack(str(arc), str(out))
    assert (out / "A.ASN").read_bytes() == PLAIN["A.ASN"]
    assert (out / "B.PYR").read_bytes() == PLAIN["B.PYR"]
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["title"] == TITLE
    assert [(m["name"], m["last"], m["lit_mode"], m["dict_bits"]) for m in manifest["entries"]] == [
        ("A.ASN", 0, 1, 6), ("B.PYR", 1, 1, 6)]
    assert (out / "_streams" / "A.ASN.dcl").is_file()
    assert (out / "_streams" / "B.PYR.dcl").is_file()
    back = tmp_path / "back.arc"
    ac.pack(str(out), str(back))
    assert back.read_bytes() == arc.read_bytes()


def test_pack_reuses_the_stored_stream_when_the_plain_file_is_unchanged(tmp_path):
    arc = tmp_path / "league.arc"
    arc.write_bytes(_arc_bytes())
    out = tmp_path / "unpacked"
    ac.unpack(str(arc), str(out))
    alt = ac.implode(PLAIN["A.ASN"], 0, 4)  # a different valid stream for the same plain data
    (out / "_streams" / "A.ASN.dcl").write_bytes(alt)
    back = tmp_path / "back.arc"
    ac.pack(str(out), str(back))
    _, got = ac.read_arc(back.read_bytes())
    assert got[0]["stream"] == alt
    assert ac.explode(got[0]["stream"]) == PLAIN["A.ASN"]


def test_unpack_refuses_a_traversal_name_and_writes_nothing_outside_out_dir(tmp_path):
    evil = ac.write_arc(TITLE, [{"name": "../evil", "stream": ac.implode(b"owned"), "crc": zlib.crc32(b"owned")}])
    arc = tmp_path / "evil.arc"
    arc.write_bytes(evil)
    out = tmp_path / "out"
    with pytest.raises(ValueError):
        ac.unpack(str(arc), str(out))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["evil.arc", "out"]
