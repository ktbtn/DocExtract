# 智文识别 0.7.0 本地依赖与许可清单

2026-12-29 从项目 .venv 的 distribution 元数据读取，包含开发、测试及传递依赖。路径相对于 .venv/Lib/site-packages，每包最多列出三处声明。许可列按本地声明抄录，仅供清点，分发前仍要核对各自的原文和随附 NOTICE。

桌面使用 PySide6 / Qt。识别采用 paddleocr、paddlepaddle、paddlex 与 PP-OCRv5_mobile_det、PP-OCRv5_mobile_rec。图像、PDF 与导出使用 Pillow、NumPy、OpenCV、pypdfium2、python-docx。psutil 和 pypdf 用于测试。SQLite 随 Python 3.12.9 提供。清单不等于分发包内容。

模型目录只见 inference.json、inference.yml、inference.pdiparams，模型授权资料仍需独立归档。Qt、PDFium、OpenCV 第三方组件和运行库须逐项核对。当前两个 OpenCV 发行包提供同一个 cv2 命名空间，打包前需在隔离环境评估并锁定单一兼容组合。此版未调整依赖或生成安装包。

| 包 | 版本 | 本地声明 | 声明文件 |
|---|---|---|---|
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | aiohappyeyeballs-2.7.1.dist-info/licenses/LICENSE |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | aiohttp-3.14.5.dist-info/licenses/LICENSE.txt, aiohttp-3.14.5.dist-info/licenses/vendor/llhttp/LICENSE |
| aiosignal | 1.4.0 | Apache 2.0 | aiosignal-1.4.0.dist-info/licenses/LICENSE |
| aistudio_sdk | 0.3.9 | Apache-2.0 | aistudio_sdk-0.3.9.dist-info/licenses/LICENSE |
| altgraph | 0.17.5 | MIT | altgraph-0.17.5.dist-info/LICENSE |
| annotated-types | 0.8.0 | MIT | annotated_types-0.8.0.dist-info/licenses/LICENSE |
| anyio | 4.16.0 | MIT | anyio-4.16.0.dist-info/licenses/LICENSE |
| attrs | 26.1.0 | MIT | attrs-26.1.0.dist-info/licenses/LICENSE |
| bce-python-sdk | 0.9.87 | Apache License 2.0 | 待核对包内文件 |
| certifi | 2026.11.20 | MPL-2.0 | certifi-2026.11.20.dist-info/licenses/LICENSE |
| cffi | 2.1.1 | MIT-0 | cffi-2.1.1.dist-info/licenses/LICENSE |
| chardet | 7.8.0 | 0BSD | chardet-7.8.0.dist-info/licenses/LICENSE |
| charset-normalizer | 3.5.3 | MIT | charset_normalizer-3.5.3.dist-info/licenses/LICENSE |
| click | 8.5.1 | BSD-3-Clause | click-8.5.1.dist-info/licenses/LICENSE.txt |
| colorama | 0.4.6 | BSD License | colorama-0.4.6.dist-info/licenses/LICENSE.txt |
| colorlog | 6.12.0 | MIT License | colorlog-6.12.0.dist-info/licenses/LICENSE |
| crc32c | 2.9.post0 | LGPL-2.1-or-later | crc32c-2.9.post0.dist-info/licenses/LICENSE, crc32c-2.9.post0.dist-info/licenses/LICENSE.google-crc32c, crc32c-2.9.post0.dist-info/licenses/LICENSE.slice-by-8 |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | cryptography-51.0.1.dist-info/licenses/LICENSE, cryptography-51.0.1.dist-info/licenses/LICENSE.APACHE, cryptography-51.0.1.dist-info/licenses/LICENSE.BSD |
| filelock | 4.7.0 | MIT | filelock-4.7.0.dist-info/licenses/LICENSE |
| frozenlist | 1.8.0 | Apache-2.0 | frozenlist-1.8.0.dist-info/licenses/LICENSE |
| fsspec | 2026.9.0 | BSD-3-Clause | fsspec-2026.9.0.dist-info/licenses/LICENSE |
| future | 1.0.0 | MIT | future-1.0.0.dist-info/LICENSE.txt |
| h11 | 0.16.0 | MIT | h11-0.16.0.dist-info/licenses/LICENSE.txt |
| hf-xet | 1.8.2 | Apache-2.0 | hf_xet-1.8.2.dist-info/licenses/LICENSE |
| httpcore | 1.0.9 | BSD-3-Clause | httpcore-1.0.9.dist-info/licenses/LICENSE.md |
| httpcore2 | 2.18.2 | BSD-3-Clause | httpcore2-2.18.2.dist-info/licenses/LICENSE.md |
| httpx | 0.29.0 | BSD-3-Clause | httpx-0.29.0.dist-info/licenses/LICENSE.md |
| httpx2 | 2.18.2 | BSD-3-Clause | httpx2-2.18.2.dist-info/licenses/LICENSE.md |
| huggingface_hub | 2.8.0 | Apache-2.0 | huggingface_hub-2.8.0.dist-info/licenses/LICENSE |
| idna | 3.22 | BSD-3-Clause | idna-3.22.dist-info/licenses/LICENSE.md |
| imagesize | 2.0.2 | MIT | imagesize-2.0.2.dist-info/licenses/LICENSE.rst |
| lxml | 6.2.1 | BSD-3-Clause | lxml-6.2.1.dist-info/licenses/LICENSE.txt, lxml-6.2.1.dist-info/licenses/LICENSES.txt |
| modelscope | 1.40.3 | Apache-2.0 | modelscope-1.40.3.dist-info/licenses/LICENSE |
| modelscope-hub | 0.7.3 | Apache-2.0 | modelscope_hub-0.7.3.dist-info/licenses/LICENSE |
| multidict | 7.3.0 | Apache-2.0 | multidict-7.3.0.dist-info/licenses/LICENSE |
| networkx | 3.7 | BSD-3-Clause | networkx-3.7.dist-info/licenses/LICENSE.txt |
| numpy | 2.3.5 | BSD License | numpy-2.3.5.dist-info/LICENSE.txt |
| opencv-contrib-python | 4.10.0.84 | Apache 2.0 | opencv_contrib_python-4.10.0.84.dist-info/LICENSE-3RD-PARTY.txt, opencv_contrib_python-4.10.0.84.dist-info/LICENSE.txt |
| opencv-python-headless | 5.1.0.95 | Apache 2.0 | opencv_python_headless-5.1.0.95.dist-info/LICENSE-3RD-PARTY.txt, opencv_python_headless-5.1.0.95.dist-info/LICENSE.txt |
| opt-einsum | 3.3.0 | MIT | opt_einsum-3.3.0.dist-info/LICENSE |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | packaging-26.4.dist-info/licenses/LICENSE, packaging-26.4.dist-info/licenses/LICENSE.APACHE, packaging-26.4.dist-info/licenses/LICENSE.BSD |
| paddleocr | 3.8.0 | Apache License 2.0 | paddleocr-3.8.0.dist-info/LICENSE |
| paddlepaddle | 3.3.1 | Apache Software License | paddlepaddle-3.3.1.dist-info/LICENSE |
| paddlex | 3.8.0 | Apache-2.0 | paddlex-3.8.0.dist-info/licenses/LICENSE |
| pandas | 3.1.2 | BSD-3-Clause | pandas-3.1.2.dist-info/licenses/LICENSE, pandas-3.1.2.dist-info/licenses/LICENSES/DATEUTIL_LICENSE, pandas-3.1.2.dist-info/licenses/LICENSES/HAVEN_LICENSE |
| pefile | 2024.8.26 | MIT | pefile-2024.8.26.dist-info/LICENSE |
| pillow | 13.0.0 | MIT-CMU | pillow-13.0.0.dist-info/licenses/LICENSE |
| pip | 24.3.1 | MIT | pip-24.3.1.dist-info/LICENSE.txt |
| prettytable | 3.19.0 | BSD-3-Clause | prettytable-3.19.0.dist-info/licenses/LICENSE |
| propcache | 0.5.4 | Apache-2.0 | propcache-0.5.4.dist-info/licenses/LICENSE, propcache-0.5.4.dist-info/licenses/NOTICE |
| protobuf | 7.37.1 | BSD-3-Clause | protobuf-7.37.1.dist-info/LICENSE |
| psutil | 7.2.2 | BSD-3-Clause | psutil-7.2.2.dist-info/LICENSE |
| py-cpuinfo | 9.0.0 | MIT | py_cpuinfo-9.0.0.dist-info/LICENSE |
| pyclipper | 1.4.0 | MIT | pyclipper-1.4.0.dist-info/licenses/LICENSE |
| pycparser | 3.12 | BSD-3-Clause | pycparser-3.12.dist-info/licenses/LICENSE |
| pycryptodome | 4.8.1 | BSD-2-Clause AND Unlicense AND MIT | pycryptodome-4.8.1.dist-info/licenses/LICENSE.rst, pycryptodome-4.8.1.dist-info/licenses/src/mldsa-native/LICENSE, pycryptodome-4.8.1.dist-info/licenses/src/mlkem-native/LICENSE |
| pydantic | 2.14.4 | MIT | pydantic-2.14.4.dist-info/licenses/LICENSE |
| pydantic_core | 2.50.5 | MIT | pydantic_core-2.50.5.dist-info/licenses/LICENSE |
| pyinstaller | 6.22.3 | GPLv2-or-later with a special exception which allows to use PyInstaller to build and distribute non-free programs (including commercial ones) | pyinstaller-6.22.3.dist-info/licenses/COPYING.txt |
| pyinstaller-hooks-contrib | 2026.11 | Apache Software License, GNU General Public License v2 (GPLv2) | pyinstaller_hooks_contrib-2026.11.dist-info/licenses/LICENSE |
| pypdf | 7.4.2 | BSD-3-Clause | pypdf-7.4.2.dist-info/licenses/LICENSE |
| pypdfium2 | 5.16.1 | BSD-3-Clause, Apache-2.0, dependency licenses | 待核对包内文件 |
| PySide6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | pyside6-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt |
| PySide6_Addons | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | pyside6_addons-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt |
| PySide6_Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | pyside6_essentials-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt |
| PySide6_Pdf | 6.12.1.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | pyside6_pdf-6.12.1.140.dist-info/licenses/LicenseRef-Qt-Commercial.txt |
| PySide6_WebEngine | 6.12.1.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | pyside6_webengine-6.12.1.140.dist-info/licenses/LicenseRef-Qt-Commercial.txt |
| python-bidi | 0.6.12 | GNU Library or Lesser General Public License (LGPL) | python_bidi-0.6.12.dist-info/licenses/COPYING, python_bidi-0.6.12.dist-info/licenses/COPYING.LESSER, python_bidi-0.6.12.dist-info/licenses/LICENSE-THIRD-PARTY.yml |
| python-dateutil | 4.0.0 | BSD-3-Clause | python_dateutil-4.0.0.dist-info/licenses/LICENSE |
| python-docx | 1.2.0 | MIT | python_docx-1.2.0.dist-info/licenses/LICENSE |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause | pywin32_ctypes-0.2.3.dist-info/LICENSE.txt |
| PyYAML | 6.0.2 | MIT | PyYAML-6.0.2.dist-info/LICENSE |
| requests | 2.34.2 | Apache-2.0 | requests-2.34.2.dist-info/licenses/LICENSE, requests-2.34.2.dist-info/licenses/NOTICE |
| ruamel.yaml | 0.19.1 | MIT | ruamel_yaml-0.19.1.dist-info/licenses/LICENSE |
| safetensors | 0.8.0 | Apache Software License | safetensors-0.8.0.dist-info/licenses/LICENSE |
| setuptools | 84.2.1 | MIT | setuptools-84.2.1.dist-info/licenses/LICENSE, setuptools/_vendor/autocommand-2.2.2.dist-info/LICENSE, setuptools/_vendor/backports.tarfile-1.2.0.dist-info/LICENSE |
| shapely | 2.2.0 | BSD-3-Clause | shapely-2.2.0.dist-info/licenses/LICENSE.txt, shapely-2.2.0.dist-info/licenses/LICENSE_GEOS, shapely-2.2.0.dist-info/licenses/LICENSE_win32 |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | shiboken6-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt |
| six | 1.17.0 | MIT | six-1.17.0.dist-info/LICENSE |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | 待核对包内文件 |
| truststore | 0.10.5 | MIT | truststore-0.10.5.dist-info/licenses/LICENSE |
| typing-inspection | 0.4.5 | MIT | typing_inspection-0.4.5.dist-info/licenses/LICENSE |
| typing_extensions | 4.16.0 | PSF-2.0 | typing_extensions-4.16.0.dist-info/licenses/LICENSE |
| tzdata | 2026.6 | Apache-2.0 | tzdata-2026.6.dist-info/licenses/LICENSE, tzdata-2026.6.dist-info/licenses/licenses/LICENSE_APACHE |
| ujson | 6.1.0 | BSD-3-Clause AND TCL | ujson-6.1.0.dist-info/licenses/LICENSE.txt |
| urllib3 | 2.8.1 | MIT | urllib3-2.8.1.dist-info/licenses/LICENSE.txt |
| wcwidth | 0.9.6 | MIT License | wcwidth-0.9.6.dist-info/licenses/LICENSE |
| yarl | 1.25.1 | Apache-2.0 | yarl-1.25.1.dist-info/licenses/LICENSE, yarl-1.25.1.dist-info/licenses/NOTICE |
