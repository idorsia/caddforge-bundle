"""Smoke-test the complete installed bundle without running external engines."""

from __future__ import annotations

from importlib import metadata, resources
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def main() -> None:
    """Check installed versions, tools, templates, GUI assets, and documentation."""
    from caddforge.gui import discover_gui_extensions
    from caddforge.plugins import discover_tools
    import caddforge_gui.app  # noqa: F401

    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)["project"]
    if metadata.version("caddforge") != project["version"]:
        raise RuntimeError("Installed bundle differs from the release specification")
    expected = set()
    expected_gui = set()
    for item in project["dependencies"]:
        requirement = Requirement(item)
        distribution = metadata.distribution(requirement.name)
        if distribution.version not in requirement.specifier:
            raise RuntimeError(f"Installed component does not match {requirement}")
        for entry in distribution.entry_points:
            if entry.group == "caddforge.tools":
                plugin = entry.load()()
                expected.add((plugin.section, plugin.name))
            if entry.group == "caddforge.gui_extensions":
                expected_gui.add(entry.load()().plugin_id)
    for distribution in metadata.distributions():
        name = canonicalize_name(distribution.metadata["Name"])
        if name == "caddforge-idorsia":
            raise RuntimeError("Private plugin found in the public installation environment")
        for item in distribution.requires or []:
            if canonicalize_name(Requirement(item).name) == "caddforge-idorsia":
                raise RuntimeError(f"Private dependency found in installed {name}")
    tools = discover_tools()
    actual = {(section, name) for section, entries in tools.items() for name in entries}
    if actual != expected:
        raise RuntimeError(f"Tool discovery mismatch: expected {expected}, found {actual}")
    subprocess.run(["caddforge", "--help"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["caddforge", "list-tools"], check=True)
    for section, name in sorted(expected):
        subprocess.run(["caddforge", "show-config", section, name], check=True, stdout=subprocess.DEVNULL)
    actual_gui = {entry.plugin_id for entry in discover_gui_extensions()}
    if actual_gui != expected_gui:
        raise RuntimeError(f"GUI discovery mismatch: expected {expected_gui}, found {actual_gui}")
    static = resources.files("caddforge_gui").joinpath("static")
    if not static.joinpath("index.html").is_file():
        raise RuntimeError("Installed GUI is missing its built frontend")
    check_documentation()
    check_local_workflow()
    print(f"Validated {len(expected)} public tools, {len(expected_gui)} GUI extensions, and installed docs on {sys.version.split()[0]}.")


def check_documentation() -> None:
    """Verify the installed viewer's command registration and packaged assets."""
    entries = metadata.distribution("caddforge-docs").entry_points
    if not any(
        entry.group == "caddforge.cli_commands"
        and entry.name == "docs"
        and entry.value == "caddforge_docs.cli:docs"
        for entry in entries
    ):
        raise RuntimeError("Installed docs do not register the caddforge docs command")
    site = resources.files("caddforge_docs").joinpath("site")
    if not site.joinpath("index.html").is_file() or not site.joinpath("search/search_index.json").is_file():
        raise RuntimeError("Installed docs are missing the built site or search index")
    subprocess.run(["caddforge", "docs", "--help"], check=True, stdout=subprocess.DEVNULL)


def check_local_workflow() -> None:
    """Verify backend execution, registry persistence, and historical result loading."""
    from datetime import datetime
    from caddforge.config import BaseConfig
    from caddforge.core import Job, JobStatus, Result, Workflow
    from caddforge.core.execution import load_result_for_job, submit_workflow
    from caddforge.core.job_registry import get_job
    from caddforge.core.runtime_context import RuntimeContext

    with TemporaryDirectory(prefix="caddforge-install-smoke-") as directory:
        root = Path(directory)
        config = BaseConfig(backend="local", run_directory=root / "runs", registry_path=root / "registry.sqlite")

        class SmokeWorkflow(Workflow):
            tool_name = "packaging-smoke"

            def prepare_job(self) -> Job:
                return Job(
                    id="packaging-smoke", tool_name=self.tool_name, backend="local",
                    run_directory=root / "runs", created_at=datetime.now().astimezone(),
                )

            def run(self, job: Job, context: RuntimeContext | None = None) -> Result:
                return Result(job.id, self.tool_name, JobStatus.COMPLETED, metrics={"ran": 1})

        job = submit_workflow(SmokeWorkflow(), config, backend_name="local")
        result = load_result_for_job(job)
        if result is None or result.status != JobStatus.COMPLETED or result.metrics.get("ran") != 1:
            raise RuntimeError("Local smoke workflow failed to persist a completed result")
        if get_job(job.id, registry_path=config.registry_path) is None:
            raise RuntimeError("Local smoke workflow is missing from the job registry")


if __name__ == "__main__":
    main()
