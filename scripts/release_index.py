"""Produce and consume one authenticated selection of the release index."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import parse_sdist_filename, parse_wheel_filename
from packaging.version import Version

TARGET = "ubuntu-24.04-x86_64-cpython-3.12"
NAMES = {
    "datascience": "Data Science",
    "descriptors": "Molecular Descriptors",
    "docking": "Docking",
    "fep": "Free Energy Perturbation",
    "md": "Molecular Dynamics",
    "ml": "Machine Learning",
    "qm": "Quantum Chemistry",
}
COMBINED = "docking-md-fep"
SELECTIONS = {key: [key] for key in NAMES}
SELECTIONS[COMBINED] = ["docking", "md", "fep"]
SELECTIONS["md-openmm"] = ["md"]
BUILD = ("packaging", "setuptools", "wheel", "cython")
Record = dict[str, Any]


# Ubuntu 24.04 uses glibc 2.39. Generate target tags independently of
# the interpreter running the discovery client.
_PLATFORMS = [
    "linux_x86_64",
    "manylinux1_x86_64",
    "manylinux2010_x86_64",
    "manylinux2014_x86_64",
    *(f"manylinux_2_{minor}_x86_64" for minor in range(5, 40)),
]
_TARGET_TAGS = set(cpython_tags((3, 12), ["cp312"], _PLATFORMS))
_TARGET_TAGS.update(compatible_tags((3, 12), "cp312", _PLATFORMS))


def unique_object(pairs: list[tuple[str, Any]]) -> Record:
    """Reject ambiguous fields at every level of the index."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate index field")
    return result


def digest(path: Path) -> str:
    """Hash large archives without buffering the whole file."""
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def archive_name(name: str, item: Record) -> str:
    """Accept only public PyPI archive identities and safe requirement tokens."""
    url = item["url"]
    if not re.fullmatch(
        r"https://files\.pythonhosted\.org/packages/[\da-f/]+/[A-Za-z0-9_.+\-]+", url
    ):
        raise ValueError("Unexpected archive location")
    filename = url.split("/")[-1]
    if filename.endswith(".whl"):
        identity, version, _, tags = parse_wheel_filename(filename)
        if tags.isdisjoint(_TARGET_TAGS):
            raise ValueError("Incompatible wheel tags")
    else:
        identity, version = parse_sdist_filename(filename)
    if (
        identity != name
        or str(version) != item["version"]
        or name == "caddforge-idorsia"
        or not re.fullmatch("[a-f0-9]{64}", item["sha256"])
    ):
        raise ValueError(f"Invalid archive for {name}")
    return filename


def verify(
    raw: bytes,
    *,
    sha256: str,
    release: str,
    revision: str,
    selection: str,
    target: str,
    floor: str,
    core: str,
    host: tuple[int, int],
) -> Record:
    """Check trusted release coordinates and client policy before using the lock."""
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError("Index digest mismatch")
    data = json.loads(raw, object_pairs_hook=unique_object)
    protocol = data["host"]
    lock = data["lock"]
    if (
        type(data["schema"]) is not int
        or data["schema"] != 1
        or any(
            type(protocol[key]) is not int or protocol[key] < 0
            for key in ("major", "minimum_minor", "maximum_minor")
        )
        or data["release"] != release
        or Version(release) < Version(floor)
        or Version(release).is_prerelease
        or data["revision"] != revision
        or not re.fullmatch("[a-f0-9]{40}", revision)
        or data["selection"] != selection
        or selection not in SELECTIONS
        or data["target"] != target
        or target != TARGET
        or lock["caddforge-core"]["version"] != core
        or protocol["major"] != host[0]
        or not protocol["minimum_minor"] <= host[1] <= protocol["maximum_minor"]
        or data["qualification"] != "installed"
        or data["engine_qualification"] != "unknown"
    ):
        raise ValueError("Incompatible or stale release")
    if (
        data["requested"] != ["caddforge-" + name for name in SELECTIONS[selection]]
        or data["engine_profile"]
        != (
            {"id": "openmm", "extras": ["minimize", "gamd"]}
            if selection == "md-openmm"
            else None
        )
        or not re.fullmatch(r"3\.12\.[0-9]+", data["python"])
    ):
        raise ValueError("Invalid profile")
    required = {*BUILD, "caddforge-core", "caddforge-gui"}
    required.update("caddforge-" + name for name in SELECTIONS[selection])
    if selection == "md-openmm":
        required.add("openmm")
    if not required <= lock.keys():
        raise ValueError("Incomplete selection")
    for name, item in lock.items():
        filename = archive_name(name, item)
        if name.startswith("caddforge-") and name.removeprefix("caddforge-") in NAMES:
            if (
                not isinstance(item["title"], str)
                or not item["title"].strip()
                or not isinstance(item["requires"], list)
                or not set(item["requires"]) <= lock.keys()
            ):
                raise ValueError("Incomplete plugin dependencies")
        if name in BUILD and not filename.endswith(".whl"):
            raise ValueError("Bootstrap must use wheels")
    return data


def requirements(lock: Record, directory: Path) -> None:
    """Verify staged bytes and write hash-enforced offline pip inputs."""
    lines = {}
    for name, item in sorted(lock.items()):
        path = directory / archive_name(name, item)
        if digest(path) != item["sha256"]:
            raise ValueError(f"Corrupt archive for {name}")
        lines[name] = f"{name}=={item['version']} --hash=sha256:{item['sha256']}\n"
    (directory / "build.txt").write_text("".join(lines[key] for key in BUILD))
    (directory / "install.txt").write_text("".join(lines.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("directory", type=Path)
    for key in (
        "sha256",
        "release",
        "revision",
        "selection",
        "target",
        "floor",
        "core",
    ):
        parser.add_argument("--" + key, required=True)
    args = vars(parser.parse_args())
    directory = args.pop("directory")
    data = verify(args.pop("index").read_bytes(), host=(1, 0), **args)
    requirements(data["lock"], directory)
