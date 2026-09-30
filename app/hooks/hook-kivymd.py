"""
Replaces KivyMD's own hook, which imports KivyMD, and importing KivyMD opens a
window (see hook-kivy.py). Bundles all of KivyMD's modules, which its layout
strings import by name, and its data files (fonts, images, .kv), found on disk.
"""
import importlib.util
import pathlib

_spec = importlib.util.spec_from_file_location("_package_files", pathlib.Path(__file__).with_name("_package_files.py"))
_package_files = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_package_files)

hiddenimports = _package_files.modules_in("kivymd")
datas = _package_files.data_files_in("kivymd")
