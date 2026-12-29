from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone, date
from decimal import Decimal
from pathlib import Path
from dataclasses import dataclass

SCHEMA = """
BEGIN;
CREATE TABLE IF NOT EXISTS documents (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, original_name TEXT NOT NULL,
 relative_path TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL UNIQUE,
 file_type TEXT NOT NULL, byte_size INTEGER NOT NULL, favorite INTEGER NOT NULL DEFAULT 0,
 category TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pages (
 id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 page_no INTEGER NOT NULL, recognition_state TEXT NOT NULL DEFAULT 'pending',
 source_kind TEXT, raw_text TEXT NOT NULL DEFAULT '', current_text TEXT NOT NULL DEFAULT '',
 revision INTEGER NOT NULL DEFAULT 0, UNIQUE(document_id,page_no)
);
CREATE TABLE IF NOT EXISTS fields (
 id INTEGER PRIMARY KEY, page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, value TEXT NOT NULL, evidence TEXT NOT NULL,
 revision INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS tags (
 document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
 name TEXT NOT NULL, PRIMARY KEY(document_id,name)
);
CREATE INDEX IF NOT EXISTS ix_pages_doc ON pages(document_id);
CREATE INDEX IF NOT EXISTS ix_fields_page ON fields(page_id);
CREATE TABLE IF NOT EXISTS text_blocks (
 page_id INTEGER REFERENCES pages(id) ON DELETE CASCADE, seq INTEGER NOT NULL,
 text TEXT NOT NULL, polygon TEXT NOT NULL, confidence REAL, checked_text TEXT,
 PRIMARY KEY(page_id,seq));
CREATE TABLE IF NOT EXISTS drafts (
 page_id INTEGER PRIMARY KEY REFERENCES pages(id) ON DELETE CASCADE,
 revision INTEGER NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trash(document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE, removed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(token TEXT PRIMARY KEY, config TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_created ON documents(created_at DESC);
CREATE INDEX IF NOT EXISTS ix_progress ON pages(document_id, recognition_state);
COMMIT;
"""
MAX_FILE = 1024 ** 3
MAX_PAGES = 2000

class Cancelled(Exception):
    pass

def check_file(source):
    if not source.is_file():
        raise ValueError("文件不存在或不是普通文件")
    size=source.stat().st_size
    if not size:
        raise ValueError("文件为空，请检查原文件")
    if size>MAX_FILE:
        raise ValueError("文件过大，单文件上限为 1 GB（1,073,741,824 字节）")
    return size


@dataclass(frozen=True)
class ImportResult:
    document_id: str
    duplicate: bool
    page_count: int

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()

def inspect_document(path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from contextlib import closing
        from .render import open_pdf
        with closing(open_pdf(path)) as pdf:
            pages=len(pdf)
        if pages>MAX_PAGES:
            raise ValueError(f"PDF 页数超限，共 {pages} 页，上限 {MAX_PAGES} 页，请拆分")
        if not pages:
            raise ValueError("PDF 没有可用页面")
        return pages
    if suffix in {".png", ".jpg", ".jpeg"}:
        from PIL import Image
        with Image.open(path) as im:
            if im.format not in {"PNG", "JPEG"} or (suffix == ".png") != (im.format == "PNG"):
                raise ValueError("扩展名与实际图像格式不一致")
            if im.width * im.height > 40_000_000:
                raise ValueError("图像像素过大")
            im.verify()
        return 1
    raise ValueError("仅支持 PNG、JPEG 和 PDF")

def extract_candidates(text):
    """Return rule candidates, never automatically confirmed."""
    patterns = [
        ("date", r"(?<!\d)(\d{4})[年/.-](\d{1,2})[月/.-](\d{1,2})日?(?!\d)"),
        ("amount", r"(?:金额|合计|应付|￥|¥)\s*[:：]?\s*(?:￥|¥)?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(?![\d.,])"),
        ("number", r"(?:文档编号|凭证号|编号|单号)\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9_-]*)")
    ]
    result = []
    for kind, pattern in patterns:
        for m in re.finditer(pattern, text):
            try:
                if kind == "date":
                    value = date(*map(int, m.groups())).isoformat()
                elif kind == "amount":
                    value = format(Decimal(m.group(1).replace(",", "")), "f")
                else:
                    value = m.group(1)
            except (ValueError, ArithmeticError):
                continue
            result.append((kind, value, m.group(0)))
    return result

class Library:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "library").mkdir(exist_ok=True)
        (self.root / "staging").mkdir(exist_ok=True)
        self.db = sqlite3.connect(self.root / "library.db")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        try:
            self.db.executescript(SCHEMA)
        except Exception:
            self.db.rollback()
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def import_document(self, source, progress=None):
        source=Path(source)
        size=check_file(source)
        try:
            page_count=inspect_document(source)
        except (OSError, SyntaxError) as exc:
            if isinstance(exc,PermissionError):
                raise
            raise ValueError("文件损坏或格式无效，无法读取") from exc
        doc_id=str(uuid.uuid4())
        rel=Path("library") / doc_id / ("source"+source.suffix.lower())
        dest=self.root/rel
        tmp=self.root/"staging"/(doc_id+".part")
        try:
            # Hash first, so a duplicate never needs an extra gigabyte of disk.
            def transfer(out=None):
                h=hashlib.sha256()
                count=0
                with source.open("rb") as stream:
                    while block:=stream.read(1024**2):
                        count+=len(block)
                        if count>size:
                            raise IOError("导入期间源文件发生变化")
                        h.update(block)
                        if out is not None:
                            out.write(block)
                        if progress:
                            progress(count+(size if out is not None else 0),2*size)
                if count!=size:
                    raise IOError("导入期间源文件发生变化")
                return h.hexdigest()
            sha=transfer()
            old=self.db.execute("SELECT id FROM documents WHERE sha256=?",(sha,)).fetchone()
            if old:
                if not self.source_path(old["id"]).is_file():
                    raise ValueError("已有记录缺失副本，请从文档菜单重新关联")
                if self.db.execute("SELECT 1 FROM trash WHERE document_id=?", (old["id"],)).fetchone():
                    raise ValueError("文档在回收站中，请从回收站还原")
                return ImportResult(old["id"],True,page_count)
            if shutil.disk_usage(self.root).free<size:
                raise IOError("磁盘可用空间不足，无法保存原件副本")
            with tmp.open("xb") as out:
                if transfer(out)!=sha:
                    raise IOError("源文件已改变，副本校验失败")
            dest.parent.mkdir()
            tmp.replace(dest)
            with self.db:
                self.db.execute("""INSERT INTO documents
                    (id,title,original_name,relative_path,sha256,file_type,byte_size,created_at)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    (doc_id,source.stem,source.name,rel.as_posix(),sha,source.suffix.lower(),dest.stat().st_size,utc_now()))
                self.db.executemany("INSERT INTO pages(document_id,page_no) VALUES(?,?)",
                                    [(doc_id,n) for n in range(1,page_count+1)])
        except Exception:
            tmp.unlink(missing_ok=True)
            dest.unlink(missing_ok=True)
            if dest.parent.exists():
                dest.parent.rmdir()
            raise
        return ImportResult(doc_id, False, page_count)

    def documents(self, query="", sort=0, state=0, trash=False):
        pattern = "%" + query.replace("\\","\\\\").replace("%","\\%").replace("_","\\_") + "%"
        order=["d.created_at DESC","d.created_at","d.title COLLATE NOCASE","complete DESC,d.title"][sort]
        status=["1","complete=page_count","complete<page_count","d.favorite=1","complete=0"][state]
        return self.db.execute(f"""SELECT d.*, (SELECT COUNT(*) FROM pages p WHERE p.document_id=d.id) AS page_count,
          (SELECT COUNT(*) FROM pages p WHERE p.document_id=d.id AND recognition_state='succeeded') AS complete FROM documents d
          WHERE EXISTS(SELECT 1 FROM trash WHERE document_id=d.id)={int(trash)} AND {status} AND (d.title LIKE ? ESCAPE '\\' OR EXISTS(SELECT 1 FROM pages q
          WHERE q.document_id=d.id AND q.current_text LIKE ? ESCAPE '\\')
          OR EXISTS(SELECT 1 FROM tags t WHERE t.document_id=d.id AND t.name LIKE ? ESCAPE '\\')
           ) ORDER BY {order}""", (pattern,pattern,pattern)).fetchall()

    def page(self,doc_id,number):
        return self.db.execute("SELECT * FROM pages WHERE document_id=? AND page_no=?",(doc_id,number)).fetchone()

    def page_count(self,doc_id):
        return self.db.execute("SELECT COUNT(*) FROM pages WHERE document_id=?",(doc_id,)).fetchone()[0]

    def pending(self,doc_id):
        return self.db.execute("SELECT page_no FROM pages WHERE document_id=? AND recognition_state!='succeeded' ORDER BY page_no",(doc_id,))

    def pages(self, doc_id):
        return self.db.execute("SELECT * FROM pages WHERE document_id=? ORDER BY page_no",(doc_id,)).fetchall()

    def source_path(self, doc_id):
        row = self.db.execute("SELECT relative_path FROM documents WHERE id=?",(doc_id,)).fetchone()
        if not row:
            raise KeyError(doc_id)
        path=self.root / row["relative_path"]
        if str(uuid.UUID(doc_id))!=doc_id or path.suffix not in (".pdf",".jpg",".jpeg",".png") or path.resolve()!=self.root/"library"/doc_id/("source"+path.suffix):
            raise ValueError("库内副本路径异常")
        return path

    def read_pdf_text(self, page_id):
        from contextlib import closing
        from .render import open_pdf,page_text
        row=self.db.execute("SELECT document_id,page_no FROM pages WHERE id=?",(page_id,)).fetchone()
        if not row:
            raise KeyError(page_id)
        path=self.source_path(row["document_id"])
        if path.suffix!=".pdf":
            raise ValueError("图片需要 OCR")
        with closing(open_pdf(path)) as pdf, closing(pdf[row["page_no"]-1]) as page:
            text=page_text(page)
        if not text:
            raise ValueError("文字层不足，需要 OCR")
        self.save_recognition(page_id, text, "pdf_text")

    def blocks(self,pid):
        return [dict(r,polygon=json.loads(r["polygon"])) for r in self.db.execute(
            "SELECT * FROM text_blocks WHERE page_id=? ORDER BY seq",(pid,))]

    def draft(self,pid):
        return self.db.execute("SELECT * FROM drafts WHERE page_id=?",(pid,)).fetchone()

    def save_recognition(self, page_id, text, source_kind, *, overwrite=False, blocks=(), extract=False):
        if source_kind not in ("pdf_text","ocr"):
            raise ValueError("未知结果来源")
        with self.db:
            row = self.db.execute("SELECT * FROM pages WHERE id=?", (page_id,)).fetchone()
            if row is None:
                raise KeyError(page_id)
            if self.draft(page_id):
                raise ValueError("有尚未处理的草稿，请先保存或放弃")
            if row["raw_text"] != row["current_text"] and not overwrite:
                raise ValueError("存在人工修改，不允许直接覆盖")
            self.db.execute("DELETE FROM text_blocks WHERE page_id=?",(page_id,))
            self.db.executemany("INSERT INTO text_blocks(page_id,seq,text,polygon,confidence) VALUES(?,?,?,?,?)",
                ((page_id,x.get("seq",i),x["text"],json.dumps(x["polygon"]),x.get("confidence")) for i,x in enumerate(blocks)))
            self.db.execute("""UPDATE pages SET raw_text=?,current_text=?,source_kind=?,
                recognition_state='succeeded',revision=revision+1 WHERE id=?""",
                (text,text,source_kind,page_id))
            self.db.execute("UPDATE fields SET status='stale' WHERE page_id=?", (page_id,))

            if extract:
                return self.extract_fields(page_id)

    def correct(self, page_id, text, *, partial=False, extract=False):
        with self.db:
            if partial and text.strip():
                self.db.execute("UPDATE pages SET recognition_state='succeeded', source_kind='region' WHERE id=? AND recognition_state='pending'",(page_id,))
            self.db.execute("DELETE FROM drafts WHERE page_id=?",(page_id,))

            cur = self.db.execute("UPDATE pages SET current_text=?,revision=revision+1 WHERE id=? AND recognition_state='succeeded'",(text,page_id))
            if cur.rowcount != 1:
                raise ValueError("页面尚无识别结果")
            self.db.execute("UPDATE fields SET status='stale' WHERE page_id=?",(page_id,))

            if extract:
                return self.extract_fields(page_id)

    def extract_fields(self,page_id):
        with self.db:
            row = self.db.execute("SELECT * FROM pages WHERE id=?",(page_id,)).fetchone()
            if row is None or row["recognition_state"] != "succeeded":
                raise ValueError("页面尚未识别")
            self.db.execute("DELETE FROM fields WHERE page_id=? AND status='pending'", (page_id,))
            for kind,value,evidence in extract_candidates(row["current_text"]):
                self.db.execute("""INSERT INTO fields(page_id,kind,value,evidence,revision)
                   SELECT ?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM fields WHERE page_id=? AND
                   kind=? AND value=? AND evidence=? AND revision=? AND status='confirmed')""",
                   (page_id,kind,value,evidence,row["revision"],page_id,kind,value,evidence,row["revision"]))
        return self.db.execute("SELECT * FROM fields WHERE page_id=? ORDER BY id",(page_id,)).fetchall()

    def confirm_field(self, field_id):
        with self.db:
            updated = self.db.execute("""UPDATE fields SET status='confirmed' WHERE id=? AND status='pending'
              AND revision=(SELECT revision FROM pages WHERE id=fields.page_id)""",(field_id,))
            if not updated.rowcount:
                raise ValueError("字段无效或已过期")

    def set_metadata(self, doc_id, title, category="", favorite=False, tags=()):
        if not title.strip():
            raise ValueError("标题不得为空")
        with self.db:
            updated = self.db.execute("UPDATE documents SET title=?,category=?,favorite=? WHERE id=?",
                                      (title.strip(),category.strip() or None,int(bool(favorite)),doc_id))
            if updated.rowcount != 1:
                raise KeyError(doc_id)
            self.db.execute("DELETE FROM tags WHERE document_id=?",(doc_id,))
            self.db.executemany("INSERT INTO tags(document_id,name) VALUES(?,?)",
                                [(doc_id,t) for t in sorted({s.strip() for s in tags if s.strip()})])

    def export_txt(self, doc_id, destination, selection=None):
        from .exports import export_document,Selection
        return export_document(self,doc_id,destination,selection or Selection(),fmt="txt")
