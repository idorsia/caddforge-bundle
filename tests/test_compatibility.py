"""Exercise resolver evidence independently of optional scientific dependencies."""

from pathlib import Path
import importlib.util

import pytest

spec = importlib.util.spec_from_file_location(
    "compatibility", Path(__file__).resolve().parents[1] / "scripts/compatibility.py"
)
assert spec and spec.loader
compatibility = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compatibility)


def report(*names):
    pins = compatibility.components()
    return {
        "install": [
            {
                "metadata": {
                    "name": name,
                    "version": next(iter(pins[name].specifier)).version,
                },
                "download_info": {
                    "url": "https://example.invalid/wheels/" + name + ".whl?not-public",
                    "archive_info": {"hashes": {"sha256": "1" * 64}},
                },
            }
            for name in names
        ]
    }


def test_incompatible_or_unverified_profile():
    for change in ("version", "digest", "private", "duplicate"):
        data = report("caddforge-core")
        item = data["install"][0]
        if change == "version":
            item["metadata"]["version"] = "0.0.0"
        elif change == "private":
            item["metadata"]["name"] = "caddforge-idorsia"
        elif change == "digest":
            item["download_info"]["archive_info"]["hashes"]["sha256"] = "missing"
        else:
            data["install"].append(item)
        with pytest.raises(ValueError):
            compatibility.artifacts(data, compatibility.components())


def test_md_requires_transitive_plugins(monkeypatch):
    monkeypatch.setattr(compatibility.metadata, "requires", lambda name: [])
    data = report("caddforge-md", "caddforge-core", "caddforge-gui")
    with pytest.raises(ValueError, match="Incomplete"):
        compatibility.generate(data, "caddforge-md")
    data["install"].extend(
        report("caddforge-descriptors", "caddforge-docking")["install"]
    )
    versions = {
        row["metadata"]["name"]: row["metadata"]["version"] for row in data["install"]
    }
    monkeypatch.setattr(compatibility.metadata, "version", versions.__getitem__)
    monkeypatch.setattr(compatibility, "host_report", lambda files: {"protocol": None})
    output = compatibility.generate(data, "caddforge-md")
    assert output["other_combinations"] == "unknown"
    assert output["artifacts"]["caddforge-md"]["filename"] == "caddforge-md.whl"
    assert "not-public" not in repr(output)
    assert "caddforge" not in output["artifacts"]


def test_selective_rejects_omitted_provider_or_unrelated_packages(monkeypatch):
    monkeypatch.setattr(compatibility.metadata, "requires", lambda name: [])
    for extras in [(), ("caddforge-gui", "caddforge-docking")]:
        with pytest.raises(ValueError, match="non-isolated"):
            compatibility.generate(
                report("caddforge-core", "caddforge-fep", *extras), "caddforge-fep"
            )


def test_transitive_registration_does_not_qualify_requested_plugin():
    with pytest.raises(ValueError, match="caddforge-md"):
        compatibility.verify_providers(
            dict.fromkeys(
                ["caddforge-md", "caddforge-descriptors", "caddforge-docking"]
            ),
            {"caddforge-docking", "caddforge-descriptors"},
        )


def test_base_only_and_workbench_capabilities():
    setup = {"required": [], "optional": []}
    tool = {"spec": {"setup": setup}}
    assert compatibility.service_ready(tool)
    for key, name in [("required", "editor.v1"), ("optional", "workbench.v1")]:
        setup[key] = [name]
        assert not compatibility.service_ready(tool)
        setup[key] = []


@pytest.mark.parametrize("expanded", [False, True])
def test_external_probe_negotiates_optional_operations(tmp_path, monkeypatch, expanded):
    module = importlib.util.spec_from_file_location(
        "host_probe", Path(__file__).resolve().parents[1] / "scripts/host_probe.py"
    )
    client = importlib.util.module_from_spec(module)
    module.loader.exec_module(client)
    features = ["catalog", "review", "submit", "lookup", "results"]
    if expanded:
        features.extend(["pipeline.v1", "slurm.v1"])
    replies = {
        "hello": {"capabilities": features},
        "catalog": {
            "diagnostics": [],
            "tools": [
                {
                    "id": "md/plain-md",
                    "blockers": {"setup": ["missing:workbench.v1"]},
                    "outputs": [{"result_path_key": "host_simulation"}],
                }
            ],
        },
    }
    if expanded:
        replies.update(
            {
                "pipeline.capabilities": {"scatter": False},
                "readiness": {"status": "blocked"},
            }
        )
    monkeypatch.setattr(client, "call", lambda root, method, **params: replies[method])
    report = client.probe(tmp_path)
    assert report["scheduler"] == replies.get("readiness")
    assert report["graph"] == replies.get("pipeline.capabilities")
    assert report["tools"]["md/plain-md"]["outputs"] == ["host_simulation"]
    assert report["tools"]["md/plain-md"]["blockers"]["setup"]
    assert report["engines"] == "unverified"
    replies["catalog"]["diagnostics"].append("failed discovery")
    with pytest.raises(ValueError):
        client.probe(tmp_path)
