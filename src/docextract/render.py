"""File-backed PDFium access. A handle belongs to one serial consumer."""
from pathlib import Path
from contextlib import closing
import pypdfium2 as pdfium
from PIL import Image, ImageOps

def open_pdf(path):
    try:
        pdf = pdfium.PdfDocument(Path(path))
    except pdfium.PdfiumError as exc:
        if exc.err_code in (4, 5):
            raise ValueError("PDF 已加密，请提供未加密的副本") from exc
        raise ValueError("PDF 损坏或格式无效，无法打开") from exc
    if pdfium.raw.FPDF_GetSecurityHandlerRevision(pdf) >= 0:
        pdf.close()
        raise ValueError("PDF 已加密，请提供未加密的副本")
    return pdf

def page_text(page):
    try:
        with closing(page.get_textpage()) as layer:
            text = layer.get_text_bounded().replace("\r\n","\n").strip()
    except pdfium.PdfiumError:
        return ""
    compact = "".join(text.split())
    if not compact or compact.count("\ufffd") > len(compact)*0.05:
        return ""
    # A scanned page sometimes contains only a digital header or page number.
    if len(compact)<100:
        w,h = page.get_size()
        for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
            x0,y0,x1,y1 = obj.get_bounds()
            if abs((x1-x0)*(y1-y0)) > w*h*0.45:
                return ""
    return text if any(c.isalnum() for c in compact) else ""

def render_pdf_page(page, scale=2.0):
    w,h = page.get_size()
    if min(w,h,scale)<=0:
        raise ValueError("PDF 页面尺寸无效")
    factor=min(scale,5000/max(w,h),(20_000_000/(w*h))**0.5)
    with closing(page.render(scale=factor)) as bitmap:
        return bitmap.to_pil().convert("RGB")

def render_page(path,page_no=1,scale=2.0):
    path=Path(path)
    if page_no<1:
        raise ValueError("页码必须从 1 开始")
    if path.suffix.lower()==".pdf":
        with closing(open_pdf(path)) as pdf:
            if page_no>len(pdf):
                raise IndexError("页码超出范围")
            with closing(pdf[page_no-1]) as page:
                return render_pdf_page(page,scale)
    if page_no!=1:
        raise IndexError("图片只有一页")
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert("RGB")

def pdf_blocks(page,text):
    """Only link exact lines with an unambiguous PDFium rectangle."""
    import ctypes
    from collections import Counter
    try:
        lines=text.split("\n")
        clean=[x.strip() for x in lines]
        counts=Counter(clean)
        index={x:i for i,x in enumerate(clean) if x and counts[x]==1}
        rects={}
        def point(x,y):
            u,v=ctypes.c_int(),ctypes.c_int()
            if not pdfium.raw.FPDF_PageToDevice(page,0,0,100000,100000,0,x,y,ctypes.byref(u),ctypes.byref(v)):
                raise ValueError("不能换算坐标")
            return [min(1,max(0,a.value/100000)) for a in (u,v)]
        with closing(page.get_textpage()) as layer:
            total=layer.count_rects()
            if total>2000:
                return []
            for i in range(total):
                l,b,r,t=layer.get_rect(i)
                key=layer.get_text_bounded(l,b,r,t).strip()
                if key in index:
                    rects[key]=None if key in rects else [point(l,t),point(r,t),point(r,b),point(l,b)]
        return [dict(seq=index[k],text=lines[index[k]],polygon=v) for k,v in rects.items() if v]
    except (ValueError,IndexError,pdfium.PdfiumError,RuntimeError,OverflowError,AttributeError):
        return []
