"""
Build the standalone Metroid Dread app with PyInstaller.

Usage:
    python tools/build_app.py [--archipelago <path>]

Output: dist/MetroidDreadClient/ (run MetroidDreadClient, or MetroidDreadClient.exe
on Windows). Needs PyInstaller, this project's requirements and Archipelago's, all
in the Python running this script. The Archipelago source checkout (AP_PATH or
--archipelago) supplies the bundled Archipelago modules.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys

from _common import ROOT, resolve_ap_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the standalone Metroid Dread app.")
    parser.add_argument("--archipelago", default=None, metavar="PATH",
                        help="Path to an Archipelago source checkout (overrides AP_PATH)")
    args = parser.parse_args()

    if importlib.util.find_spec("PyInstaller") is None:
        sys.exit("PyInstaller is not installed. Run: pip install pyinstaller")
    ap = resolve_ap_path(args.archipelago).resolve()

    env = dict(os.environ, DREAD_AP_PATH=str(ap), SKIP_REQUIREMENTS_UPDATE="1",
               # PyInstaller imports KivyMD to find its hooks, and KivyMD's fonts ask Kivy for the
               # screen DPI, which opens a window: on build machines without a display or GPU that
               # fails or hangs. Fixed metrics answer without one. (Build only; the app is unaffected.)
               KIVY_DPI="96", KIVY_METRICS_DENSITY="1", KIVY_METRICS_FONTSCALE="1", KIVY_NO_ARGS="1",
               # On Windows, PyInstaller also imports modules in helper processes while looking for
               # DLLs, and one opens a window anyway. Without a GPU, Kivy's real OpenGL backend would
               # then wait forever on its "OpenGL 2.0 not supported" message box; the mock one doesn't.
               KIVY_GL_BACKEND="mock")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm",
         "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"),
         str(ROOT / "app" / "MetroidDreadClient.spec")],
        env=env, check=True,
    )
    print(f"\nBuilt {ROOT / 'dist' / 'MetroidDreadClient'}")


if __name__ == "__main__":
    main()
