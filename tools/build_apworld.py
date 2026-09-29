"""
Build metroid_dread.apworld — a zip of the metroid_dread package plus its
archipelago.json manifest.

Usage:
    python tools/build_apworld.py
    python tools/build_apworld.py output/metroid_dread.apworld
"""
import argparse
import pathlib

from _common import APWORLD_NAME, ROOT, WORLD_DIR, build_apworld


def main() -> None:
    parser = argparse.ArgumentParser(description="Package the metroid_dread APWorld.")
    parser.add_argument(
        "output", nargs="?",
        default=str(ROOT / "output" / APWORLD_NAME),
        help=f"Destination .apworld file (default: output/{APWORLD_NAME})",
    )
    args = parser.parse_args()

    if not WORLD_DIR.is_dir():
        raise SystemExit(f"metroid_dread package not found at: {WORLD_DIR}")

    out = pathlib.Path(args.output)
    if out.name != APWORLD_NAME:
        raise SystemExit(
            f"The file must be named {APWORLD_NAME}: Archipelago imports a zipped "
            f"world by its file name, so any other name will fail to load."
        )

    included = build_apworld(out)
    print(f"Packaged {len(included)} files -> {out}")
    for name in included:
        print(f"  {name}")


if __name__ == "__main__":
    main()
