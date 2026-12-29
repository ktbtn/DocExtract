"""Workstation proof-reading, with page-local anchors and recoverable drafts."""
from collections import Counter
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QTextCursor,QColor,QKeySequence
from PySide6.QtWidgets import (QMessageBox,QTextEdit,QPushButton,QDialog,QFormLayout,QLineEdit,
    QHBoxLayout,QVBoxLayout,QPlainTextEdit,QApplication,QLabel)
from .dialogs import push
from .actions import Title

def mapping(rows,original,edited):
    # A changed paragraph boundary or rearrangement can invalidate line numbers.
    src=original.split("\n")
    dst=edited.split("\n")
    counts=Counter(dst)
    unique={v:i for i,v in enumerate(dst) if counts[v]==1 and v}
    old=Counter(src)
    stable=len(src)==len(dst) and all(i==unique[x] for i,x in enumerate(src) if old[x]==1 and x in unique)
    return {i:(row["seq"] if stable else unique.get(row["text"]) if old[row["text"]]==1 else None)
            for i,row in enumerate(rows)}

class Proof:
    def init_proof(self,m,r):
        self.rows=[]
        self.current=None
        self.low=set()
        self.line_map={}
        self.loading=False
        self.partial=False
        self.draft_timer=QTimer(self)
        self.draft_timer.setSingleShot(True)
        self.draft_timer.timeout.connect(self.autodraft)
        self.edit.textChanged.connect(self.changed)
        for edit in (self.edit,self.raw):
            edit.cursorPositionChanged.connect(self.locate)
            edit.selectionChanged.connect(self.locate)
        self.tabs.currentChanged.connect(self.locate)
        tools=QHBoxLayout()
        m.insertLayout(2,tools)
        def btn(layout,title,fn,hint):
            b=push(layout,title,fn)
            b.setObjectName("small")
            b.setToolTip(hint)
            return b
        self.boxes=btn(tools,"识别框",self.canvas.update,"显示或隐藏识别框，点击框定位文字")
        self.boxes.setCheckable(True)
        self.boxes.setChecked(True)
        self.pickarea=btn(tools,"框选",self.area_mode,"在原图拖动选区，按 Esc 取消")
        self.pickarea.setCheckable(True)
        self.pickarea.toggled.connect(self.area_mode)
        self.areaocr=btn(tools,"识别选区",self.region_job,"只识别框选区域，不自动覆盖正文")
        self.filters=btn(tools,"图像处理",self.enhance,"处理预览、单页或批量增强")
        row=QHBoxLayout()
        r.insertLayout(1,row)
        self.before=btn(row,"‹",lambda:self.step_review(-1),"上一处待校对  Shift+F4")
        self.todo=QLabel()
        row.addWidget(self.todo,1)
        self.after=btn(row,"›",lambda:self.step_review(1),"下一处待校对  F4")
        self.check=btn(row,"确认",self.toggle_check,"确认或取消确认当前文字块")
        self.info=Title()
        self.info.setMinimumWidth(10)
        from PySide6.QtWidgets import QSizePolicy
        self.info.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.info.setTextFormat(Qt.PlainText)
        r.insertWidget(2,self.info)
        menu=self.menuBar().insertMenu
        from PySide6.QtWidgets import QMenu
        self.proof_menu=QMenu("校对(&P)",self)
        menu(self.help_menu.menuAction(),self.proof_menu)
        def add(title,key,fn):
            a=self.proof_menu.addAction(title)
            a.setShortcut(QKeySequence(key))
            a.triggered.connect(lambda checked=False:fn())
            return a
        self.undoaction=add("撤销","Ctrl+Z",self.edit.undo)
        self.redoaction=add("重做","Ctrl+Y",self.edit.redo)
        self.edit.undoAvailable.connect(self.undoaction.setEnabled)
        self.edit.redoAvailable.connect(self.redoaction.setEnabled)
        self.findaction=add("查找与替换…","Ctrl+H",self.find_dialog)
        self.restoreaction=add("恢复本页识别原文","Ctrl+Shift+R",self.restore_text)
        self.proof_menu.addSeparator()
        self.nextcheck=add("下一处待校对","F4",self.after.click)
        self.prevcheck=add("上一处待校对","Shift+F4",self.before.click)
        self.areaaction=add("框选区域","Ctrl+Shift+A",self.pickarea.click)
        add("取消框选","Esc",lambda:self.pickarea.setChecked(False))

    def load_proof(self):
        self.draft_timer.stop()
        self.current=None
        self.partial=False
        self.pickarea.setChecked(False)
        self.rows=self.lib.blocks(self.page["id"]) if self.page else []
        if self.page and not self.busy:
            draft=self.lib.draft(self.page["id"])
            if draft and draft["revision"]==self.page["revision"]:
                self.partial=self.page["recognition_state"]!="succeeded"
                self.edit.setPlainText(draft["body"])
                self.edit.document().setModified(True)
                self.status.setText("已恢复本页草稿，请核对并按 Ctrl+S 保存")
        self.loading=False
        self.refresh_proof()

    def changed(self):
        if self.loading or not self.page or self.busy:
            return
        self.refresh_proof()
        if self.edit.document().isModified():
            self.draft_timer.start(1200)
        else:
            self.autodraft()

    def autodraft(self):
        if not self.page or self.loading or self.busy:
            return
        try:
            with self.lib.db:
                if self.edit.document().isModified():
                    self.lib.db.execute("INSERT OR REPLACE INTO drafts VALUES(?,?,?)",
                        (self.page["id"],self.page["revision"],self.edit.toPlainText()))
                    self.status.setText("已自动保存本页草稿 · Ctrl+S 更新正文与导出内容")
                else:
                    self.clear_draft()
        except Exception as exc:
            self.status.setText(f"草稿保存失败，请手动保存 · {exc}")

    def clear_draft(self):
        self.draft_timer.stop()
        with self.lib.db:
            self.lib.db.execute("DELETE FROM drafts WHERE page_id=?",(self.page["id"],))

    def edited_line(self,i):
        n=self.line_map.get(i)
        return None if n is None else self.edit.document().findBlockByNumber(n).text()

    def checked(self,i):
        val=self.rows[i]["checked_text"]
        return val is not None and val==self.edited_line(i)

    def description(self,i):
        row=self.rows[i]
        score=row["confidence"]
        kind="文字层" if score is None else f"模型分 {score:.3f}"
        value=self.edited_line(i)
        state="仅原文定位" if value is None else "已修改" if value!=row["text"] else "未校对"
        if self.checked(i):
            state="已校对" if state!="已修改" else "已修改 · 已校对"
        return f"第 {row['seq']+1} 行 · {kind} · {state}"

    def refresh_proof(self):
        if self.loading:
            return
        self.line_map=mapping(self.rows,self.raw.toPlainText(),self.edit.toPlainText())
        limit=self.pref.get("threshold",97)/100
        self.low={i for i,row in enumerate(self.rows) if row["confidence"] is not None
                  and row["confidence"]<limit and not self.checked(i)}
        self.todo.setText(f"待校对 {len(self.low)}")
        self.todo.setToolTip(f"模型分低于 {limit:.2f} 且尚未确认。分数不代表准确率。")
        for b in (self.before,self.after,self.prevcheck,self.nextcheck):
            b.setEnabled(bool(self.low))
        self.boxes.setEnabled(bool(self.rows))
        ready=bool(self.page and not self.busy)
        for b in (self.pickarea,self.filters,self.areaaction):
            b.setEnabled(ready and bool(self.pix))
        self.areaocr.setEnabled(ready and bool(self.canvas.region))
        writable=ready and (self.page["recognition_state"]=="succeeded" or self.partial)
        self.findaction.setEnabled(writable)
        self.restoreaction.setEnabled(writable and bool(self.page["raw_text"]))
        self.undoaction.setEnabled(writable and self.edit.document().isUndoAvailable())
        self.redoaction.setEnabled(writable and self.edit.document().isRedoAvailable())
        for edit in (self.edit,self.raw):
            highlights=[]
            for i in self.low:
                n=self.rows[i]["seq"] if edit==self.raw else self.line_map.get(i)
                if n is None:
                    continue
                sel=QTextEdit.ExtraSelection()
                sel.cursor=QTextCursor(edit.document().findBlockByNumber(n))
                sel.cursor.movePosition(QTextCursor.EndOfBlock,QTextCursor.KeepAnchor)
                sel.format.setBackground(QColor("#ffe7bd"))
                highlights.append(sel)
            edit.setExtraSelections(highlights)
        self.update_info()

    def update_info(self):
        i=self.current
        if i is not None and i>=len(self.rows):
            self.current=i=None
        can=i is not None and self.edited_line(i) is not None
        self.check.setEnabled(can and not self.busy and not self.edit.document().isModified())
        self.check.setText("取消确认" if can and self.checked(i) else "确认")
        self.check.setToolTip("请先按 Ctrl+S 保存修改，再确认本行" if self.edit.document().isModified()
                              else "点击文字或框选择一行，再确认或取消确认")
        if i is not None:
            tip=self.description(i)
        elif self.rows:
            tip="点击识别框或文字定位 · F4 校对"
        elif self.page and self.page["recognition_state"]=="succeeded":
            tip="此页无可用坐标，可对照原文校正"
        else:
            tip="识别后可在此逐行校对"
        self.info.setText(tip)
        self.canvas.update()

    def locate(self,*args):
        if self.loading or not self.rows or self.tabs.currentIndex()==2:
            return
        edit=self.tabs.currentWidget()
        cursor=edit.textCursor()
        cursor.setPosition(cursor.selectionStart())
        n=cursor.blockNumber()
        self.current=next((i for i,row in enumerate(self.rows) if
            (row["seq"] if edit==self.raw else self.line_map.get(i))==n),None)
        self.update_info()
        if self.current is not None and self.boxes.isChecked() and self.pix:
            pt=self.canvas.shape(self.rows[self.current]).boundingRect().center()
            self.scroll.ensureVisible(round(pt.x()),round(pt.y()),80,50)

    def select_row(self,i):
        n=self.line_map.get(i)
        if n is None:
            self.status.setText("段落已变化，已定位识别原文。请对照校正文字核查。")
        self.tabs.setCurrentIndex(1 if n is None else 0)
        edit=self.tabs.currentWidget()
        block=edit.document().findBlockByNumber(self.rows[i]["seq"] if n is None else n)
        cursor=QTextCursor(block)
        cursor.movePosition(QTextCursor.EndOfBlock,QTextCursor.KeepAnchor)
        edit.setTextCursor(cursor)
        edit.centerCursor()
        edit.setFocus()
        self.locate()

    def step_review(self,direction):
        if not self.low:
            return
        ids=sorted(self.low,reverse=direction<0)
        self.boxes.setChecked(True)
        self.select_row(next((i for i in ids if self.current is None or (i-self.current)*direction>0),ids[0]))

    def toggle_check(self):
        i=self.current
        row=self.rows[i]
        value=None if self.checked(i) else self.edited_line(i)
        try:
            with self.lib.db:
                self.lib.db.execute("UPDATE text_blocks SET checked_text=? WHERE page_id=? AND seq=?",
                                    (value,self.page["id"],row["seq"]))
            row["checked_text"]=value
            self.refresh_proof()
            self.status.setText("已取消确认" if value is None else "本行已确认 · F4 继续")
        except Exception as exc:
            self.warn(exc)

    def restore_text(self):
        if QMessageBox.question(self,"恢复识别原文","用本页识别原文替换编辑区内容？保存前可撤销。",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            self.tabs.setCurrentIndex(0)
            self.edit.selectAll()
            self.edit.insertPlainText(self.page["raw_text"])

    def find_dialog(self):
        self.tabs.setCurrentIndex(0)
        d=QDialog(self)
        d.setWindowTitle("查找与替换 · 当前页")
        form=QFormLayout(d)
        a=QLineEdit(self.edit.textCursor().selectedText())
        b=QLineEdit()
        form.addRow("查找",a)
        form.addRow("替换为",b)
        note=QLabel("区分大小写。留空替换内容可删除匹配文字。")
        form.addRow(note)
        from PySide6.QtGui import QTextDocument
        def find():
            if not a.text():
                note.setText("请输入要查找的文字")
                return
            flag=QTextDocument.FindCaseSensitively
            if not self.edit.find(a.text(),flag):
                self.edit.moveCursor(QTextCursor.Start)
                if not self.edit.find(a.text(),flag):
                    note.setText("未找到匹配文字")
                    return
            note.setText("已选中匹配文字")
        def replace():
            if a.text() and self.edit.textCursor().selectedText()==a.text():
                self.edit.insertPlainText(b.text())
            find()
        def all_matches():
            text=self.edit.toPlainText()
            if not a.text():
                return find()
            count=text.count(a.text())
            if count:
                self.edit.selectAll()
                self.edit.insertPlainText(text.replace(a.text(),b.text()))
            note.setText(f"已替换 {count} 处")
        actions=QHBoxLayout()
        form.addRow(actions)
        for title,fn in [("查找下一个",find),("替换",replace),("全部替换",all_matches),("完成",d.accept)]:
            push(actions,title,fn)
        d.exec()

    def area_mode(self,*args):
        self.canvas.anchor=None
        self.canvas.region=None
        self.areaocr.setEnabled(False)
        self.canvas.unsetCursor()
        self.canvas.update()
        if self.pickarea.isChecked():
            self.status.setText("在原图拖动框选 · 拖角调整 · Esc 取消")

    def region_job(self):
        if not self.canvas.region or self.busy:
            return
        from .quality_ui import region
        try:
            text=region(self)
        except Exception as exc:
            return self.warn(exc)
        if not text.strip():
            return self.warn("选区未识别到文字，请检查方向或扩大选区。")
        d=QDialog(self)
        d.setWindowTitle("局部识别结果 · 尚未写入正文")
        d.resize(475,310)
        layout=QVBoxLayout(d)
        output=QPlainTextEdit(text)
        layout.addWidget(output)
        if self.page["recognition_state"]!="succeeded":
            msg=QLabel("此页还未整页识别。保存局部正文后，本页会受人工校正保护。")
            msg.setWordWrap(True)
            layout.addWidget(msg)
        actions=QHBoxLayout()
        layout.addLayout(actions)
        def insert(end):
            value=output.toPlainText()
            if not value.strip():
                return self.warn("没有可插入的文字")
            self.tabs.setCurrentIndex(0)
            if self.page["recognition_state"]!="succeeded":
                self.partial=True
                self.edit.setReadOnly(False)
            cursor=self.edit.textCursor()
            cursor.clearSelection()
            if end:
                cursor.movePosition(QTextCursor.End)
                if self.edit.toPlainText():
                    value="\n"+value
            cursor.insertText(value)
            self.edit.setTextCursor(cursor)
            self.pickarea.setChecked(False)
            self.page_label()
            d.accept()
            self.status.setText("局部文字已插入，按 Ctrl+S 保存")
        def copy():
            QApplication.clipboard().setText(output.toPlainText())
            copybtn.setText("已复制")
        copybtn=push(actions,"复制",copy)
        push(actions,"插入光标处",lambda:insert(False))
        push(actions,"追加到正文",lambda:insert(True))
        push(actions,"关闭",d.reject)
        d.exec()

    def enhance(self):
        from .quality_ui import Enhance
        dlg=Enhance(self)
        if not dlg.exec() or not self.guard():
            return
        if dlg.batch:
            from .desktop import ROLE
            items=[[it.data(ROLE),row["page_no"],True]
                   for it in self.docs.selectedItems() or [self.docs.currentItem()]
                   for row in self.lib.pending(it.data(ROLE))]
            if not items:
                return self.warn("所选文档没有待识别页面")
        else:
            if self.page["current_text"]!=self.page["raw_text"]:
                return self.warn("已保护人工修改，无法覆盖。")
            if self.page["revision"] and QMessageBox.question(self,"处理后重新识别",
                "成功后将替换本页原文、识别框和校对状态，并需重新确认字段。继续？",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
                return
            items=[[self.uid,self.index+1,True]]
        self.start("ocr",items,enhance=dlg.options())
