"""Loading and checking stack definitions (stacks/*.toml)."""

import re
from pathlib import Path

import pytest

from tests.support import PHASE1

# The template line that sets each required key (see MINIMAL in tests/support.py).
REQUIRED = {
    "name": 'name = "t"',
    "spack.base_image": 'base_image = "docker.io/library/ubuntu:latest"',
    "spack.ref": 'ref = "v1.2.2"',
    "spack.packages_ref": 'packages_ref = "v2026.10.1"',
    "compiler.source": 'source = "none"',
    "env.path": 'path = "environments/stack-demo-groups"',
}


def test_phase1_stack(stack):
    s = stack.load_stack(PHASE1)
    assert s.name == PHASE1
    assert s.base_image == "docker.io/library/ubuntu:latest"
    assert (s.spack_ref, s.packages_ref, s.target) == ("v1.2.2", "v2026.10.1", "x86_64")
    assert s.compiler_source == "none"
    assert s.env_path == "environments/stack-demo-groups"
    assert s.develop == ("stack-demo",)
    assert s.image("dev") == f"localhost/spack-stacks/{PHASE1}:dev"


def test_default_stack(stack):
    # A stack in stacks/, whose images carry its name.
    assert stack.load_stack(stack.DEFAULT_STACK).name == stack.DEFAULT_STACK


def test_defaults(stack, stack_file):
    s = stack.load_stack(stack_file(drop=('description = "a test stack"',)))
    assert s.description == ""
    assert s.target == "x86_64"
    assert s.image_repo == stack.DEFAULT_IMAGE_REPO


@pytest.mark.parametrize("key", REQUIRED)
def test_required_key_missing(stack, stack_file, key):
    with pytest.raises(stack.StackError, match=re.escape(f"missing '{key}'")):
        stack.load_stack(stack_file(drop=(REQUIRED[key],)))


def test_unsupported_compiler_source(stack, stack_file):
    with pytest.raises(stack.StackError, match="compiler.source = 'os' is not supported yet"):
        stack.load_stack(stack_file(replace={'source = "none"': 'source = "os"'}))


def test_develop_is_required(stack, stack_file):
    with pytest.raises(stack.StackError, match="env.develop must name the package"):
        stack.load_stack(stack_file(drop=('develop = ["stack-demo"]',)))


def test_develop_may_be_a_single_name(stack, stack_file):
    s = stack.load_stack(stack_file(replace={'develop = ["stack-demo"]': 'develop = "stack-demo"'}))
    assert s.develop == ("stack-demo",)


def test_develop_must_be_names(stack, stack_file):
    with pytest.raises(stack.StackError, match="env.develop must name the package"):
        stack.load_stack(stack_file(replace={'develop = ["stack-demo"]': "develop = [1, 2]"}))


def test_env_needs_a_spack_yaml(stack, stack_file):
    path = stack_file(replace={"environments/stack-demo-groups": "environments/nowhere"})
    with pytest.raises(stack.StackError, match="no spack.yaml in environments/nowhere"):
        stack.load_stack(path)


def test_unknown_stack(stack):
    with pytest.raises(stack.StackError, match="no stack definition"):
        stack.load_stack("does-not-exist")


def test_stack_by_name_or_path(stack):
    assert stack.stack_path(PHASE1) == stack.STACKS_DIR / f"{PHASE1}.toml"
    assert stack.stack_path("elsewhere/x.toml") == Path("elsewhere/x.toml")
    # A dot in a name is not a file suffix.
    assert stack.stack_path("ubuntu24.04-gcc13") == stack.STACKS_DIR / "ubuntu24.04-gcc13.toml"


@pytest.mark.parametrize(
    ("flag", "env", "toml", "expected"),
    [
        ("from-flag", "from-env", "from-toml", "from-flag"),
        (None, "from-env", "from-toml", "from-env"),
        (None, None, "from-toml", "from-toml"),
        (None, None, None, "localhost/spack-stacks"),
    ],
)
def test_image_repo_precedence(stack, stack_file, monkeypatch, flag, env, toml, expected):
    if env:
        monkeypatch.setenv("STACK_IMAGE_REPO", env)
    description = 'description = "a test stack"'
    path = stack_file(replace={description: f'{description}\nimage_repo = "{toml}"'} if toml else None)
    assert stack.load_stack(path, image_repo=flag).image_repo == expected
