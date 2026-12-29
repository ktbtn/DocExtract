"""Shared export selection and output rules for the desktop and direct callers."""
from dataclasses import dataclass
from pathlib import Path
import csv
import re

EMPTY = "所选范围没有可导出的有效文字。请先完成识别，或调整页码范围。"
NO_FIELDS = "没有已确认且仍有效的字段。请先在字段页确认。"
INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
INVISIBLE = re.compile(r"[\s\u200b-\u200f\u2060\ufeff\ufffd]")

@dataclass(frozen=True)
class Selection:
    mode: str = "recognized"
    numbers: str = ""
    current: int = 1
    headings: bool = True

@dataclass(frozen=True)
class Plan:
    numbers: frozenset
    skipped: int
    blanks: int = 0
    fields: int = 0

def parse_ranges(value, maximum):
    result=set()
    for part in value.replace("，",",").split(","):
        match=re.fullmatch(r"\s*([0-9]{1,6})(?:\s*[-–—至]\s*([0-9]{1,6}))?\s*",part)
        if not match:
            raise ValueError("请输入页码，例如 2-5, 8, 12-15。")
        start=int(match[1])
        end=int(match[2] or match[1])
        if not 1<=start<=end<=maximum:
            raise ValueError(f"页码须在 1 至 {maximum} 之间，起始页不能大于结束页。")
        result.update(range(start,end+1))
    return result

def text_rows(lib,uid):
    # save_recognition initializes current_text with raw_text. An empty edit is intentional.
    rows=lib.db.execute("""SELECT page_no,recognition_state,COALESCE(current_text,raw_text,'')
        FROM pages WHERE document_id=? ORDER BY page_no""",(uid,))
    for number,state,value in rows:
        text=INVALID.sub("",value) if state=="succeeded" else ""
        yield number,text if INVISIBLE.sub("",text) else ""

FIELD_QUERY="""FROM pages p JOIN fields f ON p.id=f.page_id
    WHERE p.document_id=? AND f.status='confirmed' AND f.revision=p.revision"""

class Inventory:
    """Cache page numbers only, so changes to the range don't reload book text."""
    def __init__(self,lib,uid):
        self.total=lib.page_count(uid)
        if not self.total:
            raise ValueError("找不到文档")
        self.lib,self.uid=lib,uid
        self._valid=None
        counts=dict(lib.db.execute("SELECT p.page_no,COUNT(*) "+FIELD_QUERY+" GROUP BY p.page_no",(uid,)))
        self.csv=Plan(frozenset(counts),self.total-len(counts),fields=sum(counts.values()))

    @property
    def valid(self):
        if self._valid is None:
            self._valid=frozenset(n for n,text in text_rows(self.lib,self.uid) if text)
        return self._valid

    def plan(self,selection,fmt):
        if fmt=="csv":
            return self.csv
        if fmt not in ("txt","docx"):
            raise ValueError("不支持的导出格式")
        mode=selection.mode
        if mode=="recognized":
            return Plan(self.valid,self.total-len(self.valid))
        if mode=="all":
            if not self.valid:
                return Plan(frozenset(),self.total)
            return Plan(frozenset(range(1,self.total+1)),0,self.total-len(self.valid))
        if mode=="current":
            scope={selection.current}
        elif mode=="range":
            scope=parse_ranges(selection.numbers,self.total)
        else:
            raise ValueError("请选择导出范围")
        numbers=self.valid.intersection(scope)
        return Plan(numbers,len(scope)-len(numbers))

def write_csv(lib,uid,stream,tick):
    writer=csv.writer(stream)
    writer.writerow(["文档","页码","字段","确认值","原文依据"])
    rows=lib.db.execute("""SELECT (SELECT title FROM documents WHERE id=p.document_id),
        p.page_no,f.kind,f.value,f.evidence """+FIELD_QUERY+" ORDER BY p.page_no,f.id",(uid,))
    for i,row in enumerate(rows,1):
        tick(i)
        values=list(row)
        values[2]={"amount":"金额","number":"编号","date":"日期"}[values[2]]
        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in values])

def export_document(lib,uid,target,selection=Selection(),*,fmt=None,tick=lambda i:None):
    target=Path(target)
    fmt=fmt or target.suffix.lower().lstrip(".")
    plan=Inventory(lib,uid).plan(selection,fmt)
    if not plan.numbers:
        raise ValueError(NO_FIELDS if fmt=="csv" else EMPTY)
    rows=((n,t) for n,t in text_rows(lib,uid) if n in plan.numbers)
    if fmt=="csv":
        with target.open("x",encoding="utf-8-sig",newline="") as stream:
            write_csv(lib,uid,stream,tick)
    elif fmt=="txt":
        with target.open("x",encoding="utf-8") as stream:
            for i,(number,text) in enumerate(rows):
                tick(i+1)
                if i:
                    stream.write("\n\f\n" if selection.mode=="all" else "\n\n")
                if selection.headings:
                    stream.write(f"--- 第 {number} 页 ---\n")
                stream.write(text)
    else:
        from docx import Document
        doc=Document()
        for i,(number,text) in enumerate(rows):
            tick(i+1)
            if selection.headings:
                first=doc.add_heading(f"第 {number} 页",level=2)
                if text:
                    doc.add_paragraph(text)
            else:
                first=doc.add_paragraph(text)
            if i:
                first.paragraph_format.page_break_before=True
        with target.open("xb") as stream:
            doc.save(stream)
    return plan
