"""Where Rewave lives online: the repository, its releases and tips.

The update check asks GitHub for the latest published release. Nothing about
the user or the computer is sent: GitHub sees only an ordinary request.
"""
from functools import partial
import json
import re
from threading import Lock
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from look2hear.studio_i18n import tr


REPOSITORY = "Wonder505/Rewave"
REPOSITORY_URL = f"https://github.com/{REPOSITORY}"
RELEASES_URL = f"{REPOSITORY_URL}/releases"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
AUTHOR_LINKS = {"telegram": "https://t.me/reimukhan", "github": "https://github.com/Wonder505"}

# Tips are optional: Rewave is free. Each entry is shown in the app as a
# button, e.g. {"label": "Boosty", "url": "https://boosty.to/<name>"}.
# The desktop window opens only https links on the hosts listed in
# desktop/Program.cs (ExternalHosts); add a new service there as well.
SUPPORT_LINKS = []
# Crypto addresses are shown with a copy button and a QR code
# (ui/usdt-trc20.svg). Only send the named coin on the named network.
SUPPORT_WALLETS = [
    {"coin": "USDT", "network": "TRC20", "chain": "TRON", "address": "TP1B8L2kBZP7ux8ni31yRnt5Jm8FCZ4xgh",
     "qr": "/usdt-trc20.svg"},
]

CHECK_INTERVAL = 6 * 3600
RETRY_INTERVAL = 10 * 60
NOTES_LIMIT = 8000
VERSION = re.compile(r"v?(\d{1,4})\.(\d{1,4})(?:\.(\d{1,4}))?")


def parse_version(text):
    match = VERSION.fullmatch(str(text).strip())
    return tuple(int(part or 0) for part in match.groups()) if match else None


def version_text(version):
    return ".".join(map(str, version))


def project_links():
    return {"repository": REPOSITORY_URL, "releases": RELEASES_URL, **AUTHOR_LINKS,
            "support": [dict(link) for link in SUPPORT_LINKS], "wallets": [dict(wallet) for wallet in SUPPORT_WALLETS]}


def _release_link(url, fallback):
    # The app opens these links: accept only pages of this repository.
    return url if isinstance(url, str) and url.startswith(RELEASES_URL + "/") else fallback


def read_release(data, current):
    """Summarise a GitHub release for the interface."""
    if not isinstance(data, dict):
        raise ValueError("Unexpected release description.")
    latest = parse_version(data.get("tag_name", ""))
    installed = parse_version(current)
    if latest is None or installed is None:
        raise ValueError("Release tag is not a version.")
    page = _release_link(data.get("html_url"), RELEASES_URL)
    assets = [asset for asset in data.get("assets") or [] if isinstance(asset, dict)]
    installer = next((asset for asset in assets if str(asset.get("name", "")).lower().endswith(".exe")), None)
    size = installer.get("size") if installer else None
    notes = data.get("body") if isinstance(data.get("body"), str) else ""
    return {
        "current": version_text(installed), "latest": version_text(latest), "available": latest > installed,
        "name": str(data.get("name") or "")[:120], "notes": notes[:NOTES_LIMIT],
        "published": data.get("published_at") if isinstance(data.get("published_at"), str) else None,
        "url": page, "download": _release_link(installer.get("browser_download_url"), page) if installer else page,
        "size": size if isinstance(size, int) and size > 0 else None,
    }


def fetch_latest_release(timeout=8):
    request = Request(LATEST_RELEASE_API, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "Rewave-Studio",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(2 * 1024 * 1024).decode("utf-8"))


class UpdateChecker:
    """Ask GitHub at most once every few hours and remember the answer."""

    def __init__(self, current, fetch=fetch_latest_release):
        self.current = current
        self.fetch = fetch
        self.lock = Lock()
        self.result = None
        # Why there is no release to show, as a function: the remembered
        # answer is shared, but each request reads it in its own language.
        self.message = None
        self.expires = 0.0

    def check(self, force=False):
        with self.lock:
            if force or self.result is None or monotonic() >= self.expires:
                self.result, self.message = self._ask()
                self.expires = monotonic() + (CHECK_INTERVAL if self.result["status"] != "error" else RETRY_INTERVAL)
            return {**self.result, "message": self.message()} if self.message else self.result

    def _ask(self):
        try:
            return {"status": "ok", **read_release(self.fetch(), self.current)}, None
        except HTTPError as error:
            if error.code == 404:
                return self._failure("none", "Релизов на GitHub пока нет.", "No releases on GitHub yet.")
            return self._failure("error", "GitHub ответил ошибкой {code}.", "GitHub returned error {code}.",
                                 code=error.code)
        except (OSError, ValueError, TypeError, AttributeError):
            return self._failure("error", "Не удалось связаться с GitHub. Проверьте подключение к интернету.",
                                 "Couldn't reach GitHub. Check your internet connection.")

    def _failure(self, status, ru, en, **params):
        result = {"status": status, "current": self.current, "available": False, "url": RELEASES_URL}
        return result, partial(tr, ru, en, **params)
