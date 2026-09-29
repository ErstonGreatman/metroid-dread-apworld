# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the Metroid Dread Archipelago Launcher.
# Build with:  pyinstaller launcher.spec

from pathlib import Path

ROOT = Path(SPECPATH)

# Data files bundled alongside the exe (flat layout via contents_directory='.')
datas = [
    (str(ROOT / 'metroid_dread'), 'metroid_dread'),
    (str(ROOT / 'tools'),        'tools'),
]
if (ROOT / 'players').exists():
    datas.append((str(ROOT / 'players'), 'players'))
if (ROOT / 'README.md').exists():
    datas.append((str(ROOT / 'README.md'), '.'))

a = Analysis(
    [str(ROOT / 'launcher.py')],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'yaml',
        'tkinter',
        'tkinter.ttk',
        'tkinter.filedialog',
        'tkinter.messagebox',
        'tkinter.scrolledtext',
        'tkinter.simpledialog',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='MetroidDread',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MetroidDread',
    # Flat layout: data files land next to the exe, not in _internal/.
    # This lets tools/generate.py resolve ROOT = __file__.parent.parent correctly.
    contents_directory='.',
)
