"""DAC percussion synthesizers (unsigned 8-bit @ 14700 Hz) + kit builder.

New pieces go in SYNTHS; a song picks them by name in SPEC["drums"]["kit"]
without touching the engine. Keep attacks short — the DAC is mono and the
engine gives one hit priority per tick (gong > snare > toms > kick).
"""
import math

SR = 44100
DAC_STEP = 3                    # one DAC byte every 3 samples → 14700 Hz
DAC_RATE = SR // DAC_STEP


def _noise():
    s = 0xACE1
    while True:
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        yield (s & 0xFFFF) / 32768.0 - 1.0


def synth_kick():
    """909-style: fast pitch envelope 190→48 Hz + soft-clip drive + click.
    The punch lives in the pitch sweep speed and the saturation."""
    n = int(DAC_RATE * 0.22)
    noise = _noise()
    out = bytearray()
    phase = 0.0
    for i in range(n):
        t = i / DAC_RATE
        freq = 48.0 + 142.0 * math.exp(-t * 55.0)         # fast sweep
        phase += freq / DAC_RATE
        env = math.exp(-t * 11.0)
        v = math.tanh(2.4 * math.sin(2 * math.pi * phase)) * env
        if i < 30:                                        # attack click
            v += next(noise) * 0.6 * (1.0 - i / 30)
        out.append(max(0, min(255, int(v * 126) + 128)))
    return bytes(out)


def synth_gated_snare():
    """Dance snare with a baked-in CLAP layer (three retriggered noise
    bursts) + two detuned tone bodies + subtle late gate. Fat AND punchy."""
    n = int(DAC_RATE * 0.16)
    gate = int(DAC_RATE * 0.115)
    noise = _noise()
    retrigs = (0.0, 0.011, 0.022)                          # clap bursts
    out = bytearray()
    for i in range(n):
        t = i / DAC_RATE
        body = (math.sin(2 * math.pi * 188.0 * t) * 0.55
                + math.sin(2 * math.pi * 331.0 * t) * 0.35) * math.exp(-t * 30)
        burst = max(math.exp(-(t - r) * 90) for r in retrigs if t >= r)
        snap = next(noise) * (0.55 * burst + 0.55 * math.exp(-t * 14) + 0.2)
        env = 1.0 if i < gate else max(0.0, 1.0 - (i - gate) / 70.0)
        v = math.tanh(1.8 * (body + snap * 0.85)) * env
        out.append(max(0, min(255, int(v * 122) + 128)))
    return bytes(out)


def synth_tom(base_freq):
    """909 tom: pitch droop + round body."""
    n = int(DAC_RATE * 0.14)
    out = bytearray()
    phase = 0.0
    for i in range(n):
        t = i / DAC_RATE
        freq = base_freq * (1.0 + 0.5 * math.exp(-t * 40))
        phase += freq / DAC_RATE
        v = math.tanh(1.6 * math.sin(2 * math.pi * phase)) * math.exp(-t * 15)
        out.append(max(0, min(255, int(v * 118) + 128)))
    return bytes(out)


def synth_gong():
    """Chinatown gong: inharmonic partials, slow shimmering decay."""
    n = int(DAC_RATE * 0.75)
    partials = ((1.0, 1.0), (1.52, 0.6), (2.34, 0.45), (3.17, 0.3), (4.41, 0.2))
    base = 105.0
    out = bytearray()
    for i in range(n):
        t = i / DAC_RATE
        v = 0.0
        for k, (ratio, amp) in enumerate(partials):
            shimmer = 1.0 + 0.12 * math.sin(2 * math.pi * (5.7 + k) * t)
            v += amp * shimmer * math.sin(2 * math.pi * base * ratio * t)
        v = math.tanh(1.2 * v * 0.35) * math.exp(-t * 3.6)
        out.append(max(0, min(255, int(v * 120) + 128)))
    return bytes(out)


SYNTHS = {
    "kick909": synth_kick,
    "snare_clap": synth_gated_snare,
    "tom909_h": lambda: synth_tom(196.0),
    "tom909_m": lambda: synth_tom(147.0),
    "tom909_l": lambda: synth_tom(110.0),
    "gong": synth_gong,
}


def build_kit(entries):
    """entries: ordered [(slot, synth_name)] → (pcm_block, {slot: (off, len)}).
    Slot names are what the engine triggers ("kick", "snare", "tom_h"...);
    synth names index SYNTHS, so a song can put e.g. an 808 kick in the
    "kick" slot without the engine noticing."""
    block = b""
    offsets = {}
    for slot, synth in entries:
        data = SYNTHS[synth]()
        offsets[slot] = (len(block), len(data))
        block += data
    return block, offsets
