from contextlib import closing
from pathlib import Path
import json,os,tempfile,shutil,sqlite3,sys
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QDialog,QFormLayout,QPushButton,QDialogButtonBox,QComboBox,QSpinBox,
    QLineEdit,QListWidget,QListWidgetItem,QMessageBox,QFileDialog,QApplication,QAbstractItemView)
from . import safety,runtime
from .library import Library
from .operations import backup,delete_documents
from .dialogs import execute

def form(w,title,fields):
    dialog=QDialog(w)
    dialog.setWindowTitle(title)
    dialog.setMinimumWidth(390)
    layout=QFormLayout(dialog)
    for label,widget in fields:
        layout.addRow(label,widget)
    buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addRow(buttons)
    return dialog.exec()

def choices(values,index=0):
    box=QComboBox()
    box.addItems(values)
    box.setCurrentIndex(index)
    return box

class Maintenance:
    def setup_maintenance(self):
        self.order=self.state_filter=0
        self.maintaining=False
        for menu,items in [
          (self.filemenu,[("自动备份设置…",self.schedule),("仅备份数据库…",self.snapshot),
            ("查验 / 恢复备份…",self.recover),("未完成任务…",self.resume_saved)]),
          (self.docmenu,[("回收站…",self.bin_dialog),("批量编辑属性…",self.multi),
            ("排序与筛选…",self.sorting),("校验 / 重新关联副本…",self.relink)]),
          (self.help_menu,[("本地诊断与缓存…",self.diagnostics)])]:
            for title,fn in items:
                menu.addAction(title,lambda checked=False,f=fn:self.maintain(f))
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.automatic)
        self.clock.start(60000)

    def maintain(self,fn):
        if self.busy or self.maintaining or not self.guard():
            return
        self.maintaining=True
        try:
            fn()
        except Exception as exc:
            runtime.failure(fn.__name__,exc)
            self.warn(exc)
        finally:
            self.maintaining=False

    def backup_folder(self):
        folder=Path(self.pref.get("auto_dir") or self.lib.root.parent/"backups")
        if folder.drive.startswith("\\\\") or not folder.resolve().is_relative_to(self.lib.root.parent) or folder.resolve().is_relative_to(self.lib.root):
            return self.lib.root.parent/"backups"
        return folder

    def schedule(self):
        hours,keep=QSpinBox(),QSpinBox()
        hours.setRange(0,8760)
        hours.setSpecialValueText("关闭")
        hours.setValue(self.pref.get("auto_hours",0))
        keep.setRange(1,100)
        keep.setValue(self.pref.get("auto_keep",3))
        path=QPushButton(str(self.backup_folder()))
        path.clicked.connect(lambda:path.setText(QFileDialog.getExistingDirectory(self,"选择项目内备份目录",path.text()) or path.text()))
        if form(self,"自动完整备份 · 未加密",[("间隔（小时）",hours),("保留份数",keep),("存放目录",path)]):
            folder=Path(path.text()).resolve()
            if not folder.is_relative_to(self.lib.root.parent) or folder.is_relative_to(self.lib.root):
                raise ValueError("请选择项目下、文档库外的目录")
            if self.write_preferences(dict(auto_dir=str(folder),auto_hours=hours.value(),auto_keep=keep.value())):
                QTimer.singleShot(100,self.automatic)

    def automatic(self):
        if not self.isVisible() or getattr(self,"file_job",False) or self.maintaining or self.busy or QApplication.activeModalWidget() or self.edit.document().isModified():
            return
        hours=self.pref.get("auto_hours",0)
        if type(hours)!=int or hours<=0:
            return
        def run():
            folder=self.backup_folder().resolve()
            if not folder.is_relative_to(self.lib.root.parent) or folder.is_relative_to(self.lib.root):
                raise ValueError("请重新设置自动备份目录")
            keep=max(1,int(self.pref.get("auto_keep",3)))
            folder.mkdir(exist_ok=True,parents=True)
            if not safety.auto(self.lib,folder,keep,hours,None,probe=True):
                return
            if execute(self,"自动完整备份",lambda lib,n:safety.auto(lib,folder,keep,hours,n)):
                self.status.setText("自动完整备份已校验")
        self.maintain(run)

    def snapshot(self):
        self.backup_folder().mkdir(exist_ok=True,parents=True)
        path,_=QFileDialog.getSaveFileName(self,"仅数据库与设置 · 不含原件，未加密",str(self.backup_folder()/"数据库.zip"),"ZIP (*.zip)")
        if path:
            execute(self,"数据库快照",lambda lib,n:backup(lib,path,n,database_only=True))
            self.status.setText("数据库快照已创建 · 不含原件")

    def recover(self):
        path,_=QFileDialog.getOpenFileName(self,"选择可信的本地备份",str(self.backup_folder()),"ZIP (*.zip)")
        if not path:
            return
        root=self.lib.root
        def verify(lib,n):
            with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
                return safety.unpack(path,Path(tmp),n)
        ver,kind,count=execute(self,"校验备份",verify)
        from datetime import datetime
        stat=Path(path).stat()
        info=f"文件修改时间 {datetime.fromtimestamp(stat.st_mtime):%Y-%m-%d %H:%M} · {stat.st_size/1048576:.2f} MiB\n版本 {ver} · {count} 份文档 · 完整性通过"
        if kind!="full":
            return QMessageBox.information(self,"仅数据库",info+"\n不含原件，不能用于完整恢复。")
        if QMessageBox.warning(self,"恢复完整备份",info+"\n将先安全备份，再替换当前库并关闭软件。请重新启动。继续？",
              QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        self.clock.stop()
        self.request=None
        if self.preview:
            self.preview.wait()
        self.draft_timer.stop()
        self.lib.close()
        try:
            saved=execute(self,"恢复中，请勿关机",lambda _,n:safety.restore(root,path,n),exclusive=True)
        except Exception:
            if root.with_name(root.name+".rollback").exists() or not (root/"library.db").exists():
                self.warn("回滚尚未完成，请解除文件占用后重启，勿删除 .rollback 目录")
                self.close()
            else:
                self.lib=Library(root)
                self.clock.start()
                self.reload()
            raise
        QMessageBox.information(self,"恢复完成","请重新启动智文识别。安全备份位于\n"+str(saved))
        self.close()

    def bin_dialog(self):
        dialog=QDialog(self)
        dialog.setWindowTitle("回收站 · 可多选")
        layout=QFormLayout(dialog)
        listing=QListWidget()
        listing.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for doc in self.lib.documents(trash=True):
            row=QListWidgetItem(doc["title"])
            row.setData(Qt.UserRole,doc["id"])
            listing.addItem(row)
        layout.addRow(listing)
        restore=QPushButton("还原")
        purge=QPushButton("永久删除…")
        layout.addRow(restore,purge)
        restore.clicked.connect(dialog.accept)
        purge.clicked.connect(lambda:dialog.done(2))
        action=dialog.exec()
        ids=[x.data(Qt.UserRole) for x in listing.selectedItems()]
        if not ids or not action:
            return
        if action==1:
            safety.move(self.lib,ids,False)
        elif QMessageBox.warning(self,"不可撤销",f"永久删除 {len(ids)} 份库内副本、文字和字段？外部原件保留。",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            if delete_documents(self.lib,ids):
                self.warn("部分暂存副本被占用")
        self.reload()

    def multi(self):
        ids=[x.data(Qt.UserRole) for x in self.docs.selectedItems()]
        if not ids:
            return self.warn("请先选中文档")
        cat,tag,star=QLineEdit(),QLineEdit(),choices(["不变","收藏","取消收藏"])
        if form(self,f"编辑 {len(ids)} 份 · 留空保持不变",[("分类",cat),("追加标签（逗号分隔）",tag),("收藏",star)]):
            safety.batch(self.lib,ids,cat.text().strip(),tag.text(),[None,True,False][star.currentIndex()])
            self.reload()

    def sorting(self):
        order=choices(["最新导入","最早导入","名称","已完成页数"],self.order)
        status=choices(["全部","已完成","未完成","收藏","尚无完成页"],self.state_filter)
        if form(self,"文档列表",[("排序",order),("筛选",status)]):
            self.order,self.state_filter=order.currentIndex(),status.currentIndex()
            self.reload()

    def relink(self):
        if not self.uid:
            return
        uid=self.uid
        if execute(self,"校验内部副本",lambda lib,n:safety.repair(lib,uid)):
            self.status.setText("内部副本与导入时一致")
            return
        path,_=QFileDialog.getOpenFileName(self,"副本缺失或损坏，请选择原始文件")
        if path:
            if self.preview:
                self.preview.wait()
            execute(self,"校验并重新复制",lambda lib,n:safety.repair(lib,uid,path))
            self.reload()

    def resume_saved(self):
        for token,raw in self.lib.db.execute("SELECT token,config FROM tasks").fetchall():
            cfg=json.loads(raw)
            items=safety.pending(self.lib,cfg)
            if items:
                action=QMessageBox.question(self,"未完成任务",f"剩余 {len(items)} 项，继续上次{'导入' if cfg['mode']=='import' else '识别'}？\n是：继续　否：放弃队列　取消：稍后处理",
                    QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel,QMessageBox.Cancel)
                if action==QMessageBox.Cancel:
                    return
                if action==QMessageBox.Yes:
                    self.start(cfg["mode"],items,enhance=cfg.get("enhance"),previous=token,settings=cfg)
                    return
            with self.lib.db:
                self.lib.db.execute("DELETE FROM tasks WHERE token=?",(token,))
            if token==getattr(self,"task_id",None):
                self.resume_items=[]
                self.resume.hide()

    def diagnostics(self):
        from .desktop import ROOT
        import platform
        safety.check(self.lib.db)
        size=runtime.cleanup(ROOT,data=self.lib.root)
        box=QMessageBox(self)
        box.setWindowTitle("本地诊断")
        box.setText(f"Python {platform.python_version()} · SQLite {sqlite3.sqlite_version} · Windows {sys.getwindowsversion().build}\n数据库与外键正常 · 可用 {shutil.disk_usage(ROOT).free/2**30:.1f} GiB\n任务临时缓存 {size:,} 字节 · 不清理模型和文档")
        logs=box.addButton("打开日志目录",QMessageBox.ActionRole)
        clear=box.addButton("清理任务缓存",QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton()==logs:
            (ROOT/"logs").mkdir(exist_ok=True)
            os.startfile(ROOT/"logs")
        elif box.clickedButton()==clear:
            runtime.cleanup(ROOT,True,self.lib.root)
            self.status.setText("已清理任务缓存")
