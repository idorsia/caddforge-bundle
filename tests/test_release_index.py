"""Consumer contract tests independent of the public package index."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def scripts(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import qualify_selection
    import release_index

    return qualify_selection, release_index


def fixture(scripts: Any, directory: Path, selection: str) -> dict[str, Any]:
    producer, index = scripts
    names = [*index.BUILD, "caddforge-core", "caddforge-gui", "third-party"]
    names.extend("caddforge-" + name for name in index.SELECTIONS[selection])
    if selection == "md-openmm":
        names.append("openmm")
    if "caddforge-md" in names:
        names.extend(["caddforge-descriptors", "caddforge-docking"])
    rows = []
    for name in sorted(set(names)):
        filename = name.replace("-", "_") + "-1.0-py3-none-any.whl"
        path = directory / filename
        path.write_text(name)
        deps = ["caddforge-core>=1"]
        if name == "caddforge-md":
            deps.extend(["caddforge-descriptors", "caddforge-docking"])
        rows.append(
            dict(
                metadata=dict(name=name, version="1.0", requires_dist=deps),
                download_info=dict(
                    url="https://files.pythonhosted.org/packages/aa/" + filename,
                    archive_info={"hashes": {"sha256": index.digest(path)}},
                ),
            )
        )
    return dict(
        schema=1,
        release="2.0",
        revision="a" * 40,
        selection=selection,
        requested=["caddforge-" + name for name in index.SELECTIONS[selection]],
        target=index.TARGET,
        python="3.12.9",
        host=dict(major=1, minimum_minor=0, maximum_minor=2),
        engine_profile=(
            {"id": "openmm", "extras": ["minimize", "gamd"]}
            if selection == "md-openmm"
            else None
        ),
        qualification="installed",
        engine_qualification="unknown",
        lock=producer.make_lock({"install": rows}),
    )


def consume(index: Any, data: dict[str, Any], **changes: Any) -> dict[str, Any]:
    raw = json.dumps(data).encode()
    policy = dict(
        sha256=hashlib.sha256(raw).hexdigest(),
        release="2.0",
        revision="a" * 40,
        selection=data["selection"],
        target=index.TARGET,
        floor="2.0",
        core="1.0",
        host=(1, 0),
    )
    return index.verify(raw, **(policy | changes))


@pytest.mark.parametrize(
    "selection", ["docking", "md", "fep", "docking-md-fep", "md-openmm"]
)
def test_offline_lock(scripts: Any, tmp_path: Path, selection: str) -> None:
    _, index = scripts
    data = consume(index, fixture(scripts, tmp_path, selection))
    lock = data["lock"]
    if selection.startswith("md"):
        assert "caddforge-docking" in lock["caddforge-md"]["requires"]
        assert lock["caddforge-md"]["title"] == "Molecular Dynamics"
    index.requirements(lock, tmp_path)
    assert len((tmp_path / "install.txt").read_text().splitlines()) == len(lock)
    assert "third-party==1.0 --hash=sha256:" in (tmp_path / "install.txt").read_text()
    next(tmp_path.glob("third_party*.whl")).write_bytes(b"tamper")
    with pytest.raises(ValueError, match="Corrupt"):
        index.requirements(lock, tmp_path)


@pytest.mark.parametrize(
    "policy",
    [
        {"release": "1.9"},
        {"floor": "2.1"},
        {"target": "windows"},
        {"core": "1.1"},
        {"host": (1, 3)},
        {"host": (2, 0)},
        {"selection": "fep"},
        {"revision": "b" * 40},
    ],
)
def test_policy(scripts: Any, tmp_path: Path, policy: dict[str, Any]) -> None:
    _, index = scripts
    with pytest.raises(ValueError, match="stale"):
        consume(index, fixture(scripts, tmp_path, "md"), **policy)


def test_tamper_and_invalid_metadata(scripts: Any, tmp_path: Path) -> None:
    _, index = scripts
    data = fixture(scripts, tmp_path, "md")
    trusted = hashlib.sha256(json.dumps(data).encode()).hexdigest()
    data["lock"]["third-party"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digest"):
        consume(index, data, sha256=trusted)
    data["lock"]["third-party"]["url"] = "https://example.invalid/a.whl"
    with pytest.raises(ValueError, match="location"):
        consume(index, data)
    del data["lock"]["third-party"]
    del data["lock"]["caddforge-docking"]
    with pytest.raises(ValueError, match="dependencies"):
        consume(index, data)


def test_malformed_trusted_index(scripts: Any, tmp_path: Path) -> None:
    """A matching release digest cannot make malformed producer output usable."""
    _, index = scripts
    data = fixture(scripts, tmp_path, "fep")
    with pytest.raises(ValueError):
        consume(index, dict(data, schema=True))
    with pytest.raises(ValueError):
        consume(index, dict(data, host=dict(data["host"], major=True)))
    raw = b'{"schema":666,' + json.dumps(data).encode()[1:]
    with pytest.raises(ValueError, match="Duplicate"):
        index.verify(
            raw,
            sha256=hashlib.sha256(raw).hexdigest(),
            release="2.0",
            revision="a" * 40,
            selection="fep",
            target=index.TARGET,
            floor="2.0",
            core="1.0",
            host=(1, 0),
        )
    core = data["lock"]["caddforge-core"]
    url = core["url"]
    for tag in ("cp310-cp310-win_amd64", "cp312-cp312-manylinux_2_40_x86_64"):
        core["url"] = url.replace("py3-none-any", tag)
        with pytest.raises(ValueError, match="wheel tags"):
            consume(index, data)
    core["url"] = url.replace("py3-none-any", "cp310-abi3-manylinux2014_x86_64")
    consume(index, data)
