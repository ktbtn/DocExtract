# 智文识别 · DocExtract

[English](README.en.md) · Windows x64 · 0.7.0 预览版

智文识别在本机整理图片和 PDF。文字层可用时直接提取，扫描页交给本机 PP-OCRv5 模型。你可以对照原图检查低置信度行，修正文字，再把选定页面导出为 TXT、Word 或已确认字段 CSV。

**验证状态**　开发环境已完成真实扫描页抽测。便携版通过了运行环境加载和图片导入。便携版 OCR 测试中出现 Visual Studio 遥测连接告警，尚未确认来源和传输内容。请仅使用无敏感信息的测试材料。请勿将本版视为已经通过完全离线验收的正式版本。

## 便携版

取得 Windows x64 压缩包后完整解压到可写位置，保留目录结构，双击“智文识别.exe”。启动器依赖 Windows .NET Framework 4.x，目录自带 Python 3.12 运行时，无需单独安装 Python。尚未在全新 Windows 系统上验收。

1. 导入 PNG、JPEG 或 PDF，按 Ctrl+R 开始。单文件上限 1 GiB，PDF 上限 2000 页。
2. F4 定位待校对行，Ctrl+Shift+A 框选，Ctrl+S 保存。识别内容请人工复核。
3. Ctrl+E 导出。选择用户可写的文件夹，避开内部 data 目录。
4. 文件菜单可创建完整 ZIP、查验并恢复。备份、原件副本和数据库未加密。升级前请保存完整备份。

## 从源码运行

使用 Windows x64 和 Python 3.12。在项目目录新建 .venv，按 requirements.txt 安装依赖。依赖清单来自开发环境，清洁环境仍待复核。将可信来源的 PP-OCRv5_mobile_det、PP-OCRv5_mobile_rec 各放入 models/official_models 下的同名目录。每个目录需包含 inference.json、inference.yml 和 inference.pdiparams。源码不包含模型，程序不会自动下载。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\启动智文识别.cmd
```

在项目目录创建 .tmp 后，把 TEMP、TMP 指向它，PYTHONPATH 指向 src。用项目 Python 运行 -m unittest discover -s tests/unit。打包脚本见 packaging/portable.py 和 packaging/archive.py。第三方包及许可声明见 docs/third_party.md。
