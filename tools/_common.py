"""
Shared helpers for the command-line tools and the app.

  resolve_ap_path()  — locate an Archipelago installation
  install_world()    — make metroid_dread importable from that installation
  build_apworld()    — package metroid_dread/ as metroid_dread.apworld
  read_patch_file()  — load the patch data from a .apdr file
  read_patch_manifest() — its archipelago.json (slot name, server)
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import zipfile

ROOT = pathlib.Path(__file__).parent.parent      # project root
WORLD_DIR = ROOT / "metroid_dread"

# Archipelago imports a zipped world as `worlds.<file stem>`, so the .apworld
# file name must match the package folder inside it.
APWORLD_NAME = "metroid_dread.apworld"

# Manifest container versions understood by Archipelago 0.6.x (worlds/Files.py).
_CONTAINER_VERSION = 7
_APWORLD_SUFFIXES = (".py", ".json", ".md", ".txt", ".png")


def resolve_ap_path(arg: str | None) -> pathlib.Path:
    """
    Find the Archipelago installation. First match wins:
      1. --archipelago <path>   command-line argument
      2. AP_PATH                environment variable
      3. reference/archipelago/ inside the project (dev fallback)
    """
    if arg:
        p = pathlib.Path(arg)
        if not p.is_dir():
            sys.exit(f"Archipelago path not found: {p}")
        return p

    env = os.environ.get("AP_PATH")
    if env:
        p = pathlib.Path(env)
        if not p.is_dir():
            sys.exit(f"AP_PATH points to a missing directory: {p}")
        return p

    fallback = ROOT / "reference" / "archipelago"
    if fallback.is_dir():
        return fallback

    sys.exit(
        "Archipelago installation not found. Provide it via:\n"
        "  --archipelago <path>    command-line argument\n"
        "  AP_PATH=<path>          environment variable\n"
        "Or clone Archipelago to:  reference/archipelago/"
    )


def use_archipelago(ap_path: pathlib.Path) -> None:
    """
    Make Archipelago importable. Also skip its interactive requirements check
    (ModuleUpdate), which covers every bundled game and prompts on stdin — it
    hangs or crashes when run from the app. Set
    SKIP_REQUIREMENTS_UPDATE=0 to re-enable it.
    """
    os.environ.setdefault("SKIP_REQUIREMENTS_UPDATE", "1")
    if str(ap_path) not in sys.path:
        sys.path.insert(0, str(ap_path))


def _is_link(path: pathlib.Path) -> bool:
    isjunction = getattr(os.path, "isjunction", None)   # Python 3.12+
    return path.is_symlink() or bool(isjunction and isjunction(path))


def install_world(ap_path: pathlib.Path, *, quiet: bool = False) -> None:
    """
    Copy metroid_dread/ into <ap>/worlds/metroid_dread.

    If that path is already a symlink/junction pointing back at this project's
    package (the usual dev setup), nothing needs copying. A link pointing
    anywhere else is left alone rather than deleted.
    """
    dest = ap_path / "worlds" / "metroid_dread"

    if dest.exists() and dest.resolve() == WORLD_DIR.resolve():
        if not quiet:
            print(f"  World already linked -> {dest}")
        return
    if _is_link(dest):
        sys.exit(
            f"{dest} is a link to {dest.resolve()}, not to this project's "
            f"{WORLD_DIR}.\nRemove or repoint it manually, then try again."
        )

    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(WORLD_DIR, dest, ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"))
    if not quiet:
        print(f"  Installed world -> {dest}")


def build_apworld(out: pathlib.Path) -> list[str]:
    """
    Package metroid_dread/ into `out` with an archipelago.json manifest.
    Returns the archive names written.
    """
    manifest_src = WORLD_DIR / "archipelago.json"
    manifest = json.loads(manifest_src.read_text(encoding="utf-8"))
    manifest.update({"compatible_version": _CONTAINER_VERSION, "version": _CONTAINER_VERSION})

    out.parent.mkdir(parents=True, exist_ok=True)
    included: list[str] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for f in sorted(WORLD_DIR.rglob("*")):
            if (not f.is_file() or "__pycache__" in f.parts
                    or f.suffix not in _APWORLD_SUFFIXES or f == manifest_src):
                continue
            arc_name = f"metroid_dread/{f.relative_to(WORLD_DIR).as_posix()}"
            zf.write(f, arc_name)
            included.append(arc_name)
        zf.writestr("metroid_dread/archipelago.json", json.dumps(manifest, indent=2))
        included.append("metroid_dread/archipelago.json")
        # The GPL travels with every copy of the world.
        zf.write(ROOT / "LICENSE", "metroid_dread/LICENSE")
        included.append("metroid_dread/LICENSE")
    return included


def read_patch_file(path: pathlib.Path | str) -> dict:
    """
    Load the patch data from a .apdr file: a zip holding archipelago.json and
    patch.json. Older .apdr files, which were the plain JSON, are accepted too.
    """
    path = pathlib.Path(path)
    if not zipfile.is_zipfile(path):
        return json.loads(path.read_text(encoding="utf-8"))
    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read("patch.json"))


def read_patch_manifest(path: pathlib.Path | str) -> dict:
    """
    The archipelago.json of a .apdr file: player, player_name and server (filled
    in when downloaded from an Archipelago room page). Empty for older files.
    """
    path = pathlib.Path(path)
    if not zipfile.is_zipfile(path):
        return {}
    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read("archipelago.json"))
