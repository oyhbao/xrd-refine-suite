"""Version checking and controlled updates.

The plugin is meant to keep evolving, so it carries its own update surface:

* :func:`check` compares the installed version with the latest tag on GitHub;
* :func:`plan_update` returns the exact commands (never executes them);
* :func:`run_update` executes them only when asked.

The network call is optional and degrades silently when offline, so importing
this module never blocks a refinement.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from ._version import __version__

REPOSITORY = "oyhbao/xrd-refine-suite"
GITHUB_API = f"https://api.github.com/repos/{REPOSITORY}"
RAW_MAIN = f"https://raw.githubusercontent.com/{REPOSITORY}/main"


@dataclass
class UpdateStatus:
    current: str
    latest: Optional[str]
    update_available: bool
    source: str
    url: str
    note: str = ""

    def to_dict(self) -> Dict[str, object]:
        return {
            "current": self.current,
            "latest": self.latest,
            "update_available": self.update_available,
            "source": self.source,
            "url": self.url,
            "note": self.note,
        }


def _fetch_json(url: str, timeout: float = 10.0) -> Optional[dict]:
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": f"xrdrefine/{__version__}", "Accept": "application/vnd.github+json"}
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:
        return None


def latest_tag(timeout: float = 10.0) -> Optional[str]:
    """Latest release tag, falling back to the newest tag."""
    release = _fetch_json(f"{GITHUB_API}/releases/latest", timeout=timeout)
    if release and release.get("tag_name"):
        return str(release["tag_name"]).lstrip("v")
    tags = _fetch_json(f"{GITHUB_API}/tags", timeout=timeout)
    if tags and isinstance(tags, list) and tags:
        return str(tags[0].get("name", "")).lstrip("v") or None
    return None


def _parse(version: str) -> Tuple[int, ...]:
    parts = []
    for piece in version.split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def check(timeout: float = 10.0) -> UpdateStatus:
    """Compare the installed version with the latest published tag."""
    latest = latest_tag(timeout=timeout)
    if latest is None:
        return UpdateStatus(
            current=__version__,
            latest=None,
            update_available=False,
            source="offline",
            url=f"https://github.com/{REPOSITORY}",
            note="could not reach GitHub; the installed version is used as-is",
        )
    newer = _parse(latest) > _parse(__version__)
    return UpdateStatus(
        current=__version__,
        latest=latest,
        update_available=newer,
        source="github",
        url=f"https://github.com/{REPOSITORY}",
    )


def plan_update(*, editable: bool = True) -> List[str]:
    """Return the shell commands that would update the installation."""
    repo = os.environ.get("XRDREFINE_REPO", "")
    if editable and repo and Path(repo).is_dir():
        return [
            f'git -C "{repo}" pull --ff-only',
            f'python -m pip install -e "{repo}"',
        ]
    return [f"python -m pip install --upgrade git+https://github.com/{REPOSITORY}.git"]


def run_update(*, editable: bool = True, check_only: bool = False) -> Dict[str, object]:
    """Check for an update and (optionally) execute the plan."""
    status = check()
    plan = plan_update(editable=editable)
    if check_only or not status.update_available:
        return {"status": status.to_dict(), "plan": plan, "executed": False}
    results = []
    for command in plan:
        completed = subprocess.run(command, shell=True, capture_output=True, text=True)
        results.append(
            {
                "command": command,
                "returncode": completed.returncode,
                "stdout": completed.stdout[-2000:],
                "stderr": completed.stderr[-2000:],
            }
        )
    return {"status": status.to_dict(), "plan": plan, "executed": True, "results": results}


def manifest() -> Dict[str, object]:
    """Static description of the plugin surface (useful for update checks)."""
    return {
        "name": "xrdrefine",
        "version": __version__,
        "repository": f"https://github.com/{REPOSITORY}",
        "engines": {
            "fullprof": "fp2k.exe (external, required for Rietveld)",
            "jade": "MDI Jade (external, GUI-only; file bridge)",
            "origin": "Origin (external, COM when available)",
        },
        "update": plan_update(),
    }
