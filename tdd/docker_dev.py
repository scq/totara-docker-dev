"""The docker-dev checkout: its .env, its sites and their PHP containers."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TddError(Exception):
    """A failure to report to the user without a traceback."""


def load_env() -> dict[str, str]:
    """Read .env with bash, as the other commands do, so that expansions in it work the same."""
    env_file = ROOT / ".env"
    if not env_file.is_file():
        raise TddError(f"{env_file} does not exist. Copy .env.dist to .env first.")
    script = 'set -a; source "$1"; env -0'
    output = subprocess.run(["bash", "-c", script, "bash", str(env_file)], check=True, stdout=subprocess.PIPE).stdout
    return dict(entry.split("=", 1) for entry in output.decode().split("\0") if "=" in entry)


@dataclass
class Site:
    name: str
    path: Path
    remote_path: str

    @classmethod
    def find(cls, name: str) -> Site:
        """The site in a subdirectory of LOCAL_SRC."""
        env = load_env()
        source = Path(env["LOCAL_SRC"]).resolve()
        path = (source / name).resolve()
        if source not in path.parents or not (path / "version.php").is_file():
            raise TddError(f"There is no Totara site called '{name}' in {source}.")
        relative = path.relative_to(source).as_posix()
        return cls(relative, path, f"{env['REMOTE_SRC']}/{relative}")

    def php_container(self) -> str:
        """The ID of the PHP container the site runs in. It is started if necessary."""
        helper = ROOT / "bin/helpers/php_container.php"
        result = subprocess.run(["php", str(helper), str(self.path)], stdout=subprocess.PIPE, text=True)
        fields = result.stdout.split()
        if result.returncode != 0 or len(fields) < 2:
            raise TddError(f"Could not find a PHP container for '{self.name}'.")
        return fields[1]


def docker_exec(container: str, command: list[str], workdir: str = "/", stdin: bytes | None = None) -> int:
    """Run a command in a container, on this terminal unless stdin is given. Returns its exit code."""
    options = ["-i", "-w", workdir]
    if stdin is None and sys.stdin.isatty() and sys.stdout.isatty():
        options.append("-t")
    return subprocess.run(["docker", "exec", *options, container, *command], input=stdin).returncode
