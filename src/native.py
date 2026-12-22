"""Locate the MiniCPP and Picat binaries for multi-nurse instances."""

import os
from pathlib import Path
import shutil


HADDOCK_PROFILES = (
    "haddock_2020_width64",
    "haddock_2022_lr_minpi_approx_exact",
    "haddock_2022_lr_minpi_exact_default_priority",
    "haddock_legacy_project_adapted",
)
MINICPP_METHODS = ("classic",) + HADDOCK_PROFILES


def _sequence_nurse_binary(args, project_root):
    if args.sequence_nurse_bin is not None:
        return args.sequence_nurse_bin.expanduser().resolve()
    environment_path = os.environ.get("SEQUENCE_NURSE_BIN")
    if environment_path:
        return Path(environment_path).expanduser().resolve()
    local_build = project_root / "minicpp" / "build" / "sequenceNurse"
    if local_build.is_file():
        return local_build.resolve()
    path_binary = shutil.which("sequenceNurse")
    return Path(path_binary).resolve() if path_binary else local_build.resolve()


def _picat_binary(args) -> Path:
    if args.picat_bin is not None:
        return args.picat_bin.expanduser().resolve()
    environment_path = os.environ.get("PICAT_RUN_PATH")
    if environment_path:
        return Path(environment_path).expanduser().resolve()
    path_binary = shutil.which("picat")
    if path_binary:
        return Path(path_binary).resolve()
    native_home = Path(
        os.environ.get(
            "NRP_NATIVE_HOME",
            str(Path.home() / ".local" / "opt" / "sequenceconstraint"),
        )
    )
    return (native_home / "bin" / "picat").resolve()
