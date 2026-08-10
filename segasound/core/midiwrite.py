"""Minimal format-1 MIDI writer, no dependencies.

Every song's compose() builds its .mid through this module so the byte
layout (and thus the VGM conversion) stays uniform across songs.
"""
import os
import struct

TPB = 480           # ticks per beat, fixed for all songs
BAR = TPB * 4
S8 = TPB // 2       # eighth note
S16 = TPB // 4      # sixteenth note


def varlen(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(out))


class Track:
    def __init__(self, name, channel):
        self.ch = channel
        self.events = [(0, 0, b"\xFF\x03" + varlen(len(name)) + name.encode())]

    def note(self, tick, pitch, dur, vel=100):
        self.events.append((tick, 1, bytes((0x90 | self.ch, pitch, vel))))
        self.events.append((tick + dur, 0, bytes((0x80 | self.ch, pitch, 0))))

    def render(self):
        self.events.sort(key=lambda e: (e[0], e[1]))
        data, last = b"", 0
        for tick, _, ev in self.events:
            data += varlen(tick - last) + ev
            last = tick
        data += varlen(0) + b"\xFF\x2F\x00"
        return b"MTrk" + struct.pack(">I", len(data)) + data


def write_midi(path, bpm, tracks):
    """Write tempo track + `tracks` (list of Track, in order) to `path`."""
    tempo_data = (varlen(0) + b"\xFF\x51\x03"
                  + struct.pack(">I", 60_000_000 // bpm)[1:]
                  + varlen(0) + b"\xFF\x2F\x00")
    chunks = [b"MTrk" + struct.pack(">I", len(tempo_data)) + tempo_data]
    chunks += [t.render() for t in tracks]
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), TPB)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(header + b"".join(chunks))
