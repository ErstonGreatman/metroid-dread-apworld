"""
Replaces PyInstaller's Kivy hook, which imports every kivy.core module to decide
what to bundle. Importing kivy.core.window opens a window: on build machines
without a display or GPU that fails, or (Windows) waits forever on Kivy's
"OpenGL 2.0 not supported" message box. This hook finds the modules from their
files instead and bundles them all.
"""
import importlib.util
import pathlib

from kivy.tools.packaging.pyinstaller_hooks import (  # noqa: F401  datas and excludedimports are read by PyInstaller
    add_dep_paths, datas, excludedimports, get_factory_modules, kivy_modules)

_spec = importlib.util.spec_from_file_location("_package_files", pathlib.Path(__file__).with_name("_package_files.py"))
_package_files = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_package_files)

add_dep_paths()   # Kivy's SDL2/GLEW/ANGLE libraries on Windows

hiddenimports = sorted(set(get_factory_modules() + kivy_modules + _package_files.modules_in("kivy.core")))
