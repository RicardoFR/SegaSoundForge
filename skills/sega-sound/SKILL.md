---
name: sega-sound
description: >
  Compose, port and tune music and sound effects for Sega hardware: Mega Drive
  (YM2612 FM + SN76489 PSG, XGM/SGDK output) and Master System (SN76489,
  PSGlib output). Use ALWAYS when asked to write a new theme or SFX, to change
  a game's music ("more punch", "the bass gets lost", "sounds flat", "tune the
  theme"), to touch FM patches, drum kits or the mix, or to convert
  MIDI/chiptune to VGM. Never improvise register encoding or the VGM format by
  hand: use this skill's engine.
---

# SegaSoundForge — audio for Sega Mega Drive and Master System

## Rule #1: you cannot hear what you produce

There is no way for the model to judge the result. Therefore:

1. **Never declare an improvement achieved.** The loop is change → generate →
   compile → **a human listens** → adjust.
2. **One group of changes per iteration.** Change five things and it sounds
   worse, and the information is gone.
3. **On hand-off, say what to listen for.** Not "I improved the bass", but
   "check whether the bass breathes more in section B". Ask for concrete
   feedback: instrument, section, adjective.
4. **Verify whatever can be verified.** `check` validates against the chip's
   real limits, and a refactor of the engine is validated by demanding a
   byte-identical VGM (`cmp`), not by listening.

## What a song is

A Python file with two things:

- `SPEC`: a declarative dict — target, MIDI track → channel map, timbre per
  channel, drums, global parameters.
- `compose(mid_path)`: the score, free-form Python, bar by bar.

The engine does the rest: MIDI → chip registers → VGM. The score is code, which
is exactly what a model writes well; timbre and mix are what need ears.

## Choosing a target: the limits differ, one is not a "worse" version

**Mega Drive** (`--target md`): 6 FM channels, the 6th traded for DAC when
there is sampled percussion, plus 3 tone + noise of PSG. FM patches, panning,
vibrato/FMS, portamento, velocity→TL, sidechain. Sample-accurate output.

**Master System** (`--target sms`): 3 tone channels + 1 noise, 4-bit
attenuation, and nothing else. No patches, no LFO, no samples. Three hard
limits to hold in your head while composing, not while debugging:

- **3 simultaneous tone voices, maximum.** Chords are made with fast arpeggio,
  not with polyphony.
- **Bass floor of ~109 Hz** (10-bit divider: 3579545/(32·1023)). Below A2 there
  is no tone. Bass and kick come from the noise channel in mode 3 (clocked by
  channel 2's tone) or from short blips.
- **1/60 s grid.** PSGlib is a per-frame streamer: everything quantises to a
  frame. The BPM has to fit or there is jitter, and envelopes are per-frame
  writes, so they cost stream bytes.

Timbre on the SMS comes from the volume envelope, the arpeggio, the vibrato and
the noise. There is no other palette. That is `segasound/sms/voices.py`: a
"voice" is three per-frame tables (`env`, `release`, `arp`) plus an optional
vibrato. Chords are made with `CHORD_MINOR`/`CHORD_MAJOR`, which cycle the
chord tones one per frame on **a single channel** — at 60 fps the ear fuses
them.

## Commands

```
segasound build <song.py> --target md|sms -o output.vgm
segasound check <song.py> --target md|sms      # chip limits + structural report
segasound inspect <file.vgm>                   # what is actually in the stream
segasound sfx <effects.py> -o <outdir>         # one VGM per effect + a makefile
                                               # fragment naming their channels
```

Run `check` before calling anything good. It is the verifiable substitute for
ears, and it is not theoretical: while writing the probe song the bass went on
C3 assuming that was safe, and `check` caught that the bVI chord dropped it to
104 Hz, below the chip's floor. By ear that would have been "the bass sounds
odd in some bars".

Typical output:

```
sms_probe  16.1s  969 frames
  tone channels: [0, 1, 2]   noise: yes
  stream 7,468 bytes (7.7/frame before PSGlib packs it)
  loops back to bar 3 (frame 240)
  no chip-limit violations
```

## Wiring it into a game build

The tool is consumed by relative path, like devkitSMS, through an overridable
variable (`SEGASOUND_BASE ?= ../../SegaSoundForge`) so CI can point elsewhere.
On the Master System the chain is:

| Source | Chain |
|---|---|
| a score `.py` | `segasound build` → VGM → `vgm2psg` → `.psg` → the game's own generator → C data |
| an effects `.py` | `segasound sfx` → one VGM per effect + `sfx.mk` → `vgm2psg` with that effect's channels |

Two properties worth preserving in whatever build consumes this:

- **The channels an effect borrows travel with the effect.** `segasound sfx`
  emits, per effect, the channels it declared; feed those to `vgm2psg` instead
  of a fixed `23` for everything, and carry them through to the game code. Then
  re-voicing an effect cannot leave it playing on channels it was never
  converted for.
- **PSGlib takes those channels away from the music** while an effect plays, so
  the channel choice is a musical decision. A hole in the drums is almost
  inaudible; a hole in the bass is not. Prefer noise-only for effects that fire
  often.

## Tests

```
python3 tests/test_regression.py   # Mega Drive: byte-identical VGM (md5)
python3 tests/test_sms.py          # Master System: PSGlib invariants
```

The Mega Drive one is the safety net for any refactor of the shared core: if a
byte changes, the engine's behaviour changed. Its reference song must not be
"improved" for that reason. The Master System one checks that the stream
contains only PSG writes and whole-frame waits, which is all PSGlib knows how to
play back — an invalid stream does not error, it plays silence on the console.
