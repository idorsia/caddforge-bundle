"""Build local migration candidates at the bundle's pinned component versions.

These version overrides are for local validation, not publication. Explicitly versioned releases use their declared version unchanged. Publication
builds validate that version against the corresponding annotated release tag.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from packaging.requirements import Requirement


def main() -> None:
    """Build public component wheels and sdists without installing them."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()
    bundle = Path(__file__).resolve().parents[1]
    with (bundle / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    output = args.outdir.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error("Use an empty output directory to avoid mixing release candidates.")
    for dependency in project["dependencies"]:
        requirement = Requirement(dependency)
        version = next(iter(requirement.specifier)).version
        source = args.workspace.resolve() / requirement.name
        if not (source / "pyproject.toml").is_file():
            parser.error(f"Missing component source: {source}")
        env = os.environ.copy()
        env["SETUPTOOLS_SCM_PRETEND_VERSION"] = version
        subprocess.run(
            [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output), str(source)],
            env=env, check=True,
        )
    subprocess.run(
        [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output), str(bundle)],
        check=True,
    )


if __name__ == "__main__":
    main()
