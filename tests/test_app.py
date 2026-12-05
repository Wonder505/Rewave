from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import time
import unittest
from urllib.parse import quote, urlencode

import numpy as np
import soundfile as sf

from app import RewaveServer
from inference import SAMPLE_RATE
from look2hear.studio_i18n import current_language, resolve_language, tr, use_language


UPLOAD = {"X-Rewave-Request": "restore"}


def speaking(language):
    """The header the interface sends with every API request."""
    return {"X-Rewave-Lang": language} if language else {}


class AppTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.start_server()

    def start_server(self):
        self.server = RewaveServer(0, Path(self.directory.name))
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        self.thread.start()
        self.addCleanup(self.server.worker.shutdown)
        self.addCleanup(self.stop_server, self.server, self.thread)

    @staticmethod
    def stop_server(server, thread):
        server.shutdown()
        thread.join()
        server.server_close()

    def request(self, method, path, body=None, headers=None, session=True):
        headers = dict(headers or {})
        if session:
            headers["Cookie"] = f"{self.server.cookie}={self.server.token}"
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def wav(self, seconds=0.1, subtype="FLOAT"):
        source = io.BytesIO()
        tone = np.sin(np.arange(int(seconds * SAMPLE_RATE)) * (2 * np.pi * 440 / SAMPLE_RATE)) * 0.2
        sf.write(source, np.stack([tone, tone], axis=1), SAMPLE_RATE, format="WAV", subtype=subtype)
        return source

    def start(self, source, settings, language=None):
        params = urlencode({"name": "пример.wav", **settings})
        headers = {**UPLOAD, **speaking(language)}
        status, _, payload = self.request("POST", f"/api/restore?{params}", body=source.getvalue(), headers=headers)
        self.assertEqual(status, 202, payload)
        return json.loads(payload)["id"]

    def wait(self, job_id, expected="ready", language=None):
        deadline = time.monotonic() + 10
        while True:
            status, _, payload = self.request("GET", f"/api/jobs/{job_id}", headers=speaking(language))
            self.assertEqual(status, 200)
            job = json.loads(payload)
            if job["status"] in {"ready", "error"} or time.monotonic() >= deadline:
                break
            time.sleep(0.02)
        self.assertEqual(job["status"], expected, job)
        return job

    def restore(self, source, settings):
        return self.wait(self.start(source, settings))

    def job_files(self, job_id):
        return {path.name for path in (self.server.root / job_id).iterdir()}

    def message(self, method, path, language, body=None):
        status, _, payload = self.request(method, path, body, {**UPLOAD, **speaking(language)})
        return status, json.loads(payload)["message"]

    def test_favicon_is_served_as_an_icon(self):
        status, headers, data = self.request("GET", "/favicon.ico")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/vnd.microsoft.icon")
        self.assertEqual(data[:4], b"\x00\x00\x01\x00")

    def test_every_interface_file_is_served(self):
        from app import STATIC_FILES
        for path, (_, mime) in STATIC_FILES.items():
            status, headers, _ = self.request("GET", path)
            self.assertEqual((path, status, headers["Content-Type"]), (path, 200, mime))

    def test_update_check_follows_the_setting(self):
        calls = []
        self.server.updates.fetch = lambda: calls.append(1) or {
            "tag_name": "v99.0.0", "html_url": "https://github.com/Wonder505/Rewave/releases/tag/v99.0.0", "assets": []}
        status, _, payload = self.request("GET", "/api/update")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(payload)["available"])

        headers = {**UPLOAD, "Content-Type": "application/json"}
        self.request("POST", "/api/settings", json.dumps({"update_check": False}), headers)
        _, _, payload = self.request("GET", "/api/update")
        self.assertEqual(json.loads(payload)["status"], "disabled")
        # Asking explicitly still works.
        _, _, payload = self.request("GET", "/api/update?force=1")
        self.assertEqual(json.loads(payload)["latest"], "99.0.0")
        self.assertEqual(len(calls), 2)
        status, _, _ = self.request("GET", "/api/update", session=False)
        self.assertEqual(status, 401)

    def test_notices_include_project_and_apollo_credits(self):
        status, headers, data = self.request("GET", "/notices")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/plain; charset=utf-8")
        notice = data.decode("utf-8")
        self.assertIn("https://t.me/reimukhan", notice)
        self.assertIn("https://github.com/Wonder505", notice)
        self.assertIn("Apollo by Kai Li and Yi Luo", notice)
        self.assertIn("CC BY-SA 4.0", notice)

    def test_rejects_nonlocal_origin_and_unmarked_upload(self):
        status, _, _ = self.request("GET", "/", headers={"Origin": "http://example.test"})
        self.assertEqual(status, 403)
        status, _, _ = self.request("POST", "/api/restore", body=b"audio")
        self.assertEqual(status, 403)
        self.assertIsNone(self.server.job)

    def test_api_requires_the_launch_session(self):
        # Other local processes reach 127.0.0.1 too: without the cookie
        # from the launch URL, nothing in the API answers.
        status, _, _ = self.request("GET", "/api/config", session=False)
        self.assertEqual(status, 401)
        status, _, _ = self.request("POST", "/api/restore?name=a.wav", b"audio", UPLOAD, session=False)
        self.assertEqual(status, 401)
        self.assertIsNone(self.server.job)

        status, headers, _ = self.request("GET", "/?token=wrong", session=False)
        self.assertEqual((status, headers["Location"]), (303, "/"))
        self.assertNotIn("Set-Cookie", headers)

        status, headers, _ = self.request("GET", f"/?token={self.server.token}", session=False)
        self.assertEqual((status, headers["Location"]), (303, "/"))
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        status, _, _ = self.request("GET", "/api/config", headers={"Cookie": cookie.split(";")[0]}, session=False)
        self.assertEqual(status, 200)

    def test_rejected_upload_still_receives_the_reason(self):
        # The refusal comes before the body is read. The server must drain the
        # body, or the client gets a connection reset instead of this message.
        missing = Path(self.directory.name) / "unplugged-drive"
        settings = json.dumps({"folder": str(missing)})
        body = b"\0" * (16 * 1024 * 1024)
        params = urlencode({"name": "a.wav", "settings": settings})
        status, _, payload = self.request("POST", f"/api/restore?{params}", body, {**UPLOAD, **speaking("ru")})
        self.assertEqual(status, 400)
        self.assertIn("Папка сохранения", json.loads(payload)["message"])
        status, _, payload = self.request("POST", f"/api/restore?{params}", body, {**UPLOAD, **speaking("en")})
        self.assertEqual(status, 400)
        self.assertIn("save folder", json.loads(payload)["message"])

    def test_errors_come_in_the_language_of_the_request(self):
        flac = json.dumps({"format": "flac", "depth": "float"})
        self.assertEqual(self.message("POST", "/api/settings", "en", flac), (400, "FLAC supports 16-bit or 24-bit depth."))
        self.assertEqual(self.message("POST", "/api/settings", "ru", flac), (400, "FLAC поддерживает глубину 16 или 24 бит."))
        # Without the header, or with a language Rewave doesn't speak, it answers in English.
        self.assertEqual(self.message("POST", "/api/settings", None, flac), (400, "FLAC supports 16-bit or 24-bit depth."))
        self.assertEqual(self.message("POST", "/api/settings", "de", flac), (400, "FLAC supports 16-bit or 24-bit depth."))

        missing = "/api/jobs/" + "ab" * 16
        self.assertEqual(self.message("GET", missing, "en"), (404, "File or job not found."))
        self.assertEqual(self.message("GET", missing, "ru"), (404, "Файл или задача не найдены."))
        status, _, payload = self.request("GET", "/api/config", headers=speaking("ru"), session=False)
        self.assertEqual(status, 401)
        self.assertTrue(json.loads(payload)["message"].startswith("Сеанс Rewave устарел."))

    def test_job_reports_in_the_language_it_was_started_in(self):
        silent = io.BytesIO()
        sf.write(silent, np.zeros((0, 2), dtype=np.float32), SAMPLE_RATE, format="WAV", subtype="FLOAT")
        for language, other, text in (("en", "ru", "The file has no audio."), ("ru", "en", "В файле нет звука.")):
            job_id = self.start(silent, {"strength": 0, "peak": "off"}, language)
            # The worker thread keeps the language of the upload, whoever asks later.
            self.assertEqual(self.wait(job_id, "error", other)["message"], text)
        _, _, payload = self.request("GET", "/api/logs")
        log = json.loads(payload)["text"]
        self.assertIn("Error · The file has no audio. · пример.wav", log)
        self.assertIn("Ошибка · В файле нет звука. · пример.wav", log)

        job_id = self.start(self.wav(), {"strength": 0, "peak": "off"}, "en")
        self.assertEqual(self.wait(job_id, language="en")["message"], "Track restored")
        # A finished result reads in the language of whoever opens it.
        self.assertEqual(self.wait(job_id, language="ru")["message"], "Трек восстановлен")

    def test_upload_completes_and_serves_seekable_wav_and_download(self):
        source = io.BytesIO()
        sf.write(source, np.zeros((1024, 2), dtype=np.float32), SAMPLE_RATE, format="WAV", subtype="FLOAT")
        job = self.restore(source, {"strength": 0, "peak": "off"})

        status, headers, data = self.request("GET", job["output"], headers={"Range": "bytes=0-3"})
        self.assertEqual((status, data), (206, b"RIFF"))
        self.assertTrue(headers["Content-Range"].startswith("bytes 0-3/"))
        status, headers, data = self.request("GET", job["download"])
        self.assertEqual(status, 200)
        self.assertIn(quote("пример_restored.wav"), headers["Content-Disposition"])
        self.assertEqual(sf.info(io.BytesIO(data)).frames, 1024)

    def test_profile_sets_its_parameters_and_custom_keeps_them(self):
        headers = {**UPLOAD, "Content-Type": "application/json"}
        stale = {"preset": "quality", "chunk": 3, "overlap": 0.5, "context": 0.5, "fp16": True}
        status, _, payload = self.request("POST", "/api/settings", json.dumps(stale), headers)
        self.assertEqual(status, 200, payload)
        _, _, payload = self.request("GET", "/api/config")
        config = json.loads(payload)
        saved = config["settings"]
        self.assertEqual({key: saved[key] for key in config["presets"]["quality"]}, config["presets"]["quality"])
        custom = {"preset": "custom", "chunk": 4, "overlap": 0.25, "context": 0, "fp16": True}
        status, _, payload = self.request("POST", "/api/settings", json.dumps(custom), headers)
        self.assertEqual(status, 200, payload)
        _, _, payload = self.request("GET", "/api/config")
        saved = json.loads(payload)["settings"]
        self.assertEqual({key: saved[key] for key in custom}, custom)

    def test_studio_preserves_settings_exports_and_compares_with_cached_reference(self):
        source = io.BytesIO()
        tone = np.sin(np.arange(4096) * (2 * np.pi * 440 / SAMPLE_RATE)) * 0.2
        sf.write(source, tone, SAMPLE_RATE, format="WAV", subtype="FLOAT")
        settings = {"strength": 0, "limiter": False, "theme": "light", "depth": "16", "suffix": False}
        headers = {**UPLOAD, "Content-Type": "application/json"}
        status, _, payload = self.request("POST", "/api/settings", json.dumps(settings), headers)
        self.assertEqual(status, 200, payload)
        _, _, payload = self.request("GET", "/api/config")
        saved = json.loads(payload)["settings"]
        self.assertEqual({key: saved[key] for key in settings}, settings)
        job = self.restore(source, {"settings": json.dumps(saved)})
        self.assertEqual(job["filename"], "пример.wav")
        _, _, audio = self.request("GET", job["download"])
        self.assertEqual(sf.info(io.BytesIO(audio)).subtype, "PCM_16")

        job_path = job["analysis"].removesuffix("/analysis")
        status, _, payload = self.request("POST", job_path + "/reference", source.getvalue(), headers)
        self.assertEqual(status, 200, payload)
        self.assertEqual(json.loads(payload)["delta"], 0)
        _, _, payload = self.request("GET", job["analysis"])
        analysis = json.loads(payload)
        self.assertEqual(analysis["before"], analysis["after"])
        self.assertEqual(len(analysis["bands"]), 5)
        _, _, payload = self.request("GET", "/api/history")
        self.assertTrue(json.loads(payload)[0]["cached"])

    def test_full_job_keeps_decoded_audio_but_not_the_upload(self):
        settings = json.dumps({"strength": 0, "limiter": False, "depth": "float"})
        job_id = self.start(self.wav(subtype="PCM_24"), {"settings": settings})
        job = self.wait(job_id)
        # 32-bit float WAV at 44.1 kHz is restored.wav itself: no second copy.
        self.assertEqual(self.job_files(job_id), {"input.wav", "restored.wav", "analysis.json", "result.json"})
        status, _, data = self.request("GET", job["download"])
        self.assertEqual(status, 200)
        self.assertEqual(sf.info(io.BytesIO(data)).subtype, "FLOAT")

    def test_preview_keeps_only_its_excerpt(self):
        job_id = self.start(self.wav(seconds=10, subtype="PCM_24"),
                            {"mode": "preview", "position": 1, "strength": 0, "peak": "off"})
        job = self.wait(job_id)
        self.assertEqual(job["mode"], "preview")
        self.assertEqual(self.job_files(job_id), {"preview.wav", "restored.wav", "analysis.json", "result.json"})
        self.assertAlmostEqual(job["duration"], 8, places=3)

    def test_cache_keeps_recent_previews_and_honours_the_limit(self):
        previews = [self.restore(self.wav(), {"mode": "preview", "strength": 0, "peak": "off"}) for _ in range(5)]
        cached = {folder.name for folder in self.server.cached_jobs()}
        kept = {job["input"].split("/")[3] for job in previews[-3:]}
        self.assertEqual(cached, kept)

        first = self.start(self.wav(), {"strength": 0, "peak": "off"})
        self.wait(first)
        self.server.cache_limit_bytes = lambda: 1
        latest = self.start(self.wav(), {"strength": 0, "peak": "off"})
        self.wait(latest)
        # Over the limit everything older goes; the newest result stays.
        self.assertEqual({folder.name for folder in self.server.cached_jobs()}, {latest})
        _, _, payload = self.request("GET", "/api/history")
        self.assertEqual([record["cached"] for record in json.loads(payload)], [True, False])

    def test_clear_cache_reports_files_still_in_use(self):
        job_id = self.start(self.wav(), {"strength": 0, "peak": "off"})
        self.wait(job_id)
        with (self.server.root / job_id / "restored.wav").open("rb"):
            status, _, payload = self.request("POST", "/api/cache/clear", headers=UPLOAD)
        self.assertEqual(status, 200)
        result = json.loads(payload)
        self.assertEqual(result["locked"], 1 if os.name == "nt" else 0)
        # A partly deleted job never looks complete.
        status, _, _ = self.request("GET", f"/api/jobs/{job_id}")
        self.assertEqual(status, 404)
        status, _, payload = self.request("POST", "/api/cache/clear", headers=UPLOAD)
        self.assertEqual((status, json.loads(payload)["locked"]), (200, 0))
        self.assertEqual(self.server.cached_jobs(), [])

    def test_interrupted_jobs_are_removed_at_start(self):
        leftover = self.server.root / ("ab" * 16)
        leftover.mkdir()
        (leftover / "upload.wav").write_bytes(b"partial")
        self.start_server()
        self.assertFalse(leftover.exists())


class LanguageTests(unittest.TestCase):
    def test_header_values_resolve_to_english_or_russian(self):
        self.assertEqual([resolve_language(value) for value in ("ru", " RU ", "en", "de", "", None)],
                         ["ru", "ru", "en", "en", "en", "en"])

    def test_language_lasts_until_the_block_ends(self):
        with use_language("ru"):
            self.assertEqual(tr("Файл {name}", "File {name}", name="a.wav"), "Файл a.wav")
            with use_language("en"):
                self.assertEqual(tr("Файл", "File"), "File")
            self.assertEqual(current_language(), "ru")
        self.assertEqual(current_language(), "en")
