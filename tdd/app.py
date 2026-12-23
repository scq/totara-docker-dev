"""tdd app: work with Totara apps."""

from __future__ import annotations

import io
import json
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

from tdd.docker_dev import Site, TddError, docker_exec

DEFAULT_PACKAGE = Path("dist/package-dev.zip")
INSTALLER = "server/admin/tool/apps/cli/install_app.php"


def register(commands) -> None:
    app = commands.add_parser("app", help="work with Totara apps")
    app_commands = app.add_subparsers(metavar="command", required=True)

    install_parser = app_commands.add_parser(
        "install",
        help="install an app's dev package in a site",
        description="Install an app's dev package in a site. If the app is on a localhost port, it is installed "
        "with the URL http://host-<port>.localhost, which both the browser and Totara can reach.",
    )
    install_parser.add_argument("site", help="the site's directory in LOCAL_SRC, such as learn2")
    install_parser.add_argument(
        "package",
        nargs="?",
        type=Path,
        default=DEFAULT_PACKAGE,
        help="the package to install (default: %(default)s in the current directory)",
    )
    install_parser.add_argument("-y", "--yes", action="store_true", help="install without asking")
    install_parser.add_argument("--dry-run", action="store_true", help="show what would change, then stop")
    install_parser.add_argument(
        "--remote-rendering", action="store_true", help="approve the app to be rendered remotely"
    )
    install_parser.set_defaults(run=install)


def install(args) -> int:
    if not args.package.is_file():
        raise TddError(f"{args.package} does not exist. Build the app's dev package first, or give the path to one.")
    package, url = with_reachable_url(args.package.read_bytes())

    site = Site.find(args.site)
    if not (site.path / INSTALLER).is_file():
        raise TddError(f"'{site.name}' is a version of Totara that does not support apps.")
    container = site.php_container()

    options = [f"--{name}" for name in ("yes", "dry-run", "remote-rendering") if getattr(args, name.replace("-", "_"))]
    print(f"App URL: {url}", flush=True)

    # Sent over stdin, as a file in LOCAL_SRC may take a moment to sync and the app may be outside it.
    remote_package = f"/tmp/tdd-{uuid.uuid4().hex}.zip"
    try:
        if docker_exec(container, ["sh", "-c", 'cat > "$1"', "sh", remote_package], stdin=package) != 0:
            raise TddError("Could not copy the package into the PHP container.")
        return docker_exec(container, ["php", INSTALLER, f"--package={remote_package}", *options], site.remote_path)
    finally:
        docker_exec(container, ["rm", "-f", remote_package], stdin=b"")


def with_reachable_url(package: bytes) -> tuple[bytes, str]:
    """A copy of the package whose manifest has a URL that Totara can reach, and that URL."""
    output = io.BytesIO()
    try:
        with zipfile.ZipFile(io.BytesIO(package)) as source, zipfile.ZipFile(output, "w") as target:
            manifest = json.loads(source.read("manifest.json"))
            manifest["url"] = reachable_url(manifest["url"])
            for entry in source.infolist():
                is_manifest = entry.filename == "manifest.json"
                target.writestr(entry, json.dumps(manifest, indent=2) if is_manifest else source.read(entry))
    except (zipfile.BadZipFile, KeyError, TypeError, ValueError) as error:
        raise TddError(f"The package is not a valid app package: {error}") from error
    return output.getvalue(), manifest["url"]


def reachable_url(url: str) -> str:
    """Replace a localhost port, which in a container is the container's own, with its host-<port> name."""
    parts = urlsplit(url)
    if parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        return url
    if parts.scheme != "http" or parts.port is None:
        raise TddError(f"The app's URL must look like http://localhost:<port>, but it is {url}")
    return f"http://host-{parts.port}.localhost"
