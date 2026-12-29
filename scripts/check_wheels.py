"""Check component metadata, public dependency boundaries, and file ownership."""

from __future__ import annotations

import argparse
import configparser
from email import message_from_bytes
from email.message import Message
from pathlib import Path
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


PUBLIC_COMPONENTS = {
    "caddforge-core", "caddforge-datascience", "caddforge-descriptors",
    "caddforge-docking", "caddforge-fep", "caddforge-gui", "caddforge-md",
    "caddforge-ml", "caddforge-qm", "caddforge-docs",
}
MAINTAINED_DEPENDENCIES = {"caddforge-opencosmors", "caddforge-unidock-tools"}
USER_EXTRAS = {
    "caddforge-descriptors": {"aimnet2", "gui"},
    "caddforge-docking": {"gui"}, "caddforge-fep": {"gui"},
    "caddforge-md": {"gui", "minimize", "gamd"}, "caddforge-ml": {"annalog", "ui"},
}


def read_wheel(path: Path) -> tuple[Message, list[str], configparser.ConfigParser]:
    """Read the metadata and entry points from one built wheel."""
    with ZipFile(path) as wheel:
        names = wheel.namelist()
        metadata_paths = [name for name in names if name.endswith(".dist-info/METADATA")]
        if len(metadata_paths) != 1:
            raise ValueError(f"Expected one METADATA record in {path}")
        metadata = message_from_bytes(wheel.read(metadata_paths[0]))
        entry_points = configparser.ConfigParser()
        for name in names:
            if name.endswith(".dist-info/entry_points.txt"):
                entry_points.read_string(wheel.read(name).decode())
    return metadata, names, entry_points


def check_wheels(directory: Path, *, public: bool = False, complete: bool = False) -> None:
    """Reject broken bundles, stale dependencies, and unsafe public candidates."""
    wheels = list(directory.glob("*.whl"))
    if not wheels:
        raise ValueError(f"No wheels in {directory}")
    records = {}
    for path in wheels:
        metadata, names, entry_points = read_wheel(path)
        name = canonicalize_name(metadata["Name"])
        if name in records:
            raise ValueError(f"Duplicate wheel for {name}")
        records[name] = metadata
        if name not in PUBLIC_COMPONENTS | {"caddforge"}:
            raise ValueError(f"Unexpected distribution in public candidate set: {name}")
        requirements = [Requirement(item) for item in metadata.get_all("Requires-Dist", [])]
        for requirement in requirements:
            dep = canonicalize_name(requirement.name)
            if dep.startswith("caddforge-") and dep not in PUBLIC_COMPONENTS | MAINTAINED_DEPENDENCIES:
                raise ValueError(f"Nonpublic dependency in {name}: {requirement}")
            if name != "caddforge" and dep == "caddforge":
                raise ValueError(f"{name} depends on the bundle instead of core")
            if public and requirement.url:
                raise ValueError(f"PyPI rejects direct URL dependency in {name}: {requirement}")
        if public and "proprietary" in str(metadata.get("License", "")).lower():
            raise ValueError(f"Public open-source licensing review is still required for {name}")
        if name == "caddforge":
            if any(".dist-info/" not in item for item in names):
                raise ValueError("The bundle wheel must contain only distribution metadata")
            if entry_points.sections():
                raise ValueError("The bundle must not own entry points")
            if {canonicalize_name(req.name) for req in requirements} != PUBLIC_COMPONENTS:
                raise ValueError("The bundle must include exactly the public components")
            for req in requirements:
                pins = list(req.specifier)
                if req.marker or req.url or len(pins) != 1 or pins[0].operator != "==" or "*" in pins[0].version:
                    raise ValueError(f"Bundle dependencies need unconditional exact pins: {req}")
                if set(req.extras) != USER_EXTRAS.get(canonicalize_name(req.name), set()):
                    raise ValueError(f"Incorrect user-facing extras: {req}")
        elif name == "caddforge-core":
            if any(canonicalize_name(req.name) in PUBLIC_COMPONENTS | MAINTAINED_DEPENDENCIES
                   for req in requirements):
                raise ValueError("Core must not depend on scientific plugins, GUI, or docs")
            if not any(item.startswith("caddforge/") for item in names):
                raise ValueError("Core must own the caddforge import package")
            if entry_points.get("console_scripts", "caddforge", fallback=None) != "caddforge.cli.main:app":
                raise ValueError("Core must retain the caddforge CLI")
        elif not any(
            canonicalize_name(req.name) == "caddforge-core"
            and req.marker is None
            and any(
                spec.operator in {">=", ">", "==", "~="}
                and not spec.version.endswith(".*")
                and Version(spec.version) >= Version("0.21.0")
                for spec in req.specifier
            )
            and "0.20.0" not in req.specifier
            for req in requirements
        ):
            raise ValueError(f"{name} must depend on the migrated core")
        if name != "caddforge-core" and any(item.startswith("caddforge/") for item in names):
            raise ValueError(f"{name} overlaps core file ownership")
        if name == "caddforge-gui" and "caddforge_gui/static/index.html" not in names:
            raise ValueError("GUI wheel is missing its built frontend")
        if name == "caddforge-docs":
            required_assets = {
                "caddforge_docs/site/index.html",
                "caddforge_docs/site/search/search_index.json",
            }
            if not required_assets <= set(names):
                raise ValueError("Docs wheel is missing its built site or search index")
            if entry_points.get("caddforge.cli_commands", "docs", fallback=None) != "caddforge_docs.cli:docs":
                raise ValueError("Docs wheel must register the caddforge docs command")
    if complete:
        with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as stream:
            project = tomllib.load(stream)["project"]
        if records.keys() != PUBLIC_COMPONENTS | {"caddforge"}:
            raise ValueError("The release wheelhouse is missing public components")
        if records["caddforge"]["Version"] != project["version"]:
            raise ValueError("Bundle wheel version differs from the release specification")
        declared = {str(Requirement(item)) for item in project["dependencies"]}
        built = {str(Requirement(item)) for item in records["caddforge"].get_all("Requires-Dist", [])}
        if built != declared:
            raise ValueError("Bundle wheel dependencies differ from the release specification")
        for item in project["dependencies"]:
            requirement = Requirement(item)
            name = canonicalize_name(requirement.name)
            if records[name]["Version"] not in requirement.specifier:
                raise ValueError(f"Wheel version does not match bundle pin: {requirement}")
            requested = USER_EXTRAS.get(name, set())
            if not requested <= set(records[name].get_all("Provides-Extra", [])):
                raise ValueError(f"Missing component extras in {name}")
        for name, metadata in records.items():
            for item in metadata.get_all("Requires-Dist", []):
                requirement = Requirement(item)
                dep = canonicalize_name(requirement.name)
                if dep in records and records[dep]["Version"] not in requirement.specifier:
                    raise ValueError(f"Incompatible component pin in {name}: {requirement}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--public", action="store_true", help="Also enforce PyPI/open-source release prerequisites")
    parser.add_argument("--complete", action="store_true", help="Require every wheel at the bundle's exact version")
    args = parser.parse_args()
    check_wheels(args.directory, public=args.public, complete=args.complete)
    print("Wheel metadata and ownership checks passed.")
