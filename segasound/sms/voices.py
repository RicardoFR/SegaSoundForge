"""Timbre on the SN76489, which has no timbre.

There are no patches here because the chip has no patch concept: every tone
channel is the same square wave, and the only things under your control are how
loud it is this frame, what pitch it is this frame, and the noise channel. So a
"voice" is exactly that — three per-frame tables:

    env      attenuation per frame from note-on; the last value sustains
    release  attenuation per frame after note-off; when it runs out, silence
    arp      semitone offsets cycled one per frame — this is how you get chords
             out of a monophonic channel, and it is the signature 8-bit sound
    vibrato  (depth in period units, cycle length in frames, delay in frames)

Attenuation is 0 (loudest) to 15 (silent), and it is attenuation: bigger is
quieter. At 60 fps one frame is ~17 ms, so an 8-entry envelope is about an
eighth of a second.

Every value written costs stream bytes, so a busy envelope on all three
channels is also a size decision, not only a musical one.
"""

from ..psg import sn76489 as sn

SILENT = sn.SILENT


def voice(env=(0,), release=(15,), arp=(0,), vibrato=None, detune=0):
    """`detune` shifts the period by a few units. On its own it just plays
    slightly out of tune; its real use is doubling — map one MIDI track to two
    channels, detune one of them, and the two squares beat against each other
    into a single fat lead. It is the closest this chip gets to a chorus."""
    return dict(env=tuple(env), release=tuple(release), arp=tuple(arp),
                vibrato=vibrato, detune=detune)


# ── a small starting book ───────────────────────────────────────────────────
# Deliberately few: these are shapes to adapt by ear, not a patch library.

PLAIN = voice(env=(2,), release=(15,))
"""Flat square. The honest default — no envelope, no tricks."""

LEAD = voice(env=(0, 0, 1, 2, 2, 3), release=(6, 9, 12, 15),
             vibrato=(2, 12, 8))
"""Sustained lead with a soft attack and vibrato that comes in after ~8 frames,
so short notes stay straight and long ones sing."""

PLUCK = voice(env=(0, 1, 3, 5, 7, 9, 11, 13, 15), release=(15,))
"""Fast decay to nothing: guitar/harp-ish, good for arpeggio runs."""

BASS = voice(env=(0, 0, 1, 1, 2), release=(8, 12, 15))
"""Loud and stable. Remember the chip's floor is ~109 Hz — below A2 this
channel simply cannot play the note, and `check` will say so."""

CHORD_MAJOR = voice(env=(1, 1, 2, 2, 3), release=(7, 11, 15), arp=(0, 4, 7))
CHORD_MINOR = voice(env=(1, 1, 2, 2, 3), release=(7, 11, 15), arp=(0, 3, 7))
"""One channel cycling through the chord tones one per frame. At 60 fps the ear
fuses it into a chord — buzzy, unmistakably 8-bit, and it costs one channel
instead of three."""


# ── noise channel percussion ────────────────────────────────────────────────
# (noise control byte, attenuation envelope per frame). The kick is the weak
# spot of this chip: periodic low noise is the cheap option that leaves all
# three tone channels free. The better-sounding trick (noise clocked by channel
# 2's tone, sn.NOISE_FROM_CH2) costs a tone channel, so it is not the default.

KIT = {
    "kick":  (sn.NOISE_PERIODIC | sn.NOISE_LOW,  (0, 2, 5, 9, 13, 15)),
    "snare": (sn.NOISE_WHITE | sn.NOISE_MED,     (0, 1, 4, 7, 10, 13, 15)),
    "hat":   (sn.NOISE_WHITE | sn.NOISE_HIGH,    (4, 9, 15)),
    "hat_open": (sn.NOISE_WHITE | sn.NOISE_HIGH, (3, 5, 7, 9, 11, 13, 15)),
    "crash": (sn.NOISE_WHITE | sn.NOISE_MED,     (2, 3, 4, 5, 7, 9, 11, 13, 15)),
    "tom":   (sn.NOISE_PERIODIC | sn.NOISE_MED,  (0, 2, 4, 7, 10, 13, 15)),
}
