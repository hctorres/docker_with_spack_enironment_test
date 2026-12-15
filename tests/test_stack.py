"""Unit tests for the ./stack driver (no container engine needed).

    python3 -m unittest discover -s tests -v
"""

import importlib.machinery
import importlib.util
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# ./stack has no .py suffix, so load it explicitly.
_loader = importlib.machinery.SourceFileLoader("stack_driver", str(REPO / "stack"))
_spec = importlib.util.spec_from_loader("stack_driver", _loader)
stack = importlib.util.module_from_spec(_spec)
_loader.exec_module(stack)

PHASE1 = "ubuntu-latest-gcc16-groups"


def write_stack(directory: str, body: str) -> str:
    path = Path(directory, "test-stack.toml")
    path.write_text(textwrap.dedent(body))
    return str(path)


MINIMAL = """
    name = "t"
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


class LoadStack(unittest.TestCase):
    def test_phase1_stack(self):
        s = stack.load_stack(PHASE1, image_repo="localhost/test")
        self.assertEqual(s.name, PHASE1)
        self.assertEqual(s.base_image, "docker.io/library/ubuntu:latest")
        self.assertEqual((s.spack_ref, s.packages_ref, s.target), ("v1.2.2", "v2026.10.1", "x86_64"))
        self.assertEqual(s.develop, ("stack-demo",))
        self.assertEqual(s.image("dev"), f"localhost/test/{PHASE1}:dev")

    def test_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            s = stack.load_stack(write_stack(d, MINIMAL))
        self.assertEqual(s.target, "x86_64")
        self.assertEqual(s.image_repo, stack.DEFAULT_IMAGE_REPO)

    def test_missing_key(self):
        with tempfile.TemporaryDirectory() as d:
            path = write_stack(d, MINIMAL.replace('ref = "v1.2.2"', ""))
            with self.assertRaisesRegex(stack.StackError, "spack.ref"):
                stack.load_stack(path)

    def test_unsupported_compiler_source(self):
        with tempfile.TemporaryDirectory() as d:
            path = write_stack(d, MINIMAL.replace('source = "none"', 'source = "os"'))
            with self.assertRaisesRegex(stack.StackError, "not supported yet"):
                stack.load_stack(path)

    def test_develop_required(self):
        with tempfile.TemporaryDirectory() as d:
            path = write_stack(d, MINIMAL.replace('develop = ["stack-demo"]', ""))
            with self.assertRaisesRegex(stack.StackError, "env.develop"):
                stack.load_stack(path)

    def test_unknown_stack(self):
        with self.assertRaisesRegex(stack.StackError, "no stack definition"):
            stack.load_stack("does-not-exist")


class Layers(unittest.TestCase):
    def setUp(self):
        self.s = stack.load_stack(PHASE1, image_repo="r")

    def test_no_compiler_layer_when_source_is_none(self):
        self.assertEqual(self.s.layers, ("spack", "env", "dev", "app"))

    def test_base_images_chain(self):
        self.assertEqual(self.s.base_of("spack"), "docker.io/library/ubuntu:latest")
        self.assertEqual(self.s.base_of("env"), f"r/{PHASE1}:spack")
        self.assertEqual(self.s.base_of("dev"), f"r/{PHASE1}:env")
        self.assertEqual(self.s.base_of("app"), f"r/{PHASE1}:env")  # not dev

    def test_build_args(self):
        spack_args = stack.build_args(self.s, "spack", base_digest="sha256:abc")
        self.assertEqual(spack_args, {
            "BASE_IMAGE": "docker.io/library/ubuntu:latest",
            "BASE_DIGEST": "sha256:abc",
            "SPACK_REF": "v1.2.2",
            "SPACK_PACKAGES_REF": "v2026.10.1",
            "SPACK_TARGET": "x86_64",
        })
        env_args = stack.build_args(self.s, "env")
        self.assertEqual(env_args["ENV_DIR"], "environments/stack-demo-groups")
        self.assertEqual(env_args["DEVELOP_SPECS"], "stack-demo")
        self.assertEqual(env_args["SPACK_INSTALL_ARGS"], "--concurrent-packages 4")
        self.assertEqual(stack.build_args(self.s, "dev"), {"BASE_IMAGE": f"r/{PHASE1}:env"})

    def test_every_build_arg_is_declared_in_its_containerfile(self):
        for layer in self.s.layers:
            text = (REPO / self.s.containerfile(layer)).read_text()
            for key in stack.build_args(self.s, layer):
                self.assertRegex(text, rf"(?m)^ARG {key}\b", f"{layer}: ARG {key}")

    def test_build_command(self):
        cmd = stack.build_command("podman", self.s, "env", {"BASE_IMAGE": "x", "A": "b c"}, no_cache=True)
        self.assertEqual(cmd, ["podman", "build", "-f", "containers/env.Containerfile",
                               "-t", f"r/{PHASE1}:env", "--build-arg", "BASE_IMAGE=x",
                               "--build-arg", "A=b c", "--no-cache", "."])


class Engines(unittest.TestCase):
    def test_podman_maps_host_user_to_dev(self):
        self.assertIn("--userns=keep-id:uid=1000,gid=1000", stack.run_prefix("podman"))
        self.assertNotIn("-it", stack.run_prefix("podman"))
        self.assertIn("-it", stack.run_prefix("podman", interactive=True))

    def test_docker_has_no_userns_flag(self):
        self.assertEqual(stack.run_prefix("docker"), ["docker", "run", "--rm", "--security-opt", "label=disable"])

    def test_repository_of(self):
        self.assertEqual(stack.repository_of("docker.io/library/ubuntu:latest"), "docker.io/library/ubuntu")
        self.assertEqual(stack.repository_of("localhost:5000/img"), "localhost:5000/img")
        self.assertEqual(stack.repository_of("localhost:5000/img:1@sha256:x"), "localhost:5000/img")
        self.assertEqual(stack.repository_of("ubuntu"), "ubuntu")


if __name__ == "__main__":
    unittest.main()
