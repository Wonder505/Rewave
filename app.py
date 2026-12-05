import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import wraps
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import shutil
import subprocess
import sys
from time import monotonic, sleep
from threading import Event, Lock, Thread
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4
import webbrowser

import soundfile as sf
import torch

from inference import (
    DEFAULT_PEAK_DBTP,
    DEFAULT_STRENGTH,
    OFFICIAL_CHECKPOINT,
    OFFICIAL_SHA256,
    SAMPLE_RATE,
    ChecksumError,
    run_inference,
    select_device,
    verify_checkpoint,
)
from look2hear.models.base_model import CheckpointError
from look2hear.studio_audio import (
    MIME, compare_reference, encode_audio, export_name, save_to_folder, scan_audio, source_metadata, spectrogram_pair,
)
from look2hear.studio_i18n import LANGUAGE_HEADER, current_language, tr, use_language
from look2hear.studio_project import UpdateChecker, project_links
from look2hear.studio_state import (
    PRESETS, STUDIO_VERSION, StudioStorage, read_json, validate_settings, write_json,
)


UI = Path(__file__).resolve().parent / "ui"
EXAMPLE = UI.parent / "asserts" / "input_wav.wav"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/favicon.ico": ("favicon.ico", "image/vnd.microsoft.icon"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/player.js": ("player.js", "text/javascript; charset=utf-8"),
    "/settings.js": ("settings.js", "text/javascript; charset=utf-8"),
    "/icons.js": ("icons.js", "text/javascript; charset=utf-8"),
    "/whatsnew.js": ("whatsnew.js", "text/javascript; charset=utf-8"),
    "/i18n.js": ("i18n.js", "text/javascript; charset=utf-8"),
    "/usdt-trc20.svg": ("usdt-trc20.svg", "image/svg+xml"),
}
FORMATS = {".wav": "wav", ".mp3": "mp3", ".m4a": "mov", ".flac": "flac"}
IO_BLOCK = 128 * 1024
PREVIEW_SECONDS = 8
PREVIEWS_KEPT = 3
JOB_ID = re.compile(r"[a-f0-9]{32}")


def cuda_unavailable():
    return tr("CUDA недоступна в этом движке. Выберите «Авто» или CPU в настройках.",
              "CUDA isn't available in this engine. Choose Auto or CPU in Settings.")


def unreadable_file():
    return tr("Файл не удалось открыть. Проверьте, что он воспроизводится, и выберите его снова.",
              "Couldn't open the file. Make sure it plays, then choose it again.")


def empty_audio():
    return tr("В файле нет звука.", "The file has no audio.")


def ready_message(mode):
    return tr("Фрагмент готов", "Preview ready") if mode == "preview" else tr("Трек восстановлен", "Track restored")


class AppError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class JobCancelled(Exception):
    pass


@dataclass
class Job:
    id: str
    folder: Path
    name: str
    state: dict = field(default_factory=lambda: {"status": "uploading", "progress": 0})
    source: Path | None = None
    export: Path | None = None
    cancel: Event = field(default_factory=Event)
    info: dict = field(default_factory=dict)
    # The language of the request that started the job: its worker thread
    # reports progress and errors in it.
    language: str = field(default_factory=current_language)

    @property
    def output(self):
        return self.folder / "restored.wav"

    def update(self, status, progress, message, **details):
        self.state = {"status": status, "progress": progress, "message": message, **self.info, **details}


def folder_size(folder):
    total = 0
    for path in folder.iterdir():
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            pass
    return total


def remove_job_folder(folder):
    """Delete a cached job. Returns False if Windows still holds a file open.

    result.json goes first, so a partly deleted folder never looks complete.
    """
    try:
        (folder / "result.json").unlink(missing_ok=True)
    except OSError:
        pass
    for attempt in range(3):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return True
        sleep(0.2)
    return False


def convert_with_pyav(upload, destination, check):
    try:
        import av
    except ImportError as error:
        raise AppError(tr("Для этого файла нужен FFmpeg. Установите его или выберите WAV с частотой 44 100 Гц.",
                          "This file needs FFmpeg. Install it, or choose a 44.1 kHz WAV.")) from error

    try:
        with av.open(str(upload), format=FORMATS[upload.suffix], options={"protocol_whitelist": "file"}) as media:
            stream = media.streams.audio[0]
            layout = stream.codec_context.layout
            resampler = av.AudioResampler(format="fltp", layout=layout, rate=SAMPLE_RATE)
            with sf.SoundFile(destination, "w", SAMPLE_RATE, len(layout.channels), subtype="FLOAT") as writer:
                for frame in media.decode(stream):
                    check()
                    for block in resampler.resample(frame):
                        writer.write(block.to_ndarray().T)
                for block in resampler.resample(None):
                    writer.write(block.to_ndarray().T)
    except (av.error.FFmpegError, IndexError, ValueError) as error:
        raise AppError(unreadable_file()) from error
    return destination


def prepare_audio(upload, destination, check):
    try:
        info = sf.info(upload)
    except sf.LibsndfileError:
        info = None

    if info is not None and info.samplerate == SAMPLE_RATE:
        if not info.frames:
            raise AppError(empty_audio())
        if info.format == "WAV" and info.subtype in {"PCM_16", "FLOAT"}:
            return upload
        with sf.SoundFile(upload) as reader, sf.SoundFile(
            destination, "w", SAMPLE_RATE, info.channels, subtype="FLOAT"
        ) as writer:
            for block in reader.blocks(blocksize=IO_BLOCK, dtype="float32"):
                check()
                writer.write(block)
        return destination

    if os.environ.get("REWAVE_CHECKPOINT"):
        return convert_with_pyav(upload, destination, check)
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return convert_with_pyav(upload, destination, check)
    conversion = subprocess.run(
        [ffmpeg, "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file",
         "-f", FORMATS[upload.suffix], "-i", str(upload), "-map", "0:a:0",
         "-ar", str(SAMPLE_RATE), "-c:a", "pcm_f32le", str(destination)],
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if conversion.returncode:
        raise AppError(unreadable_file())
    check()
    return destination


def process_job(server, job, upload, options, mode, position, legacy):
    """Run a job on the worker thread, in the language of the request that started it."""
    with use_language(job.language):
        run_job(server, job, upload, options, mode, position, legacy)


def run_job(server, job, upload, options, mode, position, legacy):
    def check():
        if job.cancel.is_set() or server.stop_requested.is_set():
            raise JobCancelled()

    def fail(message, log):
        job.update("error", 0, message)
        server.storage.log(f"{log} · {job.name}")
        shutil.rmtree(job.folder, ignore_errors=True)

    try:
        check()
        job.update("running", 5, tr("Подготавливаем аудио…", "Preparing audio…"))
        source = prepare_audio(upload, job.folder / "input.wav", check)
        info = sf.info(source)
        if not info.frames:
            raise AppError(empty_audio())
        metadata = source_metadata(upload, source, job.name)
        if source != upload:
            upload.unlink(missing_ok=True)  # The decoded copy replaces it in the cache.
        start = 0
        if mode == "preview":
            frames = min(info.frames, PREVIEW_SECONDS * SAMPLE_RATE)
            start = round(min(position, (info.frames - frames) / SAMPLE_RATE) * SAMPLE_RATE)
            excerpt, _ = sf.read(source, start=start, frames=frames, dtype="float32", always_2d=True)
            full = source
            source = job.folder / "preview.wav"
            sf.write(source, excerpt, SAMPLE_RATE, subtype="FLOAT")
            full.unlink(missing_ok=True)  # A preview keeps only its excerpt.

        check()
        input_stats = scan_audio(source, check)
        job.source = source
        job.info = {"wave": input_stats["wave"], "duration": sf.info(source).duration, "source_meta": metadata}
        strength = options["strength"]
        if strength and options["device"] == "cuda" and not torch.cuda.is_available():
            raise AppError(cuda_unavailable())
        device = select_device(options["device"]) if strength else torch.device("cpu")
        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)
        memory_total = torch.cuda.get_device_properties(device).total_memory if device.type == "cuda" else None
        began = monotonic()

        def report_chunk(completed, total, samples, frames):
            check()
            fraction = samples / frames
            elapsed = max(0.001, monotonic() - began)
            job.update("running", round(12 + 76 * fraction), tr("Восстанавливаем звук…", "Restoring audio…"),
                       fraction=fraction, chunk=completed, chunks=total, speed=(samples / SAMPLE_RATE) / elapsed,
                       eta=elapsed * (1 - fraction) / fraction, vram_total=memory_total,
                       vram=torch.cuda.max_memory_allocated(device) if memory_total else None)

        job.update("running", 12, tr("Загружаем модель…", "Loading the model…") if strength
                   else tr("Подготавливаем результат…", "Preparing the result…"), fraction=0)
        if options["model"] == "local":
            checkpoint, expected_sha256 = options["checkpoint"], None
        else:
            checkpoint = os.environ.get("REWAVE_CHECKPOINT", OFFICIAL_CHECKPOINT)
            expected_sha256 = OFFICIAL_SHA256
        used_device = run_inference(
            source, job.output, checkpoint, requested_device=options["device"],
            chunk_seconds=options["chunk"], overlap_seconds=options["overlap"], chunk_pad_seconds=options["context"],
            chunk_batch_size=options["batch"], strength=strength, adaptive=options["adaptive"], fp16=options["fp16"],
            peak_dbfs=None, peak_dbtp=options["ceiling"] if options["limiter"] else None, on_chunk=report_chunk,
            expected_sha256=expected_sha256, reuse_model=True,
        )
        check()
        job.update("running", 90, tr("Строим спектрограммы…", "Building spectrograms…"), fraction=1)
        analysis = spectrogram_pair(source, job.output, check)
        output_stats = scan_audio(job.output, check)
        write_json(job.folder / "analysis.json", analysis)

        job.update("running", 96, tr("Готовим экспорт…", "Preparing the export…"), fraction=1)
        destination, filename = None, f"{Path(job.name).stem}_restored.wav"
        export_rate = SAMPLE_RATE
        job.export = job.output
        if not legacy and mode == "full":
            export_rate = metadata["rate"] if options["rate"] == "source" else int(options["rate"])
            if not (options["format"] == "wav" and options["depth"] == "float" and export_rate == SAMPLE_RATE):
                job.export = job.folder / f"export.{options['format']}"
                export_rate = encode_audio(job.output, job.export, options, metadata["rate"], check)
            check()
            filename = export_name(job.name, options)
            if options["folder"]:
                destination = save_to_folder(job.export, options["folder"], filename, check)

        base = f"/api/jobs/{job.id}"
        result = dict(
            **job.info, status="ready", progress=100,
            message=ready_message(mode),
            mode=mode, start=start / SAMPLE_RATE, device=used_device.type,
            input=f"{base}/input", output=f"{base}/output", download=f"{base}/download",
            analysis=f"{base}/analysis", output_wave=output_stats["wave"], input_peak=input_stats["peak"],
            output_peak=output_stats["peak"], saved=str(destination) if destination else None, filename=filename,
            export_meta={"format": job.export.suffix[1:].upper(), "rate": export_rate,
                         "depth": options["depth"] if not legacy and mode == "full" else "float",
                         "bitrate": int(options["bitrate"]) if job.export.suffix == ".mp3" else None},
        )
        with server.lock:
            write_json(job.folder / "result.json", {"name": job.name, "state": result,
                                                   "source": job.source.name, "export": job.export.name})
            if mode == "full":
                server.storage.add_history({"id": job.id, "name": job.name, "saved": result["saved"],
                                            "date": datetime.now(timezone.utc).isoformat(), "duration": job.info["duration"],
                                            "format": result["export_meta"]["format"], "device": used_device.type})
            server.storage.log(tr("Готово · {name} · {device}", "Done · {name} · {device}",
                                  name=job.name, device=used_device.type.upper()))
            try:
                server.prune_cache(keep={job.id})
            except OSError as error:
                server.storage.log(tr("Очистка кэша · {error}", "Cache cleanup · {error}", error=error))
            job.state = result  # Published last: the cache is settled by then.
        if destination and options["open_folder"]:
            try:
                os.startfile(destination.parent)
            except (OSError, AttributeError) as error:
                server.storage.log(tr("Папка экспорта · {error}", "Export folder · {error}", error=error))
    except JobCancelled:
        job.update("cancelled", 0, tr("Обработка отменена", "Processing canceled"))
        server.storage.log(tr("Отменено · {name}", "Canceled · {name}", name=job.name))
        shutil.rmtree(job.folder, ignore_errors=True)
    except torch.OutOfMemoryError:
        fail(tr("Недостаточно видеопамяти. Уменьшите размер чанка или Batch Size и повторите.",
                "Not enough video memory. Lower the chunk length or Batch Size and try again."),
             tr("Недостаточно видеопамяти", "Not enough video memory"))
    except AppError as error:
        fail(str(error), tr("Ошибка · {error}", "Error · {error}", error=error))
    except ChecksumError:
        fail(tr("Веса Apollo повреждены. Переустановите движок в настройках.",
                "The Apollo weights are damaged. Reinstall the engine in Settings."),
             tr("Повреждены веса Apollo", "Apollo weights damaged"))
    except CheckpointError:
        fail(tr("Чекпоинт не подходит: это не веса Apollo или файл содержит недопустимые данные.",
                "This checkpoint can't be used: it isn't Apollo weights, or it contains invalid data."),
             tr("Неподходящий чекпоинт", "Unsupported checkpoint"))
    except Exception as error:
        print(f"Rewave: {type(error).__name__}: {error}", flush=True)
        fail(tr("Не удалось обработать файл. {error}", "Couldn't process the file. {error}", error=error),
             tr("Ошибка · {error}", "Error · {error}", error=error))


class RewaveServer(ThreadingHTTPServer):
    def __init__(self, port, studio_dir):
        super().__init__(("127.0.0.1", port), RewaveHandler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        # Only the window or tab opened with this token can use the API:
        # 127.0.0.1 is reachable by every process and every user of the PC.
        self.token = secrets.token_urlsafe(32)
        self.cookie = f"rewave_{self.server_port}"
        self.storage = StudioStorage(studio_dir)
        self.root = self.storage.cache
        self.job = None
        self.jobs = {}
        self.repairing = False
        self.lock = Lock()
        self.stop_requested = Event()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.updates = UpdateChecker(STUDIO_VERSION)
        self.prune_cache()

    @property
    def launch_url(self):
        return f"{self.origin}/?token={self.token}"

    def create_job(self, name):
        with self.lock:
            previous = self.job
            if self.repairing or (previous and previous.state["status"] in {"uploading", "running"}):
                raise AppError(tr("Обработка уже идёт. Дождитесь результата.",
                                  "A track is already processing. Wait for it to finish."), 409)
            job_id = uuid4().hex
            folder = self.root / job_id
            folder.mkdir()
            self.job = Job(job_id, folder, name)
            self.jobs[job_id] = self.job
            return self.job

    def get_job(self, job_id):
        job = self.jobs.get(job_id)
        if job:
            return job
        folder = self.root / job_id
        record = read_json(folder / "result.json", None)
        if record:
            return Job(job_id, folder, record["name"], record["state"], folder / record["source"], folder / record["export"])
        return None

    def require_idle(self):
        if self.repairing or (self.job and self.job.state["status"] in {"uploading", "running"}):
            raise AppError(tr("Дождитесь завершения обработки.", "Wait for processing to finish."), 409)

    def cache_limit_bytes(self):
        return int(self.storage.settings()["cache_limit"]) * 1024 ** 3

    def cached_jobs(self):
        return [folder for folder in self.root.iterdir()
                if JOB_ID.fullmatch(folder.name) and folder.is_dir() and not folder.is_symlink()]

    def prune_cache(self, keep=()):
        """Drop interrupted jobs, surplus previews, then the oldest results over the limit."""
        keep = set(keep)
        if self.job and self.job.state["status"] in {"uploading", "running"}:
            keep.add(self.job.id)
        finished, kept_size, kept_previews = [], 0, 0
        for folder in self.cached_jobs():
            if folder.name in keep:
                kept_size += folder_size(folder)
                record = read_json(folder / "result.json", None)
                kept_previews += isinstance(record, dict) and record.get("state", {}).get("mode") == "preview"
                continue
            record_path = folder / "result.json"
            record = read_json(record_path, None)
            if not isinstance(record, dict):
                if remove_job_folder(folder):
                    self.jobs.pop(folder.name, None)
                continue
            mode = record.get("state", {}).get("mode")
            finished.append((record_path.stat().st_mtime, mode, folder, folder_size(folder)))
        finished.sort(key=lambda item: item[0], reverse=True)

        previews = [item for item in finished if item[1] == "preview"]
        for item in previews[max(0, PREVIEWS_KEPT - kept_previews):]:
            if remove_job_folder(item[2]):
                finished.remove(item)
                self.jobs.pop(item[2].name, None)

        limit = self.cache_limit_bytes()
        total = kept_size + sum(item[3] for item in finished)
        while limit and total > limit and finished:
            _, _, folder, size = finished.pop()  # Oldest first.
            if remove_job_folder(folder):
                total -= size
                self.jobs.pop(folder.name, None)


def in_request_language(method):
    """Answer a request in the language the interface names in its header."""
    @wraps(method)
    def answer(self):
        with use_language(self.headers.get(LANGUAGE_HEADER)):
            method(self)
    return answer


class RewaveHandler(BaseHTTPRequestHandler):
    body_left = 0

    def log_message(self, *_):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        super().end_headers()

    def check_origin(self):
        if self.headers.get("Host") != self.server.origin.removeprefix("http://"):
            raise AppError(tr("Приложение доступно только на этом компьютере.",
                              "Rewave is only available on this computer."), 403)
        origin = self.headers.get("Origin")
        if origin and origin != self.server.origin:
            raise AppError(tr("Недопустимый источник запроса.", "This request's origin isn't allowed."), 403)

    def has_session(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie") or "")
        except CookieError:
            return False
        morsel = cookies.get(self.server.cookie)
        return morsel is not None and hmac.compare_digest(morsel.value.encode(), self.server.token.encode())

    def require_session(self):
        if not self.has_session():
            raise AppError(tr("Сеанс Rewave устарел. Закройте вкладку и откройте Rewave заново.",
                              "This Rewave session has expired. Close the tab and open Rewave again."), 401)

    def start_session(self, token):
        """Exchange the launch token for a cookie, then drop it from the address."""
        self.send_response(303)
        self.send_header("Location", "/")
        if hmac.compare_digest(token.encode(), self.server.token.encode()):
            self.send_header("Set-Cookie", f"{self.server.cookie}={self.server.token}; Path=/; HttpOnly; SameSite=Strict")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_json(self, status, payload):
        content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def send_file(self, path, mime, download_name=None, ranges=False):
        with path.open("rb") as handle:
            size = path.stat().st_size
            start, end = 0, size - 1
            status = 200
            requested_range = self.headers.get("Range") if ranges else None
            if requested_range:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested_range)
                valid = match is not None and any(match.groups())
                if valid:
                    first, last = match.groups()
                    if first:
                        start = int(first)
                        end = min(end, int(last)) if last else end
                    else:
                        start = max(0, size - int(last))
                    valid = start <= end
                if not valid:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206

            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(end - start + 1))
            if ranges:
                self.send_header("Accept-Ranges", "bytes")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            if download_name:
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(download_name, safe='')}")
            self.end_headers()
            if self.command == "HEAD":
                return
            handle.seek(start)
            remaining = end - start + 1
            while remaining:
                data = handle.read(min(IO_BLOCK, remaining))
                if not data:
                    break
                self.wfile.write(data)
                remaining -= len(data)

    @in_request_language
    def do_GET(self):
        try:
            self.check_origin()
            route = urlsplit(self.path)
            path = route.path
            if path == "/" and "token" in parse_qs(route.query):
                self.start_session(parse_qs(route.query)["token"][0])
                return
            if path == "/example.wav" and EXAMPLE.is_file():
                self.send_file(EXAMPLE, "audio/wav", ranges=True)
                return
            if path in STATIC_FILES:
                filename, mime = STATIC_FILES[path]
                self.send_file(UI / filename, mime)
                return
            if path == "/license":
                self.send_file(UI.parent / "LICENSE", "text/plain; charset=utf-8")
                return
            if path == "/notices":
                self.send_file(UI.parent / "THIRD_PARTY_NOTICES.md", "text/plain; charset=utf-8")
                return
            if path.startswith("/api/"):
                self.require_session()
            if path == "/api/config":
                device = select_device("auto").type
                self.send_json(200, {
                    "device": device, "gpu": torch.cuda.get_device_name() if device == "cuda" else None,
                    "vram": torch.cuda.get_device_properties(0).total_memory if device == "cuda" else None,
                    "version": STUDIO_VERSION, "model": "Apollo · MP3 Restore",
                    "managed": bool(os.environ.get("REWAVE_CHECKPOINT")), "settings": self.server.storage.settings(),
                    "cache_bytes": self.server.storage.cache_size(), "example": EXAMPLE.is_file(),
                    "links": project_links(), "presets": PRESETS,
                })
                return
            if path == "/api/update":
                force = parse_qs(route.query).get("force") == ["1"]
                if not force and not self.server.storage.settings()["update_check"]:
                    self.send_json(200, {"status": "disabled", "current": STUDIO_VERSION, "available": False})
                else:
                    self.send_json(200, self.server.updates.check(force))
                return
            if path == "/api/history":
                records = self.server.storage.history()
                self.send_json(200, [{**record, "cached": (self.server.root / record["id"] / "result.json").is_file()}
                                     for record in records])
                return
            if path == "/api/logs":
                self.send_json(200, {"text": self.server.storage.read_log()})
                return
            match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})(?:/(input|output|download|analysis))?", path)
            job = self.server.get_job(match[1]) if match else None
            if not job:
                raise AppError(tr("Файл или задача не найдены.", "File or job not found."), 404)
            if not match[2]:
                state = job.state
                if state["status"] == "ready":
                    # A cached result may come from a session in another language.
                    state = {**state, "message": ready_message(state.get("mode"))}
                self.send_json(200, state)
            elif job.state["status"] == "ready":
                if match[2] == "analysis":
                    self.send_file(job.folder / "analysis.json", "application/json; charset=utf-8")
                elif match[2] == "download":
                    self.send_file(job.export, MIME[job.export.suffix[1:]], job.state["filename"], ranges=True)
                else:
                    self.send_file(job.source if match[2] == "input" else job.output, "audio/wav", ranges=True)
            else:
                raise AppError(tr("Файл ещё готовится.", "The file isn't ready yet."), 404)
        except AppError as error:
            self.send_json(error.status, {"message": str(error)})
        except FileNotFoundError:
            self.send_json(404, {"message": tr("Файл больше недоступен. Повторите обработку.",
                                               "This file is no longer available. Process it again.")})
        except ConnectionError:
            pass  # The player cancelled a range request, e.g. while seeking.

    do_HEAD = do_GET

    def length(self):
        size = int(self.headers.get("Content-Length", 0))
        if size < 0:
            raise AppError(tr("Некорректный размер запроса.", "Invalid request size."))
        return size

    def read_body(self, size):
        data = self.rfile.read(size)
        self.body_left -= len(data)
        return data

    def discard_body(self):
        """Read the rest of a rejected upload.

        Closing the socket while the client still sends makes Windows reset
        the connection, and the client would see a network failure instead
        of the reason the request was refused.
        """
        try:
            self.connection.settimeout(30)
            while self.body_left > 0:
                if not self.read_body(min(IO_BLOCK, self.body_left)):
                    break
        except OSError:
            pass

    def json_body(self):
        if self.body_left > 65536:
            raise AppError(tr("Запрос слишком большой.", "The request is too large."))
        return json.loads(self.read_body(self.body_left).decode("utf-8")) if self.body_left else {}

    def receive_file(self, path):
        if self.body_left == 0:
            raise AppError(tr("Выбран пустой файл.", "The selected file is empty."))
        with path.open("wb") as handle:
            while self.body_left:
                data = self.read_body(min(IO_BLOCK, self.body_left))
                if not data:
                    raise AppError(tr("Передача файла прервалась. Повторите попытку.",
                                      "The file transfer was interrupted. Try again."))
                handle.write(data)

    def studio_action(self, path):
        server = self.server
        if path == "/api/settings":
            self.send_json(200, server.storage.save_settings(self.json_body()))
            return
        if path == "/api/cache/clear":
            with server.lock:
                server.require_idle()
                locked = sum(not remove_job_folder(folder) for folder in server.cached_jobs())
                server.jobs.clear()
                server.job = None
            self.send_json(200, {"cache_bytes": server.storage.cache_size(), "locked": locked})
            return
        if path == "/api/engine/check":
            with server.lock:
                server.require_idle()
                options = server.storage.settings()
                if options["device"] == "cuda" and not torch.cuda.is_available():
                    raise AppError(cuda_unavailable())
                device = select_device(options["device"])
                if device.type == "cuda":
                    torch.ones(1, device=device).add_(1).cpu()
                model = os.environ.get("REWAVE_CHECKPOINT")
                if model:
                    try:
                        verify_checkpoint(model, OFFICIAL_SHA256, force=True)
                    except (OSError, ChecksumError) as error:
                        raise AppError(tr("Повреждены веса Apollo. Переустановите движок.",
                                          "The Apollo weights are damaged. Reinstall the engine.")) from error
                engine = {"device": device.type.upper(), "torch": torch.__version__}
                server.storage.log(tr("Проверка движка · {device} · PyTorch {torch}",
                                      "Engine check · {device} · PyTorch {torch}", **engine))
                self.send_json(200, {"message": tr("Движок исправен · {device} · PyTorch {torch}",
                                                   "Engine is working · {device} · PyTorch {torch}", **engine)})
            return
        if path == "/api/engine/reinstall":
            if not os.environ.get("REWAVE_CHECKPOINT"):
                raise AppError(tr("Для переустановки из исходников используйте setup.cmd.",
                                  "Running from source? Use setup.cmd to reinstall."))
            with server.lock:
                server.require_idle()
                server.repairing = True
                self.send_json(202, {"message": tr("Rewave откроет мастер переустановки.",
                                                   "Rewave will open the reinstall wizard.")})
                print("Rewave repair", flush=True)
            return

        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/(cancel|reference|folder)", path)
        job = server.get_job(match[1]) if match else None
        if match and match[2] == "folder":
            if job:
                saved = job.state.get("saved")
            else:
                saved = next((record.get("saved") for record in server.storage.history() if record["id"] == match[1]), None)
            folder = Path(saved).parent if saved else None
            if not folder or not folder.is_dir() or not hasattr(os, "startfile"):
                raise AppError(tr("Папка сохранения недоступна.", "The save folder isn't available."), 404)
            os.startfile(folder)
            self.send_json(200, {"message": tr("Папка открыта", "Folder opened")})
            return
        if not job:
            raise AppError(tr("Задача не найдена.", "Job not found."), 404)
        if match[2] == "cancel":
            job.cancel.set()
            self.send_json(202, {"message": tr("Останавливаем после текущего блока…", "Stopping after the current block…")})
        else:
            with server.lock:
                server.require_idle()
                if job.state["status"] != "ready":
                    raise AppError(tr("Сначала завершите обработку.", "Finish processing first."))
                reference = job.folder / "reference.wav"
                try:
                    self.receive_file(reference)
                    score = compare_reference(job.source, job.output, reference)
                    analysis_path = job.folder / "analysis.json"
                    analysis = read_json(analysis_path, {})
                    analysis["reference"] = score
                    write_json(analysis_path, analysis)
                    self.send_json(200, score)
                finally:
                    reference.unlink(missing_ok=True)

    @in_request_language
    def do_POST(self):
        job = None
        self.body_left = 0
        try:
            self.check_origin()
            self.body_left = self.length()
            route = urlsplit(self.path)
            if self.headers.get("X-Rewave-Request") != "restore":
                raise AppError(tr("Запрос не поддерживается.", "This request isn't supported."), 403)
            self.require_session()
            if route.path != "/api/restore":
                self.studio_action(route.path)
                return
            params = {key: values[0] for key, values in parse_qs(route.query).items()}
            name = PureWindowsPath(params.get("name", "")).name
            suffix = Path(name).suffix.lower()
            if suffix not in FORMATS:
                raise AppError(tr("Выберите WAV, MP3, M4A или FLAC.", "Choose a WAV, MP3, M4A or FLAC file."))
            mode = params.get("mode", "full")
            position = float(params.get("position", "0"))
            if not math.isfinite(position) or position < 0 or mode not in {"preview", "full"}:
                raise AppError(tr("Проверьте параметры восстановления.", "Check the restoration settings."))
            legacy = "settings" not in params
            if legacy:
                peak = params.get("peak", str(DEFAULT_PEAK_DBTP))
                config = {"strength": float(params.get("strength", DEFAULT_STRENGTH)), "limiter": peak != "off",
                          "ceiling": -1 if peak == "off" else float(peak), "device": params.get("device", "auto"),
                          "adaptive": params.get("adaptive") == "1"}
            else:
                config = json.loads(params["settings"])
            options = validate_settings(config)
            if options["folder"]:
                path = Path(options["folder"])
                if not path.is_absolute() or not path.is_dir():
                    raise AppError(tr("Папка сохранения из настроек недоступна. Выберите существующую папку.",
                                      "The save folder in Settings isn't available. Choose a folder that exists."))
            if options["model"] == "local":
                path = Path(options["checkpoint"])
                if not path.is_absolute() or not path.is_file() or path.suffix.lower() not in {".bin", ".pth", ".ckpt", ".pt"}:
                    raise AppError(tr("Выберите совместимый локальный чекпоинт Apollo.",
                                      "Choose a compatible local Apollo checkpoint."))
            if self.body_left <= 0:
                raise AppError(tr("Выбран пустой файл.", "The selected file is empty."))

            job = self.server.create_job(name)
            upload = job.folder / f"upload{suffix}"
            self.receive_file(upload)
            self.server.worker.submit(process_job, self.server, job, upload, options, mode, position, legacy)
            self.send_json(202, {"id": job.id})
        except (AppError, OSError, ValueError, RuntimeError) as error:
            if job and job.state["status"] == "uploading":
                job.update("error", 0, str(error))
                shutil.rmtree(job.folder, ignore_errors=True)
            self.discard_body()
            try:
                self.send_json(getattr(error, "status", 400), {"message": str(error)})
            except ConnectionError:
                pass


def main():
    parser = argparse.ArgumentParser(description="Local Rewave interface")
    parser.add_argument("--no-browser", action="store_true", help="Print the local address without opening a tab")
    parser.add_argument("--port", type=int, default=0, help="Use a specific local port instead of an available one")
    parser.add_argument("--close-with-stdin", action="store_true", help="Stop when the desktop host closes its pipe")
    parser.add_argument("--studio-dir", type=Path, help="Folder for settings, audio cache and history")
    args = parser.parse_args()

    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    studio_dir = args.studio_dir or local / "Rewave" / "studio-source"
    with RewaveServer(args.port, studio_dir) as server:
        print(f"Rewave: {server.launch_url}", flush=True)
        print("Press Ctrl+C to stop Rewave.", flush=True)
        if not args.no_browser:
            webbrowser.open(server.launch_url)
        if args.close_with_stdin:
            def close_on_pipe_end():
                sys.stdin.buffer.read()
                server.stop_requested.set()
                server.shutdown()

            Thread(target=close_on_pipe_end, daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.stop_requested.set()
            server.worker.shutdown()


if __name__ == "__main__":
    main()
