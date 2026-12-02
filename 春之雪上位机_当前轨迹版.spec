# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

pcan_dll = Path(SPECPATH) / 'PCANBasic.dll'

a = Analysis(
    ['gnss_host.py'],
    pathex=[],
    binaries=[(str(pcan_dll), '.')] if pcan_dll.is_file() else [],
    datas=[('assets', 'assets')],
    hiddenimports=['can.interfaces.pcan'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='春之雪上位机_当前轨迹版',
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
    name='春之雪上位机_当前轨迹版',
)
