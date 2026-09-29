"""
Convenience wrapper: apply a Metroid Dread Archipelago patch (.apdr) to a
romfs dump and install it into an emulator's mods folder.

Usage:
    python tools/patch.py <patch.apdr> --romfs <path/to/romfs> [--mods-dir <path>]

--mods-dir is the emulator's mod folder for Metroid Dread; the mod is written to
<mods-dir>/DreadRandovania. If omitted, MetroidDreadPatcher defaults to Ryujinx's
%APPDATA%/Ryujinx/mods/contents/010093801237c000.
"""
import argparse
import pathlib
import subprocess
import sys

_HERE = pathlib.Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Apply a .apdr patch to a Metroid Dread romfs dump."
    )
    parser.add_argument("patch", help="Path to the .apdr patch file")
    parser.add_argument("--romfs", required=True,
                        help="Path to the extracted Metroid Dread romfs folder")
    parser.add_argument("--mods-dir", default=None,
                        help="The emulator's mods folder for Metroid Dread "
                             "(Ryujinx: .../mods/contents/010093801237c000, "
                             "Eden: .../load/010093801237C000). Defaults to Ryujinx's.")
    args = parser.parse_args()

    patch_path = pathlib.Path(args.patch)
    if not patch_path.exists():
        sys.exit(f"Patch file not found: {patch_path}")

    cmd = [sys.executable, str(_HERE / "MetroidDreadPatcher.py"),
           str(patch_path), "--romfs", args.romfs]
    if args.mods_dir:
        cmd += ["--output", args.mods_dir]

    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
