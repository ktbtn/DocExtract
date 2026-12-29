"""Page coordinates stay relative to the original upright bitmap."""
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QPolygonF,QPainter,QPen,QColor
from PySide6.QtWidgets import QLabel

def turn(x,y,angle):
    for _ in range((angle%360)//90):
        x,y=1-y,x
    return x,y

class Canvas(QLabel):
    def __init__(self,window):
        super().__init__()
        self.w=window
        self.region=None
        self.anchor=None
        self.setMouseTracking(True)

    def screen(self,x,y):
        x,y=turn(x,y,self.w.angle)
        return QPointF(x*self.width(),y*self.height())

    def original(self,pt):
        return turn(min(1,max(0,pt.x()/self.width())),min(1,max(0,pt.y()/self.height())),-self.w.angle)

    def shape(self,block):
        key=(self.width(),self.height(),self.w.angle,id(self.w.rows))
        if getattr(self,"geometry_key",None)!=key:
            self.geometry_key=key
            self.polygons={}
        idx=id(block)
        if idx not in self.polygons:
            self.polygons[idx]=QPolygonF([self.screen(x,y) for x,y in block["polygon"]])
        return self.polygons[idx]

    def area_rect(self):
        if self.region:
            a,b,c,d=self.region
            return QRectF(self.screen(a,b),self.screen(c,d)).normalized()
        return QRectF()

    def paintEvent(self,event):
        super().paintEvent(event)
        w=self.w
        if not w.pix or not hasattr(w,"boxes"):
            return
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if w.boxes.isChecked():
            for i,block in enumerate(w.rows):
                if not self.shape(block).boundingRect().adjusted(-2,-2,2,2).intersects(QRectF(event.rect())):
                    continue
                active=i==w.current
                color=QColor("#1565cd" if active else "#c45404" if i in w.low else "#078474")
                p.setPen(QPen(color,2.5 if active else 1.4))
                color.setAlpha(60 if active else 35 if i in w.low else 10)
                p.setBrush(color)
                p.drawPolygon(self.shape(block))
        if self.region:
            p.setPen(QPen(QColor("#155cc1"),2,Qt.DashLine))
            p.setBrush(QColor(37,109,241,35))
            rect=self.area_rect()
            p.drawRect(rect)
            for pt in (rect.topLeft(),rect.topRight(),rect.bottomLeft(),rect.bottomRight()):
                p.drawEllipse(pt,4,4)
        p.end()

    def mousePressEvent(self,e):
        w=self.w
        if not w.pix:
            return
        if e.button()==Qt.RightButton:
            w.pickarea.setChecked(False)
        elif w.pickarea.isChecked():
            pt=e.position()
            r=self.area_rect()
            for a,b in [(r.topLeft(),r.bottomRight()),(r.topRight(),r.bottomLeft()),
                        (r.bottomLeft(),r.topRight()),(r.bottomRight(),r.topLeft())]:
                if self.region and (a-pt).manhattanLength()<14:
                    self.anchor=self.original(b)
                    return
            self.anchor=self.original(pt)
            self.region=None
            w.areaocr.setEnabled(False)
            self.update()
        elif w.boxes.isChecked():
            for i,row in enumerate(w.rows):
                if self.shape(row).containsPoint(e.position(),Qt.OddEvenFill):
                    w.select_row(i)
                    return

    def mouseMoveEvent(self,e):
        if self.anchor is not None:
            x,y=self.anchor
            u,v=self.original(e.position())
            self.region=min(x,u),min(y,v),max(x,u),max(y,v)
            self.update()
        elif self.w.pickarea.isChecked():
            self.setCursor(Qt.CrossCursor)
        else:
            self.unsetCursor()
            if self.w.boxes.isChecked():
                for i,row in enumerate(self.w.rows):
                    if self.shape(row).containsPoint(e.position(),Qt.OddEvenFill):
                        self.setToolTip(self.w.description(i)+" ｜ "+row["text"][:120])
                        return
            self.setToolTip("")

    def mouseReleaseEvent(self,e):
        if self.anchor is None:
            return
        self.mouseMoveEvent(e)
        self.anchor=None
        r=self.area_rect()
        if min(r.width(),r.height())<4:
            self.region=None
            self.w.status.setText("选区过小，请放大或重新框选")
        else:
            self.w.status.setText("拖动角点可调整，重新拖动可重选，Esc 取消")
        self.w.areaocr.setEnabled(bool(self.region) and not self.w.busy)
        self.update()
