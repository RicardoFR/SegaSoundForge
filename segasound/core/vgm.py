"""VGM 1.50 container and command encoding — the only module that knows VGM
opcodes. Chip modules build register values; this turns them into stream bytes.

The sample counter understands the DAC commands too (0x67 data block, 0x8n
write-and-wait, 0xE0 seek), so it is correct for both a plain PSG stream and a
Mega Drive stream with PCM drums in it.

Clocks are parameters, not constants: an SMS file declares only the SN76489,
a Mega Drive file declares both chips.
"""

import struct

SAMPLE_RATE = 44_100          # VGM's fixed time base
DATA_START = 0x40
END_OF_STREAM = bytes([0x66])


# ── command encoding ────────────────────────────────────────────────────────
def ym0(reg, val): return bytes([0x52, reg & 0xFF, val & 0xFF])      # YM2612 port 0
def ym1(reg, val): return bytes([0x53, reg & 0xFF, val & 0xFF])      # YM2612 port 1
def psg(val):      return bytes([0x50, val & 0xFF])                  # SN76489


def wait_samples_cmd(n):
    """Wait n samples, using whole-frame waits (0x62) where possible."""
    out = b''; n = int(max(0, n))
    while n > 0:
        if n >= 735:
            count = min(n // 735, 255)
            out += bytes([0x62] * count); n -= count * 735
        else:
            chunk = min(n, 65535)
            out += bytes([0x61, chunk & 0xFF, chunk >> 8]); n -= chunk
    return out


def count_samples(stream):
    """Total playback length of a stream, in samples."""
    total, i = 0, 0
    while i < len(stream):
        cmd = stream[i]
        if cmd == 0x67:                                  # PCM data block
            size = struct.unpack("<I", stream[i + 3:i + 7])[0]
            i += 7 + size
        elif 0x80 <= cmd <= 0x8F:                        # DAC write + wait n
            total += cmd & 0xF
            i += 1
        elif cmd == 0xE0:                                # PCM stream seek
            i += 5
        elif cmd in (0x52, 0x53): i += 3
        elif cmd == 0x50: i += 2
        elif cmd == 0x61: total += stream[i+1] | (stream[i+2] << 8); i += 3
        elif cmd == 0x62: total += 735; i += 1
        elif cmd == 0x63: total += 882; i += 1
        elif 0x70 <= cmd <= 0x7F: total += (cmd & 0xF) + 1; i += 1
        elif cmd == 0x66: break
        else: i += 1
    return total


# ── container ───────────────────────────────────────────────────────────────
def make_gd3(track='', game='', author='', system='Sega Mega Drive', notes=''):
    def s(t): return (t + '\x00').encode('utf-16-le')
    body = (s(track) + s('') + s(game) + s('') +
            s(system) + s('') + s(author) + s('') +
            s('') + s('VGM Converter') + s(notes))
    return b'Gd3 ' + struct.pack('<II', 0x100, len(body)) + body


def inspect(path):
    """Report what a VGM actually contains: chips declared, length, loop, and a
    tally of writes per chip. Reading the bytes back is the closest thing to
    listening that a model gets, so this exists to be run, not admired."""
    data = open(path, 'rb').read()
    if data[0:4] != b'Vgm ':
        raise SystemExit(f"segasound: {path} is not a VGM (bad magic)")
    ver = struct.unpack('<I', data[8:12])[0]
    psg_clk, ym_clk = (struct.unpack('<I', data[12:16])[0],
                       struct.unpack('<I', data[44:48])[0])
    total = struct.unpack('<I', data[24:28])[0]
    loop_off, loop_len = (struct.unpack('<I', data[28:32])[0],
                          struct.unpack('<I', data[32:36])[0])
    data_off = struct.unpack('<I', data[52:56])[0]
    start = (0x34 + data_off) if data_off else DATA_START
    stream = data[start:]

    tally, i = {'psg': 0, 'ym port0': 0, 'ym port1': 0, 'dac': 0, 'wait': 0}, 0
    while i < len(stream):
        c = stream[i]
        if c == 0x50: tally['psg'] += 1; i += 2
        elif c == 0x52: tally['ym port0'] += 1; i += 3
        elif c == 0x53: tally['ym port1'] += 1; i += 3
        elif c == 0x67:
            tally['dac'] += 1
            i += 7 + struct.unpack('<I', stream[i + 3:i + 7])[0]
        elif 0x80 <= c <= 0x8F: tally['dac'] += 1; i += 1
        elif c == 0xE0: i += 5
        elif c == 0x61: tally['wait'] += 1; i += 3
        elif c in (0x62, 0x63): tally['wait'] += 1; i += 1
        elif 0x70 <= c <= 0x7F: tally['wait'] += 1; i += 1
        elif c == 0x66: break
        else: i += 1

    print(f"{path}")
    print(f"  VGM {ver >> 8:x}.{ver & 0xFF:02x}   {len(data):,} bytes")
    print(f"  SN76489  {psg_clk or '-':>9}   YM2612 {ym_clk or '-':>9}")
    print(f"  duration {total / SAMPLE_RATE:.1f}s"
          + (f"   loop {loop_len / SAMPLE_RATE:.1f}s" if loop_off else "   no loop"))
    print("  writes: " + "  ".join(f"{k}={v:,}" for k, v in tally.items() if v))


def build_vgm(stream, gd3, fps=60, psg_clock=0, ym2612_clock=0,
              loop_stream_offset=0, loop_samples=None, loop=True):
    """Wrap a command stream in a VGM 1.50 header.

    By default the whole stream loops. Pass loop_stream_offset (a byte offset
    into `stream`) and loop_samples to loop back to a later point instead —
    what a track with an intro needs, so the intro plays once. Pass loop=False
    for a one-shot, which is what every sound effect is.
    """
    total_samples = count_samples(stream)
    if loop_samples is None:
        loop_samples = total_samples
    gd3_abs = DATA_START + len(stream)
    file_size = gd3_abs + len(gd3)
    hdr = bytearray(DATA_START)
    hdr[0:4]   = b'Vgm '
    hdr[4:8]   = struct.pack('<I', file_size - 4)
    hdr[8:12]  = struct.pack('<I', 0x00000150)
    hdr[12:16] = struct.pack('<I', psg_clock)
    hdr[16:20] = struct.pack('<I', 0)
    hdr[20:24] = struct.pack('<I', gd3_abs - 0x14)
    hdr[24:28] = struct.pack('<I', total_samples)
    # loop point (offset is relative to header pos 0x1C); 0 means no loop
    hdr[28:32] = struct.pack('<I', DATA_START + loop_stream_offset - 0x1C if loop else 0)
    hdr[32:36] = struct.pack('<I', loop_samples if loop else 0)
    hdr[36:40] = struct.pack('<I', fps)
    hdr[40:42] = struct.pack('<H', 0x0009)          # noise feedback
    hdr[42]    = 0x10                               # noise shift width
    hdr[43]    = 0x00
    hdr[44:48] = struct.pack('<I', ym2612_clock)
    hdr[48:52] = struct.pack('<I', 0)
    hdr[52:56] = struct.pack('<I', DATA_START - 0x34)
    return bytes(hdr) + stream + gd3
