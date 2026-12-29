"""Connect PDF text extraction and local OCR to the document repository."""
from pathlib import Path
from tempfile import TemporaryDirectory
from .render import render_page
from .ocr_engine import LocalOCR

class RecognitionService:
    def __init__(self, project_root, library):
        self.root = Path(project_root).resolve()
        self.library = library
        self.engine = None
        self.dpi=144
        self.options={}

        self.pdf = None
        self.uid = None

    def close(self):
        if self.pdf is not None:
            self.pdf.close()
            self.pdf=None
        self.uid=None

    def process_page(self, document_id, page_no, *, force_ocr=False):
        from contextlib import closing
        from .render import open_pdf,page_text,render_pdf_page,pdf_blocks
        row=self.library.page(document_id,page_no)
        if not row:
            raise KeyError("页面不存在")
        if row["raw_text"]!=row["current_text"] or self.library.draft(row["id"]):
            raise ValueError("页面存在人工修改，禁止覆盖")
        path=self.library.source_path(document_id)
        if self.uid!=document_id:
            self.close()
            if path.suffix.lower()==".pdf":
                self.pdf=open_pdf(path)
            self.uid=document_id
        if self.pdf is not None:
            with closing(self.pdf[page_no-1]) as page:
                text="" if force_ocr else page_text(page)
                if text:
                    fields=self.library.save_recognition(row["id"],text,"pdf_text",blocks=pdf_blocks(page,text),extract=True)
                    return {"source":"pdf_text","fields":fields}
                image=render_pdf_page(page,self.dpi/72)
        else:
            image=render_page(path,page_no)
        with image:
            if self.engine is None:
                self.engine=LocalOCR(self.root)
            from .imaging import recognize
            blocks=recognize(self.engine,image,self.options)
        fields=self.library.save_recognition(row["id"],"\n".join(b["text"] for b in blocks),"ocr",blocks=blocks,extract=True)
        return {"source":"ocr","blocks":blocks,"fields":fields}
