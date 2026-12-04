"""Exercise real pip file ownership through the legacy-core migration."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import venv

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
BUNDLE_VERSION = PROJECT["version"]
CORE_REQUIREMENT = next(
    dependency for dependency in PROJECT["dependencies"]
    if dependency.startswith("caddforge-core==")
)
CORE_VERSION = CORE_REQUIREMENT.split("==")[1]


def test_legacy_migration_and_bundle_uninstall(tmp_path: Path) -> None:
    """Check the candidate bundle with the exact core wheel it pins."""
    legacy = tmp_path / "legacy"
    package = legacy / "src" / "caddforge"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("LEGACY_FIXTURE = True\n", encoding="utf-8")
    (legacy / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n'
        '[project]\nname = "caddforge"\nversion = "0.20.0"\nrequires-python = ">=3.10"\n'
        '[tool.hatch.build.targets.wheel]\npackages = ["src/caddforge"]\n',
        encoding="utf-8",
    )
    wheels = tmp_path / "wheels"
    candidate = os.environ.get("CADD_FORGE_CANDIDATE_CORE_WHEEL")
    if candidate:
        wheels.mkdir()
        shutil.copy2(candidate, wheels)
    else:
        subprocess.run(
            [sys.executable, "-m", "pip", "--isolated", "download", "--index-url",
             "https://pypi.org/simple", "--only-binary=:all:", "--no-deps",
             "--dest", str(wheels), CORE_REQUIREMENT],
            check=True, capture_output=True, text=True,
        )
    core_wheel, = wheels.glob("caddforge_core-*.whl")
    for source in (legacy, ROOT):
        subprocess.run(
            [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(wheels), str(source)],
            check=True, capture_output=True, text=True,
        )
    environment = tmp_path / "environment"
    venv.EnvBuilder(with_pip=True, symlinks=True).create(environment)
    python = environment / "bin/python"
    cli = environment / "bin/caddforge"
    process_env = os.environ.copy()
    process_env.pop("PYTHONPATH", None)

    def run(*args: str) -> None:
        subprocess.run([str(python), *args], env=process_env, check=True, capture_output=True, text=True)

    run("-m", "pip", "install", "--no-index", "--no-deps", "--ignore-installed", str(wheels / "caddforge-0.20.0-py3-none-any.whl"))
    run("-c", "import caddforge, sys; from pathlib import Path; assert caddforge.LEGACY_FIXTURE; assert Path(caddforge.__file__).is_relative_to(Path(sys.prefix))")
    historical = tmp_path / "result.json"
    historical.write_text(json.dumps({
        "job_id": "old-job", "tool_name": "dummy", "status": "COMPLETED",
        "metrics": {}, "paths": {},
        "extra": {"software": {"packages": {"caddforge": "0.20.0"}}},
    }), encoding="utf-8")
    run("-m", "pip", "uninstall", "--yes", "caddforge")
    run("-m", "pip", "--isolated", "install", "--index-url", "https://pypi.org/simple", str(core_wheel))
    run("-m", "pip", "install", "--no-index", "--no-deps", str(wheels / f"caddforge-{BUNDLE_VERSION}-py3-none-any.whl"))
    run("-c", f"from importlib.metadata import version; assert version('caddforge-core') == {CORE_VERSION!r}; assert version('caddforge') == {BUNDLE_VERSION!r}")
    run("-m", "pip", "uninstall", "--yes", "caddforge")
    run("-c", f"import caddforge, sys; from pathlib import Path; from importlib.metadata import version; assert Path(caddforge.__file__).is_relative_to(Path(sys.prefix)); assert version('caddforge-core') == {CORE_VERSION!r}; assert not hasattr(caddforge, 'LEGACY_FIXTURE')")
    subprocess.run([str(cli), "--help"], env=process_env, check=True, capture_output=True)
    run("-c", f"import json; from pathlib import Path; from caddforge.core import Result; result = Result.from_dict(json.loads(Path({str(historical)!r}).read_text())); assert result.job_id == 'old-job'; assert result.extra['software']['packages']['caddforge'] == '0.20.0'")
