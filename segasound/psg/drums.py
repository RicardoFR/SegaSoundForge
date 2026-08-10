"""General MIDI drum notes → SN76489 percussion.

Percussion on this chip is the noise channel plus, for the kick, a very low
tone. Both consoles can use it: on the Mega Drive it is the cheap kit (the
expensive one is DAC samples), on the Master System it is the only kit.

Toms deliberately use the noise channel rather than a tone channel: a tone tom
comes out as a piercing beep that dominates the mix.
"""

from ..core.vgm import psg
from .sn76489 import CLOCK

KICK_NOTES   = {35, 36}
SNARE_NOTES  = {38, 40}
HIHAT_CLOSED = {42, 44}
HIHAT_OPEN   = {46}
TOM_NOTES    = {41, 43, 45, 47, 48, 50}
CRASH_NOTES  = {49, 51, 55, 57}
TOM_FREQ     = {41: 82, 43: 98, 45: 110, 47: 131, 48: 147, 50: 165}


def handle_drum(note, is_on):
    if is_on:
        if note in KICK_NOTES:
            period = max(1, int(CLOCK / (2 * 55 * 16)))
            lo = period & 0xF; hi = (period >> 4) & 0x3F
            return psg(0x80 | lo) + psg(hi) + psg(0x90)
        if note in SNARE_NOTES:   return psg(0xE7) + psg(0xF0)
        if note in HIHAT_CLOSED:  return psg(0xE4) + psg(0xF5)
        if note in HIHAT_OPEN:    return psg(0xE7) + psg(0xF3)
        if note in CRASH_NOTES:   return psg(0xE7) + psg(0xF0)
        if note in TOM_NOTES:
            freq = TOM_FREQ.get(note, 110)
            if freq < 100:        return psg(0xE5) + psg(0xF2)  # periodic mid
            elif freq < 140:      return psg(0xE6) + psg(0xF2)  # periodic low
            else:                 return psg(0xE7) + psg(0xF2)  # white noise
        return b''
    else:
        if note in KICK_NOTES:    return psg(0x9F)
        if note in (SNARE_NOTES | HIHAT_CLOSED | HIHAT_OPEN | CRASH_NOTES): return psg(0xFF)
        if note in TOM_NOTES:     return psg(0xFF)  # silence noise ch3
        return b''
