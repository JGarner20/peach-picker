# 🍑 Peach Picker

Finds and crops screenshots of peaches from orchard videos, with a heuristic
score for how likely each crop is to show the blossom-end "dimple" (the
bottom of the peach) — so you can review the best candidates first instead
of scrubbing through hours of footage by hand.

## Quick Start

```bash
git clone https://github.com/JGarner20/peach-picker.git
cd peach-picker
pip install -r requirements.txt
python3 peach_picker_gui.py
```

That's it — the GUI window will open. Point it at a folder of your videos
and click "🍑 Pick Peaches!". See [Setup](#setup) below if you hit any
install snags.

## What's included

- **`peach_picker_gui.py`** — a simple, cute desktop app. Point it at a
  folder of videos, click "Pick Peaches!", and it runs everything for you.
- **`peach_bottom_extractor.py`** — the core extraction script (command-line).
  Samples frames from your videos, detects round peach-colored objects,
  crops them with padding, discards blurry crops, and optionally scores
  each crop for dimple-likelihood.
- **`contact_sheet.py`** — takes a folder of crops and lays them out as
  labeled thumbnail grids ("contact sheets") for fast visual review,
  ordered by dimple score when available.

## How good is the dimple detection?

It's a heuristic (looks for a small, roughly circular dark indentation),
not a trained classifier. Treat the score as a way to prioritize which
crops to look at first, not as ground truth. It's genuinely good at the
reliable parts of this problem — finding peach-shaped, peach-colored
objects in a frame and giving you a sharp, well-cropped image of each —
but "is this specifically the bottom of the peach" is a harder, more
subjective visual judgment call that a simple heuristic can only
approximate.

## Setup

Requires Python 3.9+.

```bash
pip install -r requirements.txt
```

`tkinter` (used for the GUI) ships with most Python installs. If
`python3 peach_picker_gui.py` complains it's missing:
- **macOS + conda:** `conda install -c conda-forge tk`
- **macOS + python.org install:** it should already be included
- **Linux:** `sudo apt install python3-tk` (Debian/Ubuntu) or your
  distro's equivalent

## Usage

### GUI (recommended)

```bash
python3 peach_picker_gui.py
```

Pick your videos folder, pick (or accept the default) output folder, and
click "🍑 Pick Peaches!". Progress streams into the log box; when it's
done, click "Open Results Folder" to see the contact sheets.

### Command line

```bash
python3 peach_bottom_extractor.py --input /path/to/videos --output /path/to/crops --score-dimple
python3 contact_sheet.py --input /path/to/crops --output /path/to/sheets
```

See `python3 peach_bottom_extractor.py --help` and
`python3 contact_sheet.py --help` for all options (sampling rate, crop
padding, blur threshold, grid size, etc.).

## Notes

- Detection is color/shape based (round + peach-colored against green
  foliage), so it works best with reasonably ripe fruit against typical
  orchard backgrounds. If your fruit is still green, you may need to
  loosen the color range in `detect_peaches()`.
- Videos are never modified; all output goes into a separate folder.
