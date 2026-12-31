"""View-only transforms shared by graph previews and Layout, never exported."""
from PySide6.QtCore import QObject,QEvent,QPointF,QRectF,Qt
from PySide6.QtWidgets import QHBoxLayout,QToolButton,QMenu,QWidget
from viewport_math import view_rect,zoom_at

E = QEvent.Type
K = Qt.Key
BUTTON = Qt.MouseButton
CTRL = Qt.KeyboardModifier.ControlModifier


class Viewport(QObject):
    def __init__(self,page,layout=False):
        super().__init__(page)
        self.page = page
        self.layout = layout
        self.zoom = 1.
        self.offset = (0.,0.)
        self.pan = None
        self.space = False
        page.installEventFilter(self)

    def dimensions(self):
        p = self.page
        margin = 18 if self.layout else 0
        vw,vh = max(1,p.width()-2*margin),max(1,p.height()-2*margin)
        if self.layout:
            return vw,vh,p.item["width"],p.item["height"]
        if p.external is not None and not p.external.isNull():
            return vw,vh,p.external.width(),p.external.height()
        return vw,vh,vw,vh

    def frame(self):
        rect = QRectF(*view_rect(*self.dimensions(),self.zoom,*self.offset))
        return rect.translated(18,18) if self.layout else rect

    def refresh(self):
        p = self.page
        from direct_edit import dismiss
        dismiss(p)
        if not self.layout:
            p.hover = None
        p.update()
        window = p.window()
        if hasattr(window,"zoom_strip") and window.active.tabs.currentWidget() is p:
            window.zoom_strip.show_page(p)

    def scale(self,value,anchor=None):
        if self.pan or self.page.drag:
            return
        if anchor is None:
            anchor = QPointF(self.page.rect().center())
        if self.layout:
            anchor -= QPointF(18,18)
        target = min(8.,max(.25,value))
        self.offset = zoom_at(*self.dimensions(),self.zoom,*self.offset,target,anchor.x(),anchor.y())
        self.zoom = target
        self.refresh()

    def fit(self):
        self.zoom = 1.
        self.offset = (0.,0.)
        self.pan = None
        self.page.unsetCursor()
        self.refresh()

    def drag_to(self,pos):
        start,initial = self.pan
        delta = pos-start
        raw = initial[0]+delta.x(),initial[1]+delta.y()
        self.offset = zoom_at(*self.dimensions(),self.zoom,*raw,self.zoom,0,0)
        self.refresh()

    def eventFilter(self,watched,event):
        kind = event.type()
        p = self.page
        if not self.layout and p.panel is None:
            return False
        if getattr(p,"mark_drag",None):
            if kind in (E.FocusOut,E.Hide,E.Resize):
                p.mark_drag = None
                p.unsetCursor()
                p.update()
            elif kind in (E.Wheel,E.MouseButtonPress):
                return True
        if getattr(p,"marquee",None) and (kind in (E.FocusOut,E.Hide) or (kind==E.KeyPress and event.key()==K.Key_Escape)):
            from layer_tree import cancel
            cancel(p)
        if kind in (E.FocusOut,E.Hide):
            if kind==E.Hide:
                from direct_edit import dismiss
                dismiss(p)
            self.space = False
            self.pan = None
            p.unsetCursor()
        elif kind==E.Wheel:
            steps = event.angleDelta().y()/120 or event.pixelDelta().y()/100
            if steps:
                self.scale(self.zoom*1.2**max(-6,min(6,steps)),event.position())
                event.accept()
                return True
        elif kind in (E.KeyPress,E.KeyRelease):
            key = event.key()
            if key==K.Key_Space:
                if not event.isAutoRepeat():
                    self.space = kind==E.KeyPress
                    if not self.pan:
                        if self.space:
                            p.setCursor(Qt.CursorShape.OpenHandCursor)
                        else:
                            p.unsetCursor()
                return True
            if kind==E.KeyPress and event.modifiers() & CTRL:
                if key==K.Key_0:
                    self.fit()
                elif key in (K.Key_Plus,K.Key_Equal,K.Key_Minus):
                    self.scale(self.zoom*(.8 if key==K.Key_Minus else 1.25))
                elif self.layout and key==K.Key_A:
                    p.doc.layout_tools.select_all()
                elif not self.layout and event.modifiers() & Qt.KeyboardModifier.ShiftModifier and key in (K.Key_C,K.Key_V):
                    if p.panel:
                        styles = p.panel.styles
                        (styles.copy_button if key==K.Key_C else styles.paste_button).click()
                else:
                    return False
                return True
            if kind==E.KeyPress and key==K.Key_Escape and self.pan:
                self.offset = self.pan[1]
                self.pan = None
                p.unsetCursor()
                self.refresh()
                return True
        elif kind in (E.MouseButtonPress,E.MouseButtonDblClick):
            if event.button()==BUTTON.MiddleButton or (self.space and event.button()==BUTTON.LeftButton):
                p.setFocus()
                if not p.drag:
                    self.pan = event.position(),self.offset
                    p.setCursor(Qt.CursorShape.ClosedHandCursor)
                return True
        elif kind==E.MouseMove and self.pan:
            self.drag_to(event.position())
            return True
        elif kind==E.MouseButtonRelease and self.pan:
            self.drag_to(event.position())
            self.pan = None
            p.unsetCursor()
            return True
        elif kind==E.ContextMenu and (self.layout or p.active()):
            p.setFocus()
            menu = self.menu(QPointF(event.pos()))
            menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            menu.popup(event.globalPos())
            return True
        return False

    def menu(self,pos):
        p = self.page
        menu = QMenu(p)
        def reveal():
            doc = p.doc if self.layout else p.panel.doc
            doc.side.setCurrentIndex(0)
            host = doc.tabs.window()
            if hasattr(host,"visibility"):
                host.visibility[-1].setChecked(True)
            doc.sections["objects"].expand()
            doc.side.widget(0).reveal(doc.sections["objects"])
        if self.layout:
            p.notes.clear()
            i = p.hit(pos)
            if i is not None and i not in p.selected:
                p.selected = {i}
                p.sync()
            tools = p.doc.layout_tools
            if i is not None:
                uid = p.item["panels"][i]["graph"]
                for axis in ("x","y"):
                    menu.addAction("所选分图 · "+axis.upper()+" 轴…",lambda _,a=axis:tools.safe(lambda:tools.edit_axis(a)))
                menu.addAction("打开源图",lambda:p.doc.tabs.setCurrentWidget(p.doc.pages[uid]))
                menu.addAction("移除选中分图    Delete",lambda:tools.safe(p.remove))
            menu.addAction("全选分图    Ctrl+A",tools.select_all)
            menu.addAction("按当前列数排列",lambda:tools.safe(tools.grid))
            if len(p.selected)>1:
                align = menu.addMenu("对齐与分布")
                for j in range(tools.mode.count()):
                    align.addAction(tools.mode.itemText(j),lambda checked=False,n=j:self.align(n))
            menu.addAction("整页导出…",p.job.choose)
        else:
            panel = p.panel
            menu.addAction("编辑此处属性",lambda:p.select_at(pos))
            from canvas_edit import formatting,apply_labels
            keys = {h[1] for h in p.selected_hits()}
            hit = p.hit(pos)
            if hit and hit[0] in ("text","title","legend","sig") and hit[1] not in keys:
                keys = {hit[1]}
            if keys:
                menu.addAction(f"文字外观 · {len(keys)} 项…",lambda:formatting(p,keys))
                menu.addAction("还原所选文字",lambda:apply_labels(p,keys,{}))
            menu.addAction("复制样式    Ctrl+Shift+C",panel.styles.copy_button.click)
            action = menu.addAction("粘贴样式    Ctrl+Shift+V",panel.styles.paste_button.click)
            action.setEnabled(panel.styles.paste_button.isEnabled())
            menu.addAction("同一结果新建图形",panel.doc.variant.click)
            menu.addAction("恢复此图原始外观",panel.reset)
            if panel.doc.save_figure.isEnabled():
                menu.addAction("导出图形…",panel.doc.save_figure.click)
        menu.addSeparator()
        menu.addAction("放大    Ctrl++",lambda:self.scale(self.zoom*1.25,pos))
        menu.addAction("缩小    Ctrl+−",lambda:self.scale(self.zoom*.8,pos))
        menu.addAction("适应窗口    Ctrl+0",self.fit)
        menu.addAction("图层树 · 选择与对齐",reveal)
        return menu

    def align(self,index):
        tools = self.page.doc.layout_tools
        tools.mode.setCurrentIndex(index)
        tools.safe(tools.align)


class ZoomStrip(QWidget):
    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(3)
        for text,ratio in (("−",.8),("100%",1),("＋",1.25),("适应窗口",1)):
            btn = QToolButton()
            btn.setText(text)
            btn.setToolTip("滚轮缩放 · 中键或空格拖动 · Ctrl+0 适应窗口")
            btn.setStyleSheet("padding:2px 6px")
            btn.clicked.connect(lambda _,r=ratio:self.click(r))
            row.addWidget(btn)
            if text=="100%":
                self.percent = btn
                levels = QMenu(btn)
                for value in (25,50,75,100,125,150,200,300,400,600,800):
                    levels.addAction(f"{value}%",lambda checked=False,n=value:self.exact(n))
                btn.setMenu(levels)
                btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
                btn.setStyleSheet("QToolButton{padding:2px 16px 2px 6px;}QToolButton::menu-button{width:14px;}")

        self.hide()

    def exact(self,percent):
        if self.view:
            self.view.scale(percent/100)
            self.view.page.setFocus()

    def show_page(self,page):
        self.view = getattr(page,"viewport_state",None)
        self.setVisible(self.view is not None)
        if self.view:
            self.percent.setText(f"{self.view.zoom:.0%}")

    def click(self,ratio):
        if self.view:
            if ratio==1:
                self.view.fit()
            else:
                self.view.scale(self.view.zoom*ratio)
            self.view.page.setFocus()
