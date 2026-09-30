"""
Entry point of the standalone Metroid Dread app (built with tools/build_app.py).

The app bundles the Archipelago client and everything it needs, so players do
not install Python or Archipelago. It can also be run from source:
    python app/dread_app.py [patch.apdr | server]
"""
import os
import pathlib
import sys

# Archipelago's requirements check covers every game and prompts on stdin.
os.environ.setdefault("SKIP_REQUIREMENTS_UPDATE", "1")

if getattr(sys, "frozen", False):
    import Utils

    # Archipelago keeps logs and settings in user_path(), which in this bundle
    # would be the hidden _internal folder. Use the app's own folder instead, or
    # Archipelago's home folder on macOS, where the .app bundle is read-only.
    app_dir = os.path.dirname(sys.executable)
    if not Utils.is_macos and os.access(app_dir, os.W_OK):
        Utils.user_path.cached_path = app_dir
else:
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "tools"))

import MetroidDreadClient  # noqa: E402

MetroidDreadClient.launch()
