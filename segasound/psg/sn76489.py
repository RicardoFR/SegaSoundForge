"""SN76489 PSG: 3 tone channels + 1 noise channel, 4-bit attenuation.

Shared by both consoles — the Mega Drive carries this same chip alongside the
YM2612, and on the Master System it is the whole sound hardware.

Register format (every write is one byte, 0x50 in a VGM stream):
    1cc t dddd   latch:  cc = channel, t = 1 volume / 0 tone, dddd = low 4 bits
    0 dddddd     data:   high 6 bits of a 10-bit tone period
Attenuation runs 0 (loudest) to 15 (silent) — it is attenuation, not volume.

The tone divider is 10 bits, so the lowest note the chip can play is
CLOCK/(32*1023) ~= 109 Hz: there is no bass below A2. Low end has to come from
the noise channel in mode 3 (clocked by channel 2's tone) or short blips.
"""

from ..core.vgm import psg

CLOCK = 3_579_545                    # NTSC. PAL machines run 3_546_893
MIN_PERIOD, MAX_PERIOD = 1, 1023
SILENT = 0x0F

TONE_CHANNELS = (0, 1, 2)
NOISE_CHANNEL = 3

# Noise control byte (channel 3 tone latch): 0xE0 | mode | rate
NOISE_PERIODIC, NOISE_WHITE = 0x00, 0x04
NOISE_HIGH, NOISE_MED, NOISE_LOW, NOISE_FROM_CH2 = 0x00, 0x01, 0x02, 0x03


def lowest_hz():
    """The chip's bass floor — below this a tone channel simply cannot go."""
    return CLOCK / (32.0 * MAX_PERIOD)


def period_for_hz(hz):
    return max(MIN_PERIOD, min(MAX_PERIOD, int(round(CLOCK / (32.0 * hz)))))


def hz_for_note(note):
    return 440.0 * 2 ** ((note - 69) / 12.0)


def set_tone(ch, period):
    """Latch a 10-bit period on a tone channel (two bytes)."""
    return psg(0x80 | (ch << 5) | (period & 0xF)) + psg((period >> 4) & 0x3F)


def set_attenuation(ch, att):
    return psg(0x90 | (ch << 5) | (att & 0x0F))


def set_noise(control):
    """Channel 3 noise control: mode + rate, e.g. NOISE_WHITE | NOISE_HIGH."""
    return psg(0xE0 | (control & 0x0F))


def note_on(ch, note, vel):
    """Melodic note with velocity mapped onto the 4-bit attenuation scale."""
    period = period_for_hz(hz_for_note(note))
    att = max(1, min(14, (127 - vel) // 9 + 2))
    return (psg(0x80 | (ch << 5) | (period & 0xF))
            + psg((period >> 4) & 0x3F)
            + psg(0x90 | (ch << 5) | att))


def note_off(ch):
    return psg(0x90 | (ch << 5) | SILENT)


def silence_all():
    return psg(0x9F) + psg(0xBF) + psg(0xDF) + psg(0xFF)
