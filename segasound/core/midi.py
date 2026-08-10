"""Standard MIDI file reading — no chip knowledge, no external dependencies.

`mido` is deliberately not used: the whole engine must run with nothing but the
stdlib.

parse_track returns events as (abs_tick, type, midi_channel, a, b) where type is
one of note_on / note_off / tempo / name / end; for tempo, `a` is µs per beat,
and for name, `a` is the decoded track name.
"""

import struct


def read_varlen(data, pos):
    val = 0
    while True:
        b = data[pos]; pos += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80): break
    return val, pos


def parse_track(tdata):
    events = []; pos = 0; running_status = 0; abs_tick = 0
    while pos < len(tdata):
        dt, pos = read_varlen(tdata, pos)
        abs_tick += dt
        b = tdata[pos]
        if b & 0x80:
            status = b; pos += 1; running_status = status
        else:
            status = running_status
        ch = status & 0x0F; etype = status >> 4
        if etype == 0x9:
            note, vel = tdata[pos], tdata[pos+1]; pos += 2
            events.append((abs_tick, 'note_on' if vel > 0 else 'note_off', ch, note, vel))
        elif etype == 0x8:
            note, vel = tdata[pos], tdata[pos+1]; pos += 2
            events.append((abs_tick, 'note_off', ch, note, vel))
        elif etype in (0xA, 0xB): pos += 2
        elif etype == 0xC: pos += 1
        elif etype in (0xD,): pos += 1
        elif etype == 0xE: pos += 2
        elif status == 0xFF:
            mtype = tdata[pos]; pos += 1
            mlen, pos = read_varlen(tdata, pos); mdata = tdata[pos:pos+mlen]; pos += mlen
            if mtype == 0x51:
                tempo = (mdata[0] << 16) | (mdata[1] << 8) | mdata[2]
                events.append((abs_tick, 'tempo', 0, tempo, 0))
            elif mtype == 0x03:
                events.append((abs_tick, 'name', 0, mdata.decode('latin1','replace'), 0))
            elif mtype == 0x2F:
                events.append((abs_tick, 'end', 0, 0, 0))
        elif status in (0xF0, 0xF7):
            slen, pos = read_varlen(tdata, pos); pos += slen
        else: break
    return events


def read_midi(path):
    with open(path, 'rb') as f: data = f.read()
    assert data[0:4] == b'MThd', "Not a MIDI file"
    hdr_len = struct.unpack('>I', data[4:8])[0]
    fmt, ntracks, tpb = struct.unpack('>HHH', data[8:14])
    pos = 8 + hdr_len; tracks = []
    for _ in range(ntracks):
        tlen = struct.unpack('>I', data[pos+4:pos+8])[0]
        tracks.append(data[pos+8:pos+8+tlen]); pos += 8 + tlen
    return fmt, ntracks, tpb, tracks
