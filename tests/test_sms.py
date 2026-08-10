"""Master System backend: the properties PSGlib depends on.

There is no byte-identical baseline here (this backend is new, nothing produced
these bytes before), so instead of a digest these are structural invariants.
The important one is `test_stream_is_pure_psg_frames`: PSGlib is a per-frame
streamer, so a stream containing anything other than PSG writes and whole-frame
waits is a stream it cannot play — and that failure would only show up as
silence on real hardware.

Run:  python3 tests/test_sms.py     (or: pytest tests/)
"""

import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SONG = os.path.join(ROOT, "songs", "sms_probe.py")


def build(outdir):
    out = os.path.join(outdir, "sms_probe.vgm")
    subprocess.run([sys.executable, os.path.join(ROOT, "bin", "segasound"),
                    "build", SONG, "-o", out],
                   check=True, capture_output=True, text=True)
    return open(out, "rb").read()


def stream_of(data):
    data_off = struct.unpack("<I", data[52:56])[0]
    start = (0x34 + data_off) if data_off else 0x40
    gd3_off = struct.unpack("<I", data[20:24])[0]
    end = (0x14 + gd3_off) if gd3_off else len(data)
    return data[start:end]


def test_declares_psg_only():
    """An SMS file must declare the SN76489 and no YM2612, or players will
    happily 'play' it as a Mega Drive file."""
    with tempfile.TemporaryDirectory() as tmp:
        data = build(tmp)
    assert data[0:4] == b"Vgm ", "not a VGM"
    assert struct.unpack("<I", data[12:16])[0] == 3_579_545, "SN76489 clock missing"
    assert struct.unpack("<I", data[44:48])[0] == 0, "YM2612 declared on an SMS file"


def test_stream_is_pure_psg_frames():
    with tempfile.TemporaryDirectory() as tmp:
        data = build(tmp)
    stream, i, frames = stream_of(data), 0, 0
    while i < len(stream):
        cmd = stream[i]
        if cmd == 0x50: i += 2
        elif cmd == 0x62: frames += 1; i += 1
        elif cmd == 0x66: break
        else:
            raise AssertionError(
                f"command 0x{cmd:02X} at {i} — PSGlib only takes PSG writes "
                f"(0x50) and whole-frame waits (0x62)")
    assert frames > 0, "no frames emitted"
    total = struct.unpack("<I", data[24:28])[0]
    assert total == frames * 735, f"header says {total} samples, stream has {frames} frames"


def test_loop_point_is_inside_the_stream():
    """loop_bar=2 means the two intro bars play once. The offset is stored
    relative to header position 0x1C, which is easy to get wrong by 0x1C."""
    with tempfile.TemporaryDirectory() as tmp:
        data = build(tmp)
    loop_abs = 0x1C + struct.unpack("<I", data[28:32])[0]
    loop_len = struct.unpack("<I", data[32:36])[0]
    total = struct.unpack("<I", data[24:28])[0]
    assert 0x40 <= loop_abs < len(data), f"loop offset {loop_abs:#x} outside the file"
    assert loop_abs > 0x40, "loop points at the start — the intro would repeat"
    assert 0 < loop_len < total, f"loop length {loop_len} vs total {total}"


def test_probe_has_no_chip_violations():
    from segasound.sms import render
    song = {}
    exec(compile(open(SONG).read(), SONG, "exec"), song)
    with tempfile.TemporaryDirectory() as tmp:
        mid = os.path.join(tmp, "probe.mid")
        song["compose"](mid)
        assert render.check(song["SPEC"], mid) == 0, "the probe song must stay clean"


def _two_track_midi(path, second_start):
    """Two tracks aimed at the same channel; `second_start` decides whether
    they overlap."""
    from segasound.core.midiwrite import BAR, Track, write_midi
    a, b = Track("A", 0), Track("B", 1)
    a.note(0, 60, BAR - 40, 100)
    b.note(second_start, 64, BAR - 40, 100)
    write_midi(path, 120, [a, b])


def _shared_channel_spec():
    from segasound.sms import voices
    return dict(target="sms", slug="shared", tone=[
        dict(track=1, ch=0, voice=voices.PLAIN),
        dict(track=2, ch=0, voice=voices.PLUCK),
    ])


def test_channel_sharing_is_allowed_when_they_take_turns():
    """Two tracks on one channel is the whole point — sections reuse channels."""
    from segasound.sms import render
    from segasound.core.midiwrite import BAR
    with tempfile.TemporaryDirectory() as tmp:
        mid = os.path.join(tmp, "ok.mid")
        _two_track_midi(mid, second_start=2 * BAR)
        assert render.check(_shared_channel_spec(), mid) == 0


def test_channel_sharing_collision_is_an_error():
    """...and the only thing making that safe is catching the overlap."""
    from segasound.sms import render
    from segasound.core.midiwrite import BAR
    with tempfile.TemporaryDirectory() as tmp:
        mid = os.path.join(tmp, "clash.mid")
        _two_track_midi(mid, second_start=BAR // 2)     # lands inside track A
        assert render.check(_shared_channel_spec(), mid) == 1, \
            "two tracks sounding on one channel must be reported"


def test_sub_bass_reaches_below_the_tone_floor():
    """The periodic-noise trick is the only way under ~109 Hz. Verify both that
    it is switched on and that ch2 is silenced while it clocks the noise."""
    from segasound.core.midiwrite import BAR, Track, write_midi
    from segasound.psg import sn76489 as sn
    from segasound.sms import render, voices
    with tempfile.TemporaryDirectory() as tmp:
        mid = os.path.join(tmp, "sub.mid")
        t = Track("SUB", 0)
        t.note(0, 33, BAR - 40, 110)            # A1, 55 Hz — half the floor
        write_midi(mid, 120, [t])
        spec = dict(target="sms", slug="sub",
                    bass=dict(track=1, voice=voices.BASS))
        stream, diag = render._build(spec, mid)
        assert not diag["bass_out_of_range"], "A1 must be reachable"

    control = sn.NOISE_PERIODIC | sn.NOISE_FROM_CH2
    assert bytes((0x50, 0xE0 | control)) in stream, "noise not clocked by ch2"
    # ch2 must be attenuated to silence: it is a clock, not a voice.
    assert bytes((0x50, 0xD0 | sn.SILENT)) in stream, "ch2 audible while clocking"


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"OK    {name}")
            except AssertionError as e:
                failures += 1
                print(f"FAIL  {name}: {e}")
    sys.exit(1 if failures else 0)
