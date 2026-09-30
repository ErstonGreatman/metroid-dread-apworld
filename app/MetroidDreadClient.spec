# PyInstaller spec for the standalone Metroid Dread app. Build with tools/build_app.py,
# which sets DREAD_AP_PATH to the Archipelago source checkout whose modules get bundled.
import importlib.util
import os
import pathlib
import sys

ROOT = pathlib.Path(SPECPATH).parent
AP = pathlib.Path(os.environ["DREAD_AP_PATH"])
# Found without importing Kivy: nothing in the build may open a window (see hooks/hook-kivy.py).
KIVY_DATA = pathlib.Path(importlib.util.find_spec("kivy").submodule_search_locations[0]) / "data"


def tree(src: pathlib.Path, dest: str) -> list[tuple[str, str]]:
    """(file, destination folder) pairs for everything under src, minus Python caches."""
    return [(str(f), str(pathlib.PurePath(dest, f.parent.relative_to(src))))
            for f in src.rglob("*")
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"]


datas = (
    # Archipelago's GUI layouts and icons, and Kivy's own data (shaders, fonts). A
    # frozen Kivy reads its data from the bundle's data/ folder, like Archipelago.
    tree(AP / "data", "data")
    + tree(KIVY_DATA, "data")
    # worlds/__init__ loads games by scanning its folder, so the two games the
    # client needs ship as real folders: Archipelago's generic world and ours.
    + tree(AP / "worlds" / "generic", "worlds/generic")
    + tree(ROOT / "metroid_dread", "worlds/metroid_dread")
    # The GPL travels with every copy of the app.
    + [(str(ROOT / "LICENSE"), ".")]
)

a = Analysis(
    [str(ROOT / "app" / "dread_app.py")],
    pathex=[str(ROOT / "tools"), str(AP)],
    datas=datas,
    # Our Kivy and KivyMD hooks replace theirs, which import Kivy's window (see hooks/hook-kivy.py).
    hookspath=[str(ROOT / "app" / "hooks")],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MetroidDreadClient",
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="MetroidDreadClient")

if sys.platform == "darwin":
    # macOS users expect a double-clickable .app rather than a folder with an executable.
    app = BUNDLE(coll, name="MetroidDreadClient.app", info_plist={"NSHighResolutionCapable": True})
