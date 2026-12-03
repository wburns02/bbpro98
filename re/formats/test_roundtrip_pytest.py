"""Pytest positive controls for the PYR round-trip helper in test_roundtrip.py.

The helper needs the game's PYR files and the research pyr_io module. Each test
skips with a reason when either is missing, so the suite stays green on a
machine without the game files.
"""
import os

import pytest

import test_roundtrip


def _existing_pyr_paths():
    return [(path, label) for path, label in test_roundtrip.PYR_PATHS if os.path.exists(path)]


def test_pyr_files_roundtrip_byte_for_byte():
    existing = _existing_pyr_paths()
    if not existing:
        pytest.skip('no PYR game files at the PYR_PATHS locations')
    for path, label in existing:
        try:
            ok = test_roundtrip.roundtrip_pyr(path)
        except ImportError as exc:
            pytest.skip(f'pyr_io cannot be imported: {exc}')
        assert ok is True, f'{label}: {path} did not round-trip byte for byte'


def test_roundtrip_detects_a_changed_byte(monkeypatch):
    existing = _existing_pyr_paths()
    if not existing:
        pytest.skip('no PYR game files at the PYR_PATHS locations')
    path = existing[0][0]
    try:
        import pyr_io
    except ImportError as exc:
        pytest.skip(f'pyr_io cannot be imported: {exc}')

    real_write = pyr_io.write

    def write_then_flip_first_byte(out_path, hdr, plain_recs, fwd):
        real_write(out_path, hdr, plain_recs, fwd)
        with open(out_path, 'r+b') as f:
            first = f.read(1)
            f.seek(0)
            f.write(bytes([first[0] ^ 0xFF]))

    monkeypatch.setattr(pyr_io, 'write', write_then_flip_first_byte)
    assert test_roundtrip.roundtrip_pyr(path) is False


def test_helper_is_not_collected_as_a_test():
    assert not test_roundtrip.roundtrip_pyr.__name__.startswith('test')
    assert not hasattr(test_roundtrip, 'test_pyr_roundtrip')
