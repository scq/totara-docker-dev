import io
import json
import unittest
import zipfile

from tdd.app import reachable_url, with_reachable_url
from tdd.docker_dev import TddError


def build_package(files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as package:
        for name, content in files.items():
            package.writestr(name, content)
    return output.getvalue()


class ReachableUrlTest(unittest.TestCase):
    def test_replaces_loopback_ports(self):
        for url in ("http://localhost:5173", "http://127.0.0.1:5173", "http://[::1]:5173"):
            self.assertEqual(reachable_url(url), "http://host-5173.localhost")

    def test_keeps_other_urls(self):
        for url in ("https://app.example.com", "https://my-app.apps.localhost:4443"):
            self.assertEqual(reachable_url(url), url)

    def test_refuses_loopback_urls_that_cannot_be_forwarded(self):
        for url in ("https://localhost:5173", "http://localhost"):
            with self.assertRaises(TddError):
                reachable_url(url)


class PackageTest(unittest.TestCase):
    def test_changes_only_the_url(self):
        manifest = {"id": "com.example.app", "name": "Café", "url": "http://localhost:5173"}
        files = {"manifest.json": json.dumps(manifest), "jwks.json": '{"keys": []}', "lang/fr.json": "{}"}

        package, url = with_reachable_url(build_package(files))

        with zipfile.ZipFile(io.BytesIO(package)) as result:
            self.assertEqual(result.namelist(), list(files))
            self.assertEqual(json.loads(result.read("manifest.json")), {**manifest, "url": url})
            self.assertEqual(result.read("jwks.json").decode(), files["jwks.json"])

    def test_refuses_invalid_packages(self):
        for package in (b"not a zip", build_package({"other.json": "{}"}), build_package({"manifest.json": "[]"})):
            with self.assertRaises(TddError):
                with_reachable_url(package)


if __name__ == "__main__":
    unittest.main()
