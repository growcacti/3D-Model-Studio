# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['model_studio.py'],
    pathex=[],
    binaries=[],
    datas=[('blender_worker.py','.'),('brush_engine.py','.'),('creative_engine.py','.'),('viewport_materials.py','.'),('surface_paint_worker.py','.')],
    hiddenimports=[],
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
    a.binaries,
    a.datas,
    [],
    name='model_studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
