# CADDForge Toolbox

`caddforge==0.27.0` installs the complete public CADDForge toolbox. This is a
metadata-only distribution: `caddforge-core` owns the `caddforge` Python package
and CLI. Component versions evolve independently, and the `0.x` series permits
API changes before a future stable 1.0 release.

## Installation

Provision recommended conda-managed scientific runtimes first, then install:

```bash
python -m pip install caddforge==0.27.0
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

## Component set

The exact contract is `project.dependencies` in `pyproject.toml`.

| Component | Version | Enabled extras |
| --- | --- | --- |
| Core | `0.26.1` | None |
| GUI | `0.9.0` | None |
| Descriptors | `0.14.0` | `gui` |
| Docking | `0.8.0` | `gui` |
| MD | `0.15.0` | `gui`, `minimize`, `gamd` |
| FEP | `0.9.0` | `gui` |
| Docs | `0.6.0` | None |
| Data science | `0.5.0` | None |
| ML | `0.5.0` | `annalog`, `ui` |
| QM | `0.3.0` | None |

### Changes in 0.27.0 (release candidate)

- Core 0.26.1 and GUI 0.9.0 add deferred scientific submission and setup warnings. FEP 0.9.0 adds Hybrid RBFE.
- Core waits for terminal workers to exit before pipeline recovery can retry or reuse their results.
- Descriptors 0.14.0 adds Dimorphite-DL protonation-state enumeration and a per-record audit.
- ML 0.5.0 adds ANNalog analogue generation, including the optional model runtime in this bundle.
- Docs 0.6.0 covers both workflows. The other pins reuse published packages.

These versions are prepared candidates. Release tags and PyPI publication are pending
validation, approval and successful branch and tag workflows.

## Migration from the old core distribution

Prefer a fresh environment. The former `caddforge` distribution owned core files;
remove it before installing the metadata-only bundle and renamed core:

```bash
python -m pip uninstall caddforge
python -m pip install caddforge==0.27.0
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
Release core before GUI and FEP. Release descriptors and ML before docs 0.6.0, and release bundle 0.27.0 last. For each repository, push `main` with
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
