# Astral Age — the star-magic pilot

[![make.fun competition](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/competitions/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/Zikri167/makefun-astral-age-sprint-cc1ccc1c/rank.svg)](https://make.fun/competitions/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/Zikri167/makefun-astral-age-sprint-cc1ccc1c/reward.svg)](https://make.fun/competitions/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A 48-second vertical pilot for an 80s New Age space-magic fantasy series,
generated entirely by code. A hooded star-wanderer — indigo hood with gold
trim, amber eyes, teal robe, orange scarf, and a crescent staff crowned
with a cyan crystal — crosses a chrome causeway over a sea of stars,
wakes a floating crystal, stands beneath a rotating chrome octahedron
temple, meets an aurora ribbon-serpent, opens a sigil portal, rides a
ring tunnel, and returns beneath a giant mandala as the title lands:
**ASTRAL AGE**.

Every frame and every sound is original and procedural: fractal nebulae,
glowing sigils, chrome gradients, and a dreamy synth score of maj9/min9
pads, bell arpeggios, and a soft sub pulse. No stock, no samples, no
borrowed characters.

## Files

- `video.mp4` — the pilot: 720x1280, 24 fps, 48 seconds, H.264 + AAC.
- `make_video.py` — the procedural program that renders the video and
  synthesizes its audio from scratch (PIL + numpy + ffmpeg).
- `keyframes.jpg` — the sheet of 8 stills taken from `video.mp4` with
  the exact commands in the competition rules.
- `main.py` — the make.fun entrypoint: copies `keyframes.jpg` to
  `entry.png` in the output directory and prints that path.

## Run it

Render the video (needs Python 3 with Pillow and numpy, plus ffmpeg
with libx264 and the AAC encoder):

    python3 make_video.py

That writes `video.mp4` next to the script — eight 6-second shots joined
by half-second crossfades, with slow camera drift, drifting particles,
and rotating sigils in every shot. The render is deterministic: the same
seed produces the same pilot every run, and the audio is synthesized in
the same pass, so no other files are needed.

Run the entrypoint the way make.fun does:

    MAKEFUN_OUTPUT_DIR=/output python3 main.py

It copies `keyframes.jpg` to `/output/entry.png` and prints the path.

Entered on [make.fun](https://make.fun/competitions/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c).
