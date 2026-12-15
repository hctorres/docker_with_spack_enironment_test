#!/usr/bin/env python3
"""Create the unprivileged developer account that owns Spack and its installs.

    create_dev_user.py --name dev --uid 1000 --gid 1000 --own /opt/spack /opt/software ...

UID/GID 1000 match the first user on most Linux hosts, so files written to a
bind-mounted source tree keep the right owner: directly with Docker, and with
rootless Podman via `--userns=keep-id:uid=1000,gid=1000`. Base images that
already use these IDs (ubuntu:24.04 and newer ship a user `ubuntu` with UID
1000) have that account removed first.

Runs on the distro's python3 (3.6 or newer), standard library only.
"""

import argparse
import grp
import os
import pwd
import subprocess


def run(*cmd, check=True):
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=check)


def holder_of_uid(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return None


def holder_of_gid(gid):
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return None


def chown_tree(path, uid, gid):
    """Hand `path` and everything already inside it to uid:gid."""
    os.lchown(path, uid, gid)
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            os.lchown(os.path.join(root, name), uid, gid)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", default="dev")
    parser.add_argument("--uid", type=int, default=1000)
    parser.add_argument("--gid", type=int, default=1000)
    parser.add_argument("--own", nargs="*", default=[], metavar="DIR",
                        help="directories to create if needed and give to the user")
    args = parser.parse_args()

    # Free the IDs if another account holds them. userdel also removes that
    # account's primary group; it may warn about a missing mail spool.
    user = holder_of_uid(args.uid)
    if user and user != args.name:
        run("userdel", "--remove", user, check=False)
    group = holder_of_gid(args.gid)
    if group and group != args.name:
        run("groupdel", group)

    if holder_of_gid(args.gid) is None:
        run("groupadd", "--gid", str(args.gid), args.name)
    if holder_of_uid(args.uid) is None:
        run("useradd", "--uid", str(args.uid), "--gid", str(args.gid),
            "--create-home", "--shell", "/bin/bash", args.name)

    for path in args.own:
        os.makedirs(path, exist_ok=True)
        chown_tree(path, args.uid, args.gid)
        print("owned by {}: {}".format(args.name, path), flush=True)


if __name__ == "__main__":
    main()
