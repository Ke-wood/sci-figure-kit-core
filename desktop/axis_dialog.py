"""Link only the current selection, with optional absolute bounds and spacing."""
from PySide6.QtWidgets import QDialog,QFormLayout,QLabel,QLineEdit,QCheckBox,QDialogButtonBox
from page_axes import assign


def edit(page,axis):
    item = page.item
    panels = item["panels"]
    ids = [panels[i]["graph"] for i in sorted(page.selected)]
    if not ids:
        raise ValueError("请先选中分图，Ctrl 可多选")
    labels = lambda keys:"、".join(chr(i+65) for i,p in enumerate(panels) if p["graph"] in keys)
    cfg = item["uniform"]
    groups = [g for g in cfg.get("axis_groups",[]) if g["axis"]==axis]
    if axis=="y" and cfg.get("share_y"):
        groups.append(dict(graphs=[p["graph"] for p in panels],spec={},title=""))
    same = next((g for g in groups if set(ids)<=set(g["graphs"])),{})
    dlg = QDialog(page)
    dlg.setWindowTitle("分图 "+labels(ids)+" · "+axis.upper()+" 轴")
    form = QFormLayout(dlg)
    form.addRow(QLabel("主图连续数值轴 · 请确认各图量纲一致\n留空自动计算，改动仅在此页生效"))
    if groups:
        form.addRow("当前联动",QLabel("  /  ".join(labels(g["graphs"]) for g in groups)))
    entire = QCheckBox("同步至原联动组 "+labels(same.get("graphs",[])))
    entire.setChecked(bool(same))
    if same and set(ids)!=set(same["graphs"]):
        form.addRow(entire)
    edits = {}
    for name,label in (("min","下限"),("max","上限"),("step","主刻度间距")):
        field = edits[name] = QLineEdit(str(same.get("spec",{}).get(name,"")))
        field.setPlaceholderText("自动")
        form.addRow(label,field)
    title = QLineEdit(same.get("title",""))
    title.setMaxLength(100)
    title.setPlaceholderText("沿用各自的轴标题")
    form.addRow("轴标题",title)
    buttons = QDialogButtonBox()
    accept = buttons.addButton("联动 / 应用",QDialogButtonBox.ButtonRole.AcceptRole)
    detach = buttons.addButton("解除所选",QDialogButtonBox.ButtonRole.DestructiveRole)
    buttons.addButton("取消",QDialogButtonBox.ButtonRole.RejectRole)
    form.addRow(buttons)
    buttons.rejected.connect(dlg.reject)
    accept.clicked.connect(dlg.accept)
    detach.clicked.connect(lambda:dlg.done(2))
    result = dlg.exec()
    if result==2:
        page.change(uniform=assign(item,ids,axis,None))
    elif result:
        if entire.isChecked():
            ids = same["graphs"]
        try:
            spec = {k:float(e.text()) for k,e in edits.items() if e.text().strip()}
        except ValueError:
            raise ValueError("范围和刻度请输入数字或留空")
        if page.job.images and any(axis not in page.job.axes[i]["limits"] for i,p in enumerate(panels) if p["graph"] in ids):
            raise ValueError("请选择连续线性数值轴")
        page.change(uniform=assign(item,ids,axis,spec,title.text().strip()))
