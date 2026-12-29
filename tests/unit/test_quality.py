import unittest,sys,tempfile,sqlite3,json
from pathlib import Path
from contextlib import closing
from PIL import Image
from docextract.library import Library
from docextract.desktop import ROOT
from docextract.render import open_pdf,page_text,pdf_blocks
from docextract.imaging import crop,process,recognize
from docextract.overlay import turn
from docextract.proof import mapping
from docextract.recognition import RecognitionService
sys.path.insert(0,str(ROOT/"tests"))
from bench_long import make_book

class Quality(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT/".tmp")
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.book=self.folder/"book.pdf"
        make_book(self.book,4)
        self.lib=Library(self.folder/"db")
        self.addCleanup(self.lib.close)
        self.uid=self.lib.import_document(self.book).document_id
        self.pid=self.lib.page(self.uid,1)["id"]

    def test_text_layer(self):
        service=RecognitionService(ROOT,self.lib)
        try:
            service.process_page(self.uid,1)
            self.assertIsNone(service.engine)
            rows=self.lib.blocks(self.pid)
            self.assertEqual(len(rows),1)
            self.assertIsNone(rows[0]["confidence"])
            x,y=rows[0]["polygon"][0]
            self.assertAlmostEqual(x,20/612,delta=.008)
            self.assertAlmostEqual(y,42/792,delta=.008)
        finally:
            service.close()

    def test_older(self):
        lib=self.lib
        lib.save_recognition(self.pid,"before","ocr")
        lib.correct(self.pid,"人工校正")
        lib.set_metadata(self.uid,"旧标题","课本",True,["中文"])
        lib.db.executescript("DROP TABLE text_blocks; DROP TABLE drafts;")
        lib.close()
        other=Library(self.folder/"db")
        self.addCleanup(other.close)
        self.assertEqual(other.page(self.uid,1)["current_text"],"人工校正")
        doc=other.documents("中文")[0]
        self.assertEqual((doc["favorite"],doc["category"],doc["title"]),(1,"课本","旧标题"))
        self.assertEqual(other.blocks(self.pid),[])
        with self.assertRaises(ValueError):
            other.save_recognition(self.pid,"new","ocr")

    def test_atomic(self):
        row=dict(text="A",polygon=[[0,0],[1,0],[1,1],[0,1]],seq=0,confidence=.6)
        self.lib.save_recognition(self.pid,"A","ocr",blocks=[row])
        with self.assertRaises(sqlite3.IntegrityError):
            self.lib.save_recognition(self.pid,"X","ocr",blocks=[row,row])
        self.assertEqual(self.lib.blocks(self.pid)[0]["confidence"],.6)
        self.assertEqual(self.lib.page(self.uid,1)["raw_text"],"A")

    def test_partial(self):
        self.lib.correct(self.pid,"选区文字",partial=True)
        with self.assertRaises(ValueError):
            self.lib.save_recognition(self.pid,"X","ocr")
        self.assertEqual(self.lib.page(self.uid,1)["current_text"],"选区文字")

    def test_geometry(self):
        for a in range(0,360,90):
            x,y=turn(*turn(.14,.81,a),-a)
            self.assertAlmostEqual(x,.14)
            self.assertAlmostEqual(y,.81)
        with Image.open(ROOT/"tests/ocr_probe.png") as img:
            for opts in [dict(gray=True),dict(binary=True),dict(contrast=True),dict(denoise=True)]:
                out,_,_=process(img.convert("RGB"),opts)
                self.assertEqual(out.size,img.size)
                out.close()
            tilted=img.convert("RGB").rotate(7,expand=True,fillcolor="white")
            out,inv,a=process(tilted,dict(deskew=True))
            self.assertAlmostEqual(a,-7,delta=1)
            out.close()

    def test_region(self):
        with Image.open(ROOT/"tests/ocr_probe.png") as img:
            with self.assertRaisesRegex(ValueError,"过小"):
                crop(img,(0,0,.001,.001),0)
            with self.assertRaisesRegex(ValueError,"空白"):
                crop(img,(.85,.1,.95,.3),0)
            with crop(img,(0,0,.5,.2),90) as part:
                self.assertEqual(part.size,(120,700))

    def test_anchor(self):
        rows=[dict(seq=i,text=t) for i,t in enumerate(["abc","def"])]
        self.assertEqual(mapping(rows,"abc\ndef","abc\nXYZ"),{0:0,1:1})
        self.assertEqual(mapping(rows,"abc\ndef","abc\nadd\ndef"),{0:0,1:2})
        self.assertEqual(mapping(rows,"abc\ndef","abc def"),{0:None,1:None})

    def test_scan_and_filters(self):
        from PIL import ImageEnhance,ImageFilter
        from docextract.render import render_page
        with Image.open(ROOT/"tests/ocr_probe.png") as chart:
            path=self.folder/"scan.pdf"
            chart.convert("RGB").save(path,"PDF",resolution=144)
            with closing(open_pdf(path)) as pdf,closing(pdf[0]) as page:
                self.assertEqual(page_text(page),"")
            with render_page(path) as image:
                self.assertEqual(image.size,chart.size)
                for source,opts in [(ImageEnhance.Contrast(image).enhance(.12),dict(binary=True)),
                                    (image.filter(ImageFilter.GaussianBlur(3)),dict(contrast=True))]:
                    with source:
                        original=source.tobytes()
                        result,_,_=process(source,opts)
                        with result:
                            self.assertEqual(result.size,source.size)
                            self.assertNotEqual(result.tobytes(),original)
                            self.assertEqual(source.tobytes(),original)

    def test_transform(self):
        import numpy as np
        with Image.open(ROOT/"tests/ocr_probe.png") as chart:
            image=chart.convert("RGB")
            for a in (90,180,270):
                result,inverse,_=process(image,dict(angle=a))
                with result:
                    xy=np.array([(.2,.3),(.4,.3),(.4,.4),(.2,.4)])
                    rotated=np.array([turn(x,y,a) for x,y in xy])*result.size
                    restored=(rotated@inverse[:,:2].T+inverse[:,2])/image.size
                    self.assertLess(np.abs(xy-restored).max(),.002)

    def test_draft_blocks_recognition(self):
        with self.lib.db:
            self.lib.db.execute("INSERT INTO drafts VALUES(?,?,?)",(self.pid,0,"恢复内容"))
        service=RecognitionService(ROOT,self.lib)
        with self.assertRaises(ValueError):
            service.process_page(self.uid,1)
        self.assertEqual(self.lib.draft(self.pid)["body"],"恢复内容")
