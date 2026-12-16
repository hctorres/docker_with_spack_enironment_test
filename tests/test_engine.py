"""Finding the container engine, and the helpers that talk to it."""

import types

import pytest


@pytest.fixture
def installed(stack, monkeypatch):
    """Pretend that only the given engines are on PATH."""

    def set_installed(*names: str) -> None:
        def which(name: str) -> str | None:
            return f"/usr/bin/{name}" if name in names else None

        monkeypatch.setattr(stack, "shutil", types.SimpleNamespace(which=which))

    return set_installed


@pytest.mark.parametrize(("engines", "expected"), [(("podman", "docker"), "podman"), (("docker",), "docker")])
def test_prefers_podman(stack, installed, engines, expected):
    installed(*engines)
    assert stack.detect_engine(None) == expected


def test_flag_beats_environment_variable(stack, installed, monkeypatch):
    installed("podman", "docker")
    monkeypatch.setenv("STACK_ENGINE", "podman")
    assert stack.detect_engine("docker") == "docker"
    assert stack.detect_engine(None) == "podman"


def test_unsupported_engine(stack, installed, monkeypatch):
    installed("podman")
    monkeypatch.setenv("STACK_ENGINE", "nerdctl")
    with pytest.raises(stack.StackError, match="unsupported container engine 'nerdctl'"):
        stack.detect_engine(None)


def test_requested_engine_not_found(stack, installed):
    installed("podman")
    with pytest.raises(stack.StackError, match="container engine 'docker' not found"):
        stack.detect_engine("docker")


def test_no_engine_found(stack, installed):
    installed()
    with pytest.raises(stack.StackError, match="neither podman nor docker"):
        stack.detect_engine(None)


def test_podman_maps_the_host_user_to_dev(stack):
    assert stack.run_prefix("podman") == [
        "podman", "run", "--rm", "--security-opt", "label=disable", "--userns=keep-id:uid=1000,gid=1000",
    ]  # fmt: skip
    assert "-it" in stack.run_prefix("podman", interactive=True)


def test_docker_keeps_host_uids(stack):
    assert stack.run_prefix("docker") == ["docker", "run", "--rm", "--security-opt", "label=disable"]


@pytest.mark.parametrize(
    ("image", "repository"),
    [
        ("docker.io/library/ubuntu:latest", "docker.io/library/ubuntu"),
        ("ubuntu", "ubuntu"),
        ("ubuntu:24.04", "ubuntu"),
        ("localhost:5000/img", "localhost:5000/img"),
        ("localhost:5000/img:1@sha256:abc", "localhost:5000/img"),
        ("ghcr.io/org/img@sha256:abc", "ghcr.io/org/img"),
    ],
)
def test_repository_of(stack, image, repository):
    assert stack.repository_of(image) == repository


def test_image_digest(stack, fake_engine):
    fake_engine.add_image("img", digests=("docker.io/library/img@sha256:abc",))
    assert stack.image_digest("podman", "img") == "sha256:abc"


def test_image_digest_unknown(stack, fake_engine):
    fake_engine.add_image("local-build")  # built here, never pulled: no RepoDigests
    assert stack.image_digest("podman", "local-build") == ""
    assert stack.image_digest("podman", "missing") == ""  # inspect fails


def test_image_digest_unreadable(stack, fake_engine):
    fake_engine.respond("RepoDigests", stdout="not json")
    assert stack.image_digest("podman", "img") == ""
