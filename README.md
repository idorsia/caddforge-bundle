# CADDForge Toolbox

`caddforge==0.32.0` installs the complete public CADDForge toolbox. This is a
metadata-only distribution: `caddforge-core` owns the `caddforge` Python package
and CLI. Component versions evolve independently, and the `0.x` series permits
API changes before a future stable 1.0 release.

## Installation

Provision recommended conda-managed scientific runtimes first, then install:

```bash
python -m pip install caddforge==0.32.0
python -m pip check
caddforge list-tools
caddforge docs
```

The bundle enables descriptors, docking, FEP and MD GUI integrations, MD
minimization and GaMD, ANNalog and the ML UI and the built offline documentation
viewer. It excludes authoring/test extras and the separately installed private
plugin. External scientific engines, OpenFE/OpenFF/AmberTools environments,
Java 21+, model weights, GPU drivers and Slurm remain separate prerequisites.
Release CI targets Linux on Python 3.10 and 3.12.

For a smaller installation, install `caddforge-core` or an individual plugin.
Add `caddforge-docs` separately to enable `caddforge docs`. The docs viewer needs
no checkout, documentation build tools or internet connection. It supports
`--host`, `--port` and `--no-browser`.

## Selective release index v1

Starting with 0.32.0, release tags attach one JSON file per tested installation to the
[GitHub release](https://github.com/idorsia/caddforge-bundle/releases)
after PyPI publication. Older tags may have no index. Branch and PR artifacts
are test evidence only. The existing bundle and compatibility reports remain
available independently.

### Discover and verify an update

1. Fetch all pages of `https://api.github.com/repos/idorsia/caddforge-bundle/releases`
   over authenticated HTTPS. Ignore drafts and prereleases. Consider stable
   `v<release>` tags in descending PEP 440 order. Resolve each Git tag through
   the repository API to its commit, peeling annotated tags. Look for
   `index-v1-ubuntu-24.04-x86_64-cpython-3.12-<selection>.json` in that release's
   uploaded assets. Require a unique match and a GitHub asset `digest` of
   `sha256:<64 lowercase hex digits>`. Reject missing or conflicting evidence.
2. Trust the fixed repository, its release maintainers and GitHub's API over
   TLS. Compare the downloaded bytes with that independent digest before parsing.
   This does not protect against repository or GitHub compromise. Persist the
   verified digest and commit per tag and asset outside the download cache.
   Reject replacement bytes for an accepted identity. Enforce a minimum release
   from the client and its highest accepted version for the selection. Never
   silently downgrade on failure. Retain previous verified locks, archives and
   environments for explicit rollback and active jobs. Offline verification
   requires the previously trusted record and cannot discover revocations.
3. Check `schema` 1, `release`, `revision`, `target`, `selection` and the inclusive
   `host` major and minor range against the client. The only qualified target is
   Ubuntu 24.04 x86_64 with CPython 3.12. The `python` field records the tested
   patch. Check the exact `lock.caddforge-core.version` against client policy.
   Pick the newest compatible release. Fail closed on malformed documents,
   integrity errors or unsupported profiles. Never union independently resolved locks.

Selections are `datascience`, `descriptors`, `docking`, `fep`, `md`, `ml`, `qm`,
`docking-md-fep` and `md-openmm`. The last selects the OpenMM engine profile
with MD extras `minimize` and `gamd`. Base selections have a null `engine_profile`.
Dependencies may themselves require engine packages. For example, FEP may
pull in OpenMM through PDBFixer. `requested` lists stable distribution IDs.
The `lock` maps normalized distribution names to exact versions, public PyPI
archive URLs and SHA-256 hashes. Scientific plugins also have a friendly
`title` and `requires` listing direct default CADDForge component dependencies.
Core, GUI and transitive plugins are automatic. MD pulls in Descriptors and Docking.

### Offline replay

CI resolves with pip ignoring installed packages under the bundle constraints,
verifies all downloads and replays each lock with index access disabled.
It checks installed versions, `pip check` and representative Host descriptors.
`qualification: installed` and `engine_qualification: unknown` leave execution
readiness to the target. Check external tools such as GNINA, OpenFE, Java,
driver and accelerator availability separately.

For [Neistra #377](https://github.com/ManuelSe/Neistra/issues/377), this is
a Python layer over a managed interpreter. Its adapter must provision the base
and support local builds before activation. The legacy Conda/wheel manifest
cannot consume this format directly. Provision pip and a C/C++ toolchain with
Python headers. Some inputs including ParmEd and PLUMED are source archives.
The lock fixes their inputs and Python build tools. Native builds depend on
the system toolchain and need not produce byte-identical wheels. Run builds
without credentials, with network disabled and in a disposable environment.

Use the trusted client copy of `scripts/release_index.py` with `packaging`
installed. After `verify` succeeds, mirror each lock URL to its original
basename in a dedicated empty directory. Transfer that directory, index and
separately trusted coordinates to the offline host. The example uses Host 1.0
and a fresh target venv with only pip. Supply the verified values from above
and the local client policy, with the digest stripped of its prefix.

```bash
set -e
python scripts/release_index.py "$index" "$archives" --sha256 "$digest" \
  --release "$release" --revision "$commit" --selection "$selection" \
  --target ubuntu-24.04-x86_64-cpython-3.12 --floor "$minimum" --core "$core"
python3.12 -m venv runtime
for file in build install; do
  runtime/bin/python -m pip --isolated install --no-cache-dir --no-index \
    --find-links "$archives" --no-build-isolation --require-hashes -r "$archives/$file.txt"
done
runtime/bin/python -m pip check
```

Recheck the installed Host and requested operations before switching environments.
Keep local activation, permissions and job continuity in the client.

## Component set

The exact contract is `project.dependencies` in `pyproject.toml`.

| Component | Version | Enabled extras |
| --- | --- | --- |
| Core | `0.28.1` | None |
| GUI | `0.12.0` | None |
| Descriptors | `0.15.0` | `gui` |
| Docking | `0.9.0` | `gui` |
| MD | `0.17.0` | `gui`, `minimize`, `gamd` |
| FEP | `0.13.0` | `gui` |
| Docs | `0.11.0` | None |
| Data science | `0.6.0` | None |
| ML | `0.6.0` | `annalog`, `ui` |
| QM | `0.4.0` | None |

### Changes in 0.32.0

The [selective release index](#selective-release-index-v1) adds verified
installation locks for seven individual plugins, combined Docking/MD/FEP and
MD with the OpenMM profile. Docs 0.11.0 explains how to select and verify a
lock. All other component pins and extras are unchanged.

### Changes in 0.31.0

Core 0.28.1 adds Host monitoring, scheduler submission and pipeline recovery.
MD 0.17.0 and FEP 0.13.0 expose molecular handoffs and ABFE diagnostics.
Docs 0.10.0 includes the corresponding client and deployment guidance.

### Changes in 0.30.0

Core supplies Host API v1. The GUI adds Workbench services and the scientific
plugins declare supported operations, runtime requirements and result contracts.
The release also updates trajectory clocks, GaMD preparation and ABFE sampling.
Install Cofoldia separately with `python -m pip install caddforge-structure==0.1.0`.
Its engine packs and databases require separate provisioning.

## Migration from the old core distribution

Prefer a fresh environment. The former `caddforge` distribution owned core files;
remove it before installing the metadata-only bundle and renamed core:

```bash
python -m pip uninstall caddforge
python -m pip install caddforge==0.32.0
python -m pip check
caddforge list-tools
```

For a minimal installation, install `caddforge-core` and upgrade each retained
plugin. Old plugins depended on the legacy bundle name; keep them in their original
environments. If old and renamed core distributions already overlap, uninstall the
old distribution and force-reinstall `caddforge-core` afterwards. Upgrade private
plugins separately.

Imports, commands, registries, historical results and entry-point groups retain
names. `importlib.metadata.version("caddforge-core")` reports the runtime;
`version("caddforge")` reports the optional bundle. Uninstalling the new bundle
leaves its dependencies installed.

## Build and validation

Use a separate build environment for sibling checkouts:

```bash
python -m pip install build hatchling hatch-vcs packaging pytest twine
python -m pip install -r ../caddforge-docs/requirements.txt
python scripts/build_workspace.py --outdir /tmp/caddforge-candidates
python scripts/check_wheels.py /tmp/caddforge-candidates --complete --public
python -m twine check /tmp/caddforge-candidates/*
```

Local candidates use the bundle pins. Explicitly versioned sources build that
version without a tag; unchanged VCS-versioned components use a temporary build
override. These candidates are validation artifacts. Publication builds run on
matching annotated release tags and validate wheel/source metadata.

The metadata checker verifies exact pins, user-facing extras, public dependencies,
core file/CLI ownership, GUI assets and packaged docs. It rejects private packages
and direct URL dependencies. For clean public-index validation, install the bundle
wheel without `--find-links`, then run:

```bash
python -m pip check
python scripts/check_install.py
```

A complete installation must resolve all dependencies; `--no-deps` is insufficient.
GitHub Actions tests installed wheels on Python 3.10/3.12, runs ownership migration
against the exact pinned public core wheel, and requires complete public-index
installation on branch pushes and before publishing. The full-install job frees unused runner SDKs,
disables pip caches and reports disk/inode usage. Migration and full-install gates
remain mandatory. A manual `release.yml` run with `full_install: true` also runs
the complete installation job.

## Release workflow

Prepare all versions, dependency floors, documentation and pins before pushing.
Derive the release order from runtime, optional and validation dependencies.
For each repository, push `main` with
`--no-follow-tags`, wait for branch CI on the reviewed commit, create its matching
annotated tag on that commit, and push only that tag. Wait for publication before
moving to the next repository. Tag creation requires no source edits. Preserve
historical tags; avoid pushing all local tags.

Only pushed matching `v*` tags publish through PyPI Trusted Publishing after
required checks. Branch/PR/manual runs never publish. Configure the PyPI project,
GitHub owner `idorsia`, repository, workflow `release.yml` and environment `pypi`
before tag publication. The bundle's PyPI project is `caddforge` and its repository
is `caddforge-bundle`. These account settings are external to repository workflows.
See the documentation [version matrix](https://github.com/idorsia/caddforge-docs/blob/main/docs/plugins/version-matrix.md)
for the component contract and release sequence.

## Compatibility reports

The CI workflow produces a schema 1 `compatibility.json` per installation.
Download it from the matching workflow run as
`compatibility-bundle-3.10`, `compatibility-bundle-3.12` or
`compatibility-<plugin>-3.12`. Keep the release commit and workflow run
with the report. Workflow artifacts expire under repository retention
settings. Preserve release reports alongside distribution archives.

- `profile` identifies the installation tested. Selective jobs install
  one requested plugin and the Workbench provider, with normal resolver
  dependencies. MD also needs Descriptors and Docking. The full jobs
  install the bundle with its declared runtime extras.
- `bundle_requirements` records the release matrix. `artifacts` records
  versions, filenames and SHA-256 values for resolved matrix packages.
  Verify the chosen archive before installing. These references do not
  lock third-party dependencies or authenticate an untrusted report.
- `platform` records OS, architecture and Python. `qualification` covers
  installation. Other combinations and external engines remain unknown.
  `host.protocol` gives the supported major and inclusive minor range.
  A null protocol identifies a legacy installation without Host support.
- `host.tools` records the provider, Workbench status, declared target
  requirements, operation blockers and which descriptors were checked.
  The report checks a representative public batch tool per scientific
  distribution. Full Host checks also install two versions of a new
  fixture plugin against one client. Never use report membership or a
  bundle pin as a tool allowlist. Negotiate with the installed runtime,
  check the actual operation and recheck readiness on its execution target.

From this source tree in a fresh Python 3.12 environment, reproduce a
selective check with the following commands. Both selective and full
installation reports require Host support in the resolved public versions.
Check provider readiness during negotiation before using an optional operation.

```bash
python -m pip install packaging
python scripts/compatibility.py bundle --constraints > pins.txt
python -m pip install --report install.json -c pins.txt caddforge-fep caddforge-gui
python -m pip check
python scripts/compatibility.py caddforge-fep > compatibility.json
```

### Host lifecycle qualification

Run the same external client in each clean environment before and after
installing the candidate wheels. It uses the Python standard library and
the Host 1.0 handshake. It records unsupported graph or scheduler capabilities
as null and preserves individual setup and result blockers.

```bash
python -m pip check
python scripts/host_probe.py > before.json
python -m pip install --force-reinstall --no-deps /path/to/candidates/*.whl
python -m pip check
python scripts/host_probe.py > after.json
```

Use a directory containing the coordinated Core, MD and FEP wheels for a selective install.
For the full upgrade include Docs and the metadata-only bundle too.
Keep the resolver report and wheel hashes alongside both probes. A local
build can have the same metadata version as a public release. Never present
an overlay as a published upgrade.

| Linux x86_64, CPython 3.12.16 | Published baseline | Development overlay |
| --- | --- | --- |
| Selective | Core 0.27.0, MD 0.16.0 and FEP 0.12.0 without GUI | Host 1.0 discovery with grouped files, producer review, monitor, packs, Slurm and file graphs. ABFE setup requires Workbench. |
| Complete | caddforge 0.30.0 | Same protocol additions with Workbench available. |

Candidate sources are [Core #32](https://github.com/idorsia/caddforge-core/pull/32),
[MD #21](https://github.com/idorsia/caddforge-md/pull/21) and
[FEP #12](https://github.com/idorsia/caddforge-fep/pull/12).
To replay the cross-package checks install pytest and run these selections
from the parent of the three matching source checkouts. Use the installed
wheels for all runtime imports.

```bash
python -m pytest -q \
  caddforge-core/tests/test_host_scheduler.py::test_scheduler \
  caddforge-core/tests/test_host_scheduler.py::test_failed_stage_and_queued_resume \
  caddforge-md/tests/test_host_recorded.py::test_minimization_warning \
  'caddforge-md/tests/test_host_recorded.py::test_production_clock[plain-md]' \
  caddforge-fep/tests/test_host_uncertainty.py::test_host_abfe_replay
```

The scheduler uses temporary commands and a forwarding interpreter. The
scientific fixtures exercise recorded outputs, including incomplete and failed
estimates. Live scheduler execution, cache relocation on production workers,
GPU sampling, other Python and platform combinations and a published package
upgrade remain unverified. Track publication in [bundle #6](https://github.com/idorsia/caddforge-bundle/issues/6).
