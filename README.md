# CADDForge Toolbox

`caddforge==0.31.0` installs the complete public CADDForge toolbox. This is a
metadata-only distribution: `caddforge-core` owns the `caddforge` Python package
and CLI. Component versions evolve independently, and the `0.x` series permits
API changes before a future stable 1.0 release.

## Installation

Provision recommended conda-managed scientific runtimes first, then install:

```bash
python -m pip install caddforge==0.31.0
python -m pip check
caddforge list-tools
caddforge docs
```

The bundle enables descriptors, docking, FEP and MD GUI integrations, MD
minimization and GaMD, ANNalog and the ML UI and the built offline documentation
viewer. It excludes authoring/test extras and the separately installed private
plugin. External scientific engines, OpenFE/OpenFF/AmberTools environments,
Java 21+, external model weights, GPU drivers and Slurm remain separate prerequisites.
Release CI targets Linux on Python 3.10 and 3.12.

For a smaller installation, install `caddforge-core` or an individual plugin.
Add `caddforge-docs` separately to enable `caddforge docs`. The docs viewer needs
no checkout, documentation build tools or internet connection. It supports
`--host`, `--port` and `--no-browser`.

## Component set

The exact contract is `project.dependencies` in `pyproject.toml`.

| Component | Version | Enabled extras |
| --- | --- | --- |
| Core | `0.27.0` | None |
| GUI | `0.12.0` | None |
| Descriptors | `0.16.0` | `admet`, `gui` |
| Docking | `0.9.0` | `gui` |
| MD | `0.16.0` | `gui`, `minimize`, `gamd` |
| FEP | `0.12.0` | `gui` |
| Docs | `0.10.0` | None |
| Data science | `0.6.0` | None |
| ML | `0.6.0` | `annalog`, `ui` |
| QM | `0.4.0` | None |

### Changes in 0.31.0

On Python 3.11+, the toolbox includes offline ADMET-AI v2.0.1 inference
through `descriptors/admet-ai`. The descriptors wheel contains ten pretrained
checkpoints and excludes DrugBank reference data. Python 3.10 retains
tool discovery and existing workflows.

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
python -m pip install caddforge==0.31.0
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
