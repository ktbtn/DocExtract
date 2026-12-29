"""Reproducible local benchmark. Requires about 2.2 GiB free disk."""
import tempfile,time,json,os,sys
from pathlib import Path
import psutil
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from docextract.desktop import Window,ROOT
from docextract.library import MAX_FILE

def make_book(path,count,size=None):
    # A valid unused stream provides bulk without changing page content.
    with path.open("wb") as f:
        f.write(b"%PDF-1.7\n")
        offsets=[0]
        def obj(body):
            offsets.append(f.tell())
            f.write(f"{len(offsets)-1} 0 obj\n{body}\nendobj\n".encode())
        obj("<< /Type /Catalog /Pages 2 0 R >>")
        kids=" ".join(f"{5+2*i} 0 R" for i in range(count))
        obj(f"<< /Type /Pages /Count {count} /Kids [{kids}] >>")
        obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        for i in range(count):
            text=f"BT /F1 12 Tf 20 740 Td (Textbook chapter page {i+1} - English text layer) Tj ET"
            obj(f"<< /Length {len(text)} >>\nstream\n{text}\nendstream")
            obj(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {4+2*i} 0 R >>")
        if size:
            offsets.append(f.tell())
            length=size-f.tell()-len(offsets)*20-2000
            f.write(f"{len(offsets)-1} 0 obj\n<< /Length {length} >>\nstream\n".encode())
            f.seek(length,1)
            f.write(b"\nendstream\nendobj\n")
        x=f.tell()
        f.write(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
        for pos in offsets[1:]:
            f.write(f"{pos:010d} 00000 n \n".encode())
        end=f"trailer\n<< /Root 1 0 R /Size {len(offsets)} >>\nstartxref\n{x}\n%%EOF\n".encode()
        if size:
            f.write(b" "*(size-f.tell()-len(end)))
        f.write(end)

def run():
    app=QApplication([])
    with tempfile.TemporaryDirectory(dir=ROOT/".tmp") as tmp:
        root=Path(tmp)
        book=root/"长篇教材.pdf"
        make_book(book,2000,MAX_FILE)
        assert book.stat().st_size==MAX_FILE
        w=Window(root/"db")
        w.show()
        errors=[]
        w.warn=errors.append
        result={"bytes":book.stat().st_size,"pages":2000}
        def measure(name,action):
            t=time.perf_counter()
            ticks=[t]
            timer=QTimer()
            timer.timeout.connect(lambda:ticks.append(time.perf_counter()))
            timer.start(25)
            peak=0
            action()
            while w.busy or w.preview:
                QTest.qWait(20)
                if w.busy:
                    try:
                        pid=w.process.processId()
                        if pid:
                            proc=psutil.Process(pid)
                            peak=max(peak,sum(p.memory_info().rss for p in [proc]+proc.children(recursive=True)))
                    except psutil.Error:
                        pass
                assert time.perf_counter()-t<300
            timer.stop()
            ticks.append(time.perf_counter())
            assert not errors,errors
            result[name]=dict(seconds=round(ticks[-1]-t,3),worker_sampled_MiB=round(peak/2**20,1),
                              max_ui_gap_ms=round(max(b-a for a,b in zip(ticks,ticks[1:]))*1000,1))
            print(name,result[name],flush=True)
        measure("import",lambda:w.start("import",[str(book)]))
        assert w.lib.page_count(w.uid)==2000
        measure("jump",lambda:w.jump.setValue(2000))
        assert w.pix and w.index==1999
        measure("recognize",w.recognize)
        assert len(w.received)==2000
        assert w.lib.db.execute("SELECT COUNT(*) FROM pages WHERE source_kind='pdf_text'").fetchone()[0]==2000
        assert "page 2000" in w.edit.toPlainText()
        w.close()
        (ROOT/"docs"/"long_pdf_metrics06.json").write_text(json.dumps(result,indent=2))
if __name__=="__main__":
    run()
