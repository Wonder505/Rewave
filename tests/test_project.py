from hashlib import sha256
from io import BytesIO
from pathlib import Path
import unittest
from urllib.error import HTTPError, URLError

from look2hear.studio_i18n import use_language
from look2hear.studio_project import RELEASES_URL, SUPPORT_WALLETS, UpdateChecker, parse_version, read_release

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def tron_address_is_valid(address):
    """Base58Check with the TRON prefix 0x41: catches any mistyped character."""
    if not address or any(char not in BASE58 for char in address):
        return False
    number = 0
    for char in address:
        number = number * 58 + BASE58.index(char)
    raw = number.to_bytes(25, "big")
    payload, checksum = raw[:21], raw[21:]
    return payload[0] == 0x41 and sha256(sha256(payload).digest()).digest()[:4] == checksum


class WalletTest(unittest.TestCase):
    def test_tron_check_rejects_a_single_changed_character(self):
        address = SUPPORT_WALLETS[0]["address"]
        self.assertFalse(tron_address_is_valid(address[:-1] + ("h" if address[-1] != "h" else "g")))

    def test_support_wallets_are_valid_and_have_their_qr_code(self):
        for wallet in SUPPORT_WALLETS:
            self.assertEqual((wallet["coin"], wallet["network"]), ("USDT", "TRC20"))
            self.assertTrue(tron_address_is_valid(wallet["address"]), wallet["address"])
            qr = Path(__file__).resolve().parents[1] / "ui" / wallet["qr"].lstrip("/")
            self.assertIn(wallet["address"], qr.read_text(encoding="utf-8"))


def release(tag="v1.1.0", **extra):
    return {
        "tag_name": tag, "name": "Rewave 1.1", "body": "- Быстрее\n- Красивее",
        "html_url": f"{RELEASES_URL}/tag/{tag}", "published_at": "2026-12-01T10:00:00Z",
        "assets": [
            {"name": "notes.txt", "browser_download_url": f"{RELEASES_URL}/download/{tag}/notes.txt", "size": 10},
            {"name": "Rewave-Setup.exe", "browser_download_url": f"{RELEASES_URL}/download/{tag}/Rewave-Setup.exe",
             "size": 4_000_000},
        ],
        **extra,
    }


class ReleaseTests(unittest.TestCase):
    def test_versions_compare_as_numbers(self):
        self.assertEqual(parse_version("v2.10.0"), (2, 10, 0))
        self.assertEqual(parse_version("2.1"), (2, 1, 0))
        self.assertGreater(parse_version("v2.10.0"), parse_version("2.9.9"))
        self.assertIsNone(parse_version("nightly"))
        self.assertIsNone(parse_version("v2.1.0-beta"))

    def test_newer_release_points_to_its_installer(self):
        result = read_release(release(), "1.0.0")
        self.assertTrue(result["available"])
        self.assertEqual(result["latest"], "1.1.0")
        self.assertTrue(result["download"].endswith("/Rewave-Setup.exe"))
        self.assertEqual(result["size"], 4_000_000)
        self.assertIn("Быстрее", result["notes"])

    def test_same_or_older_release_is_not_an_update(self):
        self.assertFalse(read_release(release("v1.0.0"), "1.0.0")["available"])
        self.assertFalse(read_release(release("v0.9.0"), "1.0.0")["available"])

    def test_links_outside_the_repository_are_not_offered(self):
        result = read_release(release(html_url="https://example.test/release", assets=[
            {"name": "Rewave-Setup.exe", "browser_download_url": "https://example.test/Rewave-Setup.exe"}]), "1.0.0")
        self.assertEqual(result["url"], RELEASES_URL)
        self.assertEqual(result["download"], RELEASES_URL)

    def test_release_without_installer_links_to_its_page(self):
        result = read_release(release(assets=[]), "1.0.0")
        self.assertEqual(result["download"], result["url"])
        self.assertIsNone(result["size"])


class CheckerTests(unittest.TestCase):
    def test_answer_is_remembered_until_forced(self):
        calls = []

        def fetch():
            calls.append(1)
            return release()

        checker = UpdateChecker("1.0.0", fetch)
        self.assertTrue(checker.check()["available"])
        checker.check()
        self.assertEqual(len(calls), 1)
        checker.check(force=True)
        self.assertEqual(len(calls), 2)

    def test_network_failure_is_reported_not_raised(self):
        def offline():
            raise URLError("offline")

        result = UpdateChecker("1.0.0", offline).check()
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["available"])

    def test_repository_without_releases(self):
        def missing():
            raise HTTPError("https://api.github.com", 404, "Not Found", {}, BytesIO())

        result = UpdateChecker("1.0.0", missing).check()
        self.assertEqual(result["status"], "none")

    def test_unexpected_answer_is_an_error(self):
        result = UpdateChecker("1.0.0", lambda: ["not", "a", "release"]).check()
        self.assertEqual(result["status"], "error")

    def test_remembered_failure_reads_in_the_language_of_each_request(self):
        calls = []

        def offline():
            calls.append(1)
            raise URLError("offline")

        checker = UpdateChecker("1.0.0", offline)
        with use_language("ru"):
            self.assertEqual(checker.check()["message"], "Не удалось связаться с GitHub. Проверьте подключение к интернету.")
        with use_language("en"):
            self.assertEqual(checker.check()["message"], "Couldn't reach GitHub. Check your internet connection.")
        self.assertEqual(len(calls), 1)

        def failing():
            raise HTTPError("https://api.github.com", 503, "Unavailable", {}, BytesIO())

        checker = UpdateChecker("1.0.0", failing)
        with use_language("ru"):
            self.assertEqual(checker.check()["message"], "GitHub ответил ошибкой 503.")
        self.assertEqual(checker.check()["message"], "GitHub returned error 503.")
        self.assertNotIn("message", UpdateChecker("1.0.0", release).check())


if __name__ == "__main__":
    unittest.main()
