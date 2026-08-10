"""Declarative SPEC → VGM renderer (XGM-ready), everything the YM2612
can give: DAC drums in the music stream, sidechain pump, velocity→TL
dynamics, per-channel panning + FMS vibrato, portamento slides, melodic
PSG, and a unified sample-accurate scheduler.

Only low-level primitives come from the shared core: core/ for MIDI parsing and
the GD3/VGM container, psg/ for SN76489 register encoding.

SPEC schema (see songs/midnight_drive.py for the live example):
    slug/title/game/author  GD3 metadata + file naming
    fm      [dict(track, ch, patch, pan="LR"|"L"|"R", vibrato=False,
                  dynamics=False, slide=False, pump=False)]
            MIDI track → FM channel. With DAC drums only ch 0-4 exist.
    psg     [dict(track, ch)]  melodic PSG (ch 0-2; 3 is the noise ch)
    drums   dict(track, kit=[(slot, synth)], gong_notes=set, tom_map={note: slot})
            or None for an all-FM song (frees FM ch5).
    pump    dict(dip, restore_samples) — kicks duck the pump=True channel
    lfo     0x22 register value (None = LFO off)
    fms     vibrato depth for vibrato=True channels
    slide   dict(steps, step_samples, max_interval) — portamento
    vel_tl_div  velocity→TL divisor: carriers attenuate (127-vel)//div
    tail_secs   silence before loop point (0.05 → imperceptible reseam)
"""
import heapq
import os
import struct

from . import ym2612
from ..core import midi, vgm
from ..psg import drums as psg_drums
from ..psg import sn76489 as psg
from .drumkits import SR, DAC_STEP, build_kit
from .patches import carriers

PAN_BITS = {"LR": 0xC0, "L": 0x80, "R": 0x40}


def render(spec, mid_path, out_path):
    fm = spec["fm"]
    psg_map = spec.get("psg", [])
    drums = spec.get("drums")
    fms = spec.get("fms", 6)
    lfo = spec.get("lfo", 0x0A)
    vel_tl_div = spec.get("vel_tl_div", 7)
    slide_cfg = spec.get("slide", {})
    slide_steps = slide_cfg.get("steps", 4)
    slide_step_samples = slide_cfg.get("step_samples", 300)
    slide_max = slide_cfg.get("max_interval", 2)
    pump_cfg = spec.get("pump")

    kit_block, kit_offsets = build_kit(drums["kit"]) if drums else (b"", {})
    gong_notes = drums.get("gong_notes", set()) if drums else set()
    tom_map = drums.get("tom_map", {}) if drums else {}

    dynamic_chs = [e["ch"] for e in fm if e.get("dynamics")]
    slide_chs = [e["ch"] for e in fm if e.get("slide")]
    carrier_tls = {e["ch"]: carriers(e["patch"]) for e in fm}
    pump_entry = next((e for e in fm if e.get("pump")), None)
    if pump_entry and pump_cfg:
        pump_tls = [(i, op["tl"])
                    for i, op in enumerate(pump_entry["patch"]["ops"])
                    if op["tl"] < 127]

    # ── stream builder with a unified sample-accurate scheduler ──────────────
    out = bytearray()
    cur = 0
    _seq = 0
    micro = []           # heap of (abs_sample, seq, bytes)
    dac_remaining = 0

    def schedule(delay, data):
        nonlocal _seq
        heapq.heappush(micro, (cur + delay, _seq, bytes(data)))
        _seq += 1

    def trigger_dac(name):
        nonlocal dac_remaining
        off, length = kit_offsets[name]
        out.extend(bytes([0xE0]) + struct.pack("<I", off))
        dac_remaining = length

    def advance(target):
        """Advance time to `target`, interleaving DAC bytes + micro events."""
        nonlocal cur, dac_remaining
        while cur < target:
            while micro and micro[0][0] <= cur:
                out.extend(heapq.heappop(micro)[2])
            if dac_remaining > 0:
                out.append(0x80 | DAC_STEP)
                cur += DAC_STEP
                dac_remaining -= 1
            else:
                nxt = target
                if micro and micro[0][0] < nxt:
                    nxt = max(cur + 1, micro[0][0])
                out.extend(vgm.wait_samples_cmd(nxt - cur))
                cur = nxt
        while micro and micro[0][0] <= cur:
            out.extend(heapq.heappop(micro)[2])

    def pump():
        ch = pump_entry["ch"]
        off = ym2612.CH_OFFSET[ch]
        restore = b""
        for op_i, tl in pump_tls:
            reg = 0x40 + ym2612.OP_OFF[op_i] + off
            out.extend(ym2612.wr(ch, reg, min(127, tl + pump_cfg["dip"])))
            restore += ym2612.wr(ch, reg, tl)
        schedule(pump_cfg["restore_samples"], restore)

    # ── MIDI → merged timeline ───────────────────────────────────────────────
    fmt, ntracks, tpb, raw = midi.read_midi(mid_path)
    tracks = [midi.parse_track(t) for t in raw]
    tempo = 500_000
    for e in tracks[0]:
        if e[1] == "tempo":
            tempo = e[3]
            break
    spt = tempo / 1_000_000 / tpb * SR      # samples per tick

    timeline = []
    for entry in fm:
        for e in tracks[entry["track"]]:
            if e[1] in ("note_on", "note_off"):
                timeline.append((e[0], e[1], "fm", entry["ch"], e[3], e[4]))
    for entry in psg_map:
        if entry["track"] < len(tracks):
            for e in tracks[entry["track"]]:
                if e[1] in ("note_on", "note_off"):
                    timeline.append((e[0], e[1], "psg", entry["ch"], e[3], e[4]))
    if drums:
        for e in tracks[drums["track"]]:
            if e[1] in ("note_on", "note_off"):
                timeline.append((e[0], e[1], "drum", 9, e[3], e[4]))
    timeline.sort(key=lambda x: (x[0], x[1] != "note_off"))  # offs first at same tick

    # ── header: FM init, DAC on, LFO on, instruments, pan/FMS ────────────────
    out.extend(ym2612.init())
    out.extend(psg.silence_all())
    if drums:
        out.extend(vgm.ym0(0x2B, 0x80))                # DAC enable (replaces FM6)
    if lfo is not None:
        out.extend(vgm.ym0(0x22, lfo))
    for entry in fm:
        out.extend(ym2612.set_instrument(entry["ch"], **entry["patch"]))
    for entry in fm:
        b4 = PAN_BITS[entry.get("pan", "LR")] | (fms if entry.get("vibrato") else 0)
        out.extend(ym2612.wr(entry["ch"], 0xB4 + ym2612.CH_OFFSET[entry["ch"]], b4))

    sounding = {}          # ch -> midi note
    last_note = {}         # slide channel -> previous midi note
    last_dyn = {}          # ch -> last velocity TL offset written

    def apply_velocity(ch, vel):
        """Attenuate carrier TLs by (127-vel)//div — MIDI dynamics on FM."""
        if ch not in dynamic_chs:
            return
        tl_add = (127 - vel) // vel_tl_div
        if last_dyn.get(ch) == tl_add:
            return
        last_dyn[ch] = tl_add
        off = ym2612.CH_OFFSET[ch]
        for op_i, base_tl in carrier_tls[ch]:
            out.extend(ym2612.wr(ch, 0x40 + ym2612.OP_OFF[op_i] + off,
                             min(127, base_tl + tl_add)))

    i = 0
    while i < len(timeline):
        tick = timeline[i][0]
        advance(int(tick * spt))

        batch = []
        while i < len(timeline) and timeline[i][0] == tick:
            batch.append(timeline[i])
            i += 1

        drum_hits = [ev[4] for ev in batch
                     if ev[2] == "drum" and ev[1] == "note_on"]
        dac_hit = None                # DAC is mono: gong > snare > toms > kick
        if any(n in gong_notes for n in drum_hits):
            dac_hit = "gong"
        elif "snare" in kit_offsets and any(n in psg_drums.SNARE_NOTES for n in drum_hits):
            dac_hit = "snare"
        else:
            for n in drum_hits:
                if n in tom_map:
                    dac_hit = tom_map[n]
                    break
            if dac_hit is None and "kick" in kit_offsets \
                    and any(n in psg_drums.KICK_NOTES for n in drum_hits):
                dac_hit = "kick"

        for _, etype, kind, ch, note, vel in batch:
            if kind == "psg":
                key = ("psg", ch)
                if etype == "note_on":
                    out.extend(psg.note_on(ch, note, vel))
                    sounding[key] = note
                elif sounding.get(key) == note:
                    out.extend(psg.note_off(ch))
                    sounding[key] = None
            elif kind == "fm":
                if etype == "note_on":
                    apply_velocity(ch, vel)
                    prev = last_note.get(ch)
                    if ch in slide_chs and prev is not None and \
                            0 < abs(note - prev) <= slide_max:
                        # portamento. If the previous note was already
                        # released, re-attack at its pitch first — otherwise
                        # the slide bends a silent channel (volume bug!)
                        if sounding.get(ch) != prev:
                            out.extend(ym2612.play_note_midi(ch, prev))
                        for s in range(1, slide_steps + 1):
                            fn = prev + (note - prev) * s / slide_steps
                            freq = 440.0 * 2 ** ((fn - 69) / 12.0)
                            block = 2
                            fnum = int(freq * (1 << (20 - block)) / ym2612.BASE)
                            while fnum > 0x7FF and block < 7:
                                block += 1
                                fnum >>= 1
                            a4h = (block << 3) | (fnum >> 8)
                            schedule(s * slide_step_samples,
                                     ym2612.set_freq_raw(ch, a4h, fnum & 0xFF))
                    else:
                        out.extend(ym2612.play_note_midi(ch, note))
                    sounding[ch] = note
                    if ch in slide_chs:
                        last_note[ch] = note
                elif sounding.get(ch) == note:
                    out.extend(ym2612.key_off(ch))
                    sounding[ch] = None
            else:  # drums
                if etype == "note_on":
                    if note in gong_notes:
                        if dac_hit == "gong":
                            trigger_dac("gong")
                    elif note in psg_drums.KICK_NOTES:
                        if dac_hit == "kick":
                            trigger_dac("kick")
                        if pump_entry and pump_cfg:
                            pump()                   # pump on every kick
                    elif note in psg_drums.SNARE_NOTES:
                        if dac_hit == "snare":
                            trigger_dac("snare")
                    elif note in tom_map:
                        if dac_hit == tom_map[note]:
                            trigger_dac(dac_hit)
                    else:
                        out.extend(psg_drums.handle_drum(note, True))
                elif (note not in psg_drums.KICK_NOTES and note not in psg_drums.SNARE_NOTES
                      and note not in tom_map and note not in gong_notes):
                    out.extend(psg_drums.handle_drum(note, False))

    advance(cur + int(spec.get("tail_secs", 0.05) * SR))
    for entry in fm:
        out.extend(ym2612.key_off(entry["ch"]))
    out.extend(psg.silence_all())
    out.append(0x66)

    # data block must precede any 0x8n command → prepend it to the stream
    stream = bytes(out)
    if kit_block:
        stream = (bytes([0x67, 0x66, 0x00])
                  + struct.pack("<I", len(kit_block)) + kit_block + stream)

    gd3 = vgm.make_gd3(track=spec["title"], game=spec.get("game", ""),
                       author=spec.get("author", ""))
    data = vgm.build_vgm(stream, gd3, psg_clock=psg.CLOCK,
                         ym2612_clock=ym2612.CLOCK)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(data)
    secs = vgm.count_samples(stream) / SR
    print(f"Written: {out_path}")
    print(f"Size: {len(data):,} bytes | Duration: {secs:.1f}s | "
          f"PCM block: {len(kit_block):,} bytes")
    return data
