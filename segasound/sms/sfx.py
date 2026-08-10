"""Sound effects for the SN76489: tiny one-shot register scripts, one step per
frame.

An effect is not a song — there is no MIDI, no tempo, no notes. It is a handful
of frames of "put this pitch and this volume on this channel", which is exactly
how it sounds on the machine.

The catch that shapes everything here: **PSGlib plays effects by borrowing
channels from the music**. While a pop is playing, whatever the BGM was doing
on that channel stops. So the channel choice is a musical decision, not a
technical one:

    noise only (ch3)   the music keeps all 3 tone voices, loses percussion
    ch2 + ch3          the classic, but bass and percussion both drop out

Prefer noise-only when the effect can carry on noise alone. A five-frame gap in
the drums is far less audible than a five-frame gap in the bass.

An effects file defines EFFECTS = {name: effect(...)}; `segasound sfx` renders
one VGM per entry plus a makefile fragment naming the channels each one needs,
so the game's build passes the right ones to vgm2psg.
"""

from ..core import vgm
from ..psg import sn76489 as sn


def effect(tone=None, noise=None):
    """One effect.

    tone   (channel, [(hz, attenuation), ...]) — one entry per frame
    noise  [(control, attenuation), ...]       — one entry per frame

    Attenuation is 0 (loudest) to 15 (silent). Frame lists may differ in
    length; the effect lasts as long as the longer one.
    """
    return dict(tone=tone, noise=noise)


def channels_of(eff):
    """Channel string for vgm2psg's third argument, e.g. "3" or "23"."""
    used = []
    if eff.get("tone"):
        used.append(eff["tone"][0])
    if eff.get("noise"):
        used.append(sn.NOISE_CHANNEL)
    return "".join(str(c) for c in sorted(set(used)))


def render(eff):
    """Effect → VGM bytes. One frame wait per step, registers on change only."""
    tone = eff.get("tone")
    noise = eff.get("noise") or []
    tone_ch, tone_frames = (tone[0], tone[1]) if tone else (None, [])
    total = max(len(tone_frames), len(noise))
    if total == 0:
        raise ValueError("effect has no frames")

    stream = bytearray()
    last_period = last_tone_att = last_control = last_noise_att = None

    for f in range(total):
        if f < len(tone_frames):
            hz, att = tone_frames[f]
            period = sn.period_for_hz(hz)
            if period != last_period:
                stream += sn.set_tone(tone_ch, period)
                last_period = period
            if att != last_tone_att:
                stream += sn.set_attenuation(tone_ch, att)
                last_tone_att = att
        if f < len(noise):
            control, att = noise[f]
            if control != last_control:
                stream += sn.set_noise(control)
                last_control = control
            if att != last_noise_att:
                stream += sn.set_attenuation(sn.NOISE_CHANNEL, att)
                last_noise_att = att
        stream += b"\x62"

    # Hand the channels back silent, or they keep ringing over the music.
    if tone is not None:
        stream += sn.set_attenuation(tone_ch, sn.SILENT)
    if noise:
        stream += sn.set_attenuation(sn.NOISE_CHANNEL, sn.SILENT)
    stream += vgm.END_OF_STREAM

    gd3 = vgm.make_gd3(system="Sega Master System")
    return vgm.build_vgm(bytes(stream), gd3, psg_clock=sn.CLOCK, loop=False)


def frames_of(eff):
    tone = eff.get("tone")
    return max(len(tone[1]) if tone else 0, len(eff.get("noise") or []))
