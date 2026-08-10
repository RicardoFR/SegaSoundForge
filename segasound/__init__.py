"""SegaSoundForge — music and SFX engine for Sega Mega Drive and Master System.

Layout mirrors what is genuinely shared between the two consoles:

    core/   chip-agnostic: MIDI read/write, event timeline, VGM container
    psg/    SN76489 — the Mega Drive carries the same PSG as the Master System
    md/     YM2612, FM patches, DAC kits, sample-accurate renderer
    sms/    frame-grid renderer (PSGlib is a per-frame streamer), soft envelopes

Pure stdlib, no install step: the games reach it by relative path.
"""

__version__ = "0.1.0"
