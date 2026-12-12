# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules, collect_all

crypto_data, crypto_bins, crypto_hidden = collect_all(
    'Crypto', include_py_files=False,
    filter_submodules=lambda name: not name.startswith('Crypto.SelfTest'),
    exclude_datas=['SelfTest/**'],
)
hidden = collect_submodules('winrt') + crypto_hidden + [
    'bleak.backends.winrt.client', 'bleak.backends.winrt.scanner',
    'qrcode.image.pil',
]
a = Analysis(
    ['app.py'], pathex=[], binaries=crypto_bins, datas=crypto_data,
    hiddenimports=hidden, hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas', 'IPython', 'pytest', 'Crypto.SelfTest'],
    noarchive=False, optimize=1,
)
# Qt 6.12 uses Windows' built-in ICU ABI. A development PATH may contain
# Poppler's unrelated, version-suffixed ICU and PyInstaller can pick that up.
# Do not redistribute that conflicting ICU (nor copy Windows system DLLs).
a.binaries = [entry for entry in a.binaries
              if entry[0].replace('\\', '/').split('/')[-1].casefold()
              not in {'icuuc.dll', 'icudt78.dll'}]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='MijiaLabelStudio',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
    console=False, disable_windowed_traceback=False,
    icon='assets/app.ico', version='version_info.txt',
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='MijiaLabelStudio')
