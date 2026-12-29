from pathlib import Path
import tempfile,unittest,sys
from unittest.mock import patch
from docx import Document
from PySide6.QtWidgets import QApplication
from docextract.library import Library
from docextract.exports import export_document,Selection,Inventory
from docextract.export_dialog import ExportDialog
from docextract.desktop import Window
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tests"))
from bench_long import make_book

class ExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=ROOT/".tmp")
        self.folder=Path(self.tmp.name)
        self.lib=Library(self.folder/"db")
        book=self.folder/"书.pdf"
        make_book(book,8)
        self.uid=self.lib.import_document(book).document_id
        self.empty=self.lib.import_document(ROOT/"tests"/"ocr_probe.png").document_id
        self.ids=[p["id"] for p in self.lib.pages(self.uid)]
        for n,text in [(2,"原文"),(3," \u200b\n\x01"),(5,"正文五"),(6,"应被删除"),(7,"错误内容"),(8,"正文八")]:
            self.lib.save_recognition(self.ids[n-1],text,"ocr")
        self.lib.correct(self.ids[1],"校正二")
        self.lib.correct(self.ids[5],"")
        with self.lib.db:
            self.lib.db.execute("UPDATE pages SET recognition_state='failed' WHERE id=?",(self.ids[6],))

    def tearDown(self):
        self.lib.close()
        self.tmp.cleanup()

    def outputs(self,selection):
        for ext in ("txt","docx"):
            path=self.folder/("output."+ext)
            plan=export_document(self.lib,self.uid,path,selection)
            text=path.read_text(encoding="utf8") if ext=="txt" else "\n".join(p.text for p in Document(path).paragraphs)
            for absent in ["未提取","尚未识别","原文","应被删除","错误内容"]:
                self.assertNotIn(absent,text)
            yield plan,text

    def test_default(self):
        for plan,text in self.outputs(Selection()):
            self.assertEqual(plan.numbers,{2,5,8})
            self.assertEqual(plan.skipped,5)
            for n in [2,5,8]:
                self.assertIn(f"第 {n} 页",text)
            self.assertIn("校正二",text)
            self.assertIn("正文五",text)
            self.assertNotIn("第 1 页",text)

    def test_current(self):
        for plan,text in self.outputs(Selection("current",current=5,headings=False)):
            self.assertEqual(text.strip(),"正文五")
            self.assertEqual(plan.skipped,0)

    def test_ranges(self):
        for plan,text in self.outputs(Selection("range","5，1-3,2,5",headings=False)):
            self.assertEqual(plan.numbers,{2,5})
            self.assertEqual(plan.skipped,2)
            self.assertNotIn("第 ",text)
            self.assertLess(text.index("校正二"),text.index("正文五"))
            self.assertNotIn("正文八",text)

    def test_all(self):
        for plan,text in self.outputs(Selection("all")):
            self.assertEqual(plan.blanks,5)
            self.assertEqual(plan.skipped,0)
            self.assertEqual(text.count("第 "),8)

    def test_empty_and_invalid(self):
        for suffix in ["txt","docx","csv"]:
            path=self.folder/("empty."+suffix)
            with self.assertRaisesRegex(ValueError,"没有"):
                export_document(self.lib,self.empty,path)
            self.assertFalse(path.exists())
        for value in ["","0","9","5-2","2,,4","2-","3-4"]:
            with self.assertRaises(ValueError):
                export_document(self.lib,self.uid,self.folder/"bad.txt",Selection("range",value))
            self.assertFalse((self.folder/"bad.txt").exists())

    def test_dialog(self):
        d=ExportDialog(None,self.lib,[self.uid,self.empty],self.uid,5)
        d.show()
        self.assertIn("导出 3 页，跳过 6 页",d.summary.text())
        self.assertEqual(d.targets,[self.uid])
        d.scope.setCurrentIndex(1)
        self.assertIn("导出 1 页",d.summary.text())
        d.scope.setCurrentIndex(2)
        self.assertFalse(d.ok.isEnabled())
        d.range.setText("1")
        self.assertFalse(d.ok.isEnabled())
        d.format.setCurrentIndex(2)
        self.assertTrue(d.scope.isHidden())
        self.assertFalse(d.ok.isEnabled())
        d.close()

    def test_desktop_export(self):
        w=Window(self.folder/"db")
        w.reload(self.uid)
        def accept(dialog):
            dialog.format.setCurrentIndex(1)
            dialog.scope.setCurrentIndex(2)
            dialog.range.setText("1-6")
            dialog.headings.setChecked(False)
            self.assertIn("导出 2 页，跳过 4 页",dialog.summary.text())
            return 1
        with patch.object(ExportDialog,"exec",accept),patch("docextract.desktop.QFileDialog.getExistingDirectory",return_value=str(self.folder)):
            w.export()
            w.export()
        w.close()
        for name in ["书.docx","书 (2).docx"]:
            self.assertEqual([p.text for p in Document(self.folder/name).paragraphs],["校正二","正文五"])

    def test_long_sparse(self):
        book=self.folder/"长篇.pdf"
        make_book(book,2000)
        uid=self.lib.import_document(book).document_id
        for n in (1,513,2000):
            self.lib.save_recognition(self.lib.page(uid,n)["id"],f"内容{n}","pdf_text")
        for ext in ("txt","docx"):
            out=self.folder/("long."+ext)
            plan=export_document(self.lib,uid,out)
            self.assertEqual(plan.skipped,1997)
            self.assertEqual(plan.numbers,{1,513,2000})
            if ext=="docx":
                self.assertEqual(len(Document(out).paragraphs),6)
            else:
                self.assertEqual(out.read_text(encoding="utf8").count("第 "),3)
