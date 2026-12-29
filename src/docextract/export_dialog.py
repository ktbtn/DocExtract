from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QComboBox,QLineEdit,
    QCheckBox,QLabel,QDialogButtonBox)
from .exports import Selection,Inventory,EMPTY,NO_FIELDS

class ExportDialog(QDialog):
    def __init__(self,parent,lib,ids,active,number):
        super().__init__(parent)
        self.setWindowTitle("导出文档")
        self.setMinimumWidth(460)
        self.ids=ids
        self.active=active
        self.number=number
        targets=set(ids+[active])
        if len(targets)>10 or any(lib.page_count(uid)>100 for uid in targets):
            from .dialogs import execute
            def prepare(db,notify):
                inventory={}
                for i,uid in enumerate(targets,1):
                    inv=Inventory(db,uid)
                    _=inv.valid
                    inv.lib=None
                    inventory[uid]=inv
                    if i%25==0:
                        notify(f"统计页面 {i}/{len(targets)}")
                return inventory
            self.inventory=execute(parent,"统计可导出页面",prepare)
        else:
            self.inventory={uid:Inventory(lib,uid) for uid in targets}
        layout=QVBoxLayout(self)
        layout.setSpacing(14)
        form=QFormLayout()
        layout.addLayout(form)
        self.format=QComboBox()
        for label,fmt in [("TXT 纯文本","txt"),("Word 文档 (.docx)","docx"),("CSV 已确认字段","csv")]:
            self.format.addItem(label,fmt)
        form.addRow("导出格式",self.format)
        self.scope=QComboBox()
        for label,mode in [("已识别且有文字的页面","recognized"),(f"当前文档 · 第 {number} 页","current"),
                           ("指定页码范围","range"),("全部页面（保留空页）","all")]:
            self.scope.addItem(label,mode)
        form.addRow("页面范围",self.scope)
        self.range=QLineEdit()
        self.range.setPlaceholderText("例如 2-5, 8, 12-15")
        form.addRow("原始页码",self.range)
        self.headings=QCheckBox("保留原始页码标题")
        self.headings.setChecked(True)
        layout.addWidget(self.headings)
        self.summary=QLabel()
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("background:#e3f2ef;padding:12px;border-radius:7px;")
        layout.addWidget(self.summary)
        self.hint=QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        self.ok=buttons.button(QDialogButtonBox.Ok)
        self.ok.setText("选择目录并导出…")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.form=form
        self.format.currentIndexChanged.connect(self.update_preview)
        self.scope.currentIndexChanged.connect(self.update_preview)
        self.range.textChanged.connect(self.update_preview)
        self.update_preview()

    def selection(self):
        return Selection(self.scope.currentData(),self.range.text(),self.number,self.headings.isChecked())

    def update_preview(self):
        self.ext=self.format.currentData()
        csv=self.ext=="csv"
        opt=self.selection()
        self.form.setRowVisible(self.scope,not csv)
        self.form.setRowVisible(self.range,not csv and opt.mode=="range")
        self.headings.setVisible(not csv)
        ids=[self.active] if not csv and opt.mode=="current" else self.ids
        self.ok.setEnabled(False)
        self.targets=[]
        try:
            plans={uid:self.inventory[uid].plan(opt,self.ext) for uid in ids}
        except ValueError as exc:
            self.summary.setText(str(exc))
            self.hint.setText("批量导出时，页码范围须适用于每份文档。")
            return
        self.targets=[uid for uid,p in plans.items() if p.numbers]
        pages=sum(len(p.numbers) for p in plans.values())
        self.skipped=skipped=sum(p.skipped for p in plans.values())
        blanks=sum(p.blanks for p in plans.values())
        fields=sum(p.fields for p in plans.values())
        self.summary.setText(f"{self.format.currentText()}  ·  {len(self.targets)} 份文件\n预计导出 {pages} 页，跳过 {skipped} 页"+
                             (f"，共 {fields} 个字段" if csv else ""))
        if not pages:
            self.hint.setText(NO_FIELDS if csv else EMPTY)
            return
        if csv:
            hint="仅导出当前修订已确认的字段，保留来源页码。"
        elif opt.mode=="all":
            hint=f"保留 {blanks} 个无有效文字的页面位置，不插入提示语。"
        else:
            hint="按原始顺序导出已保存的文字，跳过数只统计所选范围内的页面。"
        if len(self.targets)<len(ids):
            hint+=f" 已排除 {len(ids)-len(self.targets)} 份无内容文档。"
        self.hint.setText(hint)
        self.ok.setEnabled(True)
