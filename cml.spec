# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_submodules

excluded = {
    "mypy",
    "pytest",
    "ruff",
    "black",
    "hypothesis",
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
    binaries=[],
    datas=[
        ("pyproject.toml", "cmodel"),
        ("src/cmodel/assets/banner.txt", "cmodel/assets"),
    ],
    hiddenimports=[
        "psutil",
        "ollama",
        "websockets",
        "cmodel.cli.commands.config",
        *collect_submodules(
            "cmodel", filter=lambda name: not name.startswith("cmodel._llm.stub")
        ),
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
