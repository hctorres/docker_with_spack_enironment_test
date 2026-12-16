"""The ./stack commands, run through main() against a fake container engine."""

import io
import json

import pytest

from tests.support import INFO, PHASE1

IMAGE = f"localhost/spack-stacks/{PHASE1}"
ALL_LAYERS = ["spack", "env", "dev", "app"]


def built_layers(fake) -> list[str]:
    """The layers the fake engine was asked to build, in order."""
    return [cmd[cmd.index("-t") + 1].rsplit(":", 1)[1] for cmd in fake.commands("build")]


def build_arg(cmd: list[str], key: str) -> str | None:
    """The value of one --build-arg of a build command."""
    for flag, value in zip(cmd, cmd[1:], strict=False):
        if flag == "--build-arg" and value.startswith(f"{key}="):
            return value.split("=", 1)[1]
    return None


def timings(tmp_path) -> list[dict]:
    log = tmp_path / "build" / PHASE1 / "timings.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()]


# --------------------------------------------------------------------------- build


def test_build_all_layers_bottom_to_top(stack, built):
    assert stack.main(["build", PHASE1]) == 0
    assert built_layers(built) == ALL_LAYERS


def test_build_some_layers_in_stack_order(stack, built):
    assert stack.main(["build", PHASE1, "--layers", "app,env"]) == 0
    assert built_layers(built) == ["env", "app"]


def test_layer_list_may_have_spaces(stack, built):
    assert stack.main(["build", PHASE1, "--layers", "env, dev"]) == 0
    assert built_layers(built) == ["env", "dev"]


def test_unknown_layer(stack, built, capsys):
    assert stack.main(["build", PHASE1, "--layers", "compiler"]) == 1
    assert "stack: error: unknown layer(s) compiler; this stack has: spack, env, dev, app" in capsys.readouterr().err
    assert built.commands("build") == []


def test_missing_base_image_is_pulled(stack, fake_engine):
    assert stack.main(["build", PHASE1, "--layers", "spack"]) == 0
    assert fake_engine.commands("pull") == [["podman", "pull", "docker.io/library/ubuntu:latest"]]


def test_present_base_image_is_not_pulled(stack, built):
    assert stack.main(["build", PHASE1, "--layers", "spack"]) == 0
    assert built.commands("pull") == []


def test_pull_flag_pulls_anyway(stack, built):
    assert stack.main(["build", PHASE1, "--layers", "spack", "--pull"]) == 0
    assert len(built.commands("pull")) == 1


def test_upper_layers_leave_the_base_image_alone(stack, fake_engine):
    assert stack.main(["build", PHASE1, "--layers", "dev"]) == 0
    assert fake_engine.commands("pull") == []
    assert fake_engine.commands("image") == []  # not even inspected


def test_base_digest_is_passed_and_shown(stack, built, capsys):
    assert stack.main(["build", PHASE1, "--layers", "spack"]) == 0
    assert build_arg(built.commands("build")[0], "BASE_DIGEST") == "sha256:1111"
    assert "base image docker.io/library/ubuntu:latest = sha256:1111" in capsys.readouterr().out


def test_dry_run_prints_but_runs_nothing(stack, fake_engine, capsys, tmp_path):
    assert stack.main(["build", PHASE1, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert fake_engine.commands("build") == []
    assert fake_engine.commands("pull") == []
    assert "+ podman pull docker.io/library/ubuntu:latest" in out
    assert out.count("+ podman build ") == 4
    assert not (tmp_path / "build").exists()  # no timings either


def test_jobs_and_concurrent_packages_reach_spack(stack, built):
    assert stack.main(["build", PHASE1, "--layers", "env", "--jobs", "8", "--concurrent-packages", "2"]) == 0
    assert build_arg(built.commands("build")[0], "SPACK_INSTALL_ARGS") == "--concurrent-packages 2 --jobs 8"


def test_no_cache(stack, built):
    assert stack.main(["build", PHASE1, "--layers", "env", "--no-cache"]) == 0
    assert "--no-cache" in built.commands("build")[0]


def test_docker_builds_use_buildkit(stack, built):
    built.installed = ("docker",)
    assert stack.main(["--engine", "docker", "build", PHASE1, "--layers", "dev"]) == 0
    (build,) = built.commands("build")
    env = built.envs[built.calls.index(build)]
    assert build[0] == "docker"
    assert env is not None and env["DOCKER_BUILDKIT"] == "1"


def test_each_layer_is_timed(stack, built, tmp_path, capsys):
    assert stack.main(["build", PHASE1]) == 0
    records = timings(tmp_path)
    assert [r["layer"] for r in records] == ALL_LAYERS
    assert all(r["ok"] and r["engine"] == "podman" and r["stack"] == PHASE1 for r in records)
    assert records[0]["base_digest"] == "sha256:1111"
    assert "build times" in capsys.readouterr().out


def test_failed_layer_is_recorded_and_stops_the_build(stack, built, tmp_path, capsys):
    built.respond("containers/env.Containerfile", code=1)
    assert stack.main(["build", PHASE1]) == 1
    assert built_layers(built) == ["spack", "env"]  # dev and app never started
    assert [(r["layer"], r["ok"]) for r in timings(tmp_path)] == [("spack", True), ("env", False)]
    captured = capsys.readouterr()
    assert "stack: error: command failed with exit code 1" in captured.err
    assert "FAILED" in captured.out


# --------------------------------------------------------------------------- shell


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_shell_mounts_the_workspace(stack, built, tmp_path):
    assert stack.main(["shell", PHASE1, "--workspace", str(tmp_path)]) == 0
    (cmd,) = built.commands("run")
    assert cmd[:2] == ["podman", "run"]
    assert cmd[-3:] == ["-v", f"{tmp_path}:/workspace", f"{IMAGE}:dev"]


def test_shell_is_interactive_only_on_a_terminal(stack, built, tmp_path, monkeypatch):
    for stdin, interactive in ((io.StringIO(), False), (Terminal(), True)):
        monkeypatch.setattr("sys.stdin", stdin)
        assert stack.main(["shell", PHASE1, "--workspace", str(tmp_path)]) == 0
        assert ("-it" in built.commands("run")[-1]) is interactive


def test_shell_runs_a_command(stack, built, tmp_path):
    assert stack.main(["shell", PHASE1, "--workspace", str(tmp_path), "--", "cmake", "--version"]) == 0
    assert built.commands("run")[0][-3:] == [f"{IMAGE}:dev", "cmake", "--version"]


def test_shell_options_may_follow_the_stack(stack, built, tmp_path):
    # These used to end up in the container's command line instead.
    assert stack.main(["shell", PHASE1, "--layer", "app", "--workspace", str(tmp_path)]) == 0
    assert built.commands("run")[0][-3:] == ["-v", f"{tmp_path}:/workspace", f"{IMAGE}:app"]


def test_only_shell_takes_a_command(stack, built, capsys):
    with pytest.raises(SystemExit) as exit_info:
        stack.main(["build", PHASE1, "--", "echo"])
    assert exit_info.value.code == 2
    assert "only `stack shell` takes a command after --" in capsys.readouterr().err
    assert built.commands("build") == []


def test_shell_returns_the_exit_code(stack, built, tmp_path):
    built.respond("some-command", code=3)
    assert stack.main(["shell", PHASE1, "--workspace", str(tmp_path), "--", "some-command"]) == 3


def test_shell_needs_the_image(stack, fake_engine, capsys):
    assert stack.main(["shell", PHASE1]) == 1
    assert f"missing image(s): {IMAGE}:dev" in capsys.readouterr().err


# --------------------------------------------------------------------------- test


def test_test_runs_three_checks(stack, built, capsys):
    assert stack.main(["test", PHASE1]) == 0
    selftest, owner, app = built.commands("run")
    assert selftest[-3:] == [f"{IMAGE}:dev", "python3", "/src/containers/scripts/selftest.py"]
    assert owner[-3:] == [f"{IMAGE}:dev", "touch", "/workspace/owner-check"]
    assert app == ["podman", "run", "--rm", f"{IMAGE}:app", "mpiexec", "-n", "2", "stack_demo"]
    assert "all checks passed" in capsys.readouterr().out


def test_test_reports_every_failure(stack, built, capsys):
    built.respond("selftest.py", code=1)
    built.respond("mpiexec -n 2 stack_demo", stdout="not conserved\n")
    assert stack.main(["test", PHASE1]) == 1
    assert (
        "2 check(s) failed: dev image self-test (containers/scripts/selftest.py); "
        "app image runs stack_demo on 2 ranks" in capsys.readouterr().err
    )


def test_test_checks_file_ownership(stack, built, capsys):
    built.respond("owner-check")  # the container runs but the file never appears
    assert stack.main(["test", PHASE1]) == 1
    assert "1 check(s) failed: bind-mount file ownership" in capsys.readouterr().err


def test_test_needs_the_images(stack, fake_engine, capsys):
    assert stack.main(["test", PHASE1]) == 1
    assert "missing image(s)" in capsys.readouterr().err


# --------------------------------------------------------------------------- lock


def test_lock_writes_three_files(stack, built, tmp_path, capsys):
    assert stack.main(["lock", PHASE1]) == 0
    out_dir = tmp_path / "build" / PHASE1
    assert (out_dir / "spack.lock").read_text() == '{"roots": []}\n'
    assert (out_dir / "info.toml").read_text() == INFO
    summary = json.loads((out_dir / "stack.lock.json").read_text())
    assert summary["base_image_pinned"] == "docker.io/library/ubuntu@sha256:1111"
    assert summary["spack"] == "v1.2.2 (3e19345b)"
    assert summary["spack_packages"] == "v2026.10.1 (3ebd010d)"
    assert summary["compiler"] == "gcc@16.1.0"
    assert summary["images"] == {f"{IMAGE}:{layer}": f"sha256:{layer}-id" for layer in ALL_LAYERS}
    assert 'spack.base_image = "docker.io/library/ubuntu@sha256:1111"' in capsys.readouterr().out


def test_lock_without_a_base_digest(stack, built, capsys):
    built.files["/opt/stack/info"] = INFO.replace('base_digest = "sha256:1111"\n', "")
    assert stack.main(["lock", PHASE1]) == 0
    assert "None" not in capsys.readouterr().out  # no advice to pin the base image to "None"


def test_lock_needs_the_env_image(stack, fake_engine, capsys):
    assert stack.main(["lock", PHASE1]) == 1
    assert f"missing image(s): {IMAGE}:env" in capsys.readouterr().err


# --------------------------------------------------------------------------- default stack


@pytest.mark.parametrize("command", ["build", "shell", "test", "lock"])
def test_commands_without_a_stack_use_the_default(stack, built, command):
    assert stack.DEFAULT_STACK == PHASE1  # the stack whose images `built` has
    assert stack.main([command]) == 0
    images = {word for cmd in built.calls for word in cmd if word.startswith("localhost/spack-stacks/")}
    assert images and all(image.startswith(f"{IMAGE}:") for image in images), images


def test_shell_options_and_command_without_a_stack(stack, built, tmp_path):
    assert stack.main(["shell", "--layer", "app", "--workspace", str(tmp_path), "--", "cmake", "--version"]) == 0
    assert built.commands("run")[0][-5:] == ["-v", f"{tmp_path}:/workspace", f"{IMAGE}:app", "cmake", "--version"]


# --------------------------------------------------------------------------- list and errors


def test_list_shows_stacks_and_built_layers(stack, built, capsys):
    assert stack.main(["list"]) == 0
    out = capsys.readouterr().out
    assert f"{PHASE1}\n" in out
    assert "layers: spack -> env -> dev -> app" in out
    assert "built:  spack, env, dev, app" in out


def test_list_works_without_an_engine(stack, fake_engine, capsys):
    fake_engine.installed = ()
    assert stack.main(["list"]) == 0
    assert "built:  -" in capsys.readouterr().out


def test_errors_are_one_line_without_a_traceback(stack, fake_engine, capsys):
    assert stack.main(["build", "no-such-stack"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("stack: error: no stack definition")
    assert "Traceback" not in err
