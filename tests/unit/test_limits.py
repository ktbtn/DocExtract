import unittest,tempfile,sys
from pathlib import Path
from pypdf import PdfWriter
from docextract.library import Library,MAX_FILE,Cancelled
from docextract.recognition import RecognitionService
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"tests"))
from bench_long import make_book

class Limits(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/".tmp")
        self.root=Path(self.temp.name)
        self.lib=Library(self.root/"db")
        self.path=self.root/"test.pdf"
    def tearDown(self):
        self.lib.close()
        self.temp.cleanup()

    def test_errors(self):
        with self.assertRaisesRegex(ValueError,"不存在"):
            self.lib.import_document(self.path)
        self.path.touch()
        with self.assertRaisesRegex(ValueError,"为空"):
            self.lib.import_document(self.path)
        with self.path.open("wb") as f:
            f.truncate(MAX_FILE+1)
        with self.assertRaisesRegex(ValueError,"过大"):
            self.lib.import_document(self.path)
        self.path.write_bytes(b"%PDF-1.4\nbroken\n")
        with self.assertRaisesRegex(ValueError,"损坏"):
            self.lib.import_document(self.path)
        make_book(self.path,2001)
        with self.assertRaisesRegex(ValueError,"2001"):
            self.lib.import_document(self.path)
        self.assertEqual(self.lib.documents(),[])

    def test_encryption(self):
        for pwd in ["secret",""]:
            writer=PdfWriter()
            writer.add_blank_page(200,200)
            writer.encrypt(pwd,"owner")
            writer.write(self.path)
            with self.assertRaisesRegex(ValueError,"加密"):
                self.lib.import_document(self.path)

    def test_cancel_copy(self):
        make_book(self.path,2,4*1024**2)
        def cancel(done,total):
            if done>total/2:
                raise Cancelled()
        with self.assertRaises(Cancelled):
            self.lib.import_document(self.path,cancel)
        self.assertEqual(self.lib.documents(),[])
        self.assertEqual(list((self.lib.root/"staging").iterdir()),[])
        self.assertEqual(self.lib.import_document(self.path).page_count,2)

    def test_resume_without_full_read(self):
        make_book(self.path,120)
        uid=self.lib.import_document(self.path).document_id
        with patch.object(self.lib,"pages",side_effect=AssertionError("full query")):
            service=RecognitionService(ROOT,self.lib)
            try:
                for n in [1,120]:
                    self.assertEqual(service.process_page(uid,n)["source"],"pdf_text")
                self.assertIsNone(service.engine)
                self.assertEqual(len(list(self.lib.pending(uid))),118)
                self.lib.export_txt(uid,self.root/"out.txt")
            finally:
                service.close()
