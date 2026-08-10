"""Byte-identical regression: the engine must keep producing exactly the VGM it
produced when the reference digest was captured.

This is the whole safety net for refactoring the engine. Nobody can hear a
regression here by reading a diff of register writes, so the test does not
check "looks reasonable" — it checks the bytes.

If this ever fails, the engine changed behaviour: find out why before touching
anything else.

Run:  python3 tests/test_regression.py     (or: pytest tests/)
"""

import hashlib
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SONG = os.path.join(ROOT, "songs", "midnight_drive.py")

EXPECTED_MD5 = "f7353cf07303d7f7bbf2f7f928fb0791"
EXPECTED_SIZE = 407_535


def build_midnight_drive(outdir):
    """Build through the real CLI, so the test covers the entry point too."""
    out = os.path.join(outdir, "midnight_drive.vgm")
    subprocess.run([sys.executable, os.path.join(ROOT, "bin", "segasound"),
                    "build", SONG, "-o", out],
                   check=True, capture_output=True, text=True)
    return out


def test_midnight_drive_is_byte_identical():
    with tempfile.TemporaryDirectory() as tmp:
        out = build_midnight_drive(tmp)
        data = open(out, "rb").read()
    assert len(data) == EXPECTED_SIZE, (
        f"size {len(data):,} != expected {EXPECTED_SIZE:,}")
    digest = hashlib.md5(data).hexdigest()
    assert digest == EXPECTED_MD5, f"md5 {digest} != expected {EXPECTED_MD5}"


if __name__ == "__main__":
    try:
        test_midnight_drive_is_byte_identical()
    except AssertionError as e:
        sys.exit(f"REGRESSION: {e}")
    except subprocess.CalledProcessError as e:
        sys.exit(f"build failed:\n{e.stderr}")
    print(f"OK  midnight_drive.vgm  {EXPECTED_SIZE:,} bytes  md5 {EXPECTED_MD5}")
