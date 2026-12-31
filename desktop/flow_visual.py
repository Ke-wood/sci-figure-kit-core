"""One-shot, opt-in visual review. Never capture the surrounding desktop."""
import base64
from PySide6.QtCore import Qt,QIODevice,QBuffer
from extensions import require


def capture(d):
    key = d.current
    item = d.book.items[key]
    page = d.pages[key]
    require(item["kind"] in ("graph","layout") and not d.running(),"请选中已渲染的图形或排版")
    if item["kind"]=="graph":
        panel = d.graph_panel
        require(key not in panel.waiting and not (panel.job and panel.job[0]==key)
                and not page.problem,"请等待本图渲染完成")
    else:
        require(not page.job.proc and bool(page.job.images) and len(page.job.images)==len(item["panels"]),
                "请等待整页预览完成")
    from direct_edit import capture_canvas
    pix = capture_canvas(page)
    require(not pix.isNull(),"无法读取画布")
    pix = pix.scaled(min(1600,pix.width()),min(1600,pix.height()),Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    buf = QBuffer()
    require(buf.open(QIODevice.OpenModeFlag.WriteOnly) and pix.save(buf,"PNG"),"画布编码失败")
    require(buf.size()<=3*1024*1024,"画面过大，请缩小画布")
    return base64.b64encode(bytes(buf.data())).decode("ascii")


def codex_input(prompt,png):
    parts = [dict(type="text",text=prompt)]
    if png:
        parts.append(dict(type="image",url="data:image/png;base64,"+png))
    return parts


def claude_input(prompt,png):
    return dict(type="user",message=dict(role="user",content=[
        dict(type="image",source=dict(type="base64",media_type="image/png",data=png)),
        dict(type="text",text=prompt)]))
