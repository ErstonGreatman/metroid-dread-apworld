"""
Generate a Metroid Dread Archipelago multiworld from a single player YAML.

Archipelago path resolution (first match wins):
  1. --archipelago <path>   command-line argument
  2. AP_PATH                environment variable
  3. reference/archipelago/ inside the project (legacy fallback)

Usage:
    python tools/generate.py
    python tools/generate.py players/MyPlayer.yaml
    python tools/generate.py players/MyPlayer.yaml --outputpath out/
    python tools/generate.py players/MyPlayer.yaml --archipelago /path/to/Archipelago
"""
import argparse
import pathlib
import shutil
import sys
import tempfile
import zipfile

from _common import ROOT, install_world, resolve_ap_path, use_archipelago


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate a Metroid Dread Archipelago multiworld."
    )
    parser.add_argument(
        "yaml", nargs="?",
        default=str(ROOT / "players" / "Player1.yaml"),
        help="Path to the player YAML file (default: players/Player1.yaml)",
    )
    parser.add_argument(
        "--outputpath", default=str(ROOT / "output"),
        help="Directory for the output archive (default: output/)",
    )
    parser.add_argument(
        "--archipelago", default=None, metavar="PATH",
        help="Path to an Archipelago installation (overrides AP_PATH env var)",
    )
    args = parser.parse_args()

    ap = resolve_ap_path(args.archipelago)
    use_archipelago(ap)

    yaml_path = pathlib.Path(args.yaml)
    if not yaml_path.is_absolute():
        yaml_path = ROOT / yaml_path
    if not yaml_path.exists():
        sys.exit(f"YAML not found: {yaml_path}")

    output_path = pathlib.Path(args.outputpath).resolve()
    output_path.mkdir(parents=True, exist_ok=True)

    print(f"Archipelago: {ap}")
    print(f"Generating:  {yaml_path.name}")
    install_world(ap)

    with tempfile.TemporaryDirectory() as tmpdir:
        shutil.copy(yaml_path, pathlib.Path(tmpdir) / yaml_path.name)

        from Generate import mystery_argparse, main as gen_main
        from Main import main as ap_main

        gen_args = mystery_argparse([
            "--player_files_path", tmpdir,
            "--outputpath", str(output_path),
        ])
        erargs, seed = gen_main(gen_args)
        ap_main(erargs, seed)

    candidates = sorted(
        list(output_path.glob("AP_*.zip")) + list(output_path.glob("AP_*.archipelago")),
        key=lambda p: p.stat().st_mtime,
    )
    if not candidates:
        print("\nDone. Check the output/ directory.")
        return

    out_file = candidates[-1]
    print(f"\nOutput: {out_file}")

    # Pull the Dread patch files out of the zip, next to it, ready for patching.
    patches = []
    if out_file.suffix == ".zip":
        with zipfile.ZipFile(out_file) as zf:
            for name in zf.namelist():
                if name.endswith(".apdr"):
                    target = output_path / pathlib.Path(name).name
                    target.write_bytes(zf.read(name))
                    patches.append(target)
    for patch in patches:
        print(f"Patch file: {patch}")

    print(f"\nStart server:  python \"{ap / 'MultiServer.py'}\" \"{out_file}\"")
    if patches:
        print(f"Patch game:    python \"{ROOT / 'tools' / 'MetroidDreadPatcher.py'}\" \"{patches[0]}\" --romfs <romfs> --mods-dir <mods folder>")
    print(f"Connect client: python \"{ROOT / 'tools' / 'MetroidDreadClient.py'}\" localhost:38281")


if __name__ == "__main__":
    main()
