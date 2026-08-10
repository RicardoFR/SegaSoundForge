"""FM patch library + DMP (DefleMask preset) import/export.

Patch format (same dict the midi-to-vgm skill converter consumes):
    dict(alg=…, fb=…, ops=[4 × dict(ar, dr, sr, rr, sl, tl, mul, dt)])
ops listed in UI order OP1..OP4 (set_instrument maps them to register
slots). TL: 0 = loudest, 127 = mute. dt is the YM2612 register encoding
(0/4 = none, 1..3 = +1..+3, 5..7 = −1..−3). 'sr' is Yamaha D2R.

Interchange with the tracker ecosystem: load_dmp()/save_dmp() move
patches between here and DefleMask/Furnace — tune a patch by ear in
Furnace's instrument editor, export .dmp, import it here (and mine the
big public .dmp collections for ready-made YM2612 timbres).
"""
import copy

# carriers per algorithm — op indices (UI order) that reach the output;
# everything else is a modulator. Attenuate carriers for volume/dynamics,
# modulators for brightness/harshness.
CARRIERS_BY_ALG = {0: [3], 1: [3], 2: [3], 3: [3],
                   4: [1, 3], 5: [1, 2, 3], 6: [1, 2, 3], 7: [0, 1, 2, 3]}


def carriers(patch):
    """[(op_index, base_tl)] of the patch's carrier operators."""
    return [(i, patch["ops"][i]["tl"]) for i in CARRIERS_BY_ALG[patch["alg"]]]


def echo_of(patch, tl_add=14, thresh=10):
    """Quieter clone of a patch for a Koshiro-style delay channel: every
    op near full volume (tl <= thresh) is attenuated by tl_add."""
    echo = copy.deepcopy(patch)
    for op in echo["ops"]:
        if op["tl"] <= thresh:
            op["tl"] = min(127, op["tl"] + tl_add)
    return echo


# ── the patch book ───────────────────────────────────────────────────────────
# Koshiro-school: hand-built, not GM emulations. The "bite" = instant
# attack + modulators that open bright and settle fast.
SLAP_BASS = dict(alg=3, fb=6, ops=[
    dict(ar=31, dr=12, sr=3, rr=10, tl=24, sl=3, mul=1, dt=0),  # snap mod (harmonic)
    dict(ar=31, dr=10, sr=3, rr=10, tl=34, sl=2, mul=2, dt=3),  # mild edge
    dict(ar=31, dr=6,  sr=2, rr=8,  tl=14, sl=1, mul=1, dt=0),
    dict(ar=31, dr=7,  sr=2, rr=9,  tl=2,  sl=1, mul=1, dt=0),  # carrier
])
# singing lead: fast-ish attack but REAL sustain so long notes carry the
# melody; mild detune pair for width, no high-mul partials
LEAD_SAW = dict(alg=5, fb=4, ops=[
    dict(ar=28, dr=8,  sr=2, rr=8,  tl=22, sl=1, mul=1, dt=0),
    dict(ar=26, dr=4,  sr=1, rr=8,  tl=2,  sl=0, mul=1, dt=0),
    dict(ar=26, dr=4,  sr=1, rr=8,  tl=7,  sl=0, mul=1, dt=3),  # gentle chorus
    dict(ar=26, dr=4,  sr=1, rr=8,  tl=10, sl=1, mul=2, dt=0),  # octave shimmer
])
# house piano: two modulator/carrier pairs, bright hammer, ringing decay
PIANO_HOUSE = dict(alg=4, fb=5, ops=[
    dict(ar=31, dr=14, sr=4, rr=10, tl=26, sl=2, mul=2, dt=0),  # hammer mod
    dict(ar=31, dr=8,  sr=3, rr=9,  tl=3,  sl=1, mul=1, dt=0),  # carrier
    dict(ar=31, dr=12, sr=4, rr=10, tl=30, sl=2, mul=3, dt=3),  # brightness
    dict(ar=31, dr=8,  sr=3, rr=9,  tl=8,  sl=1, mul=2, dt=3),  # octave ring
])
# alg 7 = 4 parallel carriers; muls 1/2/3 stack root + octave + fifth →
# one channel voices a whole chord. Its TLs are the sidechain pump's target.
PAD_5TH = dict(alg=7, fb=1, ops=[
    dict(ar=12, dr=4, sr=1, rr=5, tl=34, sl=1, mul=1, dt=0),
    dict(ar=12, dr=4, sr=1, rr=5, tl=40, sl=1, mul=2, dt=3),
    dict(ar=12, dr=4, sr=1, rr=5, tl=38, sl=1, mul=3, dt=0),
    dict(ar=12, dr=4, sr=1, rr=5, tl=127, sl=1, mul=1, dt=0),  # op4 muted
])
# bell-like EP for sparkle arps (from the skill's instruments.md)
ELECTRIC_PIANO = dict(alg=2, fb=6, ops=[
    dict(ar=28, dr=8,  sr=2, rr=6, tl=32, sl=1, mul=1, dt=3),
    dict(ar=28, dr=8,  sr=2, rr=6, tl=32, sl=1, mul=2, dt=5),
    dict(ar=28, dr=6,  sr=1, rr=6, tl=40, sl=1, mul=4, dt=0),
    dict(ar=28, dr=10, sr=3, rr=6, tl=8,  sl=4, mul=1, dt=0),
])

# ── DMP interchange ──────────────────────────────────────────────────────────
# DMP v11 layout (deflemask.com/DMP_SPECS.txt): version, system, mode(1=FM),
# FMS, FB, ALG, AMS, then 4 ops × (MULT, TL, AR, DR, SL, RR, AM, RS, DT,
# D2R, SSGEG). Two things the spec leaves implicit, verified against
# Furnace's loader (fileOpsIns.cpp loadDMP + fmsharedbase.h):
#   - ops are stored in register-slot order OP1, OP3, OP2, OP4
#   - DT is centered on 3 (0..6 → −3..+3), not register encoding
_DMP_OP_ORDER = (0, 2, 1, 3)                 # file slot → UI op index
_DMP_DT_TO_REG = (7, 6, 5, 0, 1, 2, 3, 4)    # Furnace dtTable
_REG_DT_TO_DMP = {7: 0, 6: 1, 5: 2, 0: 3, 1: 4, 2: 5, 3: 6, 4: 3}


def load_dmp(path):
    """Read a DefleMask/Furnace .dmp Genesis FM preset → patch dict.
    Instrument-level LFO settings (FMS/AMS) are dropped — vibrato is a
    per-channel decision in the song SPEC, not baked into the timbre."""
    with open(path, "rb") as f:
        data = f.read()
    if data[0] != 11:
        raise ValueError(f"{path}: DMP version {data[0]}, only 11 supported "
                         "(re-save with DefleMask 1.x or Furnace)")
    if data[1] != 0x02:
        raise ValueError(f"{path}: system 0x{data[1]:02X}, not Genesis")
    if data[2] != 1:
        raise ValueError(f"{path}: STD instrument, not FM")
    fb, alg = data[4], data[5]
    ops = [None] * 4
    for slot in range(4):
        mult, tl, ar, dr, sl, rr, am, rs, dt, d2r, _ssg = \
            data[7 + slot * 11: 18 + slot * 11]
        ops[_DMP_OP_ORDER[slot]] = dict(
            ar=ar, dr=dr, sr=d2r, rr=rr, tl=tl, sl=sl, mul=mult,
            dt=_DMP_DT_TO_REG[dt & 7], rs=rs, am=am)
    return dict(alg=alg, fb=fb, ops=ops)


def save_dmp(patch, path):
    """Write a patch as a .dmp v11 Genesis FM preset (open it in Furnace
    or DefleMask to tune it by ear, then load_dmp it back)."""
    out = bytearray([11, 0x02, 1, 0, patch["fb"], patch["alg"], 0])
    for ui in _DMP_OP_ORDER:
        op = patch["ops"][ui]
        out += bytes([
            op.get("mul", 1), op.get("tl", 0), op.get("ar", 31),
            op.get("dr", 0), op.get("sl", 0), op.get("rr", 15),
            op.get("am", 0), op.get("rs", 0),
            _REG_DT_TO_DMP[op.get("dt", 0) & 7], op.get("sr", 0), 0])
    with open(path, "wb") as f:
        f.write(bytes(out))
