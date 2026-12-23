# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for GREENPOS (PyInstaller 6.x).

Build on Windows with:

    pip install -r requirements-dev.txt
    pyinstaller --noconfirm greenpos.spec

The result is a single self-contained file, dist\\GreenPOS.exe.
"""

a = Analysis(
    ["greenpos_launcher.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=[
        "windows_curses",
        "greenpos.ui.screens.splash",
        "greenpos.ui.screens.login",
        "greenpos.ui.screens.menu",
        "greenpos.ui.screens.register",
        "greenpos.ui.screens.lookup",
        "greenpos.ui.screens.payment",
        "greenpos.ui.screens.receipt_screen",
        "greenpos.ui.screens.products",
        "greenpos.ui.screens.reports",
        "greenpos.ui.screens.settings",
        "greenpos.ui.screens.help",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc", "test"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="GreenPOS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,          # the whole UI is a console application
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
