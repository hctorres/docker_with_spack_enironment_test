"""The README shows the commands ./stack runs; keep the two in step."""

import re
import shlex

from tests.support import REPO

# Build args the README may leave out: provenance and tuning, not needed to build.
OPTIONAL_ARGS = {"BASE_DIGEST", "SPACK_INSTALL_ARGS"}


def readme_build_commands() -> list[list[str]]:
    """The commands in the README's "Without the driver" code block."""
    section = (REPO / "README.md").read_text().split("### Without the driver", 1)[1]
    block = re.search(r"```sh\n(.*?)```", section, re.S)
    assert block, "no ```sh block under '### Without the driver'"
    lines = block.group(1).replace("\\\n", " ").splitlines()
    return [shlex.split(line) for line in lines if line.strip()]


def parse(cmd: list[str]) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Split a build command into its -f/-t options, its build args and everything else."""
    options, args, other = {}, {}, []
    words = iter(cmd)
    for word in words:
        if word in ("-f", "-t"):
            options[word] = next(words)
        elif word == "--build-arg":
            key, _, value = next(words).partition("=")
            args[key] = value
        else:
            other.append(word)
    return options, args, other


def test_readme_build_commands_match_the_driver(stack, built, capsys):
    assert stack.main(["build", "--dry-run"]) == 0  # as the README runs it, with the default stack
    printed = capsys.readouterr().out.splitlines()
    driver = [shlex.split(line[2:]) for line in printed if line.startswith("+ ") and " build " in line]
    readme = readme_build_commands()
    assert len(readme) == len(driver) == 4
    for doc, real in zip(readme, driver, strict=True):
        doc_options, doc_args, doc_other = parse(doc)
        options, args, other = parse(real)
        layer = options["-f"]
        assert (doc_options, doc_other) == (options, other), f"README command for {layer} differs"
        assert doc_args.items() <= args.items(), f"README build args for {layer} differ from the driver's"
        assert set(args) - set(doc_args) <= OPTIONAL_ARGS, f"README leaves out required build args for {layer}"
