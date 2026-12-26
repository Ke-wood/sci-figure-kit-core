"""Local no-code figure workspace. No server or account required."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import Image, ImageTk
import studio_data as sd

CHARTS = {"分组点图":"dot","分组柱图":"bar","时间 / 剂量折线":"line","线性回归":"fit"}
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
        left = ttk.Frame(pane,padding=(0,0,14,0))
        left.pack(side="left",fill="y")
        left.columnconfigure(1,weight=1)
        self.fields, self.boxes = {}, {}
        for i,(key,title,values) in enumerate([
            ("chart","图型",list(CHARTS)),("x","X / 组别",[]),("y","Y / 测量值",[]),
            ("group","系列（可选）",[]),("spread","误差列",[]),("n","样本量列",[]),
            ("error","误差类型",["SEM","SD","95% CI"]),("xlabel","横轴及单位",None),
            ("ylabel","纵轴及单位",None)]):
            ttk.Label(left,text=title).grid(row=i,column=0,sticky="w",pady=5,padx=(0,8))
            var = self.fields[key] = tk.StringVar(value=values[0] if values else "")
            if values is None:
                box = ttk.Entry(left,textvariable=var,width=18)
            else:
                box = ttk.Combobox(left,textvariable=var,values=values,width=18,state="readonly")
            box.grid(row=i,column=1,sticky="ew",pady=4)
            self.boxes[key] = box
            var.trace_add("write",self.dirty)
        for i,(key,title) in enumerate([("independent","原始数据每行是独立实验单位"),("mono","黑白印刷"),("single","单栏 89 mm（默认双栏 183 mm）")],9):
            var = self.fields[key] = tk.BooleanVar()
            toggle = ttk.Checkbutton(left,variable=var,text=title)
            toggle.grid(row=i,columnspan=2,sticky="w",pady=4)
            if key=="independent":
                self.indep_box = toggle
            var.trace_add("write",self.dirty)
        ttk.Label(left,text="原始数据请留空误差列。汇总表请选择已有的 SD 或 SEM 列。回归使用逐点 95% 置信带。",
                  wraplength=265,foreground="#516b77").grid(row=12,columnspan=2,sticky="w",pady=7)
        self.go = ttk.Button(left,text="生成预览",style="Go.TButton",command=self.render)
        self.go.grid(row=13,columnspan=2,sticky="ew",pady=4)
        self.export = ttk.Button(left,text="保存新版本及全部图件",command=self.save,state="disabled")
        self.export.grid(row=14,columnspan=2,sticky="ew",pady=4)
        right = ttk.Panedwindow(pane,orient="vertical")
        right.pack(fill="both",expand=True)
        top = tk.Frame(right,bg="white",height=330)
        top.pack_propagate(False)
        self.canvas = tk.Label(top,text="导入表格后选择 X 和 Y 列，再生成预览",bg="white",fg="#57727e")
        self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",self.resize)
        right.add(top,weight=3)
        bottom = ttk.Frame(right,height=240)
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
        for k in ("chart","spread"):
            self.boxes[k].bind("<<ComboboxSelected>>",self.sync)
        self.grid.bind("<Double-1>",self.edit)
        win.bind("<Control-z>",self.undo)
        win.bind("<Control-Return>",lambda e:self.go.invoke())
        right.add(bottom,weight=2)
        win.protocol("WM_DELETE_WINDOW",self.close)
        win.report_callback_exception = lambda cls,exc,tb: messagebox.showerror("请检查输入",str(exc))

    def dirty(self,*_):
        self.revision += 1
        self.project = self.image = None
        self.export.configure(state="disabled")
        self.canvas.configure(image="",text="参数已更改，请重新生成预览")
        if self.rows:
            self.status.set("未保存   ·   预览会核对数据、误差、图幅与矢量文字")

    def load(self, rows, title, opts=None):
        if self.history and not messagebox.askyesno("切换数据","放弃未保存的单元格编辑？"):
            return
        opts = opts or sd.suggest(rows[0])
        self.rows = rows
        self.history.clear()
        names = rows[0]
        for key in ("x","y","group","spread","n"):
            self.boxes[key].configure(values=names if key in ("x","y") else [""]+names)
        for k,v in self.fields.items():
            default = {"x":names[0],"y":names[1],"error":"SEM","mono":False,"single":False,"independent":False}.get(k,"")
            if k=="chart":
                v.set(next((a for a,b in CHARTS.items() if b==opts.get(k)),next(iter(CHARTS))))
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
        self.status.set("原始观测请确认独立性。汇总数据请选择误差列，并核对 SD 或 SEM。")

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

    def sync(self,event=None):
        chart = CHARTS[self.fields["chart"].get()]
        fit = chart=="fit"
        if chart in ("bar","dot"):
            self.fields["group"].set("")
        if fit:
            self.fields["spread"].set("")
            self.fields["error"].set("95% CI")
        spread = self.fields["spread"].get()
        self.indep_box.configure(state="disabled" if spread else "normal")
        if spread:
            self.fields["independent"].set(False)
        if not spread:
            self.fields["n"].set("")
        elif sd.spread_type(spread):
            self.fields["error"].set(sd.spread_type(spread))
        elif self.fields["error"].get()=="95% CI":
            self.fields["error"].set("SEM")
        self.boxes["error"].configure(values=["SD","SEM"] if spread else ["SEM","SD","95% CI"])
        for key,enabled in {"spread":not fit,"error":not fit,"n":bool(spread),
                            "group":chart in ("fit","line")}.items():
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

    def render(self):
        if not self.rows:
            return self.browse()
        opts = {k:v.get() for k,v in self.fields.items()}
        opts["chart"] = CHARTS[opts["chart"]]
        self.dirty()
        rev = self.revision
        self.go.configure(state="disabled")
        self.status.set("正在计算并核验 PNG、PDF 和 SVG…")
        if self.previous:
            self.previous.cleanup()
        self.previous = tempfile.TemporaryDirectory(dir=self.tmp.name)
        tmp = self.previous.name
        future = self.pool.submit(sd.preview,[r.copy() for r in self.rows],opts,tmp)
        def done():
            if not future.done():
                self.win.after(100,done)
                return
            self.go.configure(state="normal")
            if self.revision != rev:
                return
            try:
                self.project = future.result()
                with Image.open(self.project/"out.png") as im:
                    self.image = im.copy()
                self.resize()
                self.export.configure(state="normal")
                self.status.set(f"校验通过    /    {89 if opts['single'] else 183} × 60 mm    ·    300 dpi    ·    PNG、PDF、SVG、估计值表及 HTML 报告")
            except Exception as exc:
                self.status.set("无法生成，请核对数据与设置")
                messagebox.showerror("未通过校验",str(exc))
        done()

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
