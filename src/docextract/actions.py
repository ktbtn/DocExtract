from pathlib import Path
import json,os,uuid
from datetime import datetime
from PySide6.QtCore import Qt,QTimer,QSize
from PySide6.QtWidgets import (QApplication,QLabel,QMenu,QMessageBox,QFileDialog,
    QDialog,QVBoxLayout,QHBoxLayout,QSizePolicy,QStyle,QWidget)
from PySide6.QtGui import QShortcut,QKeySequence,QPixmap,QPainter,QColor,QPen,QIcon
from .dialogs import Settings,execute,Results,help_dialog,push
from .operations import backup,delete_documents

class Title(QLabel):
    def setText(self,value):
        self.full=value
        self.setToolTip(value)
        self.fit()
    def fit(self):
        super().setText(self.fontMetrics().elidedText(getattr(self,"full",""),Qt.ElideMiddle,max(10,self.width()-6)))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()

def glyph(name,color="#175f59"):
    pix=QPixmap(48,48)
    pix.fill(Qt.transparent)
    painter=QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(2,2)
    painter.setPen(QPen(QColor(color),1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    paths={
        "add":[[4,12,20,12],[12,4,12,20]],
        "scan":[[3,9,3,4,8,4],[16,4,21,4,21,9],[3,15,3,20,8,20],[16,20,21,20,21,15],[6,12,18,12]],
        "export":[[4,15,4,20,20,20,20,15],[12,15,12,3],[6,9,12,3,18,9]],
        "copy":[[7,7,20,7,20,21,7,21,7,7],[3,16,3,3,15,3]],
        "save":[[4,13,10,19,21,5]],
        "prev":[[15,5,8,12,15,19]],"next":[[9,5,16,12,9,19]],
        "minus":[[4,12,20,12]],
        "rotate":[[4,10,8,5,15,5,20,10,20,16,15,21,9,21],[4,4,4,10,10,10]],
        "fit":[[3,5,21,5,21,19,3,19,3,5],[7,9,7,15],[17,9,17,15]],
        "trash":[[3,6,21,6],[6,6,7,21,17,21,18,6],[9,6,9,3,15,3,15,6],[10,10,10,17],[14,10,14,17]]}
    for line in paths[name]:
        for i in range(0,len(line)-2,2):
            painter.drawLine(*line[i:i+4])
    painter.end()
    return QIcon(pix)

def decorate(btn,name,tip,white=False):
    btn.setIcon(glyph(name,"white" if white else "#175f59"))
    btn.setIconSize(QSize(17,17))
    btn.setToolTip(tip)
    btn.setAccessibleName(tip)

class Actions:
    def init_actions(self):
        self.setAcceptDrops(True)
        self.pref_path=self.lib.root/"preferences.json"
        try:
            self.pref=json.loads(self.pref_path.read_text(encoding="utf8"))
            if not isinstance(self.pref,dict):
                self.pref={}
        except (OSError,ValueError):
            self.pref={}
        for key,kind in dict(auto_dir=str,auto_keep=int,auto_hours=int,threshold=int,folder=str,size=int,dpi=int,layer=bool,headings=bool,guided=bool).items():
            if type(self.pref.get(key)) is not kind:
                self.pref.pop(key,None)
        for key,minimum,maximum in [("auto_hours",0,8760),("auto_keep",1,100),("threshold",0,100),("size",9,24),("dpi",100,300)]:
            if not minimum<=self.pref.get(key,minimum)<=maximum:
                self.pref.pop(key,None)
        self.apply_size()
        self.docs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.docs.customContextMenuRequested.connect(self.context)
        self.docs.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.docs.setTextElideMode(Qt.ElideMiddle)
        self.docs.setAcceptDrops(False)
        self.docs.viewport().setAcceptDrops(False)
        self.docs.setToolTip("按住 Ctrl 多选，右键查看更多操作")
        self.canvas.setTextFormat(Qt.PlainText)
        self.edit.setAcceptDrops(False)
        self.raw.setAcceptDrops(False)
        self.search.setAcceptDrops(False)
        self.edit.document().modificationChanged.connect(self.page_label)
        self.edit.textChanged.connect(self.page_label)
        self.tabs.currentChanged.connect(self.page_label)
        self.fields.currentItemChanged.connect(self.field_actions)
        self.filemenu=self.menuBar().addMenu("文件(&F)")
        self.docmenu=self.menuBar().addMenu("文档(&D)")
        self.menuBar().addAction("设置",self.settings)
        self.help_menu=self.menuBar().addMenu("帮助(&H)")
        def action(menu,text,fn,key=""):
            a=menu.addAction(text)
            a.triggered.connect(lambda checked=False:fn())
            if key:
                a.setShortcut(QKeySequence(key))
            return a
        self.importaction=action(self.filemenu,"导入文档…",self.pick,"Ctrl+O")
        self.exportaction=action(self.filemenu,"导出…",self.exportbtn.click,"Ctrl+E")
        self.backaction=action(self.filemenu,"备份文档库…",self.backup_dialog)
        self.filemenu.addSeparator()
        action(self.filemenu,"退出",self.close)
        self.runaction=action(self.docmenu,"开始或继续识别",self.runbtn.click,"Ctrl+R")
        self.forceaction=action(self.docmenu,"本页 OCR",self.force.click)
        self.saveaction=action(self.docmenu,"保存校正",self.savebtn.click,"Ctrl+S")
        self.copyaction=action(self.docmenu,"复制本页文字",self.copybtn.click,"Ctrl+Shift+C")
        self.searchaction=action(self.docmenu,"搜索文档",self.search.setFocus,"Ctrl+F")
        self.jumpaction=action(self.docmenu,"跳转页码",self.focus_page,"Ctrl+G")
        self.docmenu.addSeparator()
        self.metaaction=action(self.docmenu,"文档属性…",self.meta.click)
        self.delaction=action(self.docmenu,"从文档库删除…",self.removebtn.click)
        self.deletekey=QShortcut(QKeySequence("Delete"),self.docs,activated=self.removebtn.click)
        self.deletekey.setContext(Qt.WidgetShortcut)
        action(self.help_menu,"帮助中心",lambda:self.show_help(0),"F1")
        self.guideaction=action(self.help_menu,"重新查看新手引导",self.guide)
        action(self.help_menu,"快速入门",lambda:self.show_help(0))
        action(self.help_menu,"常见问题",lambda:self.show_help(1))
        action(self.help_menu,"快捷键",lambda:self.show_help(2))
        action(self.help_menu,"关于智文识别",lambda:self.show_help(3))
        self.setWindowIcon(glyph("scan"))
        for b,name,tip,primary in [(self.addbtn,"add","导入文档  Ctrl+O",False),
                (self.runbtn,"scan","识别所选文档的未完成页  Ctrl+R",True),
                (self.savebtn,"save","保存并重新提取字段  Ctrl+S",True),
                (self.exportbtn,"export","导出  Ctrl+E",False),
                (self.copybtn,"copy","复制当前页全文  Ctrl+Shift+C",False),
                (self.removebtn,"trash","从文档库删除所选文档",False)]:
            decorate(b,name,tip,primary)
        self.resume_items=[]
        self.bad_pages={}
        self.setMinimumSize(840,510)

    def focus_page(self):
        self.jump.setFocus()
        self.jump.selectAll()

    def show_help(self,index):
        self.help_window=help_dialog(self,index)

    def write_preferences(self,changes):
        values={**self.pref,**changes}
        tmp=self.pref_path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(values,ensure_ascii=False,indent=2),encoding="utf8")
            tmp.replace(self.pref_path)
            self.pref=values
            return True
        except OSError as exc:
            self.warn(exc)
            return False

    def apply_size(self):
        size=self.pref.get("size",11)
        if not isinstance(size,int) or not 9<=size<=24:
            size=11
        for edit in (self.edit,self.raw):
            edit.setStyleSheet(f"font-size:{size}pt;")

    def settings(self):
        d=Settings(self)
        if d.exec() and self.write_preferences(d.values):
            self.apply_size()
            self.refresh_proof()
            self.status.setText("设置已保存，识别参数从下一批任务开始生效")

    def guide(self):
        d=QDialog(self)
        self.welcome=d
        d.setWindowTitle("欢迎使用智文识别")
        d.setMinimumWidth(430)
        d.setAttribute(Qt.WA_DeleteOnClose)
        box=QVBoxLayout(d)
        box.setContentsMargins(24,22,24,22)
        box.setSpacing(15)
        title=QLabel("把图片和 PDF 整理成可搜索的文字")
        title.setObjectName("heading")
        box.addWidget(title)
        for name,tip in [("导入文档","把文件拖进窗口，或按 Ctrl+O 选择。"),
                        ("识别与校正","点击开始识别，对照原件修改文字，按 Ctrl+S 保存。"),
                        ("导出结果","按 Ctrl+E 选择范围。导出 CSV 前请先确认字段。")]:
            box.addWidget(QLabel(f"<b>{name}</b><br>{tip}"))
        box.addWidget(QLabel("文档仅保存在本机。可在帮助菜单重新查看本引导。"))
        row=QHBoxLayout()
        box.addLayout(row)
        push(row,"跳过",d.reject)
        row.addStretch()
        push(row,"导入第一份文档" if not self.uid else "选择文档",d.accept,True)
        d.finished.connect(self.guide_done)
        d.open()

    def guide_done(self,code):
        self.write_preferences({"guided":True})
        if code:
            QTimer.singleShot(0,self.pick)

    def context(self,pos):
        item=self.docs.itemAt(pos)
        menu=QMenu(self)
        if item:
            if not item.isSelected():
                self.docs.setCurrentItem(item)
            if item is not self.docs.currentItem() and not item.isSelected():
                return
            menu.addActions([self.runaction,self.exportaction])
            if len(self.docs.selectedItems())==1:
                menu.addActions([self.forceaction,self.copyaction,self.metaaction])
            menu.addSeparator()
            menu.addAction(self.delaction)
        else:
            menu.addAction(self.importaction)
        menu.exec(self.docs.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def dragEnterEvent(self,event):
        if not self.busy and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self,event):
        files=[url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if files and not self.busy and self.guard():
            event.acceptProposedAction()
            self.start("import",files)

    def copy_page(self):
        text=(self.raw if self.tabs.currentIndex()==1 else self.edit).toPlainText()
        if text.strip():
            QApplication.clipboard().setText(text)
            self.status.setText(f"已复制第 {self.index+1} 页文字，共 {len(text)} 个字符")

    def field_actions(self,*args):
        item=self.fields.currentItem()
        self.confirmbtn.setEnabled(bool(item and item.data(Qt.UserRole)) and not self.busy
                                   and not self.edit.document().isModified())

    def page_label(self,*args):
        if not hasattr(self,"copyaction"):
            return
        visible=bool(self.page)
        modified=self.edit.document().isModified()
        self.copybtn.setEnabled(visible and self.tabs.currentIndex()!=2 and bool(
            (self.raw if self.tabs.currentIndex()==1 else self.edit).toPlainText().strip()))
        self.copyaction.setEnabled(self.copybtn.isEnabled())
        self.field_actions()
        if not visible:
            self.state.clear()
            return
        row=self.page
        key=(self.uid,self.index+1)
        good=row["recognition_state"]=="succeeded"
        if modified:
            label="有未保存修改 · Ctrl+S"
        elif self.busy and self.mode=="ocr" and key in self.queued:
            label="正在识别" if key==self.active_page else "等待识别"
        elif key in self.bad_pages:
            label="重识别失败 · 保留原结果" if good else "识别失败"
        elif row["source_kind"]=="region":
            label="已保存局部文字"
        elif good:
            label="已校正" if row["current_text"]!=row["raw_text"] else ("已读取文字层" if row["source_kind"]=="pdf_text" else "OCR 已完成")
            if not row["current_text"].strip():
                label="本页无有效文字"
        elif not good and key in self.paused:
            label="已暂停 · 可继续识别"
        else:
            label="未识别"
        self.state.setText(label)
        self.state.setToolTip(self.bad_pages.get(key,label))
        self.edit.setPlaceholderText("未检测到文字，可手动补录。" if good else "点击「开始识别」处理文档，或用「本页 OCR」只识别这一页。")
        self.raw.setPlaceholderText("暂无原始文字")
        self.savebtn.setEnabled((good or self.partial) and not self.busy and modified)
        if hasattr(self,"check"):
            self.update_info()
        self.saveaction.setEnabled(self.savebtn.isEnabled())

    def sync_actions(self):
        ready=bool(self.uid) and not self.busy
        for action in (self.metaaction,self.delaction,self.forceaction,self.exportaction,self.runaction):
            action.setEnabled(ready)
        self.searchaction.setEnabled(ready)
        self.importaction.setEnabled(not self.busy)
        self.backaction.setEnabled(not self.busy)
        self.guideaction.setEnabled(not self.busy)
        self.removebtn.setEnabled(ready)
        self.jumpaction.setEnabled(self.jump.isEnabled())
        self.emptybutton.setEnabled(not self.busy)
        self.resume.setVisible(bool(self.resume_items) and not self.busy)
        self.document_progress()
        self.page_label()

    def document_progress(self):
        self.runbtn.setText("开始识别")
        if self.uid:
            count=self.lib.db.execute("SELECT COUNT(*) FROM pages WHERE document_id=? AND recognition_state='succeeded'",(self.uid,)).fetchone()[0]
            self.docprogress.setText(f"已完成 {count} / {self.jump.maximum()} 页")
            if 0<count<self.jump.maximum():
                self.runbtn.setText("继续识别")

    def remove_docs(self):
        if self.busy or not self.uid or not self.guard():
            return
        selected=self.docs.selectedItems() or [self.docs.currentItem()]
        ids=[item.data(Qt.UserRole) for item in selected]
        label=selected[0].toolTip()[:55] if len(ids)==1 else f"选中的 {len(ids)} 份文档"
        if QMessageBox.warning(self,"从文档库删除",f"确定删除「{label}」？\n移入回收站，可从文档菜单还原。\n导入时的源文件会保留。",
                               QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        self.status.setText("正在删除库内副本…")
        try:
            if self.preview:
                self.preview.wait()
            from .safety import move
            move(self.lib,ids)
            for attr in ("failed","resume_items"):
                setattr(self,attr,[x for x in getattr(self,attr) if not isinstance(x,list) or x[0] not in ids])
            self.retry.setVisible(bool(self.failed))
            self.reload()
            self.status.setText(f"已移入回收站  {len(ids)} 份，源文件已保留")
        except Exception as exc:
            self.warn(exc)

    def backup_dialog(self):
        if self.busy or not self.guard():
            return
        try:
            self.backup_folder().mkdir(parents=True,exist_ok=True)
        except OSError as exc:
            return self.warn(exc)
        default=self.backup_folder()/("智文备份-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".zip")
        path,_=QFileDialog.getSaveFileName(self,"新建备份（含原件与数据库，未加密）",str(default),"ZIP (*.zip)")
        if not path:
            return
        dest=Path(path)
        if dest.suffix.lower()!=".zip":
            dest=dest.with_name(dest.name+".zip")
        try:
            if dest.exists():
                raise ValueError("请使用新文件名，已有备份不会被覆盖。")
            count=execute(self,"备份文档库",lambda lib,notify:backup(lib,dest,notify))
            self.status.setText(f"备份已校验 · {count} 份文档")
            self.result=Results(self,[(dest,0,0)],backup=True)
            self.result.show()
        except Exception as exc:
            self.warn(exc)

    def continue_work(self):
        if self.resume_items and self.guard():
            self.start(self.mode,list(self.resume_items),carry_failed=list(self.failed))
