import json
import math
import re
from pathlib import Path
from threading import RLock

from look2hear.studio_i18n import tr


STUDIO_VERSION = "1.0.0"
# Processing profiles: fragment length, overlap and context in seconds, and
# half precision on CUDA. Measured with 60 s of music on an RTX 5060: "fast"
# takes 6.8 s and 2 GB of video memory, "balanced" 8.8 s and 2.9 GB,
# "quality" 11.2 s and 3.3 GB. "quality" matches processing the track in one
# piece; the others differ from it by about -56 to -59 dB. A larger batch
# gave no speed, so every profile keeps it at 1.
PRESETS = {
    "fast": {"chunk": 8, "overlap": 0.5, "context": 0.5, "batch": 1, "fp16": True},
    "balanced": {"chunk": 6, "overlap": 0.5, "context": 0.5, "batch": 1, "fp16": False},
    "quality": {"chunk": 6, "overlap": 1, "context": 1, "batch": 1, "fp16": False},
}
DEFAULT_SETTINGS = {
    # "auto" follows the Windows display language: Russian for ru, be, kk,
    # ky and tg, English otherwise.
    "language": "auto", "theme": "system", "preset": "balanced", "device": "auto", "model": "apollo", "checkpoint": "",
    **PRESETS["balanced"], "strength": 100, "adaptive": False,
    "limiter": True, "ceiling": -1, "format": "wav", "depth": "24", "rate": "source", "bitrate": "320",
    "folder": "", "suffix": True, "open_folder": False, "cache_limit": "10",
    # Interface state: automatic update checks, the version whose "what's new"
    # was shown, a release the user chose to skip, and the one-time tip note.
    "update_check": True, "seen_version": "", "skipped_update": "", "support_seen": False,
}
VERSION_TEXT = re.compile(r"(\d{1,4}\.){1,2}\d{1,4}")
# Gigabytes of cached comparisons to keep; "0" keeps everything.
CACHE_LIMITS = ("2", "5", "10", "20", "0")
HISTORY_LIMIT = 500
LOG_LIMIT = 1024 * 1024


def validate_settings(values):
    if not isinstance(values, dict):
        raise ValueError(tr("Неверный формат настроек.", "The settings are in the wrong format."))
    options = {**DEFAULT_SETTINGS, **{k: values[k] for k in DEFAULT_SETTINGS if k in values}}
    # A profile is its values: only "custom" keeps parameters of its own.
    if isinstance(options["preset"], str) and options["preset"] in PRESETS:
        options.update(PRESETS[options["preset"]])
    choices = {
        "language": ("auto", "en", "ru"), "theme": ("dark", "light", "system"), "preset": ("fast", "balanced", "quality", "custom"),
        "device": ("auto", "cuda", "cpu"), "model": ("apollo", "local"), "format": ("wav", "flac", "mp3"),
        "depth": ("16", "24", "float"), "rate": ("source", "44100", "48000"), "bitrate": ("192", "256", "320"),
        "cache_limit": CACHE_LIMITS,
    }
    if any(options[key] not in allowed for key, allowed in choices.items()):
        raise ValueError(tr("Выберите один из поддерживаемых вариантов в настройках.",
                            "Choose one of the supported options in Settings."))
    numbers = {"chunk": (1, 20), "overlap": (0, 10), "context": (0, 2), "batch": (1, 4),
               "strength": (0, 100), "ceiling": (-12, 0)}
    for key, (low, high) in numbers.items():
        value = options[key]
        if type(value) not in (float, int) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(tr("Один из параметров обработки вне допустимого диапазона.",
                                "A processing setting is out of range."))
    if options["overlap"] > options["chunk"] / 2 or type(options["batch"]) is not int:
        raise ValueError(tr("Перекрытие должно быть не больше половины чанка. Batch Size задаётся целым числом.",
                            "Overlap can be at most half the chunk length. Batch Size must be a whole number."))
    if options["format"] == "flac" and options["depth"] == "float":
        raise ValueError(tr("FLAC поддерживает глубину 16 или 24 бит.", "FLAC supports 16-bit or 24-bit depth."))
    bool_keys = ("fp16", "adaptive", "limiter", "suffix", "open_folder", "update_check", "support_seen")
    if any(type(options[key]) is not bool for key in bool_keys):
        raise ValueError(tr("Проверьте значения переключателей.", "Check the on/off settings."))
    for key in ("seen_version", "skipped_update"):
        if not isinstance(options[key], str) or (options[key] and not VERSION_TEXT.fullmatch(options[key])):
            raise ValueError(tr("Неверный номер версии.", "Invalid version number."))
    for key in ("folder", "checkpoint"):
        if not isinstance(options[key], str) or "\x00" in options[key]:
            raise ValueError(tr("Неверный путь.", "Invalid path."))
        options[key] = options[key].strip()
    return options


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


class StudioStorage:
    def __init__(self, root):
        self.root = Path(root)
        self.cache = self.root / "cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()

    def settings(self):
        with self.lock:
            try:
                return validate_settings(read_json(self.root / "config.json", {}))
            except ValueError:
                return DEFAULT_SETTINGS.copy()

    def save_settings(self, values):
        resolved = validate_settings(values)
        with self.lock:
            write_json(self.root / "config.json", resolved)
        return resolved

    def history(self):
        with self.lock:
            records = read_json(self.root / "history.json", [])
            return records if isinstance(records, list) else []

    def add_history(self, record):
        with self.lock:
            write_json(self.root / "history.json", [record, *self.history()][:HISTORY_LIMIT])

    def log(self, line):
        with self.lock:
            path = self.root / "studio.log"
            try:
                if path.stat().st_size > LOG_LIMIT:
                    path.replace(path.with_suffix(".log.1"))
            except OSError:
                pass
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")

    def read_log(self):
        with self.lock:
            path = self.root / "studio.log"
            if not path.is_file():
                return ""
            with path.open("rb") as handle:
                handle.seek(max(0, path.stat().st_size - 65536))
                return handle.read().decode("utf-8", errors="replace")

    def cache_size(self):
        with self.lock:
            total = 0
            for path in self.cache.rglob("*"):
                try:
                    if path.is_file():
                        total += path.stat().st_size
                except FileNotFoundError:
                    pass
            return total
