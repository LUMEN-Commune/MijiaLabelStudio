# 第三方组件与许可

标签工坊 Windows 发行物使用独立的第三方运行时。此目录补充可随发行物交付的许可正文。每份新增许可文件的原始下载地址和 SHA-256 见 [SOURCES.json](SOURCES.json)。

| 组件 | 版本与许可资料 | 对应源代码 |
| --- | --- | --- |
| PySide6 Essentials、Shiboken6 | 6.12.0。分发元数据显示 LGPL-3.0-only、GPL-2.0-only 或 GPL-3.0-only。参见此目录中对应正文与各 wheel 附带的声明。 | [Qt for Python 6.12.0 官方源码归档](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/) |
| Qt 库和插件 | 6.12.0。发行版包含 Core、Gui、Network、Widgets、Svg。使用动态链接方式，可替换兼容的库。 | [Qt Base](https://github.com/qt/qtbase/tree/v6.12.0) · [Qt SVG](https://github.com/qt/qtsvg/tree/v6.12.0) · [图像格式插件](https://github.com/qt/qtimageformats/tree/v6.12.0) |
| PyWinRT 运行时与 Windows 投影 | 3.2.1。MIT 正文含版权声明，见 [PyWinRT-3.2.1-MIT.txt](PyWinRT-3.2.1-MIT.txt)。 | [PyWinRT 3.2.1 对应源码](https://github.com/pywinrt/pywinrt/tree/v3.2.1) |
| CPython | 3.12.14。包括 Python 软件基金会许可与历史许可，见 [CPython-3.12.14-LICENSE.txt](CPython-3.12.14-LICENSE.txt)。 | [CPython 3.12.14 对应源码](https://github.com/python/cpython/tree/v3.12.14) |
| OpenSSL | 本安装版的 libssl 和 libcrypto 均为 3.5.8。附带 Apache 2.0 许可。 | [OpenSSL 3.5.8](https://github.com/openssl/openssl/tree/openssl-3.5.8) |

Windows 发行包的 licenses 目录还包含其他依赖的许可与声明。协议参考项目的来源见项目根目录的 SOURCE_NOTICE.txt。安装程序使用 [Inno Setup](https://jrsoftware.org/) 构建。
