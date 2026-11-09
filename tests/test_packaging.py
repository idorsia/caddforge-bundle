"""Distribution boundaries and failed release-gate regression tests."""

from __future__ import annotations

from email.message import EmailMessage
import importlib.util
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest
from packaging.requirements import Requirement

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
BUNDLE_VERSION = PROJECT["version"]
DOCS_REQUIREMENT = next(item for item in PROJECT["dependencies"] if item.startswith("caddforge-docs=="))
spec = importlib.util.spec_from_file_location("check_wheels", ROOT / "scripts/check_wheels.py")
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


@pytest.fixture(scope="module")
def bundle_wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("bundle-wheel")
    subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(output), str(ROOT)],
        check=True, capture_output=True, text=True,
    )
    return next(output.glob("*.whl"))


def test_bundle_owns_no_imports_or_commands(bundle_wheel: Path) -> None:
    checks.check_wheels(bundle_wheel.parent)
    with ZipFile(bundle_wheel) as archive:
        assert all(name.startswith(f"caddforge-{BUNDLE_VERSION}.dist-info/") for name in archive.namelist())


def test_bundle_includes_docs_without_authoring_extras(bundle_wheel: Path) -> None:
    metadata, _, _ = checks.read_wheel(bundle_wheel)
    requirements = metadata.get_all("Requires-Dist", [])
    assert DOCS_REQUIREMENT in requirements
    assert not any("caddforge-idorsia" in item for item in requirements)


def test_rejects_missing_gamd_runtime_extra(tmp_path: Path, bundle_wheel: Path) -> None:
    """A complete bundle must enforce GaMD's supported scientific runtime range."""
    with ZipFile(bundle_wheel) as source, ZipFile(tmp_path / bundle_wheel.name, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name.endswith(".dist-info/METADATA"):
                metadata, _, _ = checks.read_wheel(bundle_wheel)
                original = next(item for item in metadata.get_all("Requires-Dist", [])
                                if Requirement(item).name == "caddforge-md")
                requirement = Requirement(original)
                assert "gamd" in requirement.extras
                remaining = ",".join(sorted(requirement.extras - {"gamd"}))
                replacement = f"{requirement.name}[{remaining}]{requirement.specifier}"
                content = content.replace(
                    f"Requires-Dist: {original}\n".encode(),
                    f"Requires-Dist: {replacement}\n".encode(),
                )
            target.writestr(name, content)
    with pytest.raises(ValueError, match="Incorrect user-facing extras"):
        checks.check_wheels(tmp_path)


@pytest.mark.parametrize("docs_requirement", ["", DOCS_REQUIREMENT.replace("caddforge-docs", "caddforge-docs[docs]")])
def test_rejects_missing_docs_or_authoring_extras(
    tmp_path: Path, bundle_wheel: Path, docs_requirement: str,
) -> None:
    with ZipFile(bundle_wheel) as source, ZipFile(tmp_path / bundle_wheel.name, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name.endswith(".dist-info/METADATA"):
                content = content.replace(
                    f"Requires-Dist: {DOCS_REQUIREMENT}\n".encode(),
                    f"Requires-Dist: {docs_requirement}\n".encode() if docs_requirement else b"",
                )
            target.writestr(name, content)
    with pytest.raises(ValueError, match="exactly the public components|Incorrect user-facing extras"):
        checks.check_wheels(tmp_path)


def synthetic_wheel(
    directory: Path, name: str, *, dependencies: tuple[str, ...] = (),
    files: tuple[str, ...] = (), license_text: str = "MIT", entry_points: str = "",
) -> Path:
    """Write controlled wheel metadata for negative packaging tests."""
    metadata = EmailMessage()
    metadata["Metadata-Version"] = "2.4"
    metadata["Name"] = name
    metadata["Version"] = "0.21.0"
    metadata["License"] = license_text
    for dependency in dependencies:
        metadata["Requires-Dist"] = dependency
    path = directory / f"{name.replace('-', '_')}-0.21.0-py3-none-any.whl"
    with ZipFile(path, "w") as wheel:
        wheel.writestr(f"{name.replace('-', '_')}-0.21.0.dist-info/METADATA", metadata.as_bytes())
        for file in files:
            wheel.writestr(file, "")
        if entry_points:
            wheel.writestr(f"{name.replace('-', '_')}-0.21.0.dist-info/entry_points.txt", entry_points)
    return path


@pytest.mark.parametrize("dependency", [
    "caddforge-idorsia>=0.5", "caddforge>=0.20", "caddforge-unknown>=1",
])
def test_rejects_private_and_legacy_bundle_dependencies(tmp_path: Path, dependency: str) -> None:
    synthetic_wheel(tmp_path, "caddforge-qm", dependencies=("caddforge-core>=0.21.0", dependency))
    with pytest.raises(ValueError, match="Nonpublic dependency|depends on the bundle"):
        checks.check_wheels(tmp_path)


@pytest.mark.parametrize("package, dependency", [
    ("caddforge-qm", "caddforge-opencosmors==0.0.1"),
    ("caddforge-docking", "caddforge-unidock-tools==1.1.3"),
])
def test_public_gate_accepts_maintained_dependencies(
    tmp_path: Path, package: str, dependency: str,
) -> None:
    synthetic_wheel(tmp_path, package, dependencies=("caddforge-core>=0.21.0", dependency))
    checks.check_wheels(tmp_path, public=True)


@pytest.mark.parametrize("dependency", [
    "caddforge-opencosmors==0.0.1", "caddforge-unidock-tools==1.1.3",
])
def test_core_cannot_depend_on_maintained_scientific_packages(
    tmp_path: Path, dependency: str,
) -> None:
    synthetic_wheel(tmp_path, "caddforge-core", dependencies=(dependency,))
    with pytest.raises(ValueError, match="Core must not depend on scientific"):
        checks.check_wheels(tmp_path, public=True)


def test_rejects_core_file_overlap(tmp_path: Path) -> None:
    synthetic_wheel(tmp_path, "caddforge-qm", dependencies=("caddforge-core>=0.21.0",), files=("caddforge/__init__.py",))
    with pytest.raises(ValueError, match="overlaps core"):
        checks.check_wheels(tmp_path)


@pytest.mark.parametrize("dependency", ["caddforge-core>=0.20.0", "caddforge-core>=0.21.0; extra == 'gui'"])
def test_migrated_core_dependency_is_required(tmp_path: Path, dependency: str) -> None:
    synthetic_wheel(tmp_path, "caddforge-qm", dependencies=(dependency,))
    with pytest.raises(ValueError, match="migrated core"):
        checks.check_wheels(tmp_path)


@pytest.mark.parametrize("dependency", [
    "caddforge-core>=0.21.0", "caddforge-core>=0.24.0", "caddforge-core~=0.24.0",
])
def test_newer_core_minimum_is_accepted(tmp_path: Path, dependency: str) -> None:
    """Plugins may require APIs added after the initial ownership migration."""
    synthetic_wheel(tmp_path, "caddforge-qm", dependencies=(dependency,))
    checks.check_wheels(tmp_path, public=True)


def test_public_gate_rejects_git_dependencies(tmp_path: Path) -> None:
    synthetic_wheel(tmp_path, "caddforge-qm", dependencies=("caddforge-core>=0.21.0", "example @ git+https://example.org/source.git"))
    with pytest.raises(ValueError, match="direct URL"):
        checks.check_wheels(tmp_path, public=True)


def test_public_gate_rejects_unresolved_license(tmp_path: Path) -> None:
    synthetic_wheel(tmp_path, "caddforge-qm", dependencies=("caddforge-core>=0.21.0",), license_text="Proprietary")
    with pytest.raises(ValueError, match="licensing review"):
        checks.check_wheels(tmp_path, public=True)


def test_complete_check_requires_component_wheels(bundle_wheel: Path) -> None:
    with pytest.raises(ValueError, match="missing public components"):
        checks.check_wheels(bundle_wheel.parent, complete=True)


@pytest.mark.parametrize("missing_asset", ["index.html", "search/search_index.json"])
def test_rejects_docs_without_packaged_assets(tmp_path: Path, missing_asset: str) -> None:
    assets = ("index.html", "search/search_index.json")
    synthetic_wheel(
        tmp_path, "caddforge-docs", dependencies=("caddforge-core>=0.21.0",),
        files=tuple(f"caddforge_docs/site/{asset}" for asset in assets if asset != missing_asset),
        entry_points="[caddforge.cli_commands]\ndocs = caddforge_docs.cli:docs\n",
    )
    with pytest.raises(ValueError, match="built site or search index"):
        checks.check_wheels(tmp_path)


@pytest.mark.parametrize("target", ["", "wrong_package.cli:docs", "caddforge_docs.cli:docs"])
def test_checks_docs_command_registration(tmp_path: Path, target: str) -> None:
    synthetic_wheel(
        tmp_path, "caddforge-docs", dependencies=("caddforge-core>=0.21.0",),
        files=("caddforge_docs/site/index.html", "caddforge_docs/site/search/search_index.json"),
        entry_points=f"[caddforge.cli_commands]\ndocs = {target}\n" if target else "",
    )
    if target == "caddforge_docs.cli:docs":
        checks.check_wheels(tmp_path)
    else:
        with pytest.raises(ValueError, match="register the caddforge docs command"):
            checks.check_wheels(tmp_path)
