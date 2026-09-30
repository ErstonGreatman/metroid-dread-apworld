"""
Entry point of the standalone Metroid Dread app (built with tools/build_app.py).

The app bundles the Archipelago client and everything it needs, so players do
not install Python or Archipelago. It can also be run from source:
    python app/dread_app.py [patch.apdr | server]
    python app/dread_app.py --self-test     (check the bundle without a window)
"""
import os
import pathlib
import sys

# Archipelago's requirements check covers every game and prompts on stdin.
os.environ.setdefault("SKIP_REQUIREMENTS_UPDATE", "1")
# Kivy would otherwise parse the command line on import and reject the app's own options.
os.environ.setdefault("KIVY_NO_ARGS", "1")

if getattr(sys, "frozen", False):
    import Utils

    # Archipelago keeps logs and settings in user_path(), which in this bundle
    # would be the hidden _internal folder. Use the app's own folder instead; on
    # macOS (the .app bundle is read-only) or where it can't be written, the app's
    # own data folder. Not Archipelago's home folder: that would share settings
    # with a real Archipelago install, and setting it up copies files this bundle
    # doesn't have.
    app_dir = os.path.dirname(sys.executable)
    if not Utils.is_macos and os.access(app_dir, os.W_OK):
        Utils.user_path.cached_path = app_dir
    else:
        import platformdirs
        Utils.user_path.cached_path = platformdirs.user_data_dir("MetroidDreadClient", appauthor=False)
        os.makedirs(Utils.user_path.cached_path, exist_ok=True)
else:
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tools"))


def self_test() -> int:
    """
    Load everything the app needs except the window, and return 0 if it all works.
    Release builds run this on each OS, where no window can be opened. The result
    is also written to self-test.txt in the app's settings folder.
    """
    import collections
    import traceback

    try:
        import MetroidDreadClient  # noqa: F401  Archipelago's client modules and the worlds
        from worlds import AutoWorldRegister
        assert "Metroid Dread" in AutoWorldRegister.world_types, "the Metroid Dread world did not load"

        from tracker import DreadLogic
        reachable = DreadLogic({}).reachable(collections.Counter(["Missiles", "Slide"]))
        assert reachable, "the tracker logic reaches no location"

        import MetroidDreadPatcher
        assert MetroidDreadPatcher._load_pickup_data(), "pickup data is missing"
        import open_dread_rando  # noqa: F401
        import open_dread_rando_exlaunch
        deploy = pathlib.Path(open_dread_rando_exlaunch.__file__).parent / "deploy"
        assert (deploy / "main.npdm").is_file() and (deploy / "subsdk9").is_file(), "exlaunch files are missing"
        import randovania_lupa.lua51_dread as lua
        assert lua.LuaRuntime().execute("return 1 + 1") == 2, "the Lua runtime does not work"
        import zstandard  # noqa: F401

        # The window can't be opened here, so check the files it needs instead
        # (importing Kivy's window module would open one).
        import kivy
        data_dirs = [pathlib.Path(kivy.kivy_data_dir)]
        if getattr(sys, "frozen", False):
            # Frozen, Kivy's shader loader reads the bundle's data/ folder, not kivy_data_dir.
            data_dirs.append(pathlib.Path(sys._MEIPASS) / "data")
        assert all((d / "glsl" / "header.vs").is_file() for d in data_dirs), "Kivy's shaders are missing"
        window_dir = pathlib.Path(kivy.__file__).parent / "core" / "window"
        assert any(window_dir.glob("_window_sdl2*")), "Kivy's SDL2 window module is missing"
        import Utils
        assert pathlib.Path(Utils.local_path("data", "client.kv")).is_file(), "Archipelago's GUI layout is missing"
        result, code = "self-test OK", 0
    except Exception:
        result, code = "self-test FAILED\n" + traceback.format_exc(), 1

    try:
        import Utils
        report = pathlib.Path(Utils.user_path("self-test.txt"))
    except ImportError:   # Archipelago itself could not be loaded
        report = pathlib.Path("self-test.txt")
    report.write_text(result + "\n", encoding="utf-8")
    if sys.stdout:   # a windowed Windows build has none
        print(result)
    return code


if "--self-test" in sys.argv:
    sys.exit(self_test())

import MetroidDreadClient  # noqa: E402

MetroidDreadClient.launch()
