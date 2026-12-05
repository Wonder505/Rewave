# Credits and third-party notices

## Rewave

Rewave is developed by **Reimukhan (Wonder505)**.

- Telegram: https://t.me/reimukhan
- GitHub: https://github.com/Wonder505
- Repository: https://github.com/Wonder505/Rewave

Rewave contains adapted Apollo material, so it is shared under the same license: Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0), https://creativecommons.org/licenses/by-sa/4.0/. The official legal code is in the `LICENSE` file. This covers the whole repository, including Rewave's own code, interface and artwork. It does not cover the components described below, which keep their own terms. Rewave adds no further terms or restrictions.

Rewave is an independent project. It is not an official Look2Hear or Apollo product. It is not affiliated with, sponsored or endorsed by Kai Li, Yi Luo, Look2Hear, Tsinghua University, Tencent or any other Apollo contributor.

## Apollo

Rewave is built on Apollo by Kai Li and Yi Luo, developed by Look2Hear at Tsinghua University.

- Work: Apollo. Paper and model card title: "Apollo: Band-sequence Modeling for High-Quality Music Restoration in Compressed Audio". Code repository title: "Apollo: Band-sequence Modeling for High-Quality Audio Restoration".
- Authors: Kai Li (Tsinghua University; Tencent AI Lab) and Yi Luo (Tencent AI Lab).
- Code: https://github.com/JusperLee/Apollo
- Weights: https://huggingface.co/JusperLee/Apollo
- Paper: https://arxiv.org/abs/2409.08514
- Demo: https://cslikai.cn/Apollo/

The Apollo authors license the code and the published weights under CC BY-SA 4.0, as stated in the repository README and on the Hugging Face model card. The Apollo repository has no separate copyright notice. The original author headers in its source files are kept unchanged in the files Rewave includes.

The Apollo files that Rewave adapts also contain work by other contributors to the Apollo repository: Niels (NielsRogge) and Teodor Wozniak (teodly) in `look2hear/models/base_model.py`, and Djshinshin and Zakaria Zbitou (zbitouzakaria) in `inference.py` and `tests/test_inference.py`. See https://github.com/JusperLee/Apollo/graphs/contributors.

Apollo is offered by its licensors as-is and as-available, without warranties of any kind. Rewave is offered on the same terms. See Section 5 of `LICENSE`, "Disclaimer of Warranties and Limitation of Liability".

Rewave does not bundle the Apollo weights. It downloads the official `pytorch_model.bin` from Hugging Face at a fixed revision (c68bd80fdd9c0d93d2f4a833cb154624f660a561) and checks its SHA-256 hash before use. The weights are used unchanged.

### Citation

The Apollo authors ask that you cite their paper if you use Apollo in your research or project:

```bibtex
@inproceedings{li2025apollo,
  title={Apollo: Band-sequence Modeling for High-Quality Music Restoration in Compressed Audio},
  author={Li, Kai and Luo, Yi},
  booktitle={IEEE International Conference on Acoustics, Speech and Signal Processing (ICASSP)},
  year={2025},
  organization={IEEE}
}
```

### Modifications

Rewave includes adapted Apollo material. Each file below is based on the Apollo file at the same path and was changed as listed.

- `look2hear/models/apollo.py`, the Apollo model:
  - very short signals, no longer than half an STFT window, are padded with zeros instead of reflection padding, which needs more input;
  - the complex spectrum is built from float32 values, so the 882-sample FFT also works under CUDA mixed precision (FP16);
  - a diagnostic `print` of the band layout was removed;
  - a source notice was added at the top.
- `look2hear/models/base_model.py`, checkpoint loading:
  - checkpoints are loaded with a safe loader: only tensors are read, every other object in the file is replaced by an inert placeholder, and no code from the file runs;
  - loading stops with an error unless the file holds a model name and a non-empty set of tensors, and names an Apollo model class;
  - a source notice was added at the top; the original author header is kept.
- `look2hear/models/__init__.py`: the name of a class that does not exist (`GullFullband`) was removed from `__all__`; the original author header is kept.
- `inference.py`, command-line restoration, also used by the app:
  - the official weights are downloaded at a fixed revision and checked against a SHA-256 hash; `.safetensors` files are no longer accepted as local checkpoints;
  - new options mix the Apollo output with the input (`--strength`, default 70%), vary that mix over time and frequency (`--adaptive`, using `look2hear/audio_quality.py`), and keep the output under a peak ceiling (`--peak-dbtp`, default -1 dBTP; `--peak-dbfs`; `--no-peak-limit`);
  - chunked processing gives each chunk 0.5 seconds of context per edge by default (Apollo's default is none), keeps every padded chunk inside the file, handles one-sample crossfades, and reports progress to the app;
  - audio is read and written in blocks to save memory; the app can keep the loaded model between runs and use FP16 on CUDA.
- `tests/test_inference.py`: Apollo's tests for `inference.py`, extended with tests for the changes above.

Around this material Rewave adds its own desktop application, interface, installer, engine setup, processing profiles, comparison tools and settings.

## Demo recording

The Apollo repository includes a demo recording, `asserts/input_wav.wav`. The available materials do not say who wrote or performed the music or who holds the rights to the recording, so Rewave does not distribute it: it is not in this repository and not in the installer. `installer/build.ps1 -IncludeDemo` adds a local copy only to builds made after its rights are confirmed with the rightsholder.

## Other components

Third-party components keep their own licenses. Neither Apollo's license nor Rewave's replaces their terms.

- **Microsoft WebView2 SDK** (NuGet package Microsoft.Web.WebView2) provides the Windows app window. Its license and notice ship in the installed app folder as `licenses/WebView2-LICENSE.txt` and `licenses/WebView2-NOTICE.txt`. https://developer.microsoft.com/microsoft-edge/webview2/
- **Microsoft Edge WebView2 Runtime** is part of Windows. If it is missing, Rewave downloads Microsoft's installer from Microsoft and checks its signature before running it.
- The engine is not part of the installer. On first launch Rewave downloads it from official sources:
  - **uv** by Astral: https://github.com/astral-sh/uv
  - **Python**, a CPython 3.11 build from the python-build-standalone project: https://www.python.org/ · https://github.com/astral-sh/python-build-standalone
  - **PyTorch**, the CUDA 12.8 or CPU build: https://pytorch.org/ · https://download.pytorch.org/
  - **NumPy**, **SoundFile**, **PyAV** (with FFmpeg components for audio formats), **Hugging Face Hub** and their dependencies from PyPI: https://pypi.org/. `requirements.lock` lists every package with its version and hashes.
  - the **Apollo weights** from Hugging Face, as described above.

  For license details and bundled libraries, see the installed packages in the engine's `Lib/site-packages` folder, including the `*.dist-info` folders, and the rightsholders' own publications. Installed versions and transitive dependencies may have their own terms.
- The installer is built with **Inno Setup**: Copyright © 1997–2026 Jordan Russell; portions Copyright © 2000–2026 Martijn Laan. https://jrsoftware.org/ Check the terms of the version you use and the developer's recommendations for commercial users.

When you distribute builds, keep the licenses, notices and author credits of the components that each build and its dependencies include.
