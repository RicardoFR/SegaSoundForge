"""SPEC + MIDI → VGM for the Master System's SN76489.

Unlike the Mega Drive renderer, nothing here is sample-accurate. PSGlib is a
per-frame streamer — the game calls PSGFrame() once per vblank — so the whole
piece is rendered onto a 1/60 s grid: every note start, every envelope step and
every vibrato wobble lands on a frame boundary. Notes shorter than a frame do
not exist.

Four channels, and that is the whole machine. So the interesting composition
problem is not writing notes, it is **reallocating the four channels across
sections**: the same channel carrying chords in the verse and a detuned lead
double in the chorus, the noise channel playing drums in one section and sub
bass in the next. Several tracks may therefore target the same channel, and
`check` proves frame by frame that they never collide — which is the only way
to write like this without hearing it.

SPEC schema:
    target      "sms"
    slug/title/game/author   naming + GD3 metadata
    tone        [dict(track, ch, voice)]  MIDI track → tone channel 0..2.
                Several entries may share a ch if they never sound together.
    noise       dict(track, kit)  GM drums → noise channel, or None
    bass        dict(track, voice)  sub bass: periodic noise clocked by ch2.
                Costs ch2 AND ch3 while it sounds — no drums during it.
    loop_bar    bar to loop back to (0 = whole track). An intro plays once.
    tail_secs   silence appended before the loop point
    fps         60 (NTSC). PAL machines run at 50.
"""

import math
import os

from ..core import midi, vgm
from ..psg import drums as gm
from ..psg import sn76489 as sn
from . import voices as V

SAMPLES_PER_FRAME = 735          # 44100 / 60, the 0x62 wait
TONE_CHANNELS = (0, 1, 2)

# Periodic noise repeats once per full trip through the shift register, so a
# noise channel clocked by channel 2 sounds this many times lower than ch2's
# tone. The VGM header declares a 16-bit register; some SN76489 revisions use
# 15, which would put this bass a semitone-ish off. Tune by ear if it sounds
# out of tune against the other channels — the pitch of everything else is
# exact, so a flat-sounding bass means this constant, not the score.
NOISE_DIVIDER = 16


# ── MIDI → note lists ───────────────────────────────────────────────────────
def _tempo_of(tracks):
    for e in tracks[0]:
        if e[1] == "tempo":
            return e[3]
    return 500_000


def _notes(events):
    """Pair note-ons with their note-offs: (start_tick, end_tick, note, vel).

    A note left hanging (no off) comes back zero-length rather than silently
    running to the end of the piece — `check` reports those.
    """
    out, pending = [], {}
    for tick, etype, _ch, note, vel in events:
        if etype == "note_on":
            pending.setdefault(note, []).append((tick, vel))
        elif etype == "note_off":
            queue = pending.get(note)
            if queue:
                start, v = queue.pop(0)
                out.append((start, tick, note, v))
    for note, queue in pending.items():
        for start, v in queue:
            out.append((start, start, note, v))
    out.sort()
    return out


def _drum_slot(note):
    if note in gm.KICK_NOTES:    return "kick"
    if note in gm.SNARE_NOTES:   return "snare"
    if note in gm.HIHAT_CLOSED:  return "hat"
    if note in gm.HIHAT_OPEN:    return "hat_open"
    if note in gm.CRASH_NOTES:   return "crash"
    if note in gm.TOM_NOTES:     return "tom"
    return None


# ── per-frame tables ────────────────────────────────────────────────────────
def _tone_table(notes, fpt):
    """frame → (period, attenuation) for one tone channel.

    `notes` is (start_tick, end_tick, note, vel, voice) — the voice travels
    with the note so tracks sharing a channel keep their own timbre.

    A note's release tail is cut short by the next note on the channel: it is
    monophonic, so the new note simply takes it over.
    """
    table, below_floor = {}, []
    starts = [int(round(s * fpt)) for s, *_ in notes]

    for k, (s_tick, e_tick, note, vel, voice) in enumerate(notes):
        env, rel = voice["env"], voice["release"]
        arp, vib = voice["arp"], voice["vibrato"]
        detune = voice.get("detune", 0)
        start = int(round(s_tick * fpt))
        end = max(start + 1, int(round(e_tick * fpt)))
        limit = starts[k + 1] if k + 1 < len(starts) else None
        penalty = (127 - vel) // 16

        pitches = set()
        for i, f in enumerate(range(start, end if limit is None else min(end, limit))):
            semis = arp[i % len(arp)]
            pitches.add(note + semis)
            period = sn.period_for_hz(sn.hz_for_note(note + semis)) + detune
            if vib:
                depth, rate, delay = vib
                if i >= delay:
                    period += int(round(depth * math.sin(2 * math.pi * (i - delay) / rate)))
            period = max(sn.MIN_PERIOD, min(sn.MAX_PERIOD, period))
            table[f] = (period, min(15, env[min(i, len(env) - 1)] + penalty))

        # One report per note, not per frame: a held low note is one mistake.
        for pitch in sorted(pitches):
            hz = sn.hz_for_note(pitch)
            if hz < sn.lowest_hz():
                below_floor.append((s_tick, pitch, hz))

        tail_end = end + len(rel)
        if limit is not None:
            tail_end = min(tail_end, limit)
        last_period = table.get(end - 1, (sn.MIN_PERIOD, 15))[0]
        for j, f in enumerate(range(end, tail_end)):
            table[f] = (last_period, min(15, rel[j] + penalty))

    return table, below_floor


def _noise_table(notes, kit, fpt):
    """frame → (noise control, attenuation). Drums ignore note-off: the
    envelope decides how long the hit rings."""
    table, unmapped = {}, []
    starts = [int(round(s * fpt)) for s, *_ in notes]
    for k, (s_tick, _e, note, vel) in enumerate(notes):
        slot = _drum_slot(note)
        if slot is None:
            unmapped.append((s_tick, note))
            continue
        control, env = kit[slot]
        start = int(round(s_tick * fpt))
        limit = starts[k + 1] if k + 1 < len(starts) else start + len(env)
        penalty = (127 - vel) // 16
        for j, f in enumerate(range(start, min(start + len(env), max(limit, start + 1)))):
            table[f] = (control, min(15, env[j] + penalty))
    return table, unmapped


def _bass_tables(notes, voice, fpt):
    """Sub bass: the noise channel in periodic mode, clocked by channel 2.

    Channel 2's tone divider becomes the clock, so its own square is silenced
    (attenuation 15) and what you hear is channel 3 at 1/16 of that pitch —
    well below the ~109 Hz the tone channels bottom out at.

    Returns (ch2 table, ch3 table) plus the notes the trick cannot reach.
    """
    ch2, ch3, out_of_range = {}, {}, []
    env, rel = voice["env"], voice["release"]
    starts = [int(round(s * fpt)) for s, *_ in notes]

    for k, (s_tick, e_tick, note, vel) in enumerate(notes):
        clock_hz = sn.hz_for_note(note) * NOISE_DIVIDER
        period = sn.period_for_hz(clock_hz)
        # Saturated period == the chip cannot clock that low (or that high).
        if period in (sn.MIN_PERIOD, sn.MAX_PERIOD):
            actual = sn.CLOCK / (32.0 * period) / NOISE_DIVIDER
            if abs(actual - sn.hz_for_note(note)) > 1.0:
                out_of_range.append((s_tick, note, actual))
        start = int(round(s_tick * fpt))
        end = max(start + 1, int(round(e_tick * fpt)))
        limit = starts[k + 1] if k + 1 < len(starts) else None
        penalty = (127 - vel) // 16
        stop = end if limit is None else min(end, limit)

        for i, f in enumerate(range(start, stop)):
            ch2[f] = (period, sn.SILENT)
            ch3[f] = (sn.NOISE_PERIODIC | sn.NOISE_FROM_CH2,
                      min(15, env[min(i, len(env) - 1)] + penalty))
        tail_end = end + len(rel) if limit is None else min(end + len(rel), limit)
        for j, f in enumerate(range(end, tail_end)):
            ch2[f] = (period, sn.SILENT)
            ch3[f] = (sn.NOISE_PERIODIC | sn.NOISE_FROM_CH2,
                      min(15, rel[j] + penalty))

    return ch2, ch3, out_of_range


# ── the shared pass: both render() and check() go through here ──────────────
def _build(spec, mid_path):
    fps = spec.get("fps", 60)
    _fmt, _ntracks, tpb, raw = midi.read_midi(mid_path)
    tracks = [midi.parse_track(t) for t in raw]
    fpt = _tempo_of(tracks) / 1_000_000 / tpb * fps      # frames per MIDI tick

    diag = {"below_floor": [], "unmapped_drums": [], "overlaps": [],
            "sub_frame": [], "collisions": [], "bass_out_of_range": [],
            "tpb": tpb, "fps": fps, "fpt": fpt}

    def notes_of(track):
        return _notes(tracks[track]) if track < len(tracks) else []

    # Tracks sharing a channel are merged into one monophonic stream, each note
    # carrying its own voice. Overlaps between them are the composer's error.
    per_channel = {}
    for entry in spec.get("tone", []):
        voice = entry.get("voice", V.PLAIN)
        per_channel.setdefault(entry["ch"], []).extend(
            (s, e, n, v, voice) for s, e, n, v in notes_of(entry["track"]))

    sources = []            # (label, channel, table)
    for ch, notes in per_channel.items():
        notes.sort()
        for k in range(len(notes) - 1):
            if notes[k][1] > notes[k + 1][0]:
                diag["overlaps"].append((ch, notes[k + 1][0]))
        for s, e, note, _v, _voice in notes:
            if (e - s) * fpt < 1.0:
                diag["sub_frame"].append((ch, s, note))
        table, floor = _tone_table(notes, fpt)
        diag["below_floor"] += [(ch,) + f for f in floor]
        sources.append(("tone", ch, table))

    noise_cfg = spec.get("noise")
    if noise_cfg:
        table, unmapped = _noise_table(notes_of(noise_cfg["track"]),
                                       noise_cfg.get("kit", V.KIT), fpt)
        diag["unmapped_drums"] = unmapped
        sources.append(("drums", sn.NOISE_CHANNEL, table))

    bass_cfg = spec.get("bass")
    if bass_cfg:
        ch2, ch3, oor = _bass_tables(notes_of(bass_cfg["track"]),
                                     bass_cfg.get("voice", V.BASS), fpt)
        diag["bass_out_of_range"] = oor
        sources.append(("sub bass", 2, ch2))
        sources.append(("sub bass", sn.NOISE_CHANNEL, ch3))

    # Merge, and catch two sources writing the same channel on the same frame.
    merged = {ch: {} for ch in (0, 1, 2, sn.NOISE_CHANNEL)}
    owner = {ch: {} for ch in merged}
    for label, ch, table in sources:
        if ch not in merged:
            continue                      # bad channel: reported by check()
        for f, value in table.items():
            if f in owner[ch] and owner[ch][f] != label:
                diag["collisions"].append((ch, f, owner[ch][f], label))
            owner[ch][f] = label
            merged[ch][f] = value

    last_frame = max([max(t) for t in merged.values() if t] or [0])
    total = last_frame + 1 + int(spec.get("tail_secs", 0.25) * fps)
    loop_frame = int(round(spec.get("loop_bar", 0) * 4 * tpb * fpt))

    # ── emit: one 0x62 per frame, registers written only when they change ──
    stream = bytearray(sn.silence_all())
    state = {ch: (None, sn.SILENT) for ch in (0, 1, 2, sn.NOISE_CHANNEL)}
    loop_offset = 0

    for f in range(total):
        if f == loop_frame:
            loop_offset = len(stream)
        for ch in TONE_CHANNELS:
            period, att = merged[ch].get(f, (None, sn.SILENT))
            prev_period, prev_att = state[ch]
            if period is not None and period != prev_period:
                stream += sn.set_tone(ch, period)
                prev_period = period
            if att != prev_att:
                stream += sn.set_attenuation(ch, att)
            state[ch] = (prev_period, att)
        control, att = merged[sn.NOISE_CHANNEL].get(f, (None, sn.SILENT))
        prev_control, prev_att = state[sn.NOISE_CHANNEL]
        if control is not None and control != prev_control:
            stream += sn.set_noise(control)
            prev_control = control
        if att != prev_att:
            stream += sn.set_attenuation(sn.NOISE_CHANNEL, att)
        state[sn.NOISE_CHANNEL] = (prev_control, att)
        stream += b"\x62"

    stream += sn.silence_all() + vgm.END_OF_STREAM
    diag.update(total_frames=total, loop_frame=loop_frame,
                loop_offset=loop_offset, bytes=len(stream),
                channels_used=sorted(ch for ch, t in merged.items() if t))
    return bytes(stream), diag


# ── entry points ────────────────────────────────────────────────────────────
def render(spec, mid_path, out_path):
    stream, diag = _build(spec, mid_path)
    gd3 = vgm.make_gd3(track=spec.get("title", ""), game=spec.get("game", ""),
                       author=spec.get("author", ""), system="Sega Master System")
    loop_samples = (diag["total_frames"] - diag["loop_frame"]) * SAMPLES_PER_FRAME
    data = vgm.build_vgm(stream, gd3, fps=diag["fps"], psg_clock=sn.CLOCK,
                         loop_stream_offset=diag["loop_offset"],
                         loop_samples=loop_samples)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    secs = diag["total_frames"] / diag["fps"]
    print(f"Written: {out_path}")
    print(f"Size: {len(data):,} bytes | Duration: {secs:.1f}s | "
          f"{diag['total_frames']} frames | "
          f"{diag['bytes'] / max(1, diag['total_frames']):.1f} stream bytes/frame")
    return data


def check(spec, mid_path):
    """Everything about this song the chip cannot do. Exit code 1 = errors."""
    _stream, diag = _build(spec, mid_path)
    fpt, tpb = diag["fpt"], diag["tpb"]
    bar_of_tick = lambda t: int(t // (4 * tpb)) + 1              # noqa: E731
    bar_of_frame = lambda f: int(f / fpt // (4 * tpb)) + 1       # noqa: E731
    errors, warnings = [], []

    for entry in spec.get("tone", []):
        if entry["ch"] not in TONE_CHANNELS:
            errors.append(f"tone channel {entry['ch']} does not exist (valid: 0, 1, 2)")
    if spec.get("bass") and any(e["ch"] == 2 for e in spec.get("tone", [])):
        warnings.append("ch2 carries both a tone track and the sub bass clock — "
                        "fine only if they never sound at the same time "
                        "(collisions below would say otherwise)")

    for ch, tick, note, hz in diag["below_floor"][:8]:
        errors.append(f"bar {bar_of_tick(tick)} ch{ch}: note {note} is {hz:.0f} Hz, "
                      f"below the {sn.lowest_hz():.0f} Hz floor "
                      f"(a sub bass track could reach it)")
    if len(diag["below_floor"]) > 8:
        errors.append(f"...and {len(diag['below_floor']) - 8} more notes below the floor")

    for ch, tick in diag["overlaps"][:5]:
        errors.append(f"bar {bar_of_tick(tick)} ch{ch}: overlapping notes — the "
                      f"channel is monophonic, use an arp voice for chords")
    if len(diag["overlaps"]) > 5:
        errors.append(f"...and {len(diag['overlaps']) - 5} more overlaps")

    seen = set()
    for ch, frame, a, b in diag["collisions"]:
        key = (ch, a, b, bar_of_frame(frame))
        if key in seen:
            continue
        seen.add(key)
        if len(seen) > 5:
            break
        errors.append(f"bar {bar_of_frame(frame)} ch{ch}: '{a}' and '{b}' both "
                      f"want this channel — they must not sound together")
    if len(diag["collisions"]) and len(seen) > 5:
        errors.append(f"...and more collisions after bar {bar_of_frame(frame)}")

    for tick, note, actual in diag["bass_out_of_range"][:5]:
        errors.append(f"bar {bar_of_tick(tick)}: sub bass note {note} is out of "
                      f"range, it would sound at {actual:.1f} Hz")

    for ch, tick, note in diag["sub_frame"][:5]:
        warnings.append(f"bar {bar_of_tick(tick)} ch{ch}: note {note} is shorter "
                        f"than a frame, it will be stretched to one")
    for tick, note in diag["unmapped_drums"][:5]:
        warnings.append(f"bar {bar_of_tick(tick)}: drum note {note} has no kit slot, dropped")

    secs = diag["total_frames"] / diag["fps"]
    print(f"{spec.get('slug', '?')}  {secs:.1f}s  {diag['total_frames']} frames")
    print(f"  channels used: {diag['channels_used']}"
          f"   sub bass: {'yes' if spec.get('bass') else 'no'}"
          f"   drums: {'yes' if spec.get('noise') else 'no'}")
    print(f"  stream {diag['bytes']:,} bytes "
          f"({diag['bytes'] / max(1, diag['total_frames']):.1f}/frame before PSGlib packs it)")
    print(f"  loops back to bar {spec.get('loop_bar', 0) + 1} "
          f"(frame {diag['loop_frame']})")
    for w in warnings:
        print(f"  warning: {w}")
    for e in errors:
        print(f"  ERROR: {e}")
    if not errors:
        print("  no chip-limit violations")
    return 1 if errors else 0
