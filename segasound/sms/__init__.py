"""Master System backend: SN76489 only, rendered onto a 1/60 s frame grid.

PSGlib is a per-frame streamer, so unlike the Mega Drive renderer nothing here
is sample-accurate: every event snaps to a frame. With no envelope hardware,
timbre is per-frame volume writes, arpeggio, vibrato and noise — which is also
why stream size has to be watched. Output feeds devkitSMS' vgm2psg.
"""
