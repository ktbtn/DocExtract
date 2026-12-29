import hashlib
import shutil
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT / "src"))
from docextract.library import Library, extract_candidates

class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.work = ROOT / ".tmp" / ("test-" + uuid.uuid4().hex)
        self.work.mkdir(parents=True)
        self.lib = Library(self.work / "data")
        self.image = self.work / "中文测试.png"
        shutil.copyfile(ROOT / "tests" / "ocr_probe.png", self.image)

    def tearDown(self):
        self.lib.close()
        shutil.rmtree(self.work)

    def test_duplicate_and_source_preserved(self):
        before = hashlib.sha256(self.image.read_bytes()).hexdigest()
        result = self.lib.import_document(self.image)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.page_count,1)
        duplicate = self.lib.import_document(self.image)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(result.document_id,duplicate.document_id)
        self.assertEqual(before,hashlib.sha256(self.image.read_bytes()).hexdigest())
        self.assertEqual(before,hashlib.sha256(self.lib.source_path(result.document_id).read_bytes()).hexdigest())

    def test_correction_search_and_fields(self):
        result = self.lib.import_document(self.image)
        page = self.lib.pages(result.document_id)[0]["id"]
        # Explicit simulated engine result; no OCR accuracy claim.
        raw = "日期：2026年12月27日 金额：1234.50 编号：DOC-023"
        self.lib.save_recognition(page,raw,"ocr")
        items = self.lib.extract_fields(page)
        self.assertEqual({x["kind"]:x["value"] for x in items},
                         {"date":"2026-12-27","amount":"1234.50","number":"DOC-023"})
        self.lib.confirm_field(items[0]["id"])
        self.lib.correct(page,raw.replace("DOC-023","DOC-024"))
        self.assertEqual(self.lib.pages(result.document_id)[0]["raw_text"],raw)
        self.assertEqual(len(self.lib.documents("DOC-024")),1)
        self.assertTrue(all(x["status"]=="stale" for x in self.lib.db.execute("SELECT * FROM fields")))
        with self.assertRaises(ValueError):
            self.lib.save_recognition(page,"replacement","ocr")
        self.lib.set_metadata(result.document_id,"学习资料","课程",True,["考试"])
        self.assertEqual(len(self.lib.documents("考试")),1)
        target=self.work / "output.txt"
        self.lib.export_txt(result.document_id,target)
        self.assertIn("DOC-024",target.read_text(encoding="utf-8"))

    def test_invalid_input(self):
        bad=self.work / "bad.png"
        bad.write_bytes(b"not an image")
        with self.assertRaises(Exception):
            self.lib.import_document(bad)
        self.assertEqual(len(self.lib.documents()),0)
        self.assertEqual(extract_candidates("日期：2026年2月30日"),[])

    def test_pdf_import_text(self):
        from PIL import Image
        from pypdf import PdfWriter
        # Construct a minimal valid PDF with an actual text stream.
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
        writer=PdfWriter()
        page=writer.add_blank_page(612,792)
        font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
        page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):writer._add_object(font)})})
        stream=DecodedStreamObject()
        stream.set_data(b"BT /F1 24 Tf 50 700 Td (Document text ABC-2026) Tj ET")
        page[NameObject("/Contents")]=writer._add_object(stream)
        pdf=self.work / "文档.pdf"
        with pdf.open("wb") as fh:
            writer.write(fh)
        result=self.lib.import_document(pdf)
        pid=self.lib.pages(result.document_id)[0]["id"]
        self.lib.read_pdf_text(pid)
        self.assertIn("Document text",self.lib.pages(result.document_id)[0]["current_text"])

if __name__=="__main__":
    unittest.main()
