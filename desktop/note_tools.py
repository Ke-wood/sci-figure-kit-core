"""Layout note inspector and on-page gestures."""
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QPen
from PySide6.QtWidgets import QComboBox,QLineEdit,QDoubleSpinBox,QLabel
from layout_notes import KINDS,geometry,attach,frame
from alignment import align,draw_guides
from note_paint import paint,bounds


def spin(form,name,lo,hi,value,digits=2):
    widget = QDoubleSpinBox()
    widget.setDecimals(digits)
    widget.setRange(lo,hi)
    widget.setValue(value)
    form.addRow(name,widget)
    return widget


def setup(tools,template,form):
    from layout_presets import PRESETS,apply_preset
    preset = tools.preset = QComboBox()
    for key,label in PRESETS.items():
        preset.addItem(label,key)
    template.addRow("版式",preset)
    gap = spin(template,"间距 mm",0,30,4)
    def apply():
        page = tools.page
        page.change(**apply_preset(page.item,preset.currentData(),gap.value()))
    tools.buttons(template,[("套用版式",apply)])
    tip = QLabel("按编号顺序重排。保留源图与标注，排版后请复核标注位置和比例尺。")
    tip.setWordWrap(True)
    template.addRow(tip)
    kind = tools.note_kind = QComboBox()
    for k,v in KINDS.items():
        kind.addItem(v,k)
    form.addRow("工具",kind)
    tools.props = dict(text=QLineEdit(),color=QLineEdit("#243746"))
    form.addRow("文字 / 单位",tools.props["text"])
    form.addRow("颜色",tools.props["color"])
    tools.props.update(font=spin(form,"字号 pt",4,48,9),stroke=spin(form,"线宽 pt",.1,8,1),
                       length=spin(form,"实际长度",0,1e8,0,6),rate=spin(form,"单位 / 页 mm",0,1e8,0,6))
    hint = QLabel()
    hint.setWordWrap(True)
    def update():
        k = kind.currentData()
        for key in ("length","rate","font","text","stroke"):
            show = key=="stroke" and k!="text" or k=="scale" or k=="text" and key in ("font","text")
            form.setRowVisible(tools.props[key],show)
        hint.setText(dict(text="点击文字左上角。",scale="先按最终版面校准，再点击比例尺左端。改图后须重新校准。",
                          inset="在单张分图内框选源区，生成 2× 放大框。拖动放大框调整位置。").get(k,"在页内拖出起点和终点。")+" Esc 取消。")
    kind.currentIndexChanged.connect(update)
    update()
    form.addRow(hint)
    tools.buttons(form,[("开始放置",lambda:tools.page.notes.arm()),("更新选中",lambda:tools.page.notes.edit())])
    tools.buttons(form,[("移除标注",lambda:tools.page.notes.remove())])
    tools.anchor = QComboBox()
    tools.anchor.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    form.addRow("跟随分图",tools.anchor)
    tools.buttons(form,[("应用绑定",lambda:tools.page.notes.bind_to(tools.anchor.currentData())),
                        ("恢复页面坐标",lambda:tools.page.notes.bind_to(None))])


class Notes:
    index = start = draft = pending = None
    guides = (None,None)

    def __init__(self,page):
        self.page = page
        self.tools = page.doc.layout_tools

    @property
    def data(self):
        return self.page.item.get("annotations",[])

    def clear(self):
        self.index = self.start = self.draft = self.pending = None
        self.guides = (None,None)
        self.page.unsetCursor()
        self.page.update()

    def props(self):
        k = self.tools.note_kind.currentData()
        keys = ["color","font","stroke"]
        if k in ("text","scale"):
            keys.append("text")
        if k=="scale":
            keys.extend(["length","rate"])
        result = dict(kind=k)
        for key in keys:
            obj = self.tools.props[key]
            result[key] = obj.text().strip() if isinstance(obj,QLineEdit) else obj.value()
        if "text" in result and not result["text"]:
            raise ValueError("先填写文字或单位")
        if k=="scale" and not min(result["length"],result["rate"]):
            raise ValueError("请先填写实际长度和每毫米代表的单位数")
        return result

    def arm(self):
        self.clear()
        self.pending = self.props()
        self.page.selected.clear()
        self.page.sync()
        self.page.setFocus()
        self.page.setCursor(Qt.CursorShape.CrossCursor)
        self.tools.info.setText("正在放置 · "+KINDS[self.pending["kind"]])

    def bind_to(self,key):
        if self.index is None:
            raise ValueError("请先选中一项标注")
        i = self.index
        data = self.data.copy()
        data[i] = attach(self.page.item,data[i],key)
        self.page.change(annotations=data)
        self.select(i)

    def edit(self):
        if self.index is None:
            raise ValueError("请先单击选中标注")
        values = self.props()
        data = self.data.copy()
        if values["kind"]!=data[self.index]["kind"]:
            raise ValueError("更改类型请重新放置")
        data[self.index] = dict(data[self.index],**values)
        self.page.change(annotations=data)

    def remove(self):
        if self.index is not None:
            data = self.data.copy()
            data.pop(self.index)
            self.clear()
            self.page.change(annotations=data)

    def point(self,event):
        f,s = self.page.frame()
        return (event.position()-f.topLeft())/s

    def press(self,event):
        pt = self.point(event)
        if self.pending:
            self.start = pt
            return True
        self.clear()
        for i in reversed(range(len(self.data))):
            n = self.data[i]
            r = bounds(self.page.item,n)
            if not r.adjusted(-1,-1,1,1).contains(pt):
                continue
            if n["kind"]=="box" and r.adjusted(1,1,-1,-1).contains(pt):
                continue
            if n["kind"] in ("arrow","line"):
                x,y,w,h = geometry(self.page.item,n)
                if abs((pt.x()-x)*h-(pt.y()-y)*w)>1.5*(w*w+h*h)**.5:
                    continue
            self.select(i,pt)
            return True
        return False

    def select(self,i,pt=None):
        n = self.data[i]
        self.page.selected.clear()
        self.index,self.start = i,pt
        self.tools.selector.setCurrentIndex(5)
        self.tools.note_kind.setCurrentIndex(self.tools.note_kind.findData(n["kind"]))
        for k,obj in self.tools.props.items():
            if k in n:
                if isinstance(obj,QLineEdit):
                    obj.setText(n[k])
                else:
                    obj.setValue(n[k])
        self.page.sync()

    def move(self,event):
        a,b = self.start,self.point(event)
        item = self.page.item
        W,H = item["width"],item["height"]
        if not self.pending:
            n = self.data[self.index]
            delta = b-a
            if delta.manhattanLength()>0:
                others = [bounds(item,o) for j,o in enumerate(self.data) if j!=self.index]
                others += [QRectF(p["x"],p["y"],p["w"],p["h"]) for p in item["panels"]]
                delta,self.guides = align(self.page,bounds(item,n),others,QRectF(0,0,W,H),delta,
                    event.modifiers() & Qt.KeyboardModifier.AltModifier,5/self.page.frame()[1])
            else:
                self.guides = (None,None)
            _,_,width,height = frame(item,n.get("anchor"))
            self.draft = dict(n,x=n["x"]+delta.x()/width,y=n["y"]+delta.y()/height)
        else:
            k = self.pending["kind"]
            if k in ("box","inset"):
                rect = QRectF(a,b).normalized()
                a,b = rect.topLeft(),rect.bottomRight()
            n = dict(self.pending,x=a.x()/W,y=a.y()/H)
            if k not in ("scale","text"):
                n.update(dx=(b.x()-a.x())/W,dy=(b.y()-a.y())/H)
            self.draft = n
        self.page.update()

    def inset(self,n):
        from page_style import panel_height
        item = self.page.item
        x,y,w,h = geometry(item,n)
        for p in item["panels"]:
            margin = 6 if item["labels"] else 0
            r = QRectF(p["x"],p["y"]+margin,p["w"],panel_height(item,p)-margin)
            if r.contains(QRectF(x,y,w,h)):
                crop = [(x-r.x())/r.width(),(y-r.y())/r.height(),w/r.width(),h/r.height()]
                X = x+w+3 if x+w*3+3<=item["width"] else max(0,x-w*2-3)
                n.update(graph=p["graph"],crop=crop,x=X/item["width"],y=min(n["y"],1-2*n["dy"]),
                         dx=n["dx"]*2,dy=n["dy"]*2)
                return
        raise ValueError("请在同一分图内容区内框选")

    def release(self,event):
        self.move(event)
        data,n,i = self.data.copy(),self.draft,self.index
        self.clear()
        if i is None:
            if n["kind"]=="inset":
                self.inset(n)
            i = len(data)
            data.append(n)
        else:
            data[i] = n
        self.page.change(annotations=data)
        self.select(i)

    def draw(self,painter):
        page = self.page
        frame,s = page.frame()
        notes = self.data.copy()
        painter.save()
        painter.translate(frame.topLeft())
        if self.draft and self.index is not None:
            notes[self.index] = self.draft
        def image(i):
            if i<len(page.job.images):
                return page.job.images[i].toImage()
        paint(painter,page.item,notes,image,s)
        if self.draft or self.index is not None:
            n = self.draft or notes[self.index]
            painter.scale(s,s)
            draw_guides(painter,QRectF(0,0,page.item["width"],page.item["height"]),self.guides,1/s)
            painter.setPen(QPen(QColor("#087f76"),1/s,Qt.PenStyle.DashLine))
            painter.drawRect(bounds(page.item,n).adjusted(-.6,-.6,.6,.6))
        painter.restore()
