"""Layers, their base images, build args and build commands."""

import dataclasses
import re

import pytest

from tests.support import PHASE1, REPO

LAYERS = ("spack", "env", "dev", "app")


@pytest.fixture
def phase1(stack):
    return stack.load_stack(PHASE1, image_repo="r")


def test_no_compiler_layer_when_source_is_none(phase1):
    assert phase1.layers == LAYERS


def test_base_images_chain(phase1):
    assert phase1.base_of("spack") == "docker.io/library/ubuntu:latest"
    assert phase1.base_of("env") == f"r/{PHASE1}:spack"
    assert phase1.base_of("dev") == f"r/{PHASE1}:env"
    assert phase1.base_of("app") == f"r/{PHASE1}:env"  # the app image does not need the dev tools


@pytest.mark.parametrize("layer", LAYERS)
def test_each_layer_has_a_containerfile(phase1, layer):
    assert phase1.containerfile(layer) == f"containers/{layer}.Containerfile"
    assert (REPO / phase1.containerfile(layer)).is_file()


def test_a_compiler_layer_sits_between_spack_and_env(phase1):
    s = dataclasses.replace(phase1, compiler_source="os")  # Phase 2: "os" or "spack"
    assert s.layers == ("spack", "compiler", "env", "dev", "app")
    assert s.containerfile("compiler") == "containers/compiler-os.Containerfile"
    assert s.base_of("compiler") == f"r/{PHASE1}:spack"
    assert s.base_of("env") == f"r/{PHASE1}:compiler"


def test_spack_build_args(stack, phase1):
    assert stack.build_args(phase1, "spack", base_digest="sha256:abc") == {
        "BASE_IMAGE": "docker.io/library/ubuntu:latest",
        "BASE_DIGEST": "sha256:abc",
        "SPACK_REF": "v1.2.2",
        "SPACK_PACKAGES_REF": "v2026.10.1",
        "SPACK_TARGET": "x86_64",
    }


def test_env_build_args(stack, phase1):
    assert stack.build_args(phase1, "env", install_args="--jobs 2") == {
        "BASE_IMAGE": f"r/{PHASE1}:spack",
        "ENV_DIR": "environments/stack-demo-groups",
        "DEVELOP_SPECS": "stack-demo",
        "SPACK_INSTALL_ARGS": "--jobs 2",
    }
    assert stack.build_args(phase1, "env")["SPACK_INSTALL_ARGS"] == "--concurrent-packages 4"


@pytest.mark.parametrize("layer", ["dev", "app"])
def test_upper_layers_only_take_their_base(stack, phase1, layer):
    assert stack.build_args(phase1, layer) == {"BASE_IMAGE": f"r/{PHASE1}:env"}


@pytest.mark.parametrize("layer", LAYERS)
def test_every_build_arg_is_declared_in_the_containerfile(stack, phase1, layer):
    text = (REPO / phase1.containerfile(layer)).read_text()
    for key in stack.build_args(phase1, layer):
        assert re.search(rf"(?m)^ARG {key}\b", text), f"{phase1.containerfile(layer)} has no ARG {key}"


def test_build_command(stack, phase1):
    cmd = stack.build_command("podman", phase1, "env", {"BASE_IMAGE": "x", "A": "b c"}, no_cache=True)
    assert cmd == [
        "podman", "build", "-f", "containers/env.Containerfile", "-t", f"r/{PHASE1}:env",
        "--build-arg", "BASE_IMAGE=x", "--build-arg", "A=b c", "--no-cache", ".",
    ]  # fmt: skip
