# SegaSoundForge

Music and sound-effect engine for 8- and 16-bit Sega hardware, **designed to be
driven by an AI** rather than by a human with a tracker.

| Console | Chips | Output |
|---|---|---|
| Master System | SN76489 (3 tone + noise) | VGM → PSGlib (`vgm2psg`) |
| Mega Drive | YM2612 (6 FM channels + DAC) + SN76489 | VGM → XGM (SGDK) |

The two chips are not abstracted under a common interface. There is a **shared
core** (MIDI, the VGM container, and the whole SN76489 — the Mega Drive carries
the same PSG as the Master System) and **two backends** that do not pretend to
resemble each other.

Python 3 stdlib only. No dependencies, no install step.

## The design principle: the AI cannot hear

Everything else follows from this. A model can write the score but cannot judge
the result, so the tool has to make **verifiable** whatever can be:

- **Chip limits as errors, not as advice.** A note below ~109 Hz does not exist
  on the SMS PSG; neither does a fourth tone voice. `check` catches that, not
  anyone's ears.
- **Structural reports instead of adjectives.** Occupancy per channel and per
  bar, polyphony overflow, notes truncated by the frame grid, stream bytes per
  frame.
- **Byte-identical regression** for any refactor of the engine itself: the
  generated VGM is compared with `cmp`, not with an opinion.
- **A human ear is the only judge of timbre**, and it is in the loop
  explicitly: change → generate → compile → listen → adjust. One group of
  changes per iteration, and every hand-off has to say *what* to listen for.

## Usage

```
segasound build <song.py> --target md|sms -o output.vgm
segasound check <song.py> --target md|sms      # chip limits + structural report
segasound inspect <file.vgm>                   # what is actually in the stream
segasound sfx <effects.py> -o <outdir>         # one VGM per effect + a makefile
                                               # fragment naming their channels
```

A song is a Python file with a declarative `SPEC` (target, MIDI track → channel
map, timbre per channel, drums) and a `compose()` function holding the score.
See `songs/` for a worked example per backend.

## Layout

```
.claude-plugin/plugin.json   Manifest: installable as a Claude Code plugin
skills/sega-sound/           The surface the AI consumes (SKILL.md + references)
segasound/
  core/                      Chip-agnostic: MIDI, timeline, VGM container
  psg/                       SN76489 - shared by Mega Drive and Master System
  md/                        YM2612, FM patches, DAC kits, sample-accurate render
  sms/                       1/60 s grid render, software envelopes
  cli.py                     build / check / inspect / sfx
songs/                       Example songs and templates
tests/                       Byte-identical regression + backend invariants
```

## Using it from a game

The tool is not installed. A game consumes it by relative path, the same way
devkitSMS is consumed, with an overridable variable so CI can point at its own
clone:

```make
SEGASOUND_BASE ?= ../../SegaSoundForge
SEGASOUND = $(SEGASOUND_BASE)/bin/segasound
```

The generated VGM/VGZ files belong to the consuming project, not here. On the
Master System side the chain a game's build follows is `segasound build` → VGM →
`vgm2psg` → a PSGlib `.psg` stream → whatever turns that into C data for the
ROM.

## Tests

```
python3 tests/test_regression.py   # Mega Drive: byte-identical VGM (md5)
python3 tests/test_sms.py          # Master System: PSGlib invariants
```

The Mega Drive test is the safety net for any refactor of the shared core: if a
byte changes, the engine's behaviour changed, and the reference song must not be
"improved" for that reason. The Master System test checks that the stream holds
only PSG writes and whole-frame waits, which is all PSGlib can play back — an
invalid stream does not error, it plays silence on the console.
