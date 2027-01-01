"""Generate release evidence from the resolver report and installed Host API."""

from __future__ import annotations

import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import sys
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import unquote, urlparse

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

try:
    import tomllib
except ImportError:
    import tomli as tomllib


def components() -> dict[str, Requirement]:
    """Read the public matrix directly from the metadata-only bundle."""
    with (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath("pyproject.toml")
        .open("rb") as stream
    ):
        project = tomllib.load(stream)["project"]
    pins = [Requirement(item) for item in project["dependencies"]]
    return {canonicalize_name(item.name): item for item in pins}


def artifacts(report: dict[str, Any], pins: dict[str, Requirement]) -> dict[str, Any]:
    """Record exact archives without embedding local directories or credentials."""
    result = {}
    for entry in report["install"]:
        info = entry["metadata"]
        name = canonicalize_name(info["name"])
        if name == "caddforge-idorsia":
            raise ValueError("Private distribution in resolver report")
        if name not in pins and name != "caddforge":
            continue
        if name in result or (
            name in pins and info["version"] not in pins[name].specifier
        ):
            raise ValueError(f"Unexpected component resolution for {name}")
        download = entry["download_info"]
        archive = Path(unquote(urlparse(download["url"]).path)).name
        digest = download["archive_info"]["hashes"]["sha256"]
        if not re.fullmatch(r"[a-f0-9]{64}", digest) or not archive.endswith(
            (".whl", ".tar.gz")
        ):
            raise ValueError(f"Missing integrity evidence for {name}")
        result[name] = {
            "version": info["version"],
            "filename": archive,
            "sha256": digest,
        }
    return result


INFRASTRUCTURE = {"caddforge", "caddforge-docs", "caddforge-gui", "caddforge-core"}


def verify_providers(installed: dict[str, Any], providers: set[str]) -> None:
    """Never derive the expected set from registrations under test."""
    missing = installed.keys() - INFRASTRUCTURE - providers
    if missing:
        raise ValueError(f"No qualifying public batch tool for {sorted(missing)}")


def selective_components(profile: str, pins: dict[str, Requirement]) -> set[str]:
    """Follow default runtime dependencies for the chosen plugin and Workbench."""
    if profile == "docking-md-fep":
        return set().union(
            *(
                selective_components("caddforge-" + key, pins)
                for key in ("docking", "md", "fep")
            )
        )
    if profile not in pins or profile in INFRASTRUCTURE:
        raise ValueError("Unknown scientific profile")
    selected = {profile, "caddforge-core", "caddforge-gui"}
    todo = list(selected)
    while todo:
        for value in metadata.requires(todo.pop()) or ():
            dependency = Requirement(value)
            if dependency.marker and not dependency.marker.evaluate({"extra": ""}):
                continue
            name = canonicalize_name(dependency.name)
            if name in pins and name not in selected:
                selected.add(name)
                todo.append(name)
    if profile == "caddforge-md":
        selected.update({"caddforge-docking", "caddforge-descriptors"})
    return selected


def service_ready(tool: dict[str, Any]) -> bool:
    """Require Workbench qualification only where a producer declares it."""
    setup = tool["spec"]["setup"]
    capabilities = set(setup["required"]) | set(setup["optional"])
    if capabilities.isdisjoint({"workbench.v1", "editor.v1"}):
        return True
    service = tool.get("workbench_provider") or {}
    return (
        service.get("status") == "ready"
        and canonicalize_name(service.get("distribution") or "") == "caddforge-gui"
    )


def host_report(installed: dict[str, Any]) -> dict[str, Any]:
    """Check public batch descriptors with the installed frozen consumer."""
    from caddforge.host.conformance import Client, check_descriptor

    with TemporaryDirectory() as directory:
        client = Client(
            sys.executable,
            dict(os.environ, CADDFORGE_HOST_ROOT=str(Path(directory) / "host")),
        )
        features = client.call("hello", protocol=[1, 0])["capabilities"]
        catalog = client.call("catalog")
        if catalog["diagnostics"] or catalog["protocol"][0] != 1:
            raise ValueError("Host discovery failed or protocol major changed")
        eligible = [
            tool
            for tool in catalog["tools"]
            if tool.get("spec")
            and tool["spec"]["visibility"] == "public"
            and not any(tool["blockers"].values())
        ]
        checked = set()
        providers = set()
        for tool in eligible:
            if tool["spec"]["operation"] != "batch" or tool["blockers"]["results"]:
                continue
            provider = canonicalize_name(tool["provider"]["distribution"])
            if not service_ready(tool):
                continue
            if provider in installed and provider not in providers:
                check_descriptor(client, tool["id"])
                providers.add(provider)
                checked.add(tool["id"])
        declarations = {}
        for tool in catalog["tools"]:
            name = canonicalize_name(tool["provider"]["distribution"] or "")
            if name not in installed:
                continue
            spec = tool.get("spec") or {}
            declarations[tool["id"]] = dict(
                provider=name,
                requirements=spec.get("requirements"),
                workbench=tool.get("workbench_provider"),
                blockers=tool["blockers"],
                descriptor_checked=tool["id"] in checked,
                outputs=[port["result_path_key"] for port in tool["outputs"]],
            )
        verify_providers(installed, providers)
        if not declarations or not checked:
            raise ValueError("No qualifying public tools")
        return {
            "protocol": {
                "major": 1,
                "minimum_minor": 0,
                "maximum_minor": catalog["protocol"][1],
            },
            "capabilities": features,
            "pipeline": (
                client.call("pipeline.capabilities")
                if "pipeline.v1" in features
                else None
            ),
            "tools": declarations,
            "engine_qualification": "unknown",
        }


def generate(
    report: dict[str, Any], profile: str, *, require_host: bool = True
) -> dict[str, Any]:
    """Constrain installation evidence to the current runner and exact archives."""
    pins = components()
    files = artifacts(report, pins)
    required = (
        set(pins) | {"caddforge"}
        if profile == "bundle"
        else selective_components(profile, pins)
    )
    if required != files.keys():
        raise ValueError("Incomplete or non-isolated installation")
    for name, entry in files.items():
        if metadata.version(name) != entry["version"]:
            raise ValueError(f"Installed version changed for {name}")
    try:
        host = host_report(files)
        if profile == "bundle":
            from upgrade_check import verify_upgrade

            verify_upgrade()
            host["compatible_update_checked"] = True
    except ModuleNotFoundError as error:
        if (
            require_host
            or metadata.version("caddforge-core") != "0.26.1"
            or error.name
            not in {
                "caddforge.host",
                "caddforge.host.conformance",
            }
        ):
            raise
        host = {"protocol": None, "engine_qualification": "unknown"}
    return {
        "schema": 1,
        "profile": profile,
        "artifacts": files,
        "bundle_requirements": sorted(str(req) for req in pins.values()),
        "optional_providers": {
            "workbench.v1": "caddforge-gui",
            "editor.v1": "caddforge-gui",
        },
        "host": host,
        "platform": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "qualification": "installed",
        "other_combinations": "unknown",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=["bundle", *components()])
    parser.add_argument("--report", type=Path, default=Path("install.json"))
    parser.add_argument("--constraints", action="store_true")
    parser.add_argument("--allow-legacy", action="store_true")
    args = parser.parse_args()
    if args.constraints:
        for name, pin in components().items():
            print(f"{name}{pin.specifier}")
    else:
        print(
            json.dumps(
                generate(
                    json.loads(args.report.read_text()),
                    args.profile,
                    require_host=not args.allow_legacy,
                ),
                sort_keys=True,
                indent=2,
            )
        )
