"""Shared fixtures for the ./stack tests.

Fast tests never run a container engine: the autouse `no_engine` fixture fails
any test that tries, and `fake_engine` stands in for podman or docker where a
test needs one. Integration tests (marked `integration`) run the real ./stack in
a subprocess instead.
"""

from __future__ import annotations

import shlex
import types

import pytest

from tests.support import INFO, MINIMAL, PHASE1, FakeEngine, load_driver


@pytest.fixture(scope="session")
def stack() -> types.ModuleType:
    """The ./stack driver, imported as a module."""
    return load_driver()


@pytest.fixture(autouse=True)
def no_engine(stack, monkeypatch):
    """Fail any test that would run a real container engine."""

    def refuse(cmd, *args, **kwargs):
        pytest.fail(f"unexpected container-engine call: {shlex.join(map(str, cmd))}")

    monkeypatch.setattr(stack, "subprocess", types.SimpleNamespace(run=refuse))


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Ignore STACK_* settings from the developer's shell."""
    monkeypatch.delenv("STACK_ENGINE", raising=False)
    monkeypatch.delenv("STACK_IMAGE_REPO", raising=False)


@pytest.fixture
def stack_file(tmp_path):
    """Write a stack definition to tmp_path and return its path.

    `drop` removes lines of the MINIMAL template; `replace` edits its text.
    """

    def write(drop: tuple[str, ...] = (), replace: dict[str, str] | None = None) -> str:
        lines = [line for line in MINIMAL.splitlines() if line not in drop]
        body = "\n".join(lines) + "\n"
        for old, new in (replace or {}).items():
            assert old in body, old
            body = body.replace(old, new)
        path = tmp_path / "test-stack.toml"
        path.write_text(body)
        return str(path)

    return write


@pytest.fixture
def fake_engine(stack, monkeypatch, tmp_path) -> FakeEngine:
    """A fake podman: ./stack's engine calls go to it, its build/ to tmp_path."""
    fake = FakeEngine()

    def which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name in fake.installed else None

    monkeypatch.setattr(stack, "subprocess", types.SimpleNamespace(run=fake.run))
    monkeypatch.setattr(stack, "shutil", types.SimpleNamespace(which=which))
    monkeypatch.setattr(stack, "BUILD_DIR", tmp_path / "build")
    return fake


@pytest.fixture
def built(stack, fake_engine) -> FakeEngine:
    """The fake engine, with every image of the Phase 1 stack built."""
    phase1 = stack.load_stack(PHASE1)
    fake_engine.add_image(phase1.base_image, digests=(f"{phase1.base_image.rsplit(':', 1)[0]}@sha256:1111",))
    for layer in phase1.layers:
        fake_engine.add_image(phase1.image(layer), image_id=f"sha256:{layer}-id")
    fake_engine.files = {"/opt/spack-environment/spack.lock": '{"roots": []}\n', "/opt/stack/info": INFO}
    fake_engine.respond("mpiexec -n 2 stack_demo", stdout="ranks=2 ... [conserved]\n")
    return fake_engine
