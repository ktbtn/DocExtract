"""Bounded per-page filters and inverse mapping to the unmodified source."""
import numpy as np
from PIL import Image

def crop(image,box,angle):
    x,y,r,b=[round(c*n) for c,n in zip(box,image.size*2)]
    if min(r-x,b-y)<16:
        raise ValueError("选区过小，请至少选择 16×16 像素")
    part=image.crop((x,y,r,b))
    dark,light=part.convert("L").getextrema()
    if light-dark<5:
        part.close()
        raise ValueError("选区为空白或对比度太低")
    if angle:
        with part:
            return part.rotate(-angle,expand=True)
    return part

def skew(gray):
    import cv2
    scale=min(1,1600/max(gray.shape))
    small=cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    ink=cv2.threshold(small,0,255,cv2.THRESH_BINARY_INV+cv2.THRESH_OTSU)[1]
    lines=cv2.morphologyEx(ink,cv2.MORPH_CLOSE,np.ones((3,max(9,small.shape[1]//45)),np.uint8))
    angles=[]
    for contour in cv2.findContours(lines,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        _,(w,h),a=cv2.minAreaRect(contour)
        if max(w,h)<small.shape[1]*.1 or min(w,h)<3 or max(w,h)<3*min(w,h):
            continue
        a=a if w>=h else a-90
        if abs(a)<=12:
            angles.append(a)
    if len(angles)<2:
        return 0
    a=float(np.median(angles))
    return a if abs(a)>=.35 and np.median(np.abs(np.array(angles)-a))<1.5 else 0

def process(image,opts):
    import cv2
    src=np.asarray(image)
    h,w=src.shape[:2]
    tilt=skew(cv2.cvtColor(src,cv2.COLOR_RGB2GRAY)) if opts.get("deskew") else 0
    angle=tilt-opts.get("angle",0)
    matrix=cv2.getRotationMatrix2D(((w-1)/2,(h-1)/2),angle,1.)
    if angle:
        width,height=np.rint(np.abs(matrix[:,:2])@[w,h]).astype(int)
        matrix[:,2]+=[(width-w)/2,(height-h)/2]
        src=cv2.warpAffine(src,matrix,(int(width),int(height)),borderValue=(255,255,255))
    if opts.get("gray") or opts.get("binary"):
        src=cv2.cvtColor(src,cv2.COLOR_RGB2GRAY)
    if opts.get("denoise") and min(src.shape[:2])>=3:
        src=cv2.medianBlur(src,3)
    if opts.get("contrast"):
        clahe=cv2.createCLAHE(clipLimit=2.,tileGridSize=(8,8))
        if src.ndim==2:
            src=clahe.apply(src)
        else:
            lab=cv2.cvtColor(src,cv2.COLOR_RGB2LAB)
            lab[:,:,0]=clahe.apply(lab[:,:,0])
            src=cv2.cvtColor(lab,cv2.COLOR_LAB2RGB)
    if opts.get("binary"):
        src=cv2.threshold(src,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)[1]
    if src.ndim==2:
        src=cv2.cvtColor(src,cv2.COLOR_GRAY2RGB)
    return Image.fromarray(src),cv2.invertAffineTransform(matrix),tilt

def recognize(engine,image,opts):
    if any(opts.values()):
        image.thumbnail((4500,4500))
        size=image.size
        transformed,inverse,_=process(image,opts)
        with transformed:
            result=engine.recognize_image(transformed)
    else:
        size=image.size
        inverse=np.eye(2,3)
        result=engine.recognize_image(image)
    for row in result:
        pts=np.array(row["polygon"])
        row["polygon"]=np.clip((pts@inverse[:,:2].T+inverse[:,2])/size,0,1).tolist()
        row["text"]=" ".join(row["text"].splitlines())
    return result
