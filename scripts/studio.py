"""Local no-code figure workspace. No server or account required."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import json
from tkinter.scrolledtext import ScrolledText
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import Image, ImageTk
import studio_data as sd

import studio_policy as policy

CHARTS = policy.CHARTS.copy()
if not (sd.HERE.parent/"mods/drc/templates/dose_response.R").is_file():
    CHARTS.pop("剂量反应 LL.4")
DESIGNS = {"独立观测 / 已汇总":"independent","两条件配对":"paired",
           "完整重复测量":"repeated","平衡双因素":"factorial"}
ANNOTATIONS = {"不标注":"none","共享字母":"letters","显著括号":"brackets"}
PALETTES = {"深青 / 暖橙":"teal","Okabe-Ito":"okabe"}
CHOICES = {"chart":CHARTS,"design":DESIGNS,"domain":policy.DOMAINS,"annotation":ANNOTATIONS,"palette":PALETTES}
DEMO = """组别,测量值,时间
对照,1.1,1
对照,1.4,2
对照,1.2,3
对照,1.8,4
处理 A,2.3,1
处理 A,2.1,2
处理 A,2.6,3
处理 A,2.7,4
处理 B,3.5,1
处理 B,3.0,2
处理 B,3.4,3
处理 B,3.8,4"""


class Studio:
    def __init__(self, win):
        self.win = win
        win.title("科研绘图工作台    /    Figure Studio")
        win.geometry(f"{min(1240,win.winfo_screenwidth()-60)}x{min(840,win.winfo_screenheight()-90)}")
        win.minsize(920,620)
        style = ttk.Style()
        style.theme_use("clam")
        win.option_add("*Font", "{Microsoft YaHei UI} 10")
        style.configure(".", font=("Microsoft YaHei UI",10), background="#f3f6f8", foreground="#203945")
        style.configure("Treeview",rowheight=26,fieldbackground="white")
        style.configure("Treeview.Heading",background="#e0eaef")
        style.configure("TButton",padding=(9,5),borderwidth=0,background="#e1ecf0")
        style.map("TButton",background=[("active","#cddfe6")])
        style.configure("Go.TButton",background="#116c70",foreground="white",padding=9)
        style.map("Go.TButton",background=[("disabled","#90a6a9"),("active","#0a5459")])
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.tmp = tempfile.TemporaryDirectory()
        self.previous = None
        self.indep_box = None
        self.rows, self.project, self.revision = [], None, 0
        self.image = None
        self.history = []
        try:
            self.personal = policy.load_defaults()
        except (ValueError,OSError) as exc:
            self.personal={}
            messagebox.showwarning("个人偏好未读取",str(exc))
        self.project_choices = {}
        self.selection = "manual"
        bar = tk.Frame(win,bg="#143846")
        bar.pack(fill="x")
        tk.Label(bar,text="  FIGURE  /  科研绘图",fg="white",bg="#143846",
                 font=("Microsoft YaHei UI",13,"bold")).pack(side="left",padx=12,pady=12)
        for text, fn in [("导入表格",self.browse),("粘贴数据",self.paste),("打开项目",self.reopen),
                         ("示例",lambda:self.load(sd.parse(DEMO),"合成示例",{"independent":True})),
                         ("撤销编辑",self.undo)]:
            ttk.Button(bar,text=text,command=fn).pack(side="left",padx=4)
        self.status = tk.StringVar(value="请导入 CSV、TSV 或 Excel，也可从 WPS 复制包含列名的表格。")
        tk.Label(win,textvariable=self.status,anchor="w",padx=16,pady=7,bg="#e0ecec",
                 fg="#184950").pack(side="bottom",fill="x")
        pane = ttk.Frame(win,padding=14)
        pane.pack(fill="both",expand=True)
        panel = ttk.Frame(pane,padding=(0,0,14,0))
        panel.pack(side="left",fill="y")
        self.go = ttk.Button(panel,text="生成预览    Ctrl + Enter",style="Go.TButton",command=self.render)
        self.export = ttk.Button(panel,text="保存新版本及全部图件",command=self.save,state="disabled")
        self.export.pack(side="bottom",fill="x",pady=4)
        self.go.pack(side="bottom",fill="x",pady=4)
        self.controls = controls = ttk.Notebook(panel)
        controls.pack(fill="both",expand=True)
        self.fields, self.boxes, self.toggles = {}, {}, {}
        self.cache = None
        for title,items in [
                ("数据", [("chart","图型",list(CHARTS)),("x","X / 组别",[]),("y","Y / 测量值",[]),
                         ("group","系列",[]),("spread","误差列",[]),("n","样本量列",[]),
                         ("error","误差类型",["SEM","SD","95% CI"]),("independent","每行是独立实验单位",False)]),
                ("设计", [("design","设计类型",list(DESIGNS)),("subject","单位 ID",[]),
                         ("experimental_unit","实验单位",None),("domain","分析方向",list(policy.DOMAINS))]),
                ("分析", [("xunit","X 单位",None),("yunit","Y 单位",None),
                         ("compare","两两 Welch 检验 + Holm 校正",False),
                         ("annotation","比较标注",list(ANNOTATIONS)),("comparable","X 和 Y 是同一可比量",False),
                         ("identity","显示 1:1 参考线",False),
                         ("english_axes","常用轴名转英文",False)]),
                ("样式", [("xlabel","横轴标题",None),("ylabel","纵轴标题",None),("palette","配色",list(PALETTES)),
                         ("mono","黑白印刷",False),("single","单栏 89 mm（默认双栏 183 mm）",False),
                         ("grid","水平参考网格",True),("english","英文统计标注",False),
                         ("mono_single","单系列优先黑白",False),("heat_lines","热图显示格线",False)])]:
            tab = ttk.Frame(controls,padding=10)
            controls.add(tab,text="  "+title+"  ")
            tab.columnconfigure(1,weight=1)
            for i,(key,label,values) in enumerate(items):
                if isinstance(values,bool):
                    var = tk.BooleanVar(value=values)
                    box = ttk.Checkbutton(tab,variable=var,text=label,command=self.sync)
                    box.grid(row=i,columnspan=2,sticky="w",pady=5)
                    self.toggles[key] = box
                else:
                    ttk.Label(tab,text=label).grid(row=i,column=0,sticky="w",pady=5,padx=(0,8))
                    var = tk.StringVar(value=values[0] if values else "")
                    if values is None:
                        box = ttk.Entry(tab,textvariable=var,width=18)
                    else:
                        box = ttk.Combobox(tab,textvariable=var,values=values,width=18,state="readonly")
                    box.grid(row=i,column=1,sticky="ew",pady=4)
                    self.boxes[key] = box
                self.fields[key] = var
                var.trace_add("write",self.dirty)
            if title=="数据":
                self.hint = tk.StringVar(value="原始值留空误差列。汇总表选择已有 SD 或 SEM。")
                help_label = ttk.Label(tab,textvariable=self.hint)
            elif title=="设计":
                help_label = ttk.Label(tab,text="配对与重复测量请指定 ID 列和条件 X。双因素使用 X 与系列列。推荐前先确认各列与独立性。")
                self.suggest_button = ttk.Button(tab,text="检查条件并推荐图型",command=self.recommend)
                self.suggest_button.grid(row=5,columnspan=2,sticky="ew",pady=7)
                ttk.Button(tab,text="保存当前图型和样式为个人默认",command=self.remember).grid(row=6,columnspan=2,sticky="ew",pady=4)
                ttk.Button(tab,text="恢复内置默认",command=self.reset_defaults).grid(row=7,columnspan=2,sticky="ew",pady=4)
            else:
                help_label = ttk.Label(tab,text=("共享字母表示未检出差异。回归使用逐点均值区间。英文轴名仅映射常用字段，手填标题优先。"
                    if title=="分析" else "切换样式会复用已核验的结果。颜色和注释随项目保存。"))
            help_label.configure(wraplength=268,foreground="#516b77")
            help_label.grid(row=len(items),columnspan=2,sticky="w",pady=5)
        self.indep_box = self.toggles["independent"]
        self.toggles["identity"].configure(command=self.identity_layout)
        right = ttk.Panedwindow(pane,orient="vertical")
        right.pack(fill="both",expand=True)
        top = tk.Frame(right,bg="white",height=330)
        top.pack_propagate(False)
        self.canvas = tk.Label(top,text="导入表格后选择 X 和 Y 列，再生成预览",bg="white",fg="#57727e")
        self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",self.resize)
        right.add(top,weight=3)
        self.views = ttk.Notebook(right)
        bottom = ttk.Frame(self.views,height=240)
        self.views.add(bottom,text="  数据副本  ")
        self.results = ScrolledText(self.views,height=7,wrap="word",state="disabled",bg="white",
                                    relief="flat",padx=14,pady=10,fg="#143846",font=("Microsoft YaHei UI",10))
        self.views.add(self.results,text="  统计结果与诊断  ")
        self.info = ttk.Label(bottom,text="数据预览     双击单元格可编辑副本",padding=(2,7))
        self.info.pack(anchor="w")
        table = ttk.Frame(bottom)
        table.pack(expand=True,fill="both")
        self.grid = ttk.Treeview(table,show="headings",height=7)
        for axis,side,fill in [("y","right","y"),("x","bottom","x")]:
            scroll = ttk.Scrollbar(table,orient="vertical" if axis=="y" else "horizontal",
                                   command=getattr(self.grid,axis+"view"))
            scroll.pack(side=side,fill=fill)
            self.grid.configure(**{axis+"scrollcommand":scroll.set})
        self.grid.pack(fill="both",expand=True)
        for k in ("chart","spread","design"):
            self.boxes[k].bind("<<ComboboxSelected>>",self.sync)
        self.grid.bind("<Double-1>",self.edit)
        win.bind("<Control-z>",self.undo)
        win.bind("<Control-Return>",lambda e:self.go.invoke())
        right.add(self.views,weight=2)
        win.protocol("WM_DELETE_WINDOW",self.close)
        win.report_callback_exception = lambda cls,exc,tb: messagebox.showerror("请检查输入",str(exc))

    def dirty(self,*_):
        self.revision += 1
        self.show_text("预览通过后显示本次分析结果。")
        self.project = self.image = None
        self.export.configure(state="disabled")
        self.canvas.configure(image="",text="参数已更改，请重新生成预览")
        if self.rows:
            self.status.set("未保存   ·   预览会核对数据、误差、图幅与矢量文字")

    def load(self, rows, title, opts=None):
        if self.history and not messagebox.askyesno("切换数据","放弃未保存的单元格编辑？"):
            return
        self.project_choices = dict(opts or {})
        self.selection = "project" if opts and "chart" in opts else "domain"
        if not opts:
            opts = {**self.personal,**sd.suggest(rows[0])}
            preferred = opts.pop("chart",None)
            if preferred in CHARTS.values() and not (opts.get("spread") and preferred in ("fit","dose")):
                opts["chart"]=preferred
                self.selection = "personal"
            if opts.get("spread") and opts.get("chart") not in ("dot","bar"):
                opts["chart"]="dot"
        if opts.get("chart")=="dose" and "dose" not in CHARTS.values():
            raise ValueError("此项目需要包含 drc 的组装版，请使用正式入口")
        self.rows = rows
        self.history.clear()
        self.views.select(0)
        names = rows[0]
        for key in ("x","y","group","spread","n","subject"):
            self.boxes[key].configure(values=names if key in ("x","y") else [""]+names)
        for k,v in self.fields.items():
            default = {"x":names[0],"y":names[1],"error":"SEM","mono":False,"single":False,"independent":False}.get(k,"")
            if k in CHOICES:
                choices = CHOICES[k]
                v.set(next((a for a,b in choices.items() if b==opts.get(k)),next(iter(choices))))
            elif k in self.toggles:
                v.set(opts.get(k,k=="grid"))
            else:
                v.set(opts.get(k,default))
        self.grid.delete(*self.grid.get_children())
        self.grid.configure(columns=list(range(len(names))))
        for i,name in enumerate(names):
            self.grid.heading(i,text=name)
            self.grid.column(i,width=120,minwidth=80)
        for i,row in enumerate(rows[1:501],1):
            self.grid.insert("","end",iid=str(i),values=row)
        self.info.configure(text=f"{title}    /    {len(rows)-1} 行 × {len(names)} 列    ·    双击编辑副本（预览前 500 行）")
        self.sync()
        self.status.set("可在设计页检查图型。配对数据需指定 ID，汇总表请核对误差列。")

    def browse(self):
        path = filedialog.askopenfilename(filetypes=[("数据表","*.csv *.tsv *.xlsx *.txt")])
        if path:
            rows, detail = sd.open_table(path)
            self.load(rows,Path(path).name+" · "+detail)

    def paste(self):
        self.load(sd.parse(self.win.clipboard_get()),"剪贴板")

    def reopen(self):
        path = filedialog.askopenfilename(filetypes=[("工作台项目","project.json")])
        if path:
            root = Path(path).parent
            rows, settings = sd.reopen(root)
            self.load(rows,root.name,settings)

    def identity_layout(self):
        if self.fields["identity"].get():
            self.fields["single"].set(True)
        self.sync()

    def sync(self,event=None):
        chart = CHARTS[self.fields["chart"].get()]
        design=DESIGNS[self.fields["design"].get()]
        paired=design in ("paired","repeated")
        if event is not None and event.widget is self.boxes["chart"]:
            self.selection = "manual"
        if event is not None and event.widget is self.boxes["design"]:
            if paired and chart not in ("dot","bar"):
                self.fields["chart"].set("分组点图")
            if design=="factorial" and chart not in ("heat","panels"):
                self.fields["chart"].set("矩阵热图")
            chart=CHARTS[self.fields["chart"].get()]
            self.fields["independent"].set(False)
        self.boxes["subject"].configure(state="readonly" if paired else "disabled")
        if not paired:
            self.fields["subject"].set("")
        self.toggles["compare"].configure(text="两两配对 t 检验 + Holm 校正" if paired else "两两 Welch 检验 + Holm 校正")
        fit = chart in ("fit","dose")
        if chart in ("bar","dot","dose"):
            self.fields["group"].set("")
        if fit and not self.fields["spread"].get():
            self.fields["error"].set("95% CI")
        spread = self.fields["spread"].get()
        if fit and spread:
            hint="当前为汇总数据，不能直接拟合。请导入原始观测或改用点图。"
        elif paired:
            hint="按设计页的 ID 列对齐条件。原始点按同一实验单位连线，误差表示各条件边际误差。"
        elif chart in ("heat","panels"):
            hint="X 和系列分别对应两个分类因素，Y 为测量值。在设计页可选平衡双因素方差分析。"
        elif chart=="dose":
            hint="单系列正剂量，至少 5 个不同水平。LL.4 使用对数横轴，不自动剔除零剂量。"
        elif chart=="fit":
            hint="数值 X 和 Y。各系列独立拟合，报告训练误差与留一验证误差。"
        elif spread:
            hint="使用原表给出的误差。请核对 SD 或 SEM，不做原始观测检验。"
        elif chart=="line":
            hint="按 X 分别计算均值和误差。同一样本的纵向重复测量请另行建模。"
        else:
            hint="每行一个独立单位。分析页可选择组间比较，样式页可调整图幅与配色。"
        self.hint.set(hint)
        can_compare = not spread and chart in ("bar","dot")
        if not can_compare:
            self.fields["compare"].set(False)
        compare = self.fields["compare"].get()
        if not compare:
            self.fields["annotation"].set("不标注")
        self.boxes["annotation"].configure(state="readonly" if compare else "disabled")
        if chart!="fit":
            self.fields["comparable"].set(False)
        identity = chart=="fit" and self.fields["comparable"].get()
        if not identity:
            self.fields["identity"].set(False)
        for k,enabled in {"compare":can_compare,"comparable":chart=="fit","identity":identity}.items():
            self.toggles[k].configure(state="normal" if enabled else "disabled")
        self.indep_box.configure(state="disabled" if spread or paired else "normal")
        if spread or paired:
            self.fields["independent"].set(False)
        if not spread:
            self.fields["n"].set("")
        elif sd.spread_type(spread):
            self.fields["error"].set(sd.spread_type(spread))
        elif self.fields["error"].get()=="95% CI":
            self.fields["error"].set("SEM")
        self.boxes["error"].configure(values=["SD","SEM"] if spread else ["SEM","SD","95% CI"])
        for key,enabled in {"spread":not fit,"error":not fit,"n":bool(spread),
                            "group":chart in ("fit","line","heat","panels")}.items():
            self.boxes[key].configure(state="readonly" if enabled else "disabled")

    def undo(self,event=None):
        if self.history:
            i,j,old = self.history.pop()
            self.rows[i][j] = old
            self.grid.item(str(i),values=self.rows[i])
            self.dirty()

    def edit(self,event):
        item = self.grid.identify_row(event.y)
        col = self.grid.identify_column(event.x)
        if not item or not col:
            return
        i,j = int(item),int(col[1:])-1
        value = simpledialog.askstring("编辑副本",self.rows[0][j],initialvalue=self.rows[i][j])
        if value is not None:
            self.history.append((i,j,self.rows[i][j]))
            self.rows[i][j] = value
            self.grid.item(item,values=self.rows[i])
            self.dirty()

    def options(self):
        opts = {k:v.get() for k,v in self.fields.items()}
        for k, choices in CHOICES.items():
            opts[k] = choices[opts[k]]
        opts["selection"] = self.selection
        return opts

    def remember(self):
        self.personal=policy.preferences(self.options())
        policy.save_defaults(self.personal)
        self.status.set("已保存图型与样式。不会记住数据列、检验或实验设计。")

    def reset_defaults(self):
        policy.save_defaults({})
        self.personal={}
        self.status.set("新表将使用内置默认设置。当前项目未改动。")

    def recommend(self):
        if not self.rows:
            return self.browse()
        rev = self.revision
        self.suggest_button.configure(state="disabled")
        self.status.set("正在核对输入、统计前提和后端可用性…")
        job=self.pool.submit(policy.recommend,[row.copy() for row in self.rows],
                             self.options(),self.personal,self.project_choices)
        def done():
            if not job.done():
                self.win.after(100,done)
                return
            self.suggest_button.configure(state="normal")
            if rev!=self.revision:
                return
            info=job.result()
            names={v:k for k,v in policy.CHARTS.items()}
            compatible=[names[k] for k in info["choices"]]
            lines=["可用图型    "+"、".join(compatible)] if compatible else ["当前条件下没有可用图型"]
            if compatible:
                source={"project":"项目偏好","personal":"个人默认","domain":"分析方向和数据结构"}[info["source"]]
                lines.append("推荐依据    "+source)
                self.fields["chart"].set(compatible[0])
                self.selection=info["source"]
                self.sync()
            lines.extend(names[k]+"    "+reason for k,reason in info["excluded"].items())
            self.show_text("\n".join(lines))
            self.views.select(1)
            self.status.set("推荐 "+compatible[0]+"，可手选其他可用图型" if compatible else "请检查右侧提示")
        done()

    def render(self):
        if not self.rows:
            return self.browse()
        opts = self.options()
        self.dirty()
        rev = self.revision
        self.go.configure(state="disabled")
        self.status.set("正在计算并核验 PNG、PDF 和 SVG…")
        candidate = tempfile.TemporaryDirectory(dir=self.tmp.name)
        future = self.pool.submit(sd.preview,[r.copy() for r in self.rows],opts,candidate.name,self.cache)
        def done():
            if not future.done():
                self.win.after(100,done)
                return
            self.go.configure(state="normal")
            if self.revision != rev:
                candidate.cleanup()
                return
            try:
                self.project = future.result()
                if self.previous:
                    self.previous.cleanup()
                self.previous, self.cache = candidate, self.project
                audit = json.loads((self.project/"analysis.json").read_text("utf8"))
                self.show_text(sd.wb.studio_summary(self.project,audit))
                self.views.select(1)
                state = "复用原结果" if audit["reused"] else "已计算"
                with Image.open(self.project/"out.png") as im:
                    self.image = im.copy()
                self.resize()
                self.export.configure(state="normal")
                self.status.set(f"{state}  校验通过    /    {89 if opts['single'] else 183} × 60 mm    ·    300 dpi    ·    PNG、PDF、SVG、估计值表及 HTML 报告")
            except Exception as exc:
                self.status.set("无法生成，请核对数据与设置")
                messagebox.showerror("未通过校验",str(exc))
        done()

    def show_text(self,text):
        self.results.configure(state="normal")
        self.results.delete("1.0","end")
        self.results.insert("1.0",text)
        self.results.configure(state="disabled")

    def resize(self,event=None):
        if self.image:
            im = self.image.copy()
            im.thumbnail((max(1,self.canvas.winfo_width()-8),max(1,self.canvas.winfo_height()-8)),Image.Resampling.LANCZOS)
            self.photo = ImageTk.PhotoImage(im)
            self.canvas.configure(image=self.photo,text="")

    def save(self):
        root = filedialog.askdirectory(title="选择保存位置，将新建 projects/Figure 项目")
        if root and self.project:
            dest = sd.save(self.project,root)
            self.history.clear()
            self.status.set("已保存  "+str(dest))
            if messagebox.askyesno("保存成功",f"打开输出文件夹？\n{dest}"):
                import webbrowser
                webbrowser.open(dest.as_uri())

    def close(self):
        if self.history and not messagebox.askyesno("退出","关闭后会清除当前编辑副本，已保存的版本仍保留。确定退出？"):
            return
        self.pool.shutdown(wait=True)
        self.tmp.cleanup()
        self.win.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Studio(window)
    window.mainloop()
