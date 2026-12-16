"""Helpers shared by the tests: the driver loader, constants and a fake container engine."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import types
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PHASE1 = "ubuntu-latest-gcc16-groups"  # the stack in stacks/

# A minimal stack definition; tests edit it with `stack_file`.
MINIMAL = """\
name = "t"
description = "a test stack"
[spack]
base_image = "docker.io/library/ubuntu:latest"
ref = "v1.2.2"
packages_ref = "v2026.10.1"
[compiler]
source = "none"
[env]
path = "environments/stack-demo-groups"
develop = ["stack-demo"]
"""

# What /opt/stack/info holds in a built env image (see containers/).
INFO = """\
[spack]
base_image = "docker.io/library/ubuntu:latest"
base_digest = "sha256:1111"
spack_ref = "v1.2.2"
spack_commit = "3e19345b"
packages_ref = "v2026.10.1"
packages_commit = "3ebd010d"

[compiler]
spec = "gcc@16.1.0"
"""


def load_driver() -> types.ModuleType:
    """Import ./stack (it has no .py suffix) as the module `stack_driver`.

    It is compiled from source every time. An import would cache the bytecode
    in __pycache__/ and reuse it while the file's size and mtime (in whole
    seconds) match, which can hide an edit made within the same second.
    """
    path = REPO / "stack"
    module = types.ModuleType("stack_driver")
    module.__file__ = str(path)
    sys.modules["stack_driver"] = module  # dataclasses look their module up here
    exec(compile(path.read_text(), str(path), "exec"), module.__dict__)
    return module


@dataclass
class FakeEngine:
    """Answers the container-engine commands ./stack runs, and records them."""

    installed: tuple[str, ...] = ("podman",)  # engines found on PATH
    images: dict[str, dict] = field(default_factory=dict)  # image -> {"id": ..., "digests": [...]}
    files: dict[str, str] = field(default_factory=dict)  # file in the images -> content (`run … cat`)
    responses: list[tuple[str, int, str]] = field(default_factory=list)
    calls: list[list[str]] = field(default_factory=list)
    envs: list[dict | None] = field(default_factory=list)

    def add_image(self, image: str, digests: tuple[str, ...] = (), image_id: str = "") -> None:
        self.images[image] = {"digests": list(digests), "id": image_id or f"sha256:id-of-{image}"}

    def respond(self, match: str, code: int = 0, stdout: str = "") -> None:
        """Answer any command containing `match` this way. The latest matching response wins."""
        self.responses.insert(0, (match, code, stdout))

    def commands(self, verb: str) -> list[list[str]]:
        """The recorded commands of one kind, e.g. "build" or "pull"."""
        return [cmd for cmd in self.calls if len(cmd) > 1 and cmd[1] == verb]

    def run(self, cmd, *, cwd=None, env=None, capture_output=False, text=False):
        cmd = [str(part) for part in cmd]
        self.calls.append(cmd)
        self.envs.append(env)
        code, out = self._answer(cmd)
        stdout = stderr = None
        if capture_output:
            stdout, stderr = out, ("" if code == 0 else "fake engine: error")
            if not text:
                stdout, stderr = stdout.encode(), stderr.encode()
        return subprocess.CompletedProcess(cmd, code, stdout, stderr)

    def _answer(self, cmd: list[str]) -> tuple[int, str]:
        joined = shlex.join(cmd)
        for match, code, out in self.responses:
            if match in joined:
                return code, out
        verb, rest = cmd[1], cmd[2:]
        if verb == "pull":
            self.add_image(rest[-1])
            return 0, ""
        if verb == "build":
            self.add_image(rest[rest.index("-t") + 1])
            return 0, ""
        if verb == "image" and rest[:1] == ["inspect"]:
            image = rest[-1]
            if image not in self.images:
                return 1, ""
            if "{{json .RepoDigests}}" in rest:
                return 0, json.dumps(self.images[image]["digests"])
            if "{{.Id}}" in rest:
                return 0, self.images[image]["id"] + "\n"
            return 0, "[]"
        if verb == "run":
            return self._run_container(rest)
        return 1, f"fake engine: unexpected command {joined}"

    def _run_container(self, args: list[str]) -> tuple[int, str]:
        mounts, i = [], 0
        while args[i].startswith("-"):  # options come before the image
            if args[i] in ("-v", "--security-opt"):
                if args[i] == "-v":
                    mounts.append(args[i + 1])
                i += 1
            i += 1
        image, command = args[i], args[i + 1:]
        if image not in self.images:
            return 125, ""
        if command[:1] == ["cat"]:
            path = command[1]
            return (0, self.files[path]) if path in self.files else (1, "")
        if command[:1] == ["touch"]:  # write through the bind mount, as the container would
            for mount in mounts:
                host, inside = mount.split(":")[:2]
                if command[1].startswith(inside + "/"):
                    Path(host, command[1][len(inside) + 1:]).touch()
        return 0, ""

