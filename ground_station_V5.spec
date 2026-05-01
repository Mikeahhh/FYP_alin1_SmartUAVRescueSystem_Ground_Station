# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['ground_station.py'],
    pathex=[],
    binaries=[],
    datas=[('serviceAccountKey.json', '.'), ('sos_pattern.py', '.'), ('C:\\Users\\Mike\\AppData\\Local\\Programs\\Python\\Python313\\Lib\\site-packages\\customtkinter', 'customtkinter'), ('C:\\Users\\Mike\\AppData\\Local\\Programs\\Python\\Python313\\Lib\\site-packages\\tkintermapview', 'tkintermapview')],
    hiddenimports=['paho.mqtt.client', 'paho.mqtt', 'firebase_admin', 'google.cloud', 'google.auth', 'google.auth.transport.requests', 'sos_pattern'],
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
    name='ground_station_V5',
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
    icon='icon.ico',
)
