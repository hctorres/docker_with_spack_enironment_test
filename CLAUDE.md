# Working on this repository

A paper demonstrator: layered Spack development containers built by the
`./stack` driver. Start with README.md; docs/findings.md records what we learned.

- New code lands with its tests (`tests/`, pytest).
- Before committing, these must pass:
  - `uv run pytest`
  - `uv run ruff check`
  - `uv run ty check`

  When a change touches the Containerfiles or how `./stack` drives the engine,
  also run `uv run pytest -m integration`. It needs the built images.
- Python tools are dev dependencies managed by uv. Add one with
  `uv add --dev NAME` and commit `pyproject.toml` with `uv.lock`.
- `./stack` uses the standard library only and must run on plain `python3`
  3.11+, without uv.
- `containers/scripts/` run inside the images on the base image's `python3`:
  keep them compatible with Python 3.6.
