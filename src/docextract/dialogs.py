"""Shared desktop dialogs and long-running local file jobs."""
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal,QUrl,QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QPushButton,QLineEdit,
    QSpinBox,QCheckBox,QLabel,QFormLayout,QFileDialog,QTextBrowser,QTabWidget,
    QComboBox,QProgressBar,QMessageBox,QStyle)
from .library import Library
from . import __version__

class Job(QThread):
    message=Signal(str)
    def __init__(self,root,operation):
        super().__init__()
        self.root=root
        self.operation=operation
        self.error=None
        self.value=None

    def run(self):
        try:
            lib=Library(self.root) if self.root else None
            try:
                self.value=self.operation(lib,self.message.emit)
            finally:
                if lib: lib.close()
        except Exception as exc:
            from .runtime import failure
            failure("file_job",exc)
            self.error=str(exc) or type(exc).__name__

class WaitDialog(QDialog):
    def reject(self):
        if not self.job.isRunning():
            super().reject()

def execute(parent,title,operation,exclusive=False):
    d=WaitDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(370)
    layout=QVBoxLayout(d)
    label=QLabel(title+"…")
    label.setTextFormat(Qt.PlainText)
    layout.addWidget(label)
    progress=QProgressBar()
    progress.setRange(0,0)
    layout.addWidget(progress)
    d.job=Job(None if exclusive else parent.lib.root,operation)
    if title=="导出文档":
        cancel=QPushButton("取消导出")
        layout.addWidget(cancel)
        cancel.clicked.connect(d.job.requestInterruption)
        cancel.clicked.connect(lambda:cancel.setEnabled(False))
    d.job.message.connect(label.setText)
    d.job.finished.connect(d.accept)
    if getattr(parent,"file_job",False):
        raise RuntimeError("正在执行文件操作")
    parent.file_job=True
    try:
        d.job.start()
        d.exec()
        d.job.wait()
    finally:
        parent.file_job=False
        d.deleteLater()
    if d.job.error:
        raise RuntimeError(d.job.error)
    return d.job.value

def push(layout,text,fn,primary=False):
    button=QPushButton(text)
    if primary:
        button.setObjectName("primary")
    button.clicked.connect(lambda checked=False:fn())
    layout.addWidget(button)
    return button

def launch(parent,path):
    if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
        QMessageBox.warning(parent,"无法打开",f"请检查路径及系统默认打开方式。\n{path}")

class Results(QDialog):
    def __init__(self,parent,results,skipped=0,backup=False):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("备份完成" if backup else "导出结果")
        self.resize(540,200)
        box=QVBoxLayout(self)
        box.setSpacing(12)
        head=QLabel("本地备份已校验" if backup else
            f"已导出 {len(results)} 份  ·  {sum(r[1] for r in results)} 页  ·  跳过 {skipped} 页")
        head.setObjectName("heading")
        box.addWidget(head)
        self.files=QComboBox()
        self.files.setMinimumContentsLength(16)
        self.files.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        for path,pages,omit in results:
            self.files.addItem(path.name if backup else f"{path.name}   ·   {pages} 页，跳过 {omit} 页",str(path))
        box.addWidget(self.files)
        self.path=QLineEdit()
        self.path.setReadOnly(True)
        self.files.currentIndexChanged.connect(self.update_path)
        self.update_path()
        box.addWidget(self.path)
        row=QHBoxLayout()
        box.addLayout(row)
        push(row,"打开文件",lambda:launch(self,Path(self.files.currentData())),True)
        push(row,"打开所在文件夹",lambda:launch(self,Path(self.files.currentData()).parent))
        row.addStretch()
        push(row,"完成",self.close)
    def update_path(self):
        self.path.setText(self.files.currentData())
        self.path.setCursorPosition(0)
        self.path.setToolTip(self.path.text())

class Settings(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumWidth(460)
        box=QFormLayout(self)
        box.setSpacing(14)
        pref=parent.pref
        self.folder=QLineEdit(pref.get("folder",""))
        self.folder.setPlaceholderText("未设置时，从项目目录选择")
        row=QHBoxLayout()
        row.addWidget(self.folder)
        push(row,"浏览…",self.browse)
        box.addRow("默认导出目录",row)
        self.fontsize=QSpinBox()
        self.fontsize.setButtonSymbols(QSpinBox.NoButtons)
        self.fontsize.setToolTip("输入 9 至 24，或使用方向键调整")
        self.fontsize.setRange(9,24)
        self.fontsize.setValue(pref.get("size",11))
        box.addRow("正文字号（9–24 磅）",self.fontsize)
        self.dpi=QSpinBox()
        self.dpi.setButtonSymbols(QSpinBox.NoButtons)
        self.dpi.setToolTip("输入 100 至 300，或使用方向键调整")
        self.dpi.setRange(100,300)
        self.dpi.setValue(pref.get("dpi",144))
        box.addRow("扫描 DPI（100–300）",self.dpi)
        self.layer=QCheckBox("优先读取 PDF 文字层")
        self.layer.setChecked(pref.get("layer",True))
        box.addRow(self.layer)
        self.headings=QCheckBox("默认保留导出页码标题")
        self.headings.setChecked(pref.get("headings",True))
        box.addRow(self.headings)
        self.threshold=QSpinBox()
        self.threshold.setRange(0,100)
        self.threshold.setValue(pref.get("threshold",97))
        self.threshold.setToolTip("低于此分数时提示校对。模型分不代表实际准确率，0 为关闭。")
        box.addRow("校对阈值（模型分 × 100）",self.threshold)
        note=QLabel("识别设置对后续任务生效。更高 DPI 会增加内存和耗时。")
        note.setWordWrap(True)
        box.addRow(note)
        actions=QHBoxLayout()
        actions.addStretch()
        push(actions,"取消",self.reject)
        push(actions,"保存设置",self.validate,True)
        box.addRow(actions)
    def browse(self):
        path=QFileDialog.getExistingDirectory(self,"选择导出目录",self.folder.text() or str(Path.cwd()))
        if path:
            self.folder.setText(path)
    def validate(self):
        value=self.folder.text().strip()
        if value and not (Path(value).is_absolute() and Path(value).is_dir()):
            return QMessageBox.warning(self,"目录不可用","请选择已存在的完整文件夹路径。")
        self.values=dict(threshold=self.threshold.value(),folder=value,size=self.fontsize.value(),dpi=self.dpi.value(),
                         layer=self.layer.isChecked(),headings=self.headings.isChecked())
        self.accept()

HELP=[
("快速入门","""<h2>从一份文档开始</h2>
<p>点击“导入文档”，或拖入 JPG、PNG 和 PDF。原件会复制到本地库。按住 Ctrl 可以多选。</p>
<p>点击“开始识别”。文字版 PDF 优先直接读取，扫描页调用本地 OCR。输入页码并按回车跳页。</p>
<p>对照中间的原件，在右侧校正文字并按 Ctrl+S。切换到字段页，核对日期、金额和编号。</p>
<p>点击识别框与文字互相定位，F4 核对低分项。框选后点识别选区，图像处理可预览增强。Ctrl+H 查找替换。草稿需按 Ctrl+S 保存到正文。</p><p>按 Ctrl+E 导出。默认只输出有文字的成功页。CSV 只包含当前已确认字段。</p>"""),
("常见问题","""<h2>识别与导出</h2>
<h3>为什么识别有遗漏？</h3>混合页面可能只提取到文字层。可用“本页 OCR”重新识别。视图旋转不会改变原件或识别方向。人工修改过的页面受覆盖保护。
<h3>取消后怎么办？</h3>当前页处理完毕后停止。再次识别会跳过成功页。失败时可点击“重试失败项”。
<h3>为什么没有可导出的字段？</h3>先保存校正文字，再逐项确认字段。修改正文会让旧确认失效。
<h3>如何保管文档？</h3>从文件菜单创建 ZIP 备份。备份含原件副本和数据库，未加密，请妥善保管。普通删除移至文档菜单的回收站，可还原。"""),
("快捷键","""<h2>常用操作</h2><p>Ctrl+O　导入文档</p><p>Ctrl+F　搜索，回车执行</p>
<p>Ctrl+R　开始或继续识别</p><p>Ctrl+S　保存校正</p><p>Ctrl+E　导出</p>
<p>Ctrl+Shift+C　复制当前页文字</p><p>Ctrl+G　定位页码</p><p>Delete　在文档列表中删除</p><p>F1　帮助中心</p>"""),
("关于软件",f"""<h2>智文识别 {__version__}</h2><p>智能文档识别与信息提取管理系统 · Windows 开发预览版</p>
<p>本地处理中文和英文印刷体。支持单文件 1 GiB，单份 PDF 2000 页，独立图片 4000 万像素。</p>
<p>识别结果和候选字段需人工核对。文档库与备份均未加密。</p>
<p>主要组件包括 PySide6、PaddleOCR、PaddlePaddle、PDFium、SQLite、Pillow 和 python-docx。</p>""")]

def help_dialog(parent,index):
    d=QDialog(parent)
    d.setWindowTitle("帮助中心")
    d.resize(570,450)
    d.setAttribute(Qt.WA_DeleteOnClose)
    box=QVBoxLayout(d)
    tabs=QTabWidget()
    for title,html in HELP:
        text=QTextBrowser()
        text.setHtml(html)
        tabs.addTab(text,title)
    tabs.setCurrentIndex(index)
    box.addWidget(tabs)
    push(box,"关闭",d.close)
    d.show()
    return d
