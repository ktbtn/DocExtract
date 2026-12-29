from pathlib import Path
import os,sys,json,tempfile,uuid
from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QPixmap,QImage,QKeySequence,QShortcut,QTransform
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QPushButton,QLabel,QLineEdit,QListWidget,QListWidgetItem,QSplitter,QPlainTextEdit,
    QMessageBox,QFileDialog,QProgressBar,QScrollArea,QTabWidget,QInputDialog,QMenu,
    QAbstractItemView,QDialog,QFormLayout,QDialogButtonBox,QCheckBox)
from .library import Library
from .render import render_page
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QSpinBox

class Preview(QThread):
    ready=Signal(int,object,str)
    def __init__(self,parent,token,path,number):
        super().__init__(parent)
        self.args=token,path,number

    def run(self):
        token,path,number=self.args
        try:
            with render_page(path,number) as image:
                image.thumbnail((3000,3000))
                result=QImage(image.tobytes(),image.width,image.height,image.width*3,QImage.Format_RGB888).copy()
            self.ready.emit(token,result,"")
        except Exception as exc:
            self.ready.emit(token,None,str(exc))

from .exports import export_document

ROOT=Path(__file__).resolve().parents[2]
ROLE=Qt.ItemDataRole.UserRole
YES=QMessageBox.StandardButton.Yes
STYLE="""
QWidget {font: 10pt 'Microsoft YaHei UI'; color:#1b3142;background:#f3f6f8}
QLabel#brand {font: bold 17pt 'Microsoft YaHei UI';color:#103b45}
QLabel#heading {font: bold 12pt 'Microsoft YaHei UI'}
QPushButton,QLineEdit {background:white;border:1px solid #ccd7df;border-radius:6px;padding:7px 11px}
QPushButton:hover {background:#e7f4f1;border-color:#87b9b2}
QPushButton#primary {background:#08695f;color:white;border:1px solid #08695f;font-weight:bold}
QPushButton#primary:hover {background:#07594f}
QPushButton:disabled,QPushButton#primary:disabled {background:#edf1f3;color:#85929a;border-color:#d8e1e6}
QListWidget,QPlainTextEdit,QScrollArea {border:1px solid #dce3e8;background:white;border-radius:7px;padding:4px}
QPlainTextEdit {font: 11pt 'Microsoft YaHei UI';padding:10px;selection-background-color:#14796f}
QListWidget::item {padding:10px 6px;border-bottom:1px solid #edf1f4}
QListWidget::item:selected {background:#d9f0eb;color:#07594f}
QTabBar::tab {padding:9px 12px;background:#eef2f5}
QTabBar::tab:selected {color:#08695f;border-bottom:2px solid #08695f;background:white}
QTabWidget::pane {border:0}
QProgressBar {border:none;background:#dce7e9;border-radius:4px;text-align:center}
QProgressBar::chunk {background:#65cabc}
QSplitter::handle {background:transparent}
QSplitter::handle:hover {background:#bedbd6}
QMenuBar,QMenu {background:white;padding:3px}
QMenu::item,QMenuBar::item {padding:5px 12px}
QMenu::item:selected,QMenuBar::item:selected {background:#daf0eb;color:#07594f}
QComboBox,QSpinBox {background:white;border:1px solid #cdd9df;border-radius:5px;padding:5px}
QLineEdit:focus,QPlainTextEdit:focus,QSpinBox:focus {border:1px solid #128477}
QPushButton:pressed {background:#c6e5de}
QPushButton:checked:enabled {background:#d9f0eb;color:#07594f;border:1px solid #13776e}
QPlainTextEdit {selection-color:white}
QCheckBox::indicator:unchecked {border:1px solid #78929e;background:white;border-radius:3px}
QCheckBox::indicator {width:14px;height:14px}
QPushButton#small {padding:6px 7px}
QLabel#state {color:#096957;font-weight:bold}
QLabel#muted {color:#546878}
QWidget#empty {background:white;border:1px solid #d7e1e6;border-radius:12px}
QWidget#empty QLabel {background:white}
QDialog {background:#f3f6f8}
QTextBrowser {background:white;border:1px solid #dce3e8;padding:12px}
QTabBar::tab {padding:8px}
QProgressBar {min-height:18px}

"""
def pane():
    widget=QWidget()
    layout=QVBoxLayout(widget)
    layout.setContentsMargins(0,0,0,0)
    layout.setSpacing(9)
    return widget,layout

def bar(layout):
    line=QHBoxLayout()
    layout.addLayout(line)
    return line

def button(layout,label,callback,primary=False):
    b=QPushButton(label)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(lambda checked=False: callback())
    layout.addWidget(b)
    return b

from .actions import Actions,Title,decorate
from .dialogs import execute,Results
from .operations import export_batch
from PySide6.QtWidgets import QSizePolicy
from .proof import Proof
from .overlay import Canvas
from .maintenance import Maintenance
from . import runtime,safety
class Window(Maintenance,Proof,Actions,QMainWindow):
    def __init__(self,data=ROOT/"data"):
        super().__init__()
        from PySide6.QtGui import QFontDatabase
        for name in ("msyh.ttc","msyhbd.ttc"):
            font=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"/name
            if font.exists():
                QFontDatabase.addApplicationFont(str(font))
        self.lib=Library(data)
        runtime.reconcile(self.lib)
        self.uid=None
        self.page=None
        self.index=0
        self.busy=False
        self.pix=None
        self.preview=None
        self.token=0
        self.request=None
        self.failed=[]
        self.zoom=0
        self.angle=0
        self.setWindowTitle("智文识别 · 本地工作台")
        available=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1280,available.width()-36),min(780,available.height()-50))
        self.paused=set()
        self.queued=set()
        self.active_page=None
        base,layout=pane()
        layout.setContentsMargins(18,16,18,14)
        self.setCentralWidget(base)
        header=bar(layout)
        brand=QLabel("智文识别")
        brand.setObjectName("brand")
        header.addWidget(brand)
        header.addStretch()
        self.addbtn=button(header,"导入文档",self.pick)
        self.runbtn=button(header,"开始识别",self.recognize,True)
        self.force=button(header,"本页 OCR",self.force_page)
        self.exportbtn=button(header,"导出",self.export)
        self.force.setToolTip("仅识别当前页，忽略 PDF 文字层")
        self.empty=QWidget()
        self.empty.setObjectName("empty")
        blank=QVBoxLayout(self.empty)
        blank.addStretch()
        self.emptytitle=QLabel()
        self.emptytitle.setObjectName("brand")
        self.emptyhint=QLabel()
        self.emptyhint.setObjectName("muted")
        for label in (self.emptytitle,self.emptyhint):
            blank.addWidget(label,0,Qt.AlignCenter)
        self.emptybutton=button(blank,"导入文档",lambda:self.search.clear() if self.search.text() else self.pick(),True)
        blank.setAlignment(self.emptybutton,Qt.AlignCenter)
        blank.addStretch()
        layout.addWidget(self.empty,1)
        split=self.split=QSplitter()
        split.setChildrenCollapsible(False)
        split.splitterMoved.connect(lambda *args:self.draw())
        split.setHandleWidth(12)
        layout.addWidget(split,1)
        left,l=pane()
        mid,m=pane()
        right,r=pane()
        for widget in [left,mid,right]:
            split.addWidget(widget)
        split.setSizes([250,560,400])
        left.setMinimumWidth(172)
        mid.setMinimumWidth(324)
        right.setMinimumWidth(245)
        self.search=QLineEdit()
        self.search.setPlaceholderText("搜索标题、正文或标签")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.filter)
        l.addWidget(self.search)
        self.search.textChanged.connect(lambda s: self.filter() if not s and not self.busy else None)
        self.docs=QListWidget()
        self.docs.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.docs.currentItemChanged.connect(self.switch)
        l.addWidget(self.docs,1)
        props=bar(l)
        self.meta=button(props,"文档属性",self.metadata)
        self.removebtn=button(props,"删除",self.remove_docs)
        self.removebtn.setObjectName("small")
        self.heading=Title()
        self.heading.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.heading.setObjectName("heading")
        self.heading.setMinimumWidth(10)
        self.heading.setMaximumHeight(36)
        self.heading.setTextFormat(Qt.PlainText)
        m.addWidget(self.heading)
        self.docprogress=QLabel()
        self.docprogress.setObjectName("muted")
        m.addWidget(self.docprogress)
        self.scroll=QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.canvas=Canvas(self)
        self.canvas.setAlignment(Qt.AlignCenter)
        self.scroll.setWidget(self.canvas)
        m.addWidget(self.scroll,1)
        controls=bar(m)
        controls.setSpacing(4)
        self.prev=button(controls,"",lambda:self.turn(-1))
        self.jump=QSpinBox()
        self.jump.setButtonSymbols(QSpinBox.NoButtons)
        self.jump.setToolTip("输入页码后按回车跳转")
        self.jump.setKeyboardTracking(False)
        self.jump.valueChanged.connect(self.goto)
        controls.addWidget(self.jump)
        self.counter=QLabel()
        controls.addWidget(self.counter)
        self.next=button(controls,"",lambda:self.turn(1))
        controls.addStretch()
        self.tools=[]
        for icon,tip,fn in [("minus","缩小",lambda:self.scale(.8)),("fit","适应窗口",lambda:self.scale(0)),
                            ("add","放大",lambda:self.scale(1.25)),("rotate","顺时针旋转预览",self.rotate)]:
            tool=button(controls,"",fn)
            tool.setObjectName("small")
            decorate(tool,icon,tip)
            self.tools.append(tool)
        for tool,icon,tip in [(self.prev,"prev","上一页"),(self.next,"next","下一页")]:
            tool.setObjectName("small")
            decorate(tool,icon,tip)
        self.state=QLabel()
        self.state.setObjectName("state")
        r.addWidget(self.state)
        self.tabs=QTabWidget()
        self.edit=QPlainTextEdit()
        self.edit.setPlaceholderText("识别后可在这里校正文字")
        self.raw=QPlainTextEdit()
        self.raw.setReadOnly(True)
        fields,f=pane()
        self.fields=QListWidget()
        self.fieldhint=QLabel("尚无候选字段。识别或保存后自动提取日期、金额和编号。")
        self.fieldhint.setWordWrap(True)
        f.addWidget(self.fieldhint)
        f.addWidget(self.fields)
        self.confirmbtn=button(f,"确认选中字段",self.confirm)
        for widget,title in [(self.edit,"校正文字"),(self.raw,"识别原文"),(fields,"字段")]:
            self.tabs.addTab(widget,title)
        r.addWidget(self.tabs,1)
        editbar=bar(r)
        self.copybtn=button(editbar,"复制全文",self.copy_page)
        self.savebtn=button(editbar,"保存修改",self.save,True)
        footer=bar(layout)
        self.status=Title()
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setMinimumWidth(20)
        footer.addWidget(self.status,1)
        self.progress=QProgressBar()
        self.progress.setMaximumWidth(220)
        footer.addWidget(self.progress)
        self.cancel=button(footer,"取消剩余任务",self.stop)
        self.resume=button(footer,"继续剩余任务",self.continue_work)
        self.retry=button(footer,"重试失败项",self.retry_failed)
        self.progress.hide()
        self.cancel.hide()
        self.retry.hide()
        self.init_actions()
        self.setup_maintenance()
        self.init_proof(m,r)
        self.reload()
        if self.edit.document().isModified():
            self.status.setText("已恢复草稿，请核对并按 Ctrl+S 保存")
            return
        self.status.setText("本地文档库  ·  选中文档后可识别，按住 Ctrl 可多选")

    def warn(self,msg):
        QMessageBox.warning(self,"智文识别",str(msg))

    def guard(self):
        if not self.edit.document().isModified():
            if self.draft_timer.isActive():
                self.autodraft()
            return True
        B=QMessageBox.StandardButton
        answer=QMessageBox.question(self,"修改未保存","保存当前页的修改？",B.Save|B.Discard|B.Cancel,B.Save)
        if answer==B.Save:
            return self.save()
        if answer==B.Discard:
            self.clear_draft()
            self.partial=False
            self.edit.setPlainText(self.page["current_text"])
            self.controls()
            return True
        return False

    def filter(self):
        if not self.busy and self.guard():
            self.reload()

    def reload(self,focus=None):
        self.docs.blockSignals(True)
        self.docs.clear()
        selected=0
        for i,doc in enumerate(self.lib.documents(self.search.text().strip(),self.order,self.state_filter)):
            item=QListWidgetItem(("★ " if doc["favorite"] else "")+doc["title"]+f"\n{doc['category'] or '未分类'}  ·  {doc['page_count']} 页")
            item.setData(ROLE,doc["id"])
            item.setToolTip(doc["title"])
            self.docs.addItem(item)
            if doc["id"]==(focus or self.uid):
                selected=i
        self.docs.setCurrentRow(selected)
        self.docs.blockSignals(False)
        self.switch(self.docs.currentItem(),None)

    def switch(self,item,old):
        if old and not self.guard():
            self.docs.blockSignals(True)
            self.docs.setCurrentItem(old)
            self.docs.blockSignals(False)
            return
        uid=item.data(ROLE) if item else None
        if uid!=self.uid:
            self.index=0
        self.uid=uid
        self.heading.setText(item.toolTip() if item else "文档预览")
        self.split.setVisible(bool(uid))
        self.empty.setVisible(not uid)
        searching=bool(self.search.text())
        self.emptytitle.setText("没有匹配的文档" if searching else "从一份文档开始")
        self.emptyhint.setText("换个关键词，或返回文档库查看全部文件。" if searching else "拖入 PDF、JPG 或 PNG，识别后即可校正、搜索和导出。")
        self.emptybutton.setText("返回全部文档" if searching else "选择文件…")
        self.tabs.setCurrentIndex(0)
        self.show_page()

    def show_page(self):
        self.loading=True
        pages=self.lib.page_count(self.uid) if self.uid else 0
        self.page=self.lib.page(self.uid,self.index+1) if pages else None
        self.prev.setEnabled(self.index>0)
        self.next.setEnabled(self.index+1<pages)
        self.jump.blockSignals(True)
        self.jump.setRange(1,max(1,pages))
        self.jump.setValue(self.index+1)
        self.jump.setEnabled(pages>1)
        self.jump.blockSignals(False)
        self.counter.setText(f"/ {pages}" if pages else "—")
        self.zoom=self.angle=0
        self.pix=None
        self.token+=1
        self.request=None
        for tool in self.tools:
            tool.setEnabled(False)
        self.canvas.clear()
        if pages:
            self.canvas.setText("正在加载本页…")
            self.request=(self.token,self.lib.source_path(self.uid),self.index+1)
            self.start_preview()
        else:
            self.canvas.setText("未找到文档" if self.search.text() else "导入图片或 PDF，开始整理文档")
        self.canvas.adjustSize()
        self.edit.setPlainText(self.page["current_text"] if pages else "")
        self.raw.setPlainText(self.page["raw_text"] if pages else "")
        self.load_proof()
        self.refresh_fields()
        self.controls()

    def goto(self,number):
        if self.guard():
            self.index=number-1
            self.show_page()
        else:
            self.jump.blockSignals(True)
            self.jump.setValue(self.index+1)
            self.jump.blockSignals(False)

    def start_preview(self):
        if self.preview is not None or not self.request:
            return
        self.preview=Preview(self,*self.request)
        self.request=None
        self.preview.ready.connect(self.preview_ready)
        self.preview.finished.connect(self.preview_end)
        self.preview.start()

    def preview_end(self):
        self.preview.deleteLater()
        self.preview=None
        self.start_preview()

    def preview_ready(self,token,image,error):
        if token!=self.token:
            return
        if image is None:
            self.canvas.setText("预览失败  "+error[:100])
            self.canvas.adjustSize()
        else:
            self.pix=QPixmap.fromImage(image)
            self.refresh_proof()
            for tool in self.tools:
                tool.setEnabled(True)
            self.draw()

    def controls(self):
        ready=bool(self.page) and not self.busy
        for b in [self.meta,self.force,self.runbtn,self.exportbtn]:
            b.setEnabled(ready)
        editable=ready and (self.page["recognition_state"]=="succeeded" or self.partial)
        self.edit.setReadOnly(not editable)
        self.savebtn.setEnabled(editable)
        self.confirmbtn.setEnabled(editable)
        self.search.setEnabled(not self.busy)
        self.addbtn.setEnabled(not self.busy)
        self.sync_actions()
        self.refresh_proof()

    def refresh_fields(self):
        self.fields.clear()
        if not self.page:
            return
        for row in self.lib.db.execute("SELECT * FROM fields WHERE page_id=? AND status!='stale'",(self.page["id"],)):
            label={"amount":"金额","date":"日期","number":"编号"}[row["kind"]]
            state="已确认" if row["status"]=="confirmed" else "待确认"
            item=QListWidgetItem(f"{label}   {row['value']}    {state}\n{row['evidence']}")
            item.setToolTip(item.text())
            item.setData(ROLE,row["id"] if state=="待确认" else None)
            self.fields.addItem(item)
        self.fieldhint.setVisible(not self.fields.count())
        self.tabs.setTabText(2,f"字段 ({self.fields.count()})")

    def draw(self):
        if not self.pix:
            return
        pix=self.pix.transformed(QTransform().rotate(self.angle))
        frame=self.scroll.viewport().size()
        fit=min(frame.width()/pix.width(),frame.height()/pix.height())
        ratio=min(self.zoom or fit,5500/max(pix.width(),pix.height()))
        dpr=self.devicePixelRatioF()
        ratio=min(ratio,5500/(dpr*max(pix.width(),pix.height())))
        shown=pix.scaledToWidth(max(1,round(pix.width()*ratio*dpr)),Qt.SmoothTransformation)
        shown.setDevicePixelRatio(dpr)
        self.canvas.setPixmap(shown)
        self.canvas.adjustSize()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not hasattr(self,"resize_timer"):
            self.resize_timer=QTimer(self)
            self.resize_timer.setSingleShot(True)
            self.resize_timer.timeout.connect(self.draw)
        self.resize_timer.start(40)

    def scale(self,amount):
        if self.pix:
            base=self.pix.height() if self.angle%180 else self.pix.width()
            self.zoom=max(.05,self.canvas.width()/base*amount) if amount else 0
            self.draw()

    def rotate(self):
        self.angle=(self.angle+90)%360
        self.zoom=0
        self.draw()

    def turn(self,delta):
        if self.guard():
            self.index+=delta
            self.show_page()

    def save(self):
        if self.busy or not self.page or self.edit.isReadOnly():
            return False
        try:
            pid=self.page["id"]
            text=self.edit.toPlainText()
            if text!=self.page["current_text"]:
                self.lib.correct(pid,text,partial=self.partial,extract=True)
            else:
                self.lib.extract_fields(pid)
            self.clear_draft()
            self.partial=False
            self.page=self.lib.page(self.uid,self.index+1)
            self.edit.document().setModified(False)
            self.controls()
            self.refresh_fields()
            self.status.setText(f"第 {self.index+1} 页已保存，请在字段页核对提取结果")
            return True
        except Exception as error:
            runtime.failure("save",error)
            self.warn(error)
            return False

    def confirm(self):
        if self.edit.document().isModified():
            return self.warn("请先保存修改，再核对字段。")
        item=self.fields.currentItem()
        if item and item.data(ROLE):
            try:
                self.lib.confirm_field(item.data(ROLE))
                self.status.setText("字段已确认，可导出 CSV")
            except Exception as exc:
                return self.warn(exc)
            self.refresh_fields()

    def metadata(self):
        if not self.guard():
            return
        doc=self.lib.db.execute("SELECT * FROM documents WHERE id=?",(self.uid,)).fetchone()
        dialog=QDialog(self)
        dialog.setWindowTitle("文档属性")
        dialog.resize(380,220)
        form=QFormLayout(dialog)
        title=QLineEdit(doc["title"])
        cat=QLineEdit(doc["category"] or "")
        tags=QLineEdit("，".join(row[0] for row in self.lib.db.execute("SELECT name FROM tags WHERE document_id=?",(self.uid,))))
        star=QCheckBox("收藏")
        star.setChecked(bool(doc["favorite"]))
        for name,widget in [("标题",title),("分类",cat),("标签（逗号分隔）",tags),("",star)]:
            form.addRow(name,widget)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            try:
                self.lib.set_metadata(self.uid,title.text(),cat.text(),star.isChecked(),tags.text().replace("，",",").split(","))
                self.reload()
                self.status.setText("文档属性已保存")
            except Exception as error:
                self.warn(error)

    def export(self):
        if self.busy or not self.guard():
            return
        from .export_dialog import ExportDialog
        items={it.data(ROLE):it for it in self.docs.selectedItems() or [self.docs.currentItem()]}
        try:
            dialog=ExportDialog(self,self.lib,list(items),self.uid,self.index+1)
        except Exception as exc:
            return self.warn(exc)
        dialog.headings.setChecked(self.pref.get("headings",True))
        if not dialog.exec() or not dialog.targets:
            return
        items[self.uid]=self.docs.currentItem()
        ext=dialog.ext
        folder=QFileDialog.getExistingDirectory(self,"选择导出目录",self.pref.get("folder") or str(ROOT))
        if not folder:
            return
        if Path(folder).resolve().is_relative_to(self.lib.root):
            return self.warn("请选择文档库 data 目录以外的保存位置。")
        import re
        targets=[]
        reserved=set()
        for uid in dialog.targets:
            item=items[uid]
            stem=re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',item.toolTip())[:100].strip(". ") or "文档"
            if Path(stem).is_reserved():
                stem="_"+stem
            target=Path(folder)/f"{stem}.{ext}"
            n=1
            while target.exists() or target in reserved:
                n+=1
                target=Path(folder)/f"{stem} ({n}).{ext}"
            reserved.add(target)
            targets.append((uid,target))
        opt=dialog.selection()
        try:
            results,errors=execute(self,"导出文档",lambda lib,notify:export_batch(lib,targets,opt,notify))
        except Exception as exc:
            return self.warn(exc)
        skipped=dialog.skipped
        self.status.setText(f"已导出 {len(results)} 份 · {sum(r[1] for r in results)} 页 · 跳过 {skipped} 页 · 失败 {len(errors)} 份 · {folder}")
        if results:
            self.result=Results(self,results,skipped)
            self.result.show()
        if errors:
            self.warn("\n".join(errors[:10]))

    def pick(self):
        if self.busy or not self.guard():
            return
        files,_=QFileDialog.getOpenFileNames(self,"导入文档",str(ROOT),"文档 (*.png *.jpg *.jpeg *.pdf)")
        if files:
            self.start("import",files)

    def recognize(self):
        if not self.guard():
            return
        items=[]
        for item in self.docs.selectedItems() or [self.docs.currentItem()]:
            uid=item.data(ROLE)
            items.extend([uid,p["page_no"],False] for p in self.lib.pending(uid))
        if items:
            self.start("ocr",items)
        else:
            self.status.setText("所选文档均已识别。需要重识别时，请使用本页强制 OCR。")

    def force_page(self):
        if not self.guard():
            return
        if self.page["raw_text"]!=self.page["current_text"]:
            return self.warn("此页有人工修改，已阻止覆盖。")
        if self.page["revision"] and QMessageBox.question(self,"重新识别","重新识别成功后将替换原结果，字段需重新确认。继续？")!=YES:
            return
        self.start("ocr",[[self.uid,self.index+1,True]])

    def retry_failed(self):
        if self.guard():
            self.start(self.mode,list(self.failed),carry_paused=list(self.resume_items))

    def start(self,mode,items,*,carry_failed=None,carry_paused=None,enhance=None,previous=None,settings=None):
        if self.busy or getattr(self,"file_job",False) or not items:
            return
        continuing=carry_failed is not None or carry_paused is not None
        options=enhance if enhance is not None else (getattr(self,"enhance_config",{}) if continuing else {})
        self.job=ROOT/".tmp"/("zw07-"+uuid.uuid4().hex+".json")
        settings=settings or (getattr(self,"task_settings",self.pref) if continuing else self.pref)
        self.task_settings=dict(dpi=settings.get("dpi",144),layer=settings.get("layer",True))
        if continuing:
            previous=getattr(self,"task_id",None)
        try:
            self.job.parent.mkdir(exist_ok=True)
            config=dict(mode=mode,items=items,enhance=options,data=str(self.lib.root),dpi=settings.get("dpi",144),layer=settings.get("layer",True))
            if mode=="ocr":
                config["baseline"]=[self.lib.db.execute("SELECT revision FROM pages WHERE document_id=? AND page_no=?",(u,n)).fetchone()[0] for u,n,_ in items]
            raw=json.dumps(config)
            self.job.write_text(raw,encoding="utf-8")
            with self.lib.db:
                self.lib.db.execute("INSERT INTO tasks VALUES(?,?)",(self.job.stem,raw))
                if previous and not carry_paused:
                    self.lib.db.execute("DELETE FROM tasks WHERE token=?",(previous,))
            self.task_id=self.job.stem
        except Exception as exc:
            runtime.failure("queue",exc)
            self.warn(f"无法创建任务，请检查项目目录权限与磁盘空间。\n{exc}")
            return
        self.enhance_config=options
        self.mode=mode
        self.carry_failed=carry_failed or []
        self.carry_paused=carry_paused or []
        self.resume_items=[]
        self.queued={(x[0],x[1]) for x in items} if mode=="ocr" else set()
        self.active_page=tuple(items[0][:2]) if self.queued else None
        self.paused.difference_update(self.queued)
        self.items=items
        self.busy=True
        self.failed=[]
        self.errors=[]
        self.received=set()
        self.duplicates=0
        self.focus=None
        self.buffer=b""
        self.pickarea.setChecked(False)
        self.controls()
        self.unit="页" if mode=="ocr" else "份"
        self.progress.setRange(0,len(items)*100)
        self.progress.setFormat("%p%")
        self.progress.setValue(0)
        self.progress.show()
        self.progress.setToolTip(f"共 {len(items)} {self.unit}")
        self.retry.hide()
        self.cancel.show()
        self.cancel.setEnabled(True)
        self.status.setText("正在导入…" if mode=="import" else f"已处理 0 / {len(items)} 页，正在读取页面…")
        self.process=QProcess(self)
        self.process.setWorkingDirectory(str(ROOT))
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.finish)
        self.process.errorOccurred.connect(self.process_error)
        self.process.start(str(Path(sys.executable).with_name("python.exe")),["-u","-m","docextract.worker",str(self.job)])

    def process_error(self,error):
        if error==QProcess.FailedToStart:
            self.finish(-1)

    def read(self):
        self.buffer+=bytes(self.process.readAllStandardOutput())
        while b"\n" in self.buffer:
            line,self.buffer=self.buffer.split(b"\n",1)
            if not line.startswith(b"@DOC@"):
                continue
            rec=json.loads(line[5:])
            i=rec["index"]
            if "bytes_done" in rec:
                fraction=rec["bytes_done"]/rec["bytes_total"]
                self.progress.setValue(i*100+int(fraction*100))
                phase="校验" if fraction<=.5 else "复制"
                self.status.setText(f"导入第 {i+1}/{len(self.items)} 份 · {phase}中 · 本文件 {fraction:.0%}")
                continue
            self.received.add(i)
            if self.mode=="ocr":
                key=tuple(self.items[i][:2])
                self.queued.discard(key)
                self.active_page=tuple(self.items[i+1][:2]) if i+1<len(self.items) else None
                if "error" in rec:
                    self.bad_pages[key]=rec["error"]
                else:
                    self.bad_pages.pop(key,None)
                if key==(self.uid,self.index+1):
                    self.loading=True
                    self.page=self.lib.page(*key)
                    self.edit.setPlainText(self.page["current_text"])
                    self.raw.setPlainText(self.page["raw_text"])
                    self.load_proof()
                    self.refresh_fields()
                    self.sync_actions()
                else:
                    if key[0]==self.uid and (len(self.received)%10==0 or len(self.items)<30):
                        self.document_progress()
                    if self.active_page==(self.uid,self.index+1):
                        self.page_label()
            if "error" in rec:
                self.failed.append(self.items[i])
                if self.mode=="import":
                    name=Path(self.items[i]).name
                else:
                    uid,p,_=self.items[i]
                    name=self.lib.db.execute("SELECT title FROM documents WHERE id=?",(uid,)).fetchone()[0]+f" 第 {p} 页"
                self.errors.append(name+"  "+rec["error"])
            elif self.mode=="import":
                self.focus=self.focus or rec["doc"]
                self.duplicates+=int(rec["duplicate"])
            self.progress.setValue(len(self.received)*100)
            self.status.setText(f"已处理 {len(self.received)} / {len(self.items)} {self.unit}，失败 {len(self.failed)}")

    def stop(self):
        try:
            self.job.with_suffix(".stop").touch()
        except OSError as exc:
            self.warn(f"无法请求取消，当前任务仍会继续。\n{exc}")
            return
        self.cancel.setEnabled(False)
        self.status.setText("正在取消，等待当前项结束…")
        return True

    def finish(self,code,*args):
        self.read()
        stop=self.job.with_suffix(".stop")
        cancelled=stop.exists()
        missing=[item for i,item in enumerate(self.items) if i not in self.received]
        if code or (missing and not cancelled):
            self.failed.extend(missing)
            self.process.readAllStandardError()
            runtime.failure("worker_exit",RuntimeError())
            self.errors.append(f"后台任务异常结束（{code}），可在文件菜单继续未完成任务。")
        if cancelled and not code:
            self.resume_items=missing
            if self.mode=="ocr":
                self.paused.update(tuple(x[:2]) for x in missing)
        try:
            self.job.unlink(missing_ok=True)
            stop.unlink(missing_ok=True)
        except OSError as exc:
            self.errors.append(f"任务临时文件清理失败：{exc}")
        if hasattr(self,"task_id") and (not missing or cancelled):
            try:
                with self.lib.db:
                    if missing:
                        cfg=json.loads(self.lib.db.execute("SELECT config FROM tasks WHERE token=?",(self.task_id,)).fetchone()[0])
                        cfg["items"]=missing
                        cfg["offset"]=0
                        if self.mode=="ocr":
                            cfg["baseline"]=[v for i,v in enumerate(cfg["baseline"]) if i not in self.received]
                        self.lib.db.execute("UPDATE tasks SET config=? WHERE token=?",(json.dumps(cfg),self.task_id))
                    else:
                        self.lib.db.execute("DELETE FROM tasks WHERE token=?",(self.task_id,))
            except Exception as exc:
                runtime.failure("finish",exc)
        self.process.deleteLater()
        failed_now=len(self.failed)
        self.failed.extend(getattr(self,"carry_failed",[]))
        self.resume_items.extend(getattr(self,"carry_paused",[]))
        if self.resume_items and getattr(self,"carry_paused",[]):
            self.task_id=None
        self.busy=False
        self.cancel.hide()
        self.progress.hide()
        self.retry.setVisible(bool(self.failed))
        if self.focus:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        self.reload(self.focus)
        action="导入" if self.mode=="import" else "识别"
        self.status.setText(f"{action}结束  ·  已处理 {len(self.received)} / {len(self.items)} {self.unit}  ·  失败 {failed_now}"+
            (f"  ·  重复 {self.duplicates}" if self.mode=="import" else "")+("  ·  已取消剩余任务" if cancelled else ""))
        if self.errors:
            self.warn("\n".join(self.errors[:8]))

    def closeEvent(self,event):
        if getattr(self,"file_job",False):
            event.ignore()
            return
        if self.busy:
            event.ignore()
            if not self.stop():
                return
            self.status.setText("已请求取消，当前项结束后请再关闭窗口")
        elif self.guard():
            self.request=None
            if self.preview is not None:
                self.preview.wait()
            self.lib.close()
            event.accept()
        else:
            event.ignore()

if __name__=="__main__":
    app=QApplication(sys.argv)
    from PySide6.QtGui import QIcon
    if (ROOT/"resources/doc.ico").is_file():
        app.setWindowIcon(QIcon(str(ROOT/"resources/doc.ico")))
    from PySide6.QtCore import QTranslator,QLibraryInfo
    translation=QTranslator(app)
    if translation.load("qtbase_zh_CN",QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translation)
    app.setStyleSheet(STYLE)
    import contextlib
    stack=contextlib.ExitStack()
    try:
        runtime.configure(ROOT,"desktop")
        from .worker import offline
        sys.addaudithook(offline)
        stack.enter_context(runtime.lock(ROOT/"data","window"))
        with runtime.lock(ROOT/"data","worker"):
            safety.rollback(ROOT/"data")
            runtime.cleanup(ROOT,True)
            window=Window()
    except Exception as error:
        runtime.failure("startup",error)
        QMessageBox.critical(None,"启动失败",str(error))
        sys.exit(1)
    def handle_error(kind,error,tb):
        runtime.failure("desktop",error)
        window.warn("操作未完成，请检查磁盘空间、权限与文件占用。"+kind.__name__)
    sys.excepthook=handle_error
    window.show()
    if not window.pref.get("guided"):
        QTimer.singleShot(0,window.guide)
    QTimer.singleShot(300,lambda:window.maintain(window.resume_saved) if window.isVisible() else None)
    QTimer.singleShot(2000,window.automatic)
    result=app.exec()
    stack.close()
    sys.exit(result)

