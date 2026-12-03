#!/usr/bin/env python3
"""
Round-trip test for FPS Baseball Pro '98 data formats.
Tests read -> write -> compare for formats with both reader and writer.
"""
import sys, os, tempfile
sys.path.insert(0, '/home/will/bbpro98/BBPRO98_package/research')
sys.path.insert(0, '/home/will/bbpro98/BBPRO98_package/mods')

# (path, label) pairs checked by script mode and by test_roundtrip_pytest.py.
PYR_PATHS = [
    ('/home/will/seasons/s5/Assn/MLBPA97.PYR', 's5'),
    ('/home/will/seasons/s10/Assn/MLBPA97.PYR', 's10'),
    ('/home/will/seasons/s5/Assn/_DEFAULT.PYR', 's5-default'),
    ('/home/will/seasons/s10/Assn/_DEFAULT.PYR', 's10-default'),
]

def roundtrip_pyr(pyr_path):
    """Test PYR format: read, write, compare bytes."""
    import pyr_io as PYR  # lazy: importing this module must not require pyr_io
    print(f'\nTesting PYR: {pyr_path}')
    print(f'  File size: {os.path.getsize(pyr_path)} bytes')

    # Read original
    with open(pyr_path, 'rb') as f:
        original = f.read()

    # Read, write, read back
    hdr, plain_recs, fwd = PYR.read(pyr_path)
    with tempfile.NamedTemporaryFile(delete=False, suffix='.pyr') as tmp:
        tmp_path = tmp.name
    try:
        PYR.write(tmp_path, hdr, plain_recs, fwd)
        with open(tmp_path, 'rb') as f:
            roundtrip = f.read()
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)

    # Compare
    if original == roundtrip:
        print(f'  PASS: byte-identical round-trip (records={len(plain_recs)})')
        return True
    else:
        print(f'  FAIL: byte mismatch')
        print(f'    Original:  {len(original)} bytes')
        print(f'    Roundtrip: {len(roundtrip)} bytes')
        # Find first diff
        for i, (a, b) in enumerate(zip(original, roundtrip)):
            if a != b:
                print(f'    First diff at byte {i}: {a:02x} vs {b:02x}')
                break
        return False

def main():
    results = []
    for path, label in PYR_PATHS:
        if os.path.exists(path):
            passed = roundtrip_pyr(path)
            results.append((label, passed, path))
        else:
            print(f'\nSkipping {label}: file not found')

    print('\n' + '='*60)
    print('ROUNDTRIP TEST SUMMARY (PYR)')
    print('='*60)
    for label, passed, path in results:
        status = 'PASS' if passed else 'FAIL'
        print(f'{status:4s} | {label:15s} | {path}')

    passed_count = sum(1 for _, p, _ in results if p)
    total_count = len(results)
    print(f'\nPassed: {passed_count}/{total_count}')
    return 0 if passed_count == total_count else 1

# ---- pytest entry points (script mode above is unchanged) ----

def _existing_pyr_paths():
    return [(path, label) for path, label in PYR_PATHS if os.path.exists(path)]

def test_pyr_files_roundtrip_byte_for_byte():
    import pytest
    existing = _existing_pyr_paths()
    if not existing:
        pytest.skip('no PYR game files at the PYR_PATHS locations')
    for path, label in existing:
        try:
            ok = roundtrip_pyr(path)
        except ImportError as exc:
            pytest.skip(f'pyr_io cannot be imported: {exc}')
        assert ok is True, f'{label}: {path} did not round-trip byte for byte'

def test_roundtrip_detects_a_changed_byte(monkeypatch):
    import pytest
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
    assert roundtrip_pyr(path) is False

def test_helper_is_not_collected_as_a_test():
    assert not roundtrip_pyr.__name__.startswith('test')
    assert not hasattr(sys.modules[__name__], 'test_pyr_roundtrip')


if __name__ == '__main__':
    sys.exit(main())
