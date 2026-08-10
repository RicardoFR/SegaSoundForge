"""'MIDNIGHT DRIVE' (Neon Metropolis) — crimewave main theme.

Profiled on a reference analysis: 136 BPM / C minor / i-bVII-bVI-V
descending per bar / stomping quarter-ish bass (NOT 16ths) / mid-dark
register / long drive → spiky breakdown → drive. Melody is original —
only the style parameters came from the reference.

32 bars: INTRO(0-1) DRIVE-A(2-9) DRIVE-B(10-17, lead) BREAK(18-23, spiky
stabs) DRIVE-C(24-31, lead varied) → loops straight back into the intro.

This is the reference song the byte-identical regression test builds, so its
score must not be "improved" - changing a note changes the VGM, and that test is
what proves the engine still sounds the same.

Build: bin/segasound build songs/midnight_drive.py -o out/midnight_drive.vgm
"""
from segasound.core.midiwrite import TPB, BAR, S8, S16, Track, write_midi
from segasound.md import patches

BPM = 136

# MIDI track layout (write_midi puts tempo at track 0):
#   1 BASS  2 LEAD  3 ARP  4 PAD  5 ECHO  6 DRUMS  7 PSGARP  8 PSGHARM  9 PSGBASS
SPEC = dict(
    target="md",
    slug="midnight_drive",
    title="Midnight Drive",
    game="Nexus Ark",
    author="Claude x Ricardo",
    fm=[
        dict(track=1, ch=0, patch=patches.SLAP_BASS, pan="LR",
             dynamics=True, slide=True),
        dict(track=2, ch=1, patch=patches.LEAD_SAW, pan="LR",
             dynamics=True, slide=True, vibrato=True),
        dict(track=3, ch=2, patch=patches.PIANO_HOUSE, pan="L",
             dynamics=True),
        dict(track=4, ch=3, patch=patches.PAD_5TH, pan="LR", pump=True),
        dict(track=5, ch=4, patch=patches.echo_of(patches.LEAD_SAW), pan="R",
             dynamics=True, vibrato=True),
    ],
    psg=[
        dict(track=7, ch=1),    # sparkle
        dict(track=8, ch=2),    # harmony in fourths (the oriental signature)
        dict(track=9, ch=0),    # bass double
    ],
    drums=dict(
        track=6,
        kit=[("kick", "kick909"), ("snare", "snare_clap"),
             ("tom_h", "tom909_h"), ("tom_m", "tom909_m"),
             ("tom_l", "tom909_l"), ("gong", "gong")],
        gong_notes={52},                    # GM chinese cymbal → DAC gong
        tom_map={48: "tom_h", 50: "tom_h", 45: "tom_m", 47: "tom_m",
                 41: "tom_l", 43: "tom_l"},
    ),
    pump=dict(dip=14, restore_samples=2870),        # ~65 ms sidechain
    lfo=0x0A,                                       # ~6 Hz
    fms=6,
    slide=dict(steps=4, step_samples=300, max_interval=2),
    vel_tl_div=7,
    tail_secs=0.05,
)

C2, C3, C4 = 36, 48, 60
# i bVII bVI V — one chord PER BAR (busy harmonic rhythm, like the reference)
PROG = [0, -2, -4, -5]

KICK, SNARE, HHC, HHO, CRASH = 36, 38, 42, 46, 49
GONG = 52

# original hook, C natural minor, mid register (dark, syncopated)
# virtuoso hooks — (beat in 16-beat phrase, semitones from C5, dur, velocity)
# long anchors hit hard (108-116), 16th runs glide under them (82-100).
# C natural minor; chords per bar: Cm / Bb / Ab / G.
HOOK_A = [
    (0.0, 7, 0.75, 112), (0.75, 10, 0.25, 82), (1.0, 7, 0.5, 96),
    (1.5, 3, 0.5, 94), (2.0, 0, 1.0, 108),
    (3.0, 3, 0.25, 86), (3.25, 5, 0.25, 90), (3.5, 7, 0.25, 96),
    (3.75, 12, 0.25, 84),                                   # mordent grace
    (4.0, 10, 1.5, 114), (5.5, 10, 0.25, 84), (5.75, 7, 0.25, 88),
    (6.0, 10, 0.75, 104), (6.75, 12, 0.25, 92), (7.0, 10, 1.0, 106),
    (8.0, 8, 0.75, 110), (8.75, 7, 0.25, 84), (9.0, 8, 0.5, 96),
    (9.5, 12, 0.5, 100), (10.0, 15, 1.0, 115), (11.0, 12, 0.5, 98),
    (11.5, 10, 0.5, 96),
    (12.0, 7, 1.0, 110),
    (13.0, 12, 0.25, 88), (13.25, 10, 0.25, 90), (13.5, 7, 0.25, 92),
    (13.75, 5, 0.25, 94), (14.0, 2, 1.0, 106),              # pentatonic run
    (15.0, 3, 0.5, 92), (15.5, 2, 0.5, 90),
]
# verse melody — calm, songful, carries the A section (played twice)
VERSE = [
    (0.0, 0, 1.5, 102), (2.0, 3, 0.5, 90), (2.5, 2, 0.5, 88), (3.0, 3, 1.0, 96),
    (4.0, 5, 2.0, 104), (6.5, 3, 0.5, 86), (7.0, 2, 1.0, 94),
    (8.0, 3, 1.5, 100), (10.0, 5, 0.5, 88), (10.5, 7, 0.5, 92), (11.0, 8, 1.0, 98),
    (12.0, 7, 2.5, 106), (15.0, 5, 0.5, 88), (15.5, 3, 0.5, 86),
]
HOOK_B = [
    (0.0, 12, 0.75, 114), (0.75, 10, 0.25, 84), (1.0, 12, 0.5, 98),
    (1.5, 7, 0.5, 94), (2.0, 15, 1.5, 115), (3.5, 14, 0.5, 96),
    (4.0, 14, 0.75, 110), (4.75, 12, 0.25, 84), (5.0, 14, 0.5, 96),
    (5.5, 10, 0.5, 94), (6.0, 17, 1.0, 115), (7.0, 15, 0.5, 98),
    (7.5, 14, 0.5, 96),
    (8.0, 15, 1.5, 112), (9.5, 12, 0.25, 86), (9.75, 14, 0.25, 90),
    (10.0, 15, 0.75, 104), (10.75, 17, 0.25, 94), (11.0, 19, 1.0, 116),
    (12.0, 19, 0.5, 112), (12.5, 17, 0.25, 92), (12.75, 15, 0.25, 92),
    (13.0, 14, 0.5, 98), (13.5, 12, 0.25, 90), (13.75, 10, 0.25, 88),
    (14.0, 7, 1.5, 108), (15.5, 2, 0.5, 88),
]


def sec_of(bar):
    if bar < 2: return "intro"
    if bar < 10: return "a"
    if bar < 18: return "b"
    if bar < 24: return "break"
    return "c"


def compose(mid_path):
    bass, lead, arp = Track("BASS", 0), Track("LEAD", 1), Track("ARP", 2)
    pad, echo = Track("PAD", 3), Track("ECHO", 5)
    drums = Track("DRUMS", 9)
    psgarp, psgharm = Track("PSGARP", 6), Track("PSGHARM", 7)
    psgbass = Track("PSGBASS", 8)

    for bar in range(32):
        t0 = bar * BAR
        root = PROG[bar % 4]
        sec = sec_of(bar)
        next_root = PROG[(bar + 1) % 4]

        # ── pad: chord PER BAR (5th-stack patch does the voicing) ──
        pad.note(t0, C4 + root, BAR - 40, 60)

        # ── bass: stomp in A, octave-pump 8ths in the drives ──
        if sec == "a" or (sec == "break" and bar < 20):
            stomp = [(0, S8 + S16), (3 * S8, S8), (4 * S8, S8 + S16), (7 * S8, S16)]
            for i, (off_t, dur) in enumerate(stomp):
                pitch = C2 + 12 + root
                if i == 3:  # chromatic approach into the next bar (slide)
                    pitch = C2 + 12 + next_root + 1
                bass.note(t0 + off_t, pitch, dur - 12, 112 if i in (0, 2) else 96)
        elif sec in ("b", "c"):
            for i in range(8):
                if i == 7 and bar % 4 == 3:      # walk into the next chord
                    pitch = C2 + 12 + next_root + 1
                else:
                    pitch = C2 + 12 + root + (12 if i % 2 else 0)
                bass.note(t0 + i * S8, pitch, S8 - 18,
                          114 if i in (0, 4) else 95)
        elif sec == "intro" and bar == 1:
            # chromatic climb into the drop (fires the portamento slides)
            for i, (semi, vel) in enumerate(((7, 92), (8, 98), (10, 106), (11, 114))):
                bass.note(t0 + 2 * TPB + i * S8, C2 + semi, S8 - 15, vel)

        # ── piano channel: soft broken chords in intro/a, house comping
        #    on the offbeats in the drives, doubled 16ths in the climax ──
        if sec in ("intro", "a"):
            seq = (0, 3, 7, 10, 7, 3)
            for i in range(8):
                arp.note(t0 + i * S8, C4 + root + seq[i % 6], S8 - 60, 62)
        elif sec == "b":
            comp = (12, 7, 12, 15)
            for beat in range(4):
                arp.note(t0 + beat * TPB + S8, C4 + root + comp[beat],
                         S8 - 30, 98)
        elif sec == "c":
            comp = (12, 7, 12, 15)
            for beat in range(4):
                arp.note(t0 + beat * TPB + S8, C4 + root + comp[beat],
                         S8 - 30, 102)
            arp.note(t0 + 3 * TPB + S8 + S16, C4 + root + 12, S16 - 20, 84)
            arp.note(t0 + 3 * TPB + 3 * S16, C4 + root + 15, S16 - 20, 88)

        # ── PSG sparkle: high 16th shimmer in the drives, twinkles in intro,
        #    rising line through the breakdown (tension) ──
        if sec == "c":
            # climax only, and further back in the mix — support, not solo
            sseq = (0, 7, 12, 15, 12, 7, 3, 7)
            for i in range(16):
                psgarp.note(t0 + i * S16, C4 + 24 + root + sseq[i % 8],
                            S16 - 30, 42 if i % 4 else 54)
        elif sec == "intro":
            if bar == 0:
                # descending crystal cascade answering the opening stab
                for i, semi in enumerate((24, 19, 15, 12, 7, 3, 0, -5)):
                    psgarp.note(t0 + TPB + i * S16, C4 + 24 + semi,
                                S16 - 20, 72 - i * 3)
            else:
                # rising tension line into the drop
                for i, semi in enumerate((0, 3, 7, 12, 15, 19, 24, 27)):
                    psgarp.note(t0 + i * S8, C4 + 12 + semi, S8 - 30, 52 + i * 6)
        elif sec == "break":
            rise = (12, 15, 19, 24)[bar - 20] if 20 <= bar < 24 else 12
            for beat in range(4):
                psgarp.note(t0 + beat * TPB, C4 + 12 + root + rise,
                            TPB - 60, 60 + beat * 4)

        # ── PSG bass double: quiet octave-up pulse fused with the FM bass ──
        if sec in ("b", "c"):
            for i in range(8):
                psgbass.note(t0 + i * S8, C2 + 36 + root, S8 - 40, 44)

        # ── drums ──
        if sec == "intro":
            if bar == 0:
                drums.note(t0, GONG, 60, 120)           # Chinatown cold-open
                drums.note(t0, CRASH, 60, 112)
            else:
                # full-bar crescendo roll into the drop + kick pickup
                for i in range(12):
                    drums.note(t0 + TPB + i * S16, SNARE, 20, 56 + i * 5)
                drums.note(t0 + 3 * TPB + S8, KICK, 40, 108)
                drums.note(t0 + 3 * TPB + S8 + S16, KICK, 40, 118)
        elif sec == "break":
            # spiky: big gated hits, no kick four-floor
            drums.note(t0, KICK, 40, 110)
            drums.note(t0 + 2 * TPB, SNARE, 40, 112)
            if bar % 2 == 1:
                drums.note(t0 + 3 * TPB + S8, SNARE, 30, 80)
            if bar == 23:  # roll back into the drive
                for i in range(8):
                    drums.note(t0 + 2 * TPB + i * S16, SNARE, 20, 68 + i * 6)
        else:
            for beat in range(4):
                bt = t0 + beat * TPB
                drums.note(bt, KICK, 40, 118)
                if beat in (1, 3):
                    drums.note(bt, SNARE, 40, 110)
                drums.note(bt + S8, HHO if sec == "c" else HHC, 20, 58)
                if sec == "c":
                    drums.note(bt + S8 + S16, HHC, 15, 42)
            if sec == "c" and bar % 2 == 1:      # kick pickup into the 1
                drums.note(t0 + 3 * TPB + S8 + S16, KICK, 30, 96)
            if bar % 4 == 3:
                drums.note(t0 + 3 * TPB + S8, HHO, 25, 64)
        if bar in (2, 10, 24):
            drums.note(t0, CRASH, 60, 112)
        if bar == 24:
            drums.note(t0, GONG, 60, 118)               # gong on the drop
        # ── breakdown stabs: rhythmic minor hits with echo tail ──
        if sec == "break" and bar < 23:
            for off_t in (0, int(1.5 * TPB), 3 * TPB):
                lead.note(t0 + off_t, C4 + root + 7, S8, 98)
                echo.note(t0 + off_t + S16, C4 + root + 7, S8, 66)

    # ── hooks: lead + echo + PSG harmony on the long anchors ──
    MINOR = {0, 2, 3, 5, 7, 8, 10}

    def harm_below(off):
        # parallel FOURTHS first (the Chinatown signature), fifth as fallback
        for cand in (off - 5, off - 7, off - 3):
            if cand % 12 in MINOR:
                return cand
        return off - 5

    def sing(phrase, start_bar, transpose=0, harmony=False):
        for beat, off, dur, vel in phrase:
            tick = start_bar * BAR + int(beat * TPB)
            pitch = C4 + 12 + off + transpose
            lead.note(tick, pitch, int(dur * TPB) - 30, vel)
            echo.note(tick + S16, pitch, max(S16, int(dur * TPB) - 120),
                      max(30, vel - 36))
            if harmony and dur >= 0.75:
                hpitch = C4 + 24 + harm_below(off) + transpose
                psgharm.note(tick, hpitch, int(dur * TPB) - 40,
                             max(34, vel - 40))

    sing(VERSE, 2)
    sing(VERSE, 6)
    sing(HOOK_A, 10)
    sing(HOOK_B, 14, harmony=True)
    sing(HOOK_A, 24, transpose=12, harmony=True)
    sing(HOOK_B, 28, harmony=True)

    # cold-open: power stab with a double echo tail over the PSG cascade
    lead.note(0, C4 + 12, TPB + S8, 114)
    echo.note(S16, C4 + 12, TPB, 76)
    echo.note(TPB, C4 + 12, TPB, 52)
    lead.note(2 * TPB, C4 + 7, TPB, 96)          # answering stab (G)
    echo.note(2 * TPB + S16, C4 + 7, TPB - 60, 60)

    write_midi(mid_path, BPM, [bass, lead, arp, pad, echo, drums,
                               psgarp, psgharm, psgbass])
    print(f"saved {mid_path} ({32 * 4 * 60 / BPM:.1f}s at {BPM} BPM)")
