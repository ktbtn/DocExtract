"""Isolated file, state transition and error checks. No external apps or OCR."""
import tempfile, unittest, zipfile, sqlite3, sys
from pathlib import Path
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication,QMessageBox
from docextract.desktop import ROOT,Window
from docextract.library import Library
from docextract.operations import backup,delete_documents,export_batch
from docextract.exports import Selection
from docextract.worker import offline
from docextract.dialogs import launch
sys.path.insert(0,str(ROOT/"tests"))
from bench_long import make_book

class Operations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=ROOT/".tmp")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"教材.pdf"
        make_book(self.src,4)
        self.lib=Library(self.root/"db")
        self.addCleanup(self.lib.close)
        self.uid=self.lib.import_document(self.src).document_id
        self.copy=self.lib.source_path(self.uid)
        self.lib.save_recognition(self.lib.page(self.uid,1)["id"],"第一章","pdf_text")
        self.out=self.root/"backup.zip"

    def test_backup_reopen(self):
        self.assertEqual(backup(self.lib,self.out,print),1)
        with zipfile.ZipFile(self.out) as archive:
            self.assertIsNone(archive.testzip())
            archive.extractall(self.root/"check")
        restored=Library(self.root/"check")
        self.addCleanup(restored.close)
        self.assertEqual(restored.page(self.uid,1)["current_text"],"第一章")
        self.assertEqual(restored.source_path(self.uid).read_bytes(),self.src.read_bytes())

    def test_tamper(self):
        self.copy.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            backup(self.lib,self.out,print)
        self.assertFalse(self.out.exists())

    def test_conflict(self):
        self.out.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            backup(self.lib,self.out,print)
        self.assertEqual(self.out.read_bytes(),b"keep")

    def test_delete_rollback(self):
        self.lib.db.execute("CREATE TRIGGER abort_delete BEFORE DELETE ON documents BEGIN SELECT RAISE(ABORT,'stop'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            delete_documents(self.lib,[self.uid])
        self.assertTrue(self.copy.exists() and self.src.exists())
        self.assertEqual(self.lib.page_count(self.uid),4)

    def test_batch_partial(self):
        good=self.root/"good.txt"
        bad=self.root/"bad.txt"
        bad.write_bytes(b"keep")
        result,errors=export_batch(self.lib,[(self.uid,bad),(self.uid,good)],Selection(),print)
        self.assertEqual(result,[(good,1,3)])
        self.assertEqual(len(errors),1)
        self.assertEqual(bad.read_bytes(),b"keep")

    def test_launch(self):
        with patch("docextract.dialogs.QDesktopServices.openUrl",return_value=True) as opener, patch.object(QMessageBox,"warning") as warn:
            launch(None,self.src)
            launch(None,self.src.parent)
            self.assertEqual([Path(c.args[0].toLocalFile()) for c in opener.call_args_list],[self.src,self.src.parent])
            launch(None,self.out)
            warn.assert_called_once()

    def test_worker_network_policy(self):
        for event in ("socket.connect","socket.getaddrinfo","socket.sendto"):
            with self.assertRaises(PermissionError):
                offline(event,())

    def test_cancel_resume_retry(self):
        (self.lib.root/"preferences.json").write_text('{"dpi":-5,"folder":true,"size":"abc"}')
        with patch.object(Window,"start_preview"):
            w=Window(self.lib.root)
            self.addCleanup(w.close)
            self.assertFalse(w.pref)
            w.mode="ocr"
            w.unit="页"
            w.items=[[self.uid,i,False] for i in range(1,5)]
            w.job=self.root/"test.json"
            w.job.touch()
            w.process=Mock()
            w.process.readAllStandardOutput.return_value=b""
            w.buffer=b""
            w.received={0,1}
            w.failed=[w.items[1]]
            w.errors=[]
            w.focus=None
            w.stop()
            w.finish(0)
            self.assertEqual(w.resume_items,w.items[2:])
            w.goto(3)
            self.assertIn("暂停",w.state.text())
            with patch.object(w,"start") as start:
                w.continue_work()
                start.assert_called_with("ocr",w.items[2:],carry_failed=[w.items[1]])
                w.retry_failed()
                start.assert_called_with("ocr",[w.items[1]],carry_paused=w.items[2:])
