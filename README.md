# Repress

A free Windows app that restores vinyl rips without moving a beat. It takes out clicks and crackle, surface noise, mains hum and rumble. It can also rebuild cut-off highs with AI and bring tracks to a set loudness.

Made for DJs. The result lines up with the original to the sample, so beatgrids, cue points and loops in Rekordbox, Lexicon, Serato or Traktor stay where they are. Every file is checked before it is saved. If the timing would not match exactly, nothing is written.

*Nederlands: zie [hieronder](#nederlands).*

## What it does

| | |
|---|---|
| **Clicks and crackle** | A trained click detector (grooveclean) finds each tick. Only those few milliseconds are rebuilt from the music around them; this step leaves the rest of the audio alone. |
| **Surface noise** | The noise print is measured in the lead-in groove and quiet passages. Without those, it is estimated with extra care. Noise is turned down, never gated, so the record keeps its air. |
| **Mains hum and rumble** | 50/60 Hz hum is removed only when it is heard in the quiet parts of the rip. Kick drums and bass lines are left alone. You can also force 50 or 60 Hz. Sub-sonic rumble below 16 Hz always goes. |
| **Cut-off highs (AI)** | Many rips went through an encoder that cut everything above 16 kHz. In Best mode, [Apollo](https://github.com/JusperLee/Apollo) rebuilds that band. Only the missing band is added; below it the original stays untouched. |
| **Loudness** | Optional: Streaming (−14 LUFS) or Club (−9 LUFS), with a true-peak limiter at −1 dB. |

Files stay in their own format: MP3, FLAC, WAV, AIFF, M4A or OGG. Tags, cover art and key are kept. Each file gets an `OPGEKNAPT` tag (Dutch for "restored") saying when it was restored and how.

You can save a copy next to the original (`Name (restored).mp3`) or replace the original. When you replace, the original goes to a backup folder outside your music folders, and **Undo** brings it back.

## Install

Download `Repress-x.y.z-setup.exe` from [Releases](../../releases) and run it. The newest installer is always at [`releases/latest/download/Repress-setup.exe`](../../releases/latest/download/Repress-setup.exe), so a script can fetch it without knowing the version. It needs Windows 10 or 11 (64-bit) and no admin rights. Optionally it adds *Restore with Repress* to the right-click menu of audio files.

The installer is not code-signed, so Windows SmartScreen may say it "protected your PC". Click **More info**, then **Run anyway**.

## Speed

- **Fast:** about a minute per track.
- **Best:** adds the AI step, which runs on the processor and is slow: several minutes per track on most computers. It only runs on rips that stop short of 20 kHz.

## Command line

```
Repress.exe --cli [--best] [--noise off|light|medium|strong] [--hum auto|50|60|off]
                    [--master off|streaming|club] [--replace] files...
```

From source: `pip install -e .` then `repress ...` or `repress-gui`.

## Build

The GitHub Actions workflow (`.github/workflows/windows.yml`) builds the installer on Windows. These are the same steps by hand:

```
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[build,test]"
python tools/fetch_apollo.py                    # AI weights, 66 MB
# put ffmpeg.exe + ffprobe.exe (LGPL build) in packaging/ffmpeg/
python -m pytest -m "not slow"
pyinstaller --noconfirm packaging/repress.spec
ISCC.exe /DAppVersion=0.1.0 packaging\installer.iss
```

A push to `main` with a new version number in `repress/__init__.py` (or a `v*` tag) publishes a GitHub release with the installer.

## Licence

GPL-3.0-or-later. The AI model is CC BY-SA 4.0 and FFmpeg is LGPL. See [THIRD_PARTY.md](THIRD_PARTY.md).

---

## Nederlands

Repress is een gratis Windows-app die vinylrips opknapt zonder dat er een beat verschuift. Hij haalt tikken en kraak, ruis, brom en rommel weg. Met Beste herstelt AI ook afgekapt hoog, en desgewenst gaat het volume naar streaming- (−14 LUFS) of clubniveau (−9 LUFS).

Het resultaat loopt tot op de sample gelijk met het origineel, dus beatgrids, cues en loops blijven staan. Klopt de timing niet precies, dan wordt er niets opgeslagen.

Opslaan kan als kopie naast het origineel. Je kunt het origineel ook vervangen; dan gaat het naar een back-upmap en zet **Terugdraaien** het terug.
