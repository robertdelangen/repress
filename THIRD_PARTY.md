# Third-party components

Repress itself is free software under the GNU General Public License v3 or later (see `LICENSE`).
The Windows app bundles the components below. Each keeps its own licence.

## Apollo (AI restoration of cut-off highs)

- **Work:** *Apollo: Band-sequence Modeling for High-Quality Audio Restoration*, Kai Li and Yi Luo, ICASSP 2025.
- **Source:** https://github.com/JusperLee/Apollo. Weights: https://huggingface.co/JusperLee/Apollo
- **Licence:** Creative Commons Attribution-ShareAlike 4.0 (https://creativecommons.org/licenses/by-sa/4.0/)
- **Changes:**
  - The model code in `repress/apollo/model.py` runs without the Hugging Face base class and without a debug print. The model maths is unchanged.
  - The published checkpoint is converted to a plain PyTorch state dict (`tools/fetch_apollo.py`). The tensors are unchanged.
  - These adapted parts are shared under the same licence.

## grooveclean (click detection and repair)

- **Author:** grooveclean authors. Source: https://pypi.org/project/grooveclean/
- **Licence:** MIT

## FFmpeg (reading and writing audio files)

- **Build:** unmodified LGPL build by BtbN, https://github.com/BtbN/FFmpeg-Builds
- **Files:** `ffmpeg.exe` and `ffprobe.exe`. They run as separate programs.
- **Licence:** GNU LGPL 2.1 or later. The licence text ships with the app in the `ffmpeg` folder.
- **Source code:** https://ffmpeg.org/download.html and https://github.com/FFmpeg/FFmpeg

## Python libraries

| Library | Licence |
|---|---|
| PyTorch | BSD-3-Clause |
| NumPy | BSD-3-Clause |
| SciPy | BSD-3-Clause |
| pyloudnorm | MIT |
| mutagen | GPL-2.0-or-later |
| pywebview | BSD-3-Clause |
| Send2Trash | BSD-3-Clause |
| soundfile / libsndfile | BSD-3-Clause / LGPL-2.1 |
| click | BSD-3-Clause |
| Python | PSF License |

## Font

- **Archivo** by Omnibus-Type, https://github.com/Omnibus-Type/Archivo
- **Licence:** SIL Open Font License 1.1. The text is in `repress/gui/web/fonts/OFL.txt`.
