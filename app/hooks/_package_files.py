"""
Helpers for our PyInstaller hooks: list a package's modules and data files from
disk, without importing it. Importing Kivy's window module or KivyMD opens a
window, which build machines without a display or GPU can't do.
"""
import importlib.machinery
import importlib.util
import pathlib

_MODULE_SUFFIXES = [".py"] + importlib.machinery.EXTENSION_SUFFIXES


def package_dir(package: str) -> pathlib.Path:
    # find_spec only imports the parent packages, not this one.
    return pathlib.Path(importlib.util.find_spec(package).submodule_search_locations[0])


def modules_in(package: str) -> list[str]:
    """Every module of a package, Python or compiled."""
    root = package_dir(package)
    top = root.parents[len(package.split(".")) - 1]
    names = set()
    for file in root.rglob("*"):
        suffix = next((s for s in _MODULE_SUFFIXES if file.name.endswith(s)), None)
        if not suffix or "__pycache__" in file.parts:
            continue
        parts = file.relative_to(top).parts[:-1] + (file.name[:-len(suffix)],)
        names.add(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
    return sorted(names)


def data_files_in(package: str) -> list[tuple[str, str]]:
    """(file, destination folder) for every non-module file of a package, like collect_data_files()."""
    root = package_dir(package)
    top = root.parents[len(package.split(".")) - 1]
    return [(str(file), str(file.parent.relative_to(top)))
            for file in root.rglob("*")
            if file.is_file() and "__pycache__" not in file.parts
            and not any(file.name.endswith(s) for s in _MODULE_SUFFIXES + [".pyc"])]
