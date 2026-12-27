"""Linked multiple-testing families use raw two-sided P values from the parent."""
import math
from PySide6.QtCore import Qt, QRect, QPointF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,QLabel,QPushButton,QScrollArea,QTableWidget,QTableWidgetItem,
    QTabWidget,QVBoxLayout,QWidget,
)

from methods import ADJUST


def adjust(pvalues,method):
    if method not in ADJUST or not pvalues or any(not 0<=v<=1 for v in pvalues):
        raise ValueError("需要完整的原始 P 值")
    n = len(pvalues)
    if method=="Bonferroni":
        return [min(1.,v*n) for v in pvalues]
    order = sorted(range(n),key=pvalues.__getitem__)
    result = [0.]*n
    if method=="Holm":
        bound = 0.
        for rank,i in enumerate(order):
            bound = max(bound,(n-rank)*pvalues[i])
            result[i] = min(1.,bound)
    else:
        bound = 1.
        for rank in reversed(range(n)):
            i = order[rank]
            bound = min(bound,n*pvalues[i]/(rank+1))
            result[i] = bound
    return result


def derive(rows,method):
    required = ["first","second","difference","lower95","upper95","p"]
    indices = [rows[0].index(k) for k in required]
    values = [[r[i] for i in indices] for r in rows[1:]]
    corrected = adjust([float(row[-1]) for row in values],method)
    output = [required+["p_adjusted"]]
    for row,q in zip(values,corrected):
        d,lo,hi = map(float,row[2:5])
        if not all(map(math.isfinite,(lo,d,hi))) or not lo<=d<=hi:
            raise ValueError("差值区间无效")
        output.append([*map(str,row),str(q)])
    return output


class Intervals(QWidget):
    def __init__(self, rows):
        super().__init__()
        self.rows = rows
        self.setMinimumSize(520,68+32*len(rows))

    def paintEvent(self,event):
        p = QPainter(self)
        p.fillRect(self.rect(),QColor("white"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        extent = max(abs(float(r[i])) for r in self.rows for i in (3,4)) or 1
        left,right = 162,self.width()-110
        mid = (left+right)/2
        def x(v):
            return mid+(float(v)/extent)*(right-left)*.48
        p.setPen(QColor("#334652"))
        p.drawText(10,20,"First − second")
        p.drawText(int(mid)-6,20,"0")
        p.drawText(right+8,20,"Adjusted P")
        p.setPen(QPen(QColor("#b1bbc5"),1,Qt.PenStyle.DashLine))
        p.drawLine(QPointF(mid,29),QPointF(mid,32*len(self.rows)+24))
        for i,(a,b,d,lo,hi,raw,q) in enumerate(self.rows):
            y = 44+i*32
            p.setPen(QColor("#253749"))
            p.drawText(8,y+5,p.fontMetrics().elidedText(f"{a} − {b}",Qt.TextElideMode.ElideRight,147))
            p.drawText(right+8,y+5,f"{float(q):.4g}")
            color = QColor("#077c78")
            p.setPen(QPen(color,2))
            p.drawLine(QPointF(x(lo),y),QPointF(x(hi),y))
            p.setBrush(color)
            p.drawEllipse(QPointF(x(d),y),4,4)
        p.setPen(QColor("#334652"))
        bottom = 32*len(self.rows)+30
        p.drawLine(left,bottom,right,bottom)
        p.drawText(left,bottom+22,f"{-extent:.4g}")
        p.drawText(right-56,bottom+22,f"{extent:.4g}")


class Followup(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.info = QLabel()
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.copy = QPushButton("复制校正结果")
        self.copy.clicked.connect(self.copy_all)
        layout.addWidget(self.copy)

    def display(self, path, comparisons, method):
        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            widget.deleteLater()
        self.copy.setEnabled(False)
        self.rows = []
        if not comparisons:
            self.info.setText(path+"\n请先运行上游两两比较")
            return
        try:
            self.rows = derive(comparisons,method)
        except (ValueError,TypeError,IndexError) as exc:
            self.info.setText(f"无法校正 · {exc}")
            return
        control = "FDR" if method==ADJUST[-1] else "FWER"
        self.info.setText(f"{path}\n{method} · {control} · 全部 {len(self.rows)-1} 个双侧比较。差值 95% CI 未校正。")
        grid = QTableWidget(len(self.rows)-1,len(self.rows[0]))
        grid.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        grid.setHorizontalHeaderLabels(self.rows[0])
        for i,row in enumerate(self.rows[1:]):
            for j,v in enumerate(row):
                item = QTableWidgetItem(v if j<2 else f"{float(v):.5g}")
                item.setToolTip(v)
                grid.setItem(i,j,item)
        grid.resizeColumnsToContents()
        self.tabs.addTab(grid,"Adjusted comparisons")
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(Intervals(self.rows[1:]))
        self.tabs.addTab(area,"Difference · 95% CI")
        self.copy.setEnabled(True)

    def copy_all(self):
        def safe(s):
            return ("'" if s.lstrip().startswith(("=","+","-","@")) else "")+s.replace("\t"," ").replace("\n"," ").replace("\r"," ")
        QApplication.clipboard().setText("\n".join("\t".join([safe(a),safe(b),*rest]) for a,b,*rest in self.rows))
