<div align="center">

<img src="assets/rewave-icon-source.png" alt="Rewave logo" width="120" height="120">

# Rewave

**Restore music damaged by lossy compression, right on your own PC.**

[![Windows 10/11 x64](https://img.shields.io/badge/Windows-10%20%7C%2011%20x64-0078D4)](#system-requirements)
[![License: CC BY-SA 4.0](https://img.shields.io/badge/license-CC%20BY--SA%204.0-lightgrey)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/Wonder505/Rewave?sort=semver&label=release)](https://github.com/Wonder505/Rewave/releases/latest)
[![Free, no ads](https://img.shields.io/badge/free-no%20ads-2ea44f)](#support-rewave)

[**Download**](https://github.com/Wonder505/Rewave/releases/latest) · [Quick start](#quick-start) · [Using the studio](#using-the-studio) · [Support](#support-rewave) · [For developers](#for-developers) · [Credits and license](#credits-and-license)

</div>

<p align="center">
  <img src="docs/images/studio.png" alt="The Rewave studio with a restored track, dark theme">
</p>

Rewave is a free Windows app that runs **Apollo**, a music restoration model by Kai Li and Yi Luo (Look2Hear, Tsinghua University), on your own computer. Apollo estimates the mid and high frequencies that lossy encoding, such as low-bitrate MP3, damaged or threw away. Rewave wraps it in a studio where you add a track, enhance it, compare it with the original and save the result.

## Why Rewave

Lossy codecs save space by discarding detail, mostly in the mid and high frequencies, and a low bitrate leaves music dull and smeared. Apollo is a research model trained to rebuild that detail. On its own it is a research codebase that you run from a Python environment on the command line. Rewave gives you an installer, a guided first launch and a proper studio, and your audio stays on your PC.

> [!NOTE]
> Results depend on the source recording. The restored frequencies are the model's estimate, not the lost original, so always compare the result with the source by ear.

## Features

- **Restore whole tracks** in WAV, MP3, M4A or FLAC, or **preview** an eight-second fragment first.
- **Queue** several tracks and process them in order.
- **Compare A/B** at the same position, drag a **spectrogram slider** up to 22 kHz, and see which frequency bands **changed** and where. Add a clean reference to measure SI-SDR.
- **Use NVIDIA CUDA** for speed, or the CPU engine on AMD, Intel and other hardware.
- **Pick a processing profile** (Fast, Balanced or Quality) with a video memory estimate, and tune strength, adaptive processing and a True Peak ceiling.
- **Export** to WAV (16/24-bit or 32-bit float), FLAC (16/24-bit) or MP3 (192/256/320 kbps) at the sample rate you choose.
- **Search your history**, switch between light and dark themes, and use the interface in **English or Russian**.
- **Keep your audio local:** after the first setup, audio is processed on your PC and never uploaded.
- **Load weights safely:** no code runs from a weights file, and the official weights are checked against a SHA-256 hash.
- **Update in the app** from GitHub Releases.

## Quick start

1. Download **`Rewave-Setup.exe`** from the [latest release](https://github.com/Wonder505/Rewave/releases/latest).
2. Run it. Choose the app folder, a separate data folder and whether you want a desktop shortcut.
3. Open **Rewave** from the Start menu. The first launch needs an internet connection, because Rewave downloads its engine and the Apollo weights.
4. Drop a track into the window, press **Enhance**, compare **A** and **B**, then press **Save**.

You don't need to install Python, Git or the CUDA Toolkit.

### System requirements

| Component | Requirement |
|---|---|
| **Windows** | Windows 10 version 2004 or later, or Windows 11, on x64 |
| **GPU** | Optional: an NVIDIA GPU with a compatible driver for CUDA. Without one, Rewave runs on the CPU, more slowly. |
| **Disk** | About 4 MiB for the installer. The NVIDIA engine needs several gigabytes of free space in the data folder. |
| **Internet** | Needed for the first launch and for update checks |

### First launch

Rewave runs in its own window with the built-in WebView2. On first launch it checks for an NVIDIA GPU with `nvidia-smi`, downloads an isolated Python, the dependencies and the Apollo weights, and prepares the right engine:

- **NVIDIA with a driver:** PyTorch with CUDA 12.8. The PyTorch package alone is about 2.56 GiB to download. CUDA needs a compatible NVIDIA driver.
- **AMD, Intel or no usable NVIDIA GPU:** the CPU engine. The setup screen warns that restoring on the CPU is slower.
- **CUDA fails on this GPU or driver:** the error screen offers **Use CPU**. Rewave remembers the choice and frees the space the CUDA engine took.

The setup screen shows the current stage and the bytes actually downloaded, with percentages. Installing and checking show an activity indicator. You can expand the log, and after a network drop press **Try Again**. Large downloads resume where they stopped if the server supports range requests.

| Launch option | What it does |
|---|---|
| `Rewave.exe --cpu` | Use the CPU engine. |
| `Rewave.exe --cuda` | Forget an earlier switch to the CPU and try CUDA again. |
| `Rewave.exe --browser` | Open the studio in your web browser instead of the app window. See [Browser mode](#browser-mode). |

### Data folder

The engine, the Apollo weights, settings, history and cache live in the data folder you chose during setup, `%LOCALAPPDATA%\Rewave\managed` by default. Settings are stored in `studio\config.json` inside it.

- Uninstalling keeps this folder. Delete it by hand if you no longer need it.
- Reinstalling suggests the same path again.
- If you choose a different path, your data is not moved. Rewave prepares the engine again, and the old folder stays where it was.

## Using the studio

The rail on the left holds **Studio**, **Queue**, **+** to add files, **History** and **Settings**, with **♥ Support** and the keyboard shortcuts below them. The theme can be light, dark or follow Windows.

1. **Add audio.** Drag WAV, MP3, M4A or FLAC files into the window, or press **+**.
2. **Enhance.** **Enhance** processes the whole track. **Preview** processes up to eight seconds from the player position, or the last eight seconds near the end of a track. While Apollo works, the waveform fills with color and the Rewave button on the Windows taskbar shows the percentage. If the window is minimized, the button flashes when processing finishes. **Queue** processes the added tracks in order.
3. **Compare.** The player at the bottom switches between **A, the original** and **B, Rewave** at the same position. The spectrogram slider compares both versions on one scale up to 22 kHz. Before processing, click the waveform to seek.
4. **Inspect the changes.** **Changes** shows the energy difference in each frequency band and the passages that changed most. Click a passage to move the player to its start. More energy in a band means the signal changed there. If you have a clean WAV with the same start, sample count and channel count at 44.1 kHz, add it to measure the SI-SDR difference.
5. **Save.** **Save** puts the result in your Downloads folder. If you set an export folder, full tracks are saved there automatically. You can search **History** by title and reopen a comparison while it is still in the cache.

<table>
  <tr>
    <td width="50%"><img src="docs/images/compare.png" alt="Comparison view with the spectrogram, light theme"></td>
    <td width="50%"><img src="docs/images/settings.png" alt="Settings, dark theme"></td>
  </tr>
  <tr>
    <td align="center"><sub>Comparison and spectrogram (light theme)</sub></td>
    <td align="center"><sub>Settings (dark theme)</sub></td>
  </tr>
</table>

### Processing profiles

Rewave processes a track in fragments, and the **profile** in Settings sets their parameters. The panel under the switch shows exactly what is selected and how much video memory it needs, and changed rows light up for a second. One minute of music on an RTX 5060:

| Profile | Fragment · overlap · context | Time | Video memory |
|---|---|---|---|
| **Fast** | 8 · 0.5 · 0.5 s, FP16 | 6.8 s | 2 GB |
| **Balanced** | 6 · 0.5 · 0.5 s | 8.8 s | 2.9 GB |
| **Quality** | 6 · 1 · 1 s | 11.2 s | 3.3 GB |

**Quality** gives the same result as processing the whole track at once. The other profiles differ from it by roughly −56 to −59 dB. If you change a parameter by hand, the profile becomes **Custom**.

### Settings

- **Processing:** the profile, effect strength, adaptive processing and the True Peak ceiling.
- **Profile parameters:** fragment length, overlap, context, batch size and FP16, for fine-tuning by hand.
- **Engine and model:** the GPU and engine status with **Check** and **Reinstall**, CPU or CUDA, and the official Apollo weights or a compatible local checkpoint. The main window mentions the engine only when something is wrong with it.
- **Export:** WAV 16/24-bit or 32-bit float, FLAC 16/24-bit, MP3 192/256/320 kbps, plus the sample rate, the export folder and the `_enhanced` suffix.
- **Appearance:** language and theme.
- **Updates:** automatic checks and a link to all releases.
- **Maintenance:** the comparison cache and its limit, and the log.

### Languages

The interface comes in English and Russian. **Auto** follows the Windows display language. To switch, open **Settings → Language**.

### Keyboard shortcuts

| Keys | Action |
|---|---|
| `Space` | Play or pause |
| `A` / `B` | Original / Rewave result |
| `←` / `→` | Seek 5 seconds back / forward |
| `Ctrl+O` | Add files |
| `Ctrl+Enter` | Enhance the selected track |
| `Ctrl+S` | Save the result |
| `Ctrl+1` … `Ctrl+4` | Studio, Queue, History, Settings |
| `Ctrl+,` | Settings |
| `?` or `F1` | Show all shortcuts |

### Storage limits

- The comparison cache is limited to 10 GB by default, and you can change the limit in Settings. When the cache grows past it, Rewave deletes the oldest comparisons.
- Only the three most recent previews are kept. An uploaded source file is not kept after decoding.
- The log keeps about the last 1 MB of entries, and History keeps the last 500 tracks.

### Model safety

Rewave loads Apollo weights without running code from the file. Only the tensors are read, and everything else in the pickle is replaced with inert stubs. The official weights are also checked against a SHA-256 hash. A custom checkpoint gets the same protection, but take it from a source you trust anyway.

## Updates

Every few hours Rewave asks GitHub whether a new version is out. The request goes straight to `api.github.com` and carries nothing about you or your files. When an update is available, a banner appears at the top of the window and a dot appears on the Settings icon. The update window shows what changed. **Download** fetches the installer, which closes Rewave and updates it, keeping your settings, history and engine. You can skip a version. The **Settings → Updates** switch turns automatic checks off, and **Check for updates** always works.

## Privacy

- After the first setup, your audio is processed locally with the saved model and is never uploaded.
- The update check sends nothing about you or your files, and you can turn it off.
- There is no account and there are no ads.

### Browser mode

From the installed app folder, run `.\Rewave.exe --browser`. It opens the same interface in your browser, using the same isolated engine. Keep the Rewave window open until processing finishes.

The address `127.0.0.1` is reachable by every program and every user on the computer, so Rewave creates a session key at each launch. The key is passed in the address of the first page and stored in a cookie, and then it disappears from the address bar. Without the key, the API does not respond. If a tab says the session has expired, open Rewave again.

## Support Rewave

Rewave is free and will stay free, with no ads, subscriptions or paid features. Tips are optional. If Rewave helped you:

- ⭐ **Star this repository.** It helps other people find the project.
- **Tell your friends** about Rewave.
- **Send feedback or ideas** on [Telegram @reimukhan](https://t.me/reimukhan).
- **Leave a tip** in USDT on the TRON network:

<img src="ui/usdt-trc20.svg" alt="QR code for the USDT (TRC20) tip address" width="160" height="160">

**USDT · TRON (TRC20):** `TP1B8L2kBZP7ux8ni31yRnt5Jm8FCZ4xgh`

> [!WARNING]
> Send **only USDT on the TRON (TRC20) network** to this address. Any other coin, or USDT on any other network (for example Ethereum ERC20 or BNB Chain BEP20), will be lost permanently.

The **♥ Support** button in the app shows the same address, with a copy button and the QR code.

## For developers

<details>
<summary><b>Run from source</b></summary>

<br>

Clone the repository, or download and unpack it. Install 64-bit [Python 3.11 for Windows](https://www.python.org/downloads/windows/) with the `py` launcher, then open PowerShell in the project folder:

```powershell
git clone https://github.com/Wonder505/Rewave.git
cd Rewave
.\setup.cmd
.\app.cmd
```

You run `setup.cmd` once. It installs into `%LOCALAPPDATA%\Rewave\venv` the same packages as the installer, with every version and hash pinned in `requirements.lock`, and then PyTorch with CUDA 12.8 for NVIDIA. The CUDA environment takes about 4.3 GiB. On a computer without NVIDIA, run `.\setup.cmd cpu` and then `.\app.cmd`.

After that, double-click `app.cmd` to start. Rewave opens in your browser at `127.0.0.1`. Keep the console window open while you work, and press `Ctrl+C` in it to stop the app.

Rewave prepares audio at 44,100 Hz. PyAV from the same environment decodes M4A and files at other sample rates, so you don't need a separate FFmpeg. If FFmpeg is on your `PATH`, Rewave uses it to convert input files.

The first restoration downloads the Apollo weights (about 66.5 MB) into the Hugging Face cache. Rewave downloads a fixed revision and checks the file against its SHA-256 hash. The audio you choose is processed locally. To run with weights you already have and no network requests, set `$env:HF_HUB_OFFLINE = '1'` before `.\app.cmd`. [Official Apollo weights](https://huggingface.co/JusperLee/Apollo/blob/main/pytorch_model.bin)

</details>

<details>
<summary><b>Command line</b></summary>

<br>

`run.cmd` runs the restoration engine, `inference.py`, in the environment that `setup.cmd` installed:

```powershell
.\run.cmd --in_wav "input 44k.wav" --out_wav "restored.wav"
```

The input must be a WAV file at **44,100 Hz**. Use FFmpeg to convert MP3, M4A or a WAV at another sample rate:

```powershell
ffmpeg -i "track.mp3" -ar 44100 -c:a pcm_f32le "input 44k.wav"
```

Processing in chunks limits video memory use on long tracks:

```powershell
.\run.cmd --in_wav "input 44k.wav" --out_wav "restored.wav" --chunk-seconds 6
```

| Option | What it does |
|---|---|
| `--in_wav PATH` | Source file. Required. |
| `--out_wav PATH` | Result file, a separate path. An existing file there is overwritten. The result keeps the duration, channel count and sample rate, and is saved as a 32-bit float WAV. Required. |
| `--checkpoint PATH` | Use your own weights file instead of the official `JusperLee/Apollo`. No code from the file runs, but use weights from a source you trust. |
| `--device auto\|cuda\|mps\|cpu` | `auto` (the default) picks CUDA, then MPS on Apple Silicon, then CPU. On Windows you can choose `cuda` or `cpu` explicitly. The CPU can take much longer. |
| `--strength PERCENT` | How much of Apollo's output goes into the result: 0–100, default 70 (70% Apollo, 30% input). Use `--strength 40` for a gentler result. At `0` the model doesn't run. |
| `--adaptive` | Adaptive strength. `--strength` becomes the upper limit, and the actual strength varies over time and frequency. |
| `--peak-dbtp DB` | True-peak ceiling, which counts estimated peaks between samples. Default −1 dBTP. |
| `--peak-dbfs DB` | Use a sample-peak ceiling instead. |
| `--no-peak-limit` | Don't adjust the output level. |
| `--chunk-seconds SECONDS` | Process in chunks of this length. Off by default, so the model takes the whole file at once. |
| `--overlap-seconds SECONDS` | Crossfade between chunks. Default 1 s, at most half a chunk. |
| `--chunk-pad-seconds SECONDS` | Neighboring audio each chunk gets as context on each edge. Default 0.5 s; `0` turns it off. |
| `--chunk-batch-size N` | Chunks per model pass. Default 1; higher values use more memory. |

- **Adaptive mode** applies more of Apollo's correction where the input has signal but less energy than the model output, and less where the input is nearly silent or the levels are already close. To judge it, process the same fragment with and without `--adaptive`.
- **The peak ceiling** lowers the level of the whole file by one gain, the same for all channels, only when the output goes over the ceiling.
- **Out of video memory?** Try `--chunk-seconds 3 --overlap-seconds 0.5`.
- **The unmodified Apollo output** is available with `--strength 100 --no-peak-limit`.
- `.\run.cmd --help` lists every option.

</details>

<details>
<summary><b>Project layout and tests</b></summary>

<br>

| Path | Contents |
|---|---|
| `app.py` | The local server for the interface. It calls `inference.py` to process audio. |
| `inference.py` | The restoration engine and the command line |
| `ui/` | The interface: `index.html`, `style.css` and the modules `app.js`, `player.js`, `settings.js`, `icons.js`, `i18n.js` and `whatsnew.js` (the "What's new" texts) |
| `look2hear/models/` | Apollo. The model computes the spectrum of the signal, splits it into 80 frequency bands, models how the bands relate to each other and over time, and rebuilds the processed signal. |
| `look2hear/studio_project.py` | The repository address, support links and the update check |
| `desktop/` | The Windows host (`Rewave.exe` with WebView2) and the engine setup script |
| `installer/` | The Inno Setup script and the build script |
| `tests/` | Automated tests for audio processing, the server and weight loading |

GitHub Actions (`.github/workflows/tests.yml`) runs the tests on Windows, together with a syntax check of the interface scripts and a build of the desktop host. To run them locally:

```powershell
& "$env:LOCALAPPDATA\Rewave\venv\Scripts\python.exe" -B -m unittest discover -s tests -v
```

</details>

<details>
<summary><b>Update engine dependencies</b></summary>

<br>

`requirements.txt` lists the direct dependencies. `requirements.lock` lists every engine package with its hashes. The lock file is generated, so don't edit it by hand. After you change `requirements.txt`, regenerate the lock with [uv](https://github.com/astral-sh/uv):

```powershell
powershell -NoProfile -File .\desktop\update-lock.ps1 -Uv "path\to\uv.exe"
```

The PyTorch version, and the sizes and SHA-256 hashes of its wheels, are at the top of `requirements.lock`, in the `# rewave-torch` lines. Installed engines compare their marker with the hash of the lock file. When the lock changes, the engine updates itself on the next launch, and PyTorch is downloaded again only if its version changed.

</details>

<details>
<summary><b>Build the installer</b></summary>

<br>

You need Windows with the .NET SDK and Inno Setup 6 or 7. Run the build from the project folder:

```powershell
powershell -NoProfile -File .\installer\build.ps1
```

The version comes from `STUDIO_VERSION` in `look2hear/studio_state.py`, and both `Rewave.exe` and the installer get it from there.

| Parameter | What it does |
|---|---|
| `-InnoCompiler "path\to\ISCC.exe"` | Use `ISCC.exe` from a non-standard folder. |
| `-OutputDir FOLDER` | Where to put the result. Default `dist`. |
| `-IncludeDemo` | Add a local copy of Apollo's demo recording from `asserts/`. Use it only once the rights to the recording are confirmed. |

Installers built this way are not digitally signed.

</details>

<details>
<summary><b>Publish a release</b></summary>

<br>

1. Raise `STUDIO_VERSION` in `look2hear/studio_state.py`, for example to `1.1.0`. To show the "What's new" window, add items for that version to `ui/whatsnew.js`.
2. Commit the changes and push a version tag: `git tag v1.1.0`, then `git push origin v1.1.0`.
3. GitHub Actions (`.github/workflows/release.yml`) builds `Rewave-Setup.exe` and creates a draft release with it. If the tag doesn't match `STUDIO_VERSION`, the build stops.
4. Edit the release notes, which users see in the update window, and press **Publish release**.

Installed copies compare their version with the `vX.Y.Z` tag of the latest published release. Drafts and pre-releases are ignored. The app downloads the first `.exe` attached to the release. If the repository moves or is renamed, change `REPOSITORY` in `look2hear/studio_project.py`. You can also build the installer by hand and attach `Rewave-Setup.exe` to a release tagged with the version.

</details>

## Credits and license

**Rewave** is made by **Reimukhan (Wonder505)**: [Telegram @reimukhan](https://t.me/reimukhan) · [GitHub](https://github.com/Wonder505).

**Apollo**, the model behind Rewave, is by **Kai Li and Yi Luo**, developed by **Look2Hear** at Tsinghua University: [code](https://github.com/JusperLee/Apollo) · [weights](https://huggingface.co/JusperLee/Apollo) · [paper](https://arxiv.org/abs/2409.08514) · [demo](https://cslikai.cn/Apollo/). The Apollo files that Rewave adapts also contain work by other [Apollo contributors](https://github.com/JusperLee/Apollo/graphs/contributors), named in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### License

- **Apollo** ("Apollo: Band-sequence Modeling for High-Quality Music Restoration in Compressed Audio"), both its code and its weights, is licensed by its authors under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- **Rewave contains adapted Apollo code** in `look2hear/models/`, `inference.py` and `tests/test_inference.py`. The list of changes is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md#modifications). The Apollo weights are not bundled. Rewave downloads them unchanged from Hugging Face.
- **Rewave is shared under the same license, CC BY-SA 4.0.** It covers the whole repository except the third-party components below. The official legal code is in [LICENSE](LICENSE). Rewave adds no further terms or restrictions.
- **No warranty.** Apollo and Rewave are provided as-is. See Section 5 of [LICENSE](LICENSE), "Disclaimer of Warranties and Limitation of Liability".
- **Third-party components keep their own licenses.** The WebView2 SDK license and notice ship in the app's `licenses/` folder. PyTorch and the rest of the engine are downloaded on first launch from their official sources. Details are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- **Rewave is an independent project.** It is not an official Look2Hear or Apollo product, and it is not affiliated with, sponsored or endorsed by the Apollo authors, Look2Hear or Tsinghua University.

Apollo's demo recording is not part of this repository or the installer: the rights to the music in it have not been confirmed.

### Citation

If you use Rewave in research, please cite Apollo, as its authors request:

```bibtex
@inproceedings{li2025apollo,
  title={Apollo: Band-sequence Modeling for High-Quality Music Restoration in Compressed Audio},
  author={Li, Kai and Luo, Yi},
  booktitle={IEEE International Conference on Acoustics, Speech and Signal Processing (ICASSP)},
  year={2025},
  organization={IEEE}
}
```
