"""Pipeline probe for the Master System backend — not music yet.

Eight bars that exercise every feature the renderer has: a bass line near the
chip's low limit, a lead with vibrato, chords faked by arpeggio on a single
channel, and drums on the noise channel. Its job is to prove the path
SPEC → MIDI → VGM → vgm2psg → PSGlib works and that `check` is clean.

Whether it sounds good is unknown and unknowable from here: nobody has heard
it. Replace it with a real theme once someone has.

    bin/segasound check songs/sms_probe.py
    bin/segasound build songs/sms_probe.py -o out/sms_probe.vgm
"""
from segasound.core.midiwrite import TPB, BAR, S8, S16, Track, write_midi
from segasound.sms import voices

BPM = 120           # 30 frames per beat at 60 fps — everything lands on frames

# MIDI track layout (write_midi puts tempo at track 0):
#   1 BASS   2 LEAD   3 CHORD   4 DRUMS
SPEC = dict(
    target="sms",
    slug="sms_probe",
    title="SMS Probe",
    game="SegaSoundForge",
    author="Claude x Ricardo",
    tone=[
        dict(track=1, ch=2, voice=voices.BASS),    # ch2: SFX borrow it first
        dict(track=2, ch=0, voice=voices.LEAD),
        dict(track=3, ch=1, voice=voices.CHORD_MINOR),
    ],
    noise=dict(track=4, kit=voices.KIT),
    loop_bar=2,          # bars 1-2 are an intro: played once, never looped
    tail_secs=0.1,
    fps=60,
)

C3, C4, C5 = 48, 60, 72
PROG = [0, -2, -4, -5]                     # i bVII bVI V, one chord per bar
KICK, SNARE, HHC, HHO, CRASH = 36, 38, 42, 46, 49

MELODY = [                                  # (beat, semitones over C5, dur, vel)
    (0.0, 0, 1.0, 110), (1.0, 3, 0.5, 92), (1.5, 7, 0.5, 96),
    (2.0, 10, 1.0, 108), (3.0, 7, 0.5, 90), (3.5, 3, 0.5, 88),
    (4.0, 5, 1.5, 106), (5.5, 3, 0.5, 86), (6.0, 0, 2.0, 104),
]


def compose(mid_path):
    bass, lead = Track("BASS", 0), Track("LEAD", 1)
    chord, drums = Track("CHORD", 2), Track("DRUMS", 9)

    for bar in range(8):
        t0 = bar * BAR
        root = PROG[bar % 4]

        # The bass has to be folded up an octave when the chord root would drop
        # it under the chip's ~109 Hz floor. `check` caught this: C3 looked
        # safe, but the bVI takes it to G#2 at 104 Hz, which does not exist.
        pitch = C3 + root
        if pitch < 45:                      # A2, the lowest note the PSG has
            pitch += 12
        for i in range(4):
            bass.note(t0 + i * TPB, pitch, TPB - 20, 112 if i == 0 else 96)

        # One channel, three notes cycled per frame — the arp voice does it.
        chord.note(t0, C4 + root, BAR - 30, 70)

        if bar >= 2:                        # intro is bass + drums only
            for beat, semis, dur, vel in MELODY:
                if int(beat) // 4 == (bar - 2) % 2:
                    tick = t0 + int((beat % 4) * TPB)
                    lead.note(tick, C5 + semis, int(dur * TPB) - 20, vel)

        for beat in range(4):
            bt = t0 + beat * TPB
            drums.note(bt, KICK, 20, 118)
            if beat in (1, 3):
                drums.note(bt, SNARE, 20, 110)
            drums.note(bt + S8, HHC, 10, 60)
        if bar % 4 == 0:
            drums.note(t0, CRASH, 30, 112)

    write_midi(mid_path, BPM, [bass, lead, chord, drums])
    print(f"saved {mid_path} ({8 * 4 * 60 / BPM:.1f}s at {BPM} BPM)")
