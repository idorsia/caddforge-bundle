"""Resolve a public selection, replay offline and export only qualified locks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from importlib import metadata
from typing import Any
from urllib.request import urlopen
from shutil import copyfileobj
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from compatibility import components, generate, tomllib
from release_index import (
    COMBINED,
    NAMES,
    SELECTIONS,
    TARGET,
    archive_name,
    digest,
    requirements,
    verify,
)

ROOT = Path(__file__).resolve().parents[1]


def resolve(directory: Path, selection: str) -> dict[str, Any]:
    """Capture all runtime and build inputs, independent of runner packages."""
    pins = components()
    constraints = directory / "constraints.txt"
    constraints.write_text(
        "".join(f"{key}{pin.specifier}\n" for key, pin in pins.items())
    )
    roots = ["caddforge-" + name for name in SELECTIONS[selection]]
    if selection == "md-openmm":
        roots = ["caddforge-md[minimize,gamd]"]
    report = directory / "report.json"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "--isolated",
            "install",
            "--dry-run",
            "--ignore-installed",
            "--index-url",
            "https://pypi.org/simple",
            "--report",
            str(report),
            "-c",
            str(constraints),
            *roots,
            "caddforge-gui",
            "setuptools",
            "wheel",
            "Cython==3.2.4",
            "packaging",
        ],
        check=True,
    )
    return json.loads(report.read_text())


def make_lock(report: dict[str, Any]) -> dict[str, Any]:
    """Preserve exact PyPI archives and direct plugin dependency edges."""
    lock = {}
    pins = components()
    for row in report["install"]:
        meta = row["metadata"]
        name = canonicalize_name(meta["name"])
        if name in lock or row.get("is_yanked") or row.get("is_direct"):
            raise ValueError(f"Unexpected resolution for {name}")
        download = row["download_info"]
        item = dict(
            version=meta["version"],
            url=download["url"],
            sha256=download["archive_info"]["hashes"]["sha256"],
        )
        archive_name(name, item)
        if name.removeprefix("caddforge-") in NAMES and name.startswith("caddforge-"):
            item["title"] = NAMES[name.removeprefix("caddforge-")]
            item["requires"] = sorted(
                canonicalize_name(req.name)
                for req in map(Requirement, meta.get("requires_dist", []))
                if canonicalize_name(req.name) in pins
                and (not req.marker or req.marker.evaluate({"extra": ""}))
            )
        lock[name] = item
    return lock


def replay(lock: dict[str, Any], directory: Path) -> None:
    """Fetch once, then install solely from the verified local files."""

    def fetch(name: str) -> None:
        item = lock[name]
        path = directory / archive_name(name, item)
        with urlopen(item["url"], timeout=120) as stream, path.open("xb") as output:
            copyfileobj(stream, output)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(fetch, lock))
    requirements(lock, directory)
    for file in ("build.txt", "install.txt"):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "--isolated",
                "install",
                "--no-cache-dir",
                "--no-index",
                "--find-links",
                str(directory),
                "--no-build-isolation",
                "--require-hashes",
                *(["--force-reinstall"] if file == "build.txt" else []),
                "-r",
                str(directory / file),
            ],
            check=True,
        )
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
    for name, item in lock.items():
        if metadata.version(name) != item["version"]:
            raise ValueError(f"Unexpected installed version of {name}")


def qualify(selection: str, revision: str) -> None:
    """Write an index shard only after dependency and Host checks pass."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        report = resolve(directory, selection)
        lock = make_lock(report)
        replay(lock, directory)
    profile = (
        COMBINED if selection == COMBINED else "caddforge-" + SELECTIONS[selection][0]
    )
    evidence = generate(report, profile)
    Path("compatibility.json").write_text(
        json.dumps(evidence, indent=2, sort_keys=True)
    )
    data = dict(
        schema=1,
        release=project["version"],
        revision=revision,
        selection=selection,
        requested=["caddforge-" + name for name in SELECTIONS[selection]],
        engine_profile=(
            {"id": "openmm", "extras": ["minimize", "gamd"]}
            if selection == "md-openmm"
            else None
        ),
        target=TARGET,
        python=evidence["platform"]["python"],
        host=evidence["host"]["protocol"],
        qualification=evidence["qualification"],
        engine_qualification=evidence["host"]["engine_qualification"],
        lock=lock,
    )
    output = Path(f"index-v1-{TARGET}-{selection}.json")
    output.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    verify(
        output.read_bytes(),
        sha256=digest(output),
        release=project["version"],
        revision=revision,
        selection=selection,
        target=TARGET,
        floor=project["version"],
        core=lock["caddforge-core"]["version"],
        host=(1, 0),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection", choices=SELECTIONS)
    parser.add_argument("revision")
    args = parser.parse_args()
    qualify(args.selection, args.revision)
