"""Frozen external probe of Host v1 capabilities across package upgrades."""

from __future__ import annotations

import json
import os
import platform
import struct
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory


def call(root: Path, method: str, **params: object) -> dict:
    messages = [
        {
            "id": "h",
            "method": "hello",
            "params": {"protocol": [1, 0], "required": ["catalog"]},
        },
        {"id": "op", "method": method, "params": params},
    ]
    frames = [json.dumps(m).encode() for m in messages]
    response = subprocess.run(
        [sys.executable, "-m", "caddforge.host"],
        env=dict(os.environ, CADDFORGE_HOST_ROOT=str(root)),
        input=b"".join(struct.pack(">I", len(f)) + f for f in frames),
        capture_output=True,
        timeout=120,
        check=True,
    )
    data = response.stdout
    for message in messages:
        size = struct.unpack(">I", data[:4])[0]
        reply = json.loads(data[4 : 4 + size])
        if reply["id"] != message["id"] or "error" in reply:
            raise ValueError(reply)
        data = data[4 + size :]
    return reply["result"]


def probe(root: Path) -> dict:
    hello = call(root, "hello", protocol=[1, 0])
    features = hello["capabilities"]
    tools = call(root, "catalog")
    if (
        not {"catalog", "review", "submit", "lookup", "results"}.issubset(features)
        or tools["diagnostics"]
    ):
        raise ValueError("Incomplete installation")
    return dict(
        platform=platform.system(),
        architecture=platform.machine(),
        python=platform.python_version(),
        versions={
            d.name: d.version
            for d in metadata.distributions()
            if d.name.startswith("caddforge")
        },
        capabilities=features,
        graph=call(root, "pipeline.capabilities")
        if "pipeline.v1" in features
        else None,
        scheduler=call(root, "readiness", target="login")
        if "slurm.v1" in features
        else None,
        tools={
            t["id"]: dict(
                blockers=t["blockers"],
                outputs=[p["result_path_key"] for p in t["outputs"]],
            )
            for t in tools["tools"]
            if t["id"].startswith(("md/", "fep/"))
        },
        engines="unverified",
    )


if __name__ == "__main__":
    with TemporaryDirectory() as root:
        print(json.dumps(probe(Path(root) / "host"), sort_keys=True, indent=2))
