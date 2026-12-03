"""Direct tests for work/hdecode.py (per-game box score decoder, Stats/<ASSN>.Hxx).

There are no game files in the repo, so each box score is built here from the documented layout: a chain of tables
(b"\\x02\\x65" | u16 unk | u16 count | u16 recsize | count*recsize bytes), rows are little-endian u16 arrays
[0, 0, id, c0, c1, ...], recsize 40 = batting (17 stat columns), 70 = pitching (32 stat columns). The expected values
below are worked out by hand from the column mapping in the module docstring, never read back from the decoder.

Positive control: test_mutated_decoder_is_caught rewrites one column index of a copy of hdecode.py at a time and checks
that the same fixture no longer decodes to the expected values, so every field is pinned to its column.
"""
import json
import os
import struct
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
HDECODE = os.path.join(os.path.dirname(HERE), 'hdecode.py')
sys.path.insert(0, os.path.dirname(HERE))
import hdecode  # noqa: E402

AWAY = 0x8000          # the away/second side has this ORed into the id
BAT_REC, PIT_REC = 40, 70


def table(rec, rows, unk=0):
    """One table: magic, unk, count, recsize, then each row packed as rec//2 little-endian u16."""
    out = bytearray(b'\x02\x65' + struct.pack('<HHH', unk, len(rows), rec))
    for r in rows:
        assert len(r) == rec // 2
        out += struct.pack('<%dH' % len(r), *r)
    return bytes(out)


def bat(pid, cols):
    """A batting row: two zero words, the id, then up to 17 stat columns (rest zero)."""
    c = list(cols) + [0] * (17 - len(cols))
    return [0, 0, pid] + c


def pit(pid, cols):
    """A pitching row: two zero words, the id, then up to 32 stat columns (rest zero)."""
    c = list(cols) + [0] * (32 - len(cols))
    return [0, 0, pid] + c


def pcol(**kw):
    """Pitching columns by name: h1..h4 are c1..c4 (c4 = HR), bb c6, so c7, r c13, outs c18, bf c19."""
    idx = {'h1': 1, 'h2': 2, 'h3': 3, 'hr': 4, 'bb': 6, 'so': 7, 'r': 13, 'outs': 18, 'bf': 19}
    c = [0] * 32
    for k, v in kw.items():
        c[idx[k]] = v
    return c


def bcol(**kw):
    """Batting columns by name: ab c0, h1..h3 c1..c3, hr c4, rbi c5, bb c6, so c7, r c13, sb c14."""
    idx = {'ab': 0, 'h1': 1, 'h2': 2, 'h3': 3, 'hr': 4, 'rbi': 5, 'bb': 6, 'so': 7, 'r': 13, 'sb': 14}
    c = [0] * 17
    for k, v in kw.items():
        c[idx[k]] = v
    return c


def head_table():
    """The obfuscated first table (unk 0xffff, one 2698-byte record). The decoder must step over it."""
    return b'\x02\x65' + struct.pack('<HHH', 0xFFFF, 1, 2698) + bytes((i * 7 + 3) & 0xFF for i in range(2698))


def box_score():
    """A small game. Returns (file bytes, expected decoder output).

    Home batter 150: 4 AB, 1B+2B+HR = 3 H, 1 HR, 3 RBI, 1 BB, 1 SO, 2 R, 1 SB.
    Batter 100 (lowest player id): 1 AB, 1 BB.
    Away batter 2000 (id | 0x8000): 3 AB, 1 H (3B), 0 HR, 1 RBI, 0 BB, 2 SO, 0 R, 0 SB.
    Team-total rows (ids 3, 9 and 99) and an all-zero pinch runner (id 300) never appear in the output.
    Pitchers: home 700 gets 27 outs, 30 BF, 5 H (3 + 1 + 0 + 1 HR), 1 HR, 2 BB, 9 SO, 2 R.
    Away 1500 gets 5 outs, 9 BF, 4 H (2 + 2), 0 HR, 1 BB, 0 SO, 5 R.
    """
    bats = [
        bat(3, bcol(ab=40, h1=5, h2=2, h3=1, hr=1, rbi=6, bb=4, so=9, r=7, sb=2)),   # team total, skipped
        bat(150, bcol(ab=4, h1=1, h2=1, hr=1, rbi=3, bb=1, so=1, r=2, sb=1)),
        bat(300, []),                                                                  # pinch runner, all zero
        bat(AWAY | 9, bcol(ab=33, h1=4)),                                              # away team total, skipped
        bat(AWAY | 2000, bcol(ab=3, h3=1, rbi=1, so=2)),
        bat(99, bcol(ab=8, h1=8)),                                                     # highest team-row id, skipped
        bat(100, bcol(ab=1, bb=1)),                                                    # lowest player id, kept
    ]
    pits = [
        pit(3, pcol(outs=27, bf=30)),                                                  # team total, skipped
        pit(700, pcol(outs=27, bf=30, h1=3, h2=1, hr=1, bb=2, so=9, r=2)),
        pit(AWAY | 1500, pcol(outs=5, bf=9, h1=2, h2=2, bb=1, r=5)),
        pit(99, pcol(outs=3, bf=4)),                                                   # highest team-row id, skipped
        pit(1600, []),                                                                 # all zero, dropped
    ]
    data = head_table() + table(BAT_REC, bats) + table(PIT_REC, pits)
    want = {
        'batters': [
            {'pid': 150, 'ab': 4, 'h': 3, 'hr': 1, 'rbi': 3, 'bb': 1, 'so': 1, 'r': 2, 'sb': 1},
            {'pid': 2000, 'ab': 3, 'h': 1, 'hr': 0, 'rbi': 1, 'bb': 0, 'so': 2, 'r': 0, 'sb': 0},
            {'pid': 100, 'ab': 1, 'h': 0, 'hr': 0, 'rbi': 0, 'bb': 1, 'so': 0, 'r': 0, 'sb': 0},
        ],
        'pitchers': [
            {'pid': 700, 'outs': 27, 'bf': 30, 'h': 5, 'hr': 1, 'bb': 2, 'so': 9, 'r': 2},
            {'pid': 1500, 'outs': 5, 'bf': 9, 'h': 4, 'hr': 0, 'bb': 1, 'so': 0, 'r': 5},
        ],
    }
    return data, want


def decode(path, decoder=HDECODE):
    """Run a decoder the way the checker does (python -I decoder file) and parse its one JSON line."""
    r = subprocess.run([sys.executable, '-I', decoder, str(path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def write(tmp_path, data, name='game.H01'):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_known_box_score_decodes_to_known_fields(tmp_path):
    data, want = box_score()
    assert decode(write(tmp_path, data)) == want


def test_every_field_uses_its_own_column(tmp_path):
    """Column k holds 37 * (k + 1), distinct per column, so a wrong index or a wrong sum gives a different number."""
    def v(k):
        return 37 * (k + 1)
    b = [bat(100, [v(k) for k in range(17)])]
    p = [pit(101, [v(k) for k in range(32)])]
    data = table(BAT_REC, b) + table(PIT_REC, p)
    got = decode(write(tmp_path, data))
    assert got['batters'] == [{
        'pid': 100, 'ab': 37, 'h': 74 + 111 + 148 + 185, 'hr': 185, 'rbi': 222, 'bb': 259, 'so': 296,
        'r': 37 * 14, 'sb': 37 * 15}]
    assert got['pitchers'] == [{
        'pid': 101, 'outs': 37 * 19, 'bf': 37 * 20, 'h': 74 + 111 + 148 + 185, 'hr': 185, 'bb': 259, 'so': 296,
        'r': 37 * 14}]


def test_side_bit_is_masked_and_team_rows_skipped(tmp_path):
    data = table(BAT_REC, [bat(99, bcol(ab=5)), bat(AWAY | 99, bcol(ab=5)), bat(100, bcol(ab=1)),
                           bat(AWAY | 100, bcol(ab=2))])
    got = decode(write(tmp_path, data))
    # ids 99 (and 0x8000|99) are team rows; id 100 is the first player id; the side bit does not change the pid
    assert got['batters'] == [{'pid': 100, 'ab': 3, 'h': 0, 'hr': 0, 'rbi': 0, 'bb': 0, 'so': 0, 'r': 0, 'sb': 0}]


def test_same_pid_is_summed_across_rows(tmp_path):
    data = table(BAT_REC, [bat(400, bcol(ab=2, h1=1, rbi=1)), bat(400, bcol(ab=3, h2=1, hr=0, sb=1))]) + \
        table(PIT_REC, [pit(800, pcol(outs=3, bf=4, so=1)), pit(AWAY | 800, pcol(outs=6, bf=7, so=2))])
    got = decode(write(tmp_path, data))
    assert got['batters'] == [{'pid': 400, 'ab': 5, 'h': 2, 'hr': 0, 'rbi': 1, 'bb': 0, 'so': 0, 'r': 0, 'sb': 1}]
    assert got['pitchers'] == [{'pid': 800, 'outs': 9, 'bf': 11, 'h': 0, 'hr': 0, 'bb': 0, 'so': 3, 'r': 0}]


def test_all_zero_rows_are_dropped(tmp_path):
    data = table(BAT_REC, [bat(500, []), bat(501, bcol(sb=1))]) + table(PIT_REC, [pit(900, []), pit(901, pcol(bf=1))])
    got = decode(write(tmp_path, data))
    assert [b['pid'] for b in got['batters']] == [501]
    assert [p['pid'] for p in got['pitchers']] == [901]


def test_unscored_columns_do_not_count(tmp_path):
    """Columns the decoder does not map (batting c8..c12, c15, c16) must not make a row nonzero."""
    unscored = [0] * 17
    for k in (8, 9, 10, 11, 12, 15, 16):
        unscored[k] = 7
    data = table(BAT_REC, [bat(600, unscored)])
    assert decode(write(tmp_path, data)) == {'batters': [], 'pitchers': []}


def test_other_record_sizes_are_ignored(tmp_path):
    """A recsize-24 table (here with nonzero cells for pid 150 and 700) adds nothing to either side."""
    data = table(24, [[0, 0, 150] + [9] * 9, [0, 0, 700] + [9] * 9]) + table(BAT_REC, [bat(150, bcol(ab=1))]) + \
        table(PIT_REC, [pit(700, pcol(outs=3))])
    got = decode(write(tmp_path, data))
    assert got == {
        'batters': [{'pid': 150, 'ab': 1, 'h': 0, 'hr': 0, 'rbi': 0, 'bb': 0, 'so': 0, 'r': 0, 'sb': 0}],
        'pitchers': [{'pid': 700, 'outs': 3, 'bf': 0, 'h': 0, 'hr': 0, 'bb': 0, 'so': 0, 'r': 0}]}


def test_empty_and_garbage_files_decode_to_nothing(tmp_path):
    assert decode(write(tmp_path, b'', 'a.H01')) == {'batters': [], 'pitchers': []}
    assert decode(write(tmp_path, b'\x00' * 64, 'b.H01')) == {'batters': [], 'pitchers': []}


def test_tables_walks_the_chain_and_stops_on_bad_magic_or_truncation():
    data, _ = box_score()
    got = [(rec, count) for rec, _body, count in hdecode.tables(data)]
    assert got == [(2698, 1), (BAT_REC, 7), (PIT_REC, 5)]
    # a chain that stops at a bad magic yields only what came before it
    bad = data + b'\x02\x66' + b'\x00' * 6 + table(BAT_REC, [bat(150, bcol(ab=1))])
    assert [rec for rec, _b, _c in hdecode.tables(bad)] == [2698, BAT_REC, PIT_REC]
    # a table whose body runs past the end of the file is not yielded
    cut = data[:-5]
    assert [rec for rec, _b, _c in hdecode.tables(cut)] == [2698, BAT_REC]


def test_rows_unpacks_little_endian_u16_cells():
    data = table(BAT_REC, [bat(150, bcol(ab=4)), bat(151, bcol(ab=9))])
    (rec, body, count), = list(hdecode.tables(data))
    got = list(hdecode.rows(data, body, rec, count, 20))
    assert got[0][:4] == (0, 0, 150, 4) and got[1][:4] == (0, 0, 151, 9)


# Positive control: one deliberate break at a time in a copy of the decoder. Each must change the output of the
# fixture above, otherwise the tests would not notice that mutation.
def mutate(src, old, new, nth):
    """Replace only the nth (0-based) occurrence of old, so batting and pitching lines that share text break alone."""
    at = -1
    for _ in range(nth + 1):
        at = src.index(old, at + 1)
    return src[:at] + new + src[at + len(old):]


# (old, new, nth occurrence). The batting block comes before the pitching block in hdecode.py.
MUTATIONS = [
    ('d[0] += c[0]', 'd[0] += c[1]', 0),                                   # batting ab
    ('d[1] += c[1] + c[2] + c[3] + c[4]', 'd[1] += c[1] + c[2] + c[3]', 0),  # batting h drops the HR column
    ('d[2] += c[4]', 'd[2] += c[3]', 0),                                   # batting hr
    ('d[3] += c[5]', 'd[3] += c[6]', 0),                                   # batting rbi
    ('d[4] += c[6]', 'd[4] += c[7]', 0),                                   # batting bb
    ('d[5] += c[7]', 'd[5] += c[6]', 0),                                   # batting so
    ('d[6] += c[13]', 'd[6] += c[12]', 0),                                 # batting r
    ('d[7] += c[14]', 'd[7] += c[13]', 0),                                 # batting sb
    ('d[0] += c[18]', 'd[0] += c[19]', 0),                                 # pitching outs
    ('d[1] += c[19]', 'd[1] += c[18]', 0),                                 # pitching bf
    ('d[2] += c[1] + c[2] + c[3] + c[4]', 'd[2] += c[1] + c[2] + c[3]', 0),  # pitching h drops the HR column
    ('d[3] += c[4]', 'd[3] += c[3]', 0),                                   # pitching hr
    ('d[4] += c[6]', 'd[4] += c[7]', 1),                                   # pitching bb
    ('d[5] += c[7]', 'd[5] += c[6]', 1),                                   # pitching so
    ('d[6] += c[13]', 'd[6] += c[12]', 1),                                 # pitching r
    ('if pid < 100:', 'if pid < 50:', 0),                                  # team-row cutoff (batting)
    ('if pid < 100:', 'if pid < 50:', 1),                                  # team-row cutoff (pitching)
    ('pid = u[2] & 0x7FFF', 'pid = u[2]', 0),                              # side bit not masked (batting)
    ('pid = u[2] & 0x7FFF', 'pid = u[2]', 1),                              # side bit not masked (pitching)
    ('if rec == 40:', 'if rec == 41:', 0),                                 # batting table selector
    ('elif rec == 70:', 'elif rec == 71:', 0),                             # pitching table selector
    ('if any(v)]', 'if True]', 0),                                         # all-zero batters kept
    ('if any(v)]', 'if True]', 1),                                         # all-zero pitchers kept
]


@pytest.mark.parametrize('old,new,nth', MUTATIONS, ids=['%s -> %s #%d' % m for m in MUTATIONS])
def test_mutated_decoder_is_caught(tmp_path, old, new, nth):
    src = open(HDECODE).read()
    assert src.count(old) > nth, 'mutation target is gone from hdecode.py; update MUTATIONS'
    broken = tmp_path / 'broken_hdecode.py'
    broken.write_text(mutate(src, old, new, nth))
    data, want = box_score()
    f = write(tmp_path, data)
    assert decode(f) == want                       # the real decoder passes the same fixture
    # a crash is not a catch: decode() asserts rc 0, so a mutation that breaks the script fails here and is replaced
    assert decode(f, str(broken)) != want, 'mutation %r -> %r #%d went unnoticed' % (old, new, nth)


def test_mutated_byte_in_the_file_changes_exactly_that_field(tmp_path):
    """Flip one stat cell of the known file: only the matching output field moves, by the amount written."""
    data, want = box_score()
    # the batter 150 row is the 2nd batting row; its so cell is c7 = u16[3 + 7]
    bat_body = 8 + 2698 + 8
    cell = bat_body + 1 * BAT_REC + 2 * (3 + 7)
    assert struct.unpack_from('<H', data, cell)[0] == 1          # the fixture's so for pid 150
    mutated = bytearray(data)
    struct.pack_into('<H', mutated, cell, 6)
    got = decode(write(tmp_path, bytes(mutated)))
    want['batters'][0]['so'] = 6
    assert got == want
