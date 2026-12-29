"""Independent acceptance check for multi-panel layout dragging."""
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QEvent,QPointF,Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from studio import Studio


LEFT = Qt.MouseButton.LeftButton
NONE = Qt.MouseButton.NoButton
NO_MODIFIER = Qt.KeyboardModifier.NoModifier


def send_mouse(page,kind,pos,modifiers=NO_MODIFIER):
    button = LEFT if kind in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease) else NONE
    buttons = LEFT if kind in (QEvent.Type.MouseButtonPress,QEvent.Type.MouseMove) else NONE
    event = QMouseEvent(kind,QPointF(pos),QPointF(pos),button,buttons,modifiers)
    QApplication.sendEvent(page,event)


def click(page,pos,modifiers=NO_MODIFIER):
    send_mouse(page,QEvent.Type.MouseButtonPress,pos,modifiers)
    send_mouse(page,QEvent.Type.MouseButtonRelease,pos,modifiers)


def drag(page,index,dx,dy):
    scale = page.frame()[1]
    start = page.rect_for(page.item["panels"][index]).center()
    end = start+QPointF(dx*scale,dy*scale)
    send_mouse(page,QEvent.Type.MouseButtonPress,start)
    send_mouse(page,QEvent.Type.MouseMove,(start+end)/2)
    send_mouse(page,QEvent.Type.MouseMove,end)
    send_mouse(page,QEvent.Type.MouseButtonRelease,end)


def close(first,second):
    return abs(first-second)<1e-6


def assert_positions(page,expected):
    for panel,wanted in zip(page.item["panels"],expected):
        assert close(panel["x"],wanted["x"]) and close(panel["y"],wanted["y"]),(panel,wanted)


def reset(page,panels,selected=()):
    page.doc.book.change(page.uid,panels=panels)
    page.selected = set(selected)
    page.drag = None
    page.undo_stack.clear()
    page.redo_stack.clear()
    page.viewport_state.fit()
    page.sync()
    page.job.stop()
    QApplication.processEvents()


def panels(graph,*boxes):
    return [dict(graph=graph,x=x,y=y,w=w,h=h) for x,y,w,h in boxes]


def run():
    app = QApplication.instance() or QApplication([])
    with TemporaryDirectory() as tmp:
        studio = Studio(tmp)
        studio.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        studio.resize(1400,900)
        studio.show()
        app.processEvents()
        doc = studio.active
        graph = doc.current
        with patch("pages.QInputDialog.getText",return_value=("Group Drag",True)):
            doc.manage("layout")
        page = doc.pages[doc.current]
        app.processEvents()

        initial = panels(graph,(10,12,30,25),(50,20,35,30),(130,100,30,25))
        reset(page,initial)
        click(page,page.rect_for(page.item["panels"][0]).center())
        assert page.selected=={0}
        click(page,page.rect_for(page.item["panels"][1]).center(),
              Qt.KeyboardModifier.ControlModifier)
        assert page.selected=={0,1}
        drag(page,0,13.5,7.25)
        expected = [dict(panel,x=panel["x"]+13.5,y=panel["y"]+7.25) for panel in initial[:2]]
        expected.append(initial[2])
        assert_positions(page,expected)
        assert close(page.item["panels"][1]["x"]-page.item["panels"][0]["x"],
                     initial[1]["x"]-initial[0]["x"])
        assert len(page.undo_stack)==1
        QTest.keyClick(page,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
        assert_positions(page,initial)
        QTest.keyClick(page,Qt.Key.Key_Y,Qt.KeyboardModifier.ControlModifier)
        assert_positions(page,expected)

        pair = panels(graph,(10,12,30,25),(50,20,35,30))
        reset(page,pair,{0,1})
        drag(page,0,-500,-500)
        expected = [dict(pair[0],x=0,y=0),dict(pair[1],x=40,y=8)]
        assert_positions(page,expected)
        reset(page,pair,{0,1})
        drag(page,0,500,500)
        expected = [dict(pair[0],x=105,y=112),dict(pair[1],x=145,y=120)]
        assert_positions(page,expected)

        obstacle = panels(graph,(10,10,30,25),(50,10,30,25),(100,10,30,25))
        reset(page,obstacle,{0,1})
        scale = page.frame()[1]
        start = page.rect_for(page.item["panels"][0]).center()
        send_mouse(page,QEvent.Type.MouseButtonPress,start)
        send_mouse(page,QEvent.Type.MouseMove,start+QPointF(10*scale,0))
        send_mouse(page,QEvent.Type.MouseMove,start+QPointF(25*scale,0))
        send_mouse(page,QEvent.Type.MouseButtonRelease,start+QPointF(25*scale,0))
        expected = [dict(obstacle[0],x=20),dict(obstacle[1],x=60),obstacle[2]]
        assert_positions(page,expected)
        assert len(page.undo_stack)==1

        reset(page,initial,{0,1})
        page.viewport_state.scale(1.75)
        app.processEvents()
        drag(page,0,9.25,4.5)
        expected = [dict(panel,x=panel["x"]+9.25,y=panel["y"]+4.5) for panel in initial[:2]]
        expected.append(initial[2])
        assert_positions(page,expected)

        single = panels(graph,(13,17,31,26),(120,95,30,25),(10,110,30,25))
        reset(page,single)
        click(page,page.rect_for(page.item["panels"][0]).center())
        assert page.selected=={0}
        drag(page,0,10.1,8.2)
        expected = [dict(single[0],x=single[0]["x"]+10.1,y=single[0]["y"]+8.2),
                    single[1],single[2]]
        assert_positions(page,expected)

        reset(page,single,{0})
        scale = page.frame()[1]
        corner = page.rect_for(page.item["panels"][0]).bottomRight()-QPointF(2,2)
        end = corner+QPointF(5*scale,4*scale)
        send_mouse(page,QEvent.Type.MouseButtonPress,corner)
        send_mouse(page,QEvent.Type.MouseMove,end)
        send_mouse(page,QEvent.Type.MouseButtonRelease,end)
        resized = page.item["panels"][0]
        assert close(resized["w"],single[0]["w"]+5)
        assert close(resized["h"],single[0]["h"]+4)
        assert close(resized["x"],single[0]["x"]) and close(resized["y"],single[0]["y"])

        page.job.stop()
        doc.dirty = False
        studio.close()
    print("OK: group drag, relative placement, bounds, overlap, zoom, undo, single drag and resize")


if __name__=="__main__":
    run()
