"""Explicit, per-run enhancement and non-destructive regional readout."""
import json,subprocess,tempfile
from pathlib import Path
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QCheckBox,QComboBox,QLabel)
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap,QImage
from .dialogs import execute,push

def region(w):
    from .desktop import ROOT
    item=[w.uid,w.index+1,w.canvas.region,w.angle]
    config=dict(mode="region",data=str(w.lib.root),items=[item],dpi=w.pref.get("dpi",144))
    def run(lib,notify):
        notify("正在加载本地模型并识别选区…")
        with tempfile.TemporaryDirectory(dir=ROOT/".tmp") as tmp:
            job=Path(tmp)/"region.json"
            job.write_text(json.dumps(config),encoding="utf8")
            import sys
            proc=subprocess.run([str(Path(sys.executable).with_name("python.exe")),"-m","docextract.worker",str(job)],
                cwd=ROOT,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=240)
            for line in proc.stdout.splitlines():
                if line.startswith(b"@DOC@"):
                    data=json.loads(line[5:])
                    if "error" in data:
                        raise ValueError(data["error"])
                    return data["text"]
            raise RuntimeError("局部识别失败，请检查本地模型、文档和可用内存。")
    return execute(w,"识别选区",run)

class Enhance(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.setWindowTitle("图像处理 · 不修改原件")
        self.resize(min(880,w.width()-30),min(610,w.height()-45))
        layout=QVBoxLayout(self)
        options=QHBoxLayout()
        layout.addLayout(options)
        self.flags={}
        for key,name in [("gray","灰度"),("binary","二值化"),("denoise","去噪"),("contrast","增强对比度"),("deskew","自动纠偏")]:
            self.flags[key]=box=QCheckBox(name)
            options.addWidget(box)
            box.toggled.connect(self.invalidate)
        self.angle=QComboBox()
        self.angle.addItems(["保持方向","顺时针 90°","旋转 180°","逆时针 90°"])
        self.angle.currentIndexChanged.connect(self.invalidate)
        options.addWidget(self.angle)
        pair=QHBoxLayout()
        layout.addLayout(pair,1)
        self.original=QLabel()
        self.filtered=QLabel()
        from PySide6.QtWidgets import QSizePolicy
        for name,label in [("原图",self.original),("处理预览",self.filtered)]:
            col=QVBoxLayout()
            pair.addLayout(col,1)
            col.addWidget(QLabel(name))
            label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
            label.setAlignment(Qt.AlignCenter)
            label.setStyleSheet("background:white")
            col.addWidget(label,1)
        self.note=QLabel("以文件方向为准。处理后使用 OCR，批量仅处理所选文档的未完成页。")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        row=QHBoxLayout()
        layout.addLayout(row)
        push(row,"重置为原图",self.reset)
        push(row,"预览处理",self.preview)
        row.addStretch()
        self.single=push(row,"识别本页",lambda:self.apply(False),True)
        self.multi=push(row,"批量识别未完成页",lambda:self.apply(True))
        self.output=None
        self.invalidate()

    def options(self):
        return dict(angle=self.angle.currentIndex()*90,**{k:x.isChecked() for k,x in self.flags.items()})

    def invalidate(self,*args):
        self.output=None
        self.single.setEnabled(False)
        self.multi.setEnabled(False)
        self.filtered.setText("设置参数后点击「预览处理」")

    def reset(self):
        for box in self.flags.values():
            box.setChecked(False)
        self.angle.setCurrentIndex(0)
        self.output=self.w.pix
        self.redraw()
        self.note.setText("参数已清空。关闭窗口可返回正常识别。")
        self.single.setEnabled(False)
        self.multi.setEnabled(False)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.redraw()

    def redraw(self):
        for label,pix in [(self.original,self.w.pix),(self.filtered,self.output)]:
            if pix:
                label.setPixmap(pix.scaled(label.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def preview(self):
        opts=self.options()
        uid,num,dpi=self.w.uid,self.w.index+1,self.w.pref.get("dpi",144)
        def run(lib,notify):
            from .imaging import process
            from .render import render_page
            with render_page(lib.source_path(uid),num,dpi/72) as img:
                img.thumbnail((4500,4500))
                enhanced,_,angle=process(img,opts)
                with enhanced:
                    enhanced.thumbnail((1800,1800))
                    return QImage(enhanced.tobytes(),enhanced.width,enhanced.height,
                                  enhanced.width*3,QImage.Format_RGB888).copy(),angle
        try:
            data,angle=execute(self.w,"处理当前页",run)
        except Exception as exc:
            return self.w.warn(exc)
        self.output=QPixmap.fromImage(data)
        self.redraw()
        self.note.setText(f"自动纠偏 {angle:.2f}° · 识别将忽略文字层，批量跳过已完成页。")
        self.single.setEnabled(True)
        self.multi.setEnabled(True)

    def apply(self,batch):
        self.batch=batch
        self.accept()
