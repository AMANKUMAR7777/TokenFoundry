# Third-party notices

TokenFoundry uses Qt and Qt for Python (PySide6 and Shiboken6), copyright The Qt
Company Ltd. and their respective contributors. The Windows build uses the
open-source LGPL-3.0 terms for these libraries. Their license texts accompany
the official release in the `licenses` directory, with corresponding source
archives in the same GitHub release. Qt's third-party code and notices are
included in those source archives.

The bundled Qt DLLs and PySide6 extension modules are separate files under
`_internal` and can be replaced with ABI-compatible builds. To rebuild against
a modified Qt or PySide6 version, build from the corresponding release sources,
install the resulting PySide6 Essentials and Shiboken6 wheels into a virtual
environment, and pass its Python executable to `build-windows.ps1 -Python`.
Use the CPython version and architecture listed in the release notes.

The Windows bundle also includes CPython under the Python Software Foundation
License and its bundled terms, provided in `CPython-LICENSE.txt`. PyInstaller
packages the executable using its bootloader exception. See the [PyInstaller
license](https://pyinstaller.org/en/stable/license.html).
