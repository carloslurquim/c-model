# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all, collect_submodules

textual_datas, textual_binaries, textual_hidden = collect_all("textual")

excluded = {
    "mypy",
    "pytest",
    "ruff",
    "black",
    "hypothesis",
    "playwright",
    "tkinter",
    "unittest",
    "pydoc",
    "doctest",
    "test",
    "lib2to3",
    "setuptools",
    "pkg_resources",
    "wheel",
}


analysis = Analysis(
    ["scripts/cml_entry.py"],
    pathex=["src"],
    binaries=textual_binaries,
    datas=[("src/cml/tui/assets/banner.txt", "cml/tui/assets"), *textual_datas],
    hiddenimports=[
        "psutil",
        "ollama",
        "websockets",
        "textual",
        *textual_hidden,
        "cml.cli.commands.config",
        *collect_submodules("cml"),
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=sorted(excluded),
    noarchive=False,
    optimize=0,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="cml-bin",
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=True,
    upx=True,
    upx_exclude=[],
    name="cml",
)
