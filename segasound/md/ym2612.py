"""YM2612: 6 FM channels, 4 operators each. Mega Drive only.

Channel 3 is skipped in the hardware key-on ID map (0,1,2,4,5,6) — a classic
source of silent-channel bugs. Operator registers are not in operator order
either: the offsets go 0, 8, 4, 12.

Channel 6 doubles as the DAC when register 0x2B bit 7 is set, which is how PCM
drums get into the music stream at the cost of one FM voice.
"""

from ..core.vgm import ym0, ym1

CLOCK = 7_670_454                    # NTSC
BASE = CLOCK / 144                   # 53267.04 — F-num reference frequency

_CH_PORT   = [0, 0, 0, 1, 1, 1]
CH_OFFSET = [0, 1, 2, 0, 1, 2]
_CH_ID     = [0, 1, 2, 4, 5, 6]      # hardware key-on IDs (3 is skipped!)
OP_OFF    = [0, 8, 4, 12]           # operator register offset order


def wr(ch, reg, val):
    return ym0(reg, val) if _CH_PORT[ch] == 0 else ym1(reg, val)


def key_off(ch):         return ym0(0x28, _CH_ID[ch])
def key_on(ch, ops=0xF): return ym0(0x28, (ops << 4) | _CH_ID[ch])


def midi_note_to_regs(midi_note):
    freq  = 440.0 * (2 ** ((midi_note - 69) / 12.0))
    block = 4
    fnum  = int(freq * (1 << (20 - block)) / BASE)
    while fnum > 0x7FF and block < 7: block += 1; fnum = int(freq * (1 << (20 - block)) / BASE)
    while fnum < 0x100 and block > 1: block -= 1; fnum = int(freq * (1 << (20 - block)) / BASE)
    fnum = max(0, min(0x7FF, fnum))
    return (block << 3) | (fnum >> 8), fnum & 0xFF


def set_freq_raw(ch, a4h, a0h):
    off = CH_OFFSET[ch]
    return wr(ch, 0xA4 + off, a4h) + wr(ch, 0xA0 + off, a0h)


def play_note_midi(ch, midi_note):
    a4h, a0h = midi_note_to_regs(midi_note)
    return key_off(ch) + set_freq_raw(ch, a4h, a0h) + key_on(ch)


def set_instrument(ch, alg, fb, ops):
    off = CH_OFFSET[ch]; data = b''
    data += wr(ch, 0xB0 + off, (fb << 3) | alg)
    data += wr(ch, 0xB4 + off, 0xC0)  # stereo, no LFO
    for i, op in enumerate(ops):
        o = OP_OFF[i] + off
        dt = op.get('dt', 0) & 0x7; mul = op.get('mul', 1) & 0xF
        data += wr(ch, 0x30 + o, (dt << 4) | mul)
        data += wr(ch, 0x40 + o, op.get('tl', 0) & 0x7F)
        data += wr(ch, 0x50 + o, ((op.get('rs',0)&3)<<6) | (op.get('ar',31)&0x1F))
        data += wr(ch, 0x60 + o, ((op.get('am',0)&1)<<7) | (op.get('dr',0)&0x1F))
        data += wr(ch, 0x70 + o, op.get('sr', 0) & 0x1F)
        data += wr(ch, 0x80 + o, ((op.get('sl',0)&0xF)<<4) | (op.get('rr',15)&0xF))
        data += wr(ch, 0x90 + o, 0x00)
    return data


def init():
    data  = ym0(0x22, 0x00)   # LFO off
    data += ym0(0x27, 0x00)   # ch3 normal, timers off
    data += ym0(0x2B, 0x00)   # DAC off
    for ch in range(6):
        data += wr(ch, 0xB4 + CH_OFFSET[ch], 0xC0)  # stereo
        data += key_off(ch)
    return data
