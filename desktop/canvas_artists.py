"""Resolve the same artists for hit testing and PDF, SVG and raster output."""
import json
from methods import MODEL_SCRIPTS
import math
from matplotlib.collections import PathCollection
from matplotlib.container import ErrorbarContainer
from matplotlib.markers import MarkerStyle
from matplotlib.transforms import ScaledTranslation
from canvas_spec import symbol_style
from graph_style import dimensions
from methods import MATCHED, PAIR_EFFECTS

MARKERS = dict(circle="o",square="s",triangle="^",diamond="D",cross="P")


def observations(ax,method,fine):
    if method in (*MODEL_SCRIPTS,"joint","expr_qc","intervals","factorial","cluster","pearson","spearman") or (
            method=="pca" and fine.get("_matrix_view") in ("loadings","scree")):
        return []
    names = [t.get_text().rsplit("\n(n=",1)[0] for t in ax.get_xticklabels()]
    dots = [c for c in ax.collections if isinstance(c,PathCollection) and not getattr(c,"custom_overlay",False)]
    if method in MATCHED and method not in PAIR_EFFECTS:
        linked = [l for l in ax.lines if l.get_marker()=="." and len(l.get_xdata())==len(names)]
        if linked:
            for l in linked:
                l.set_marker("None")
            for i,name in enumerate(names):
                c = fine.get("colors",{}).get(name,linked[0].get_color())
                dots.append(ax.scatter([i]*len(linked),[l.get_ydata()[i] for l in linked],
                        s=linked[0].get_markersize()**2,color=c,alpha=linked[0].get_alpha(),
                        linewidths=0,zorder=2.1))
    if method in ("fit","dose") or len(names)!=len(dots):
        names = [""]*len(dots)
    if any(hasattr(c,"group_name") for c in dots) and method in ("games","tukey","welch","oneway","welch_anova"):
        names = [getattr(c,"group_name","") for c in dots]
    if method in ("pca","describe"):
        names = [getattr(c,"group_name","") for c in dots]
    for c,name in zip(dots,names):
        s = symbol_style(fine,name)
        if "shape" in s:
            marker = MarkerStyle(MARKERS[s["shape"]])
            c.set_paths([marker.get_path().transformed(marker.get_transform())])
        if "fill" in s:
            if s["fill"]=="none" and "edge" not in s and len(c.get_facecolors()):
                c.set_edgecolor(c.get_facecolors())
            c.set_facecolor(s["fill"])
        if "edge" in s:
            c.set_edgecolor(s["edge"])
        if "width" in s or "edge" in s or s.get("fill")=="none":
            c.set_linewidth(s.get("width",7)/10)
        if "alpha" in s:
            c.set_alpha(s["alpha"]/100)
    if method=="pca" and hasattr(ax.figure,"group_palette"):
        for handle,c in zip(ax.get_legend().legend_handles,dots):
            handle.set_alpha(c.get_alpha())
            handle.set_facecolor(c.get_facecolor())
            handle.set_edgecolor(c.get_edgecolor())
            handle.set_linewidth(c.get_linewidth())
            handle.set_paths(c.get_paths())
    return list(zip(dots,names))


def design_points(fig,fine):
    dots = []
    for ax in fig.axes:
        for line in ax.lines:
            name = getattr(line,"design_name",None)
            if not name:
                continue
            s = symbol_style(fine,name)
            marker = MARKERS[s["shape"]] if "shape" in s else line.get_marker()
            fill = s.get("fill",line.get_markerfacecolor())
            edge = s.get("edge",line.get_color() if fill=="none" else line.get_markeredgecolor())
            width = s["width"]/10 if "width" in s else line.get_markeredgewidth()
            dot = ax.scatter(*line.get_data(),s=line.get_markersize()**2,marker=marker,
                             facecolors=fill,edgecolors=edge,linewidths=width,
                             alpha=s.get("alpha",100)/100,zorder=line.get_zorder())
            line.set_marker("None")
            dots.append((dot,name))
            for legend in fig.legends:
                for handle,label in zip(legend.legend_handles,legend.texts):
                    if label.get_text()==name:
                        handle.set_marker(marker)
                        handle.set_markerfacecolor(fill)
                        handle.set_markeredgecolor(edge)
                        handle.set_markeredgewidth(width)
    return dots


def prepare(fig,method,fine):
    dots = design_points(fig,fine) if hasattr(fig,"design_colors") else observations(fig.axes[0],method,fine)
    if method=="describe" and fine.get("composition"):
        for extra in fig.axes[1:]:
            dots.extend(observations(extra,method,fine))
        for axis in fig.axes:
            for inset in axis.child_axes:
                observations(inset,method,fine)
    targets = []
    def add(obj,kind,key,label):
        if obj is not None and obj.get_visible() and obj.get_text():
            targets.append((obj,kind,key,label or obj.get_text()))
    add(fig._suptitle,"title","title","图标题")
    for i,ax in enumerate(fig.axes):
        if ax.get_label()=="<colorbar>":
            continue
        for role,obj in (("x",ax.xaxis.label),("y",ax.yaxis.label),("heading",ax.title),
                         ("left",ax._left_title),("right",ax._right_title)):
            key = "summary" if method=="describe" and role=="left" else f"{i}:{role}"
            add(obj,"text",key,None)
        if method=="describe":
            for tick in ax.get_xticklabels():
                add(tick,"text","group:"+tick.get_text().rsplit("\n(n",1)[0],None)
        for j,t in enumerate(ax.texts):
            gid = t.get_gid() or ""
            if gid.startswith("sig-"):
                key = getattr(fig,"sf_bindings",{}).get(gid,(gid,))[0]
                add(t,"sig",key,None)
            elif method!="factorial":
                add(t,"text",f"{i}:note:{j}",None)
    legends = [ax.get_legend() for ax in fig.axes]+list(fig.legends)
    for i,legend in enumerate(legends):
        if legend is not None and legend.get_visible():
            targets.append((legend,"legend",f"legend:{i}","图例"))
    for i,(t,kind,key,label) in enumerate(targets):
        labels = fine.get("labels",{})
        spec = labels.get(key,labels.get(t.get_gid(),{}) if kind=="sig" else {})
        if "text" in spec and kind=="text":
            t.set_parse_math(False)
            t.set_text(spec["text"])
            targets[i] = t,kind,key,t.get_text()
        for artist in (t.get_texts() if kind=="legend" else [t]):
            for field,prop in (("size","fontsize"),("rotation","rotation"),("color","color")):
                if field in spec:
                    getattr(artist,"set_"+prop)(spec[field])
            if "bold" in spec:
                artist.set_fontweight("bold" if spec["bold"] else "normal")
    moves = fine.get("moves",{})
    if moves:
        fig.canvas.draw()
        fig.set_layout_engine("none")
        for t,kind,key,_ in targets:
            move = moves.get(key,moves.get(t.get_gid()) if kind=="sig" else None)
            if not move:
                continue
            dx,dy = move
            if kind=="legend":
                bounds = t.get_window_extent().transformed(fig.transFigure.inverted())
                t.set_in_layout(False)
                t.borderaxespad = 0
                t.set_loc("lower left")
                t.set_bbox_to_anchor((bounds.x0+dx,bounds.y0-dy),transform=fig.transFigure)
                continue
            shift = ScaledTranslation(dx*fig.get_figwidth(),-dy*fig.get_figheight(),fig.dpi_scale_trans)
            if key.startswith("sig-pair-"):
                # Annotation recomputes its own transform on every draw.
                x,y = t.get_position()
                t.set_position((x+dx*fig.get_figwidth()*72,y-dy*fig.get_figheight()*72))
            else:
                t.set_transform(t.get_transform()+shift)
                t.set_clip_on(False)
            if key.startswith("sig-label-"):
                for line in t.axes.lines:
                    if line.get_gid()==t.get_gid().replace("label","bracket"):
                        line.set_transform(line.get_transform()+shift)
                        line.set_clip_on(False)
    return targets,dots


def write_map(fig,method,prepared,path):
    targets,dots = prepared
    renderer = fig.canvas.get_renderer()
    w,h = fig.canvas.get_width_height()
    hits = []
    def add(kind,key,bounds,label=""):
        x,y,r,b = bounds
        box = [x/w,1-b/h,(r-x)/w,(b-y)/h]
        if all(math.isfinite(v) for v in box):
            hits.append((kind,key,[round(float(v),7) for v in box],label))
    for slot,layer,transform in getattr(fig,"overlay_handles",[]):
        left,right,low,high = layer["extent"]
        x,y = transform.transform((left,low))
        a,b = transform.transform((right,high))
        add("hybrid",str(slot),(min(x,a),min(y,b),max(x,a),max(y,b)),
            f"{slot+1} · "+(layer.get("name") or layer["kind"].upper()))
    for key in dimensions(method):
        ax = fig.axes[int(key.endswith("2"))]
        x,y,r,b = ax.bbox.extents
        if key[0]=="y":
            add("axis",key,(max(0,x-60),y,x+3,b))
        else:
            add("axis",key,(x,max(0,y-40),r,y+3))
    for i,ax in enumerate(fig.axes):
        if ax.get_label()=="<colorbar>" or method=="factorial":
            continue
        names = [t.get_text().rsplit("\n(n",1)[0] for t in ax.get_xticklabels()]
        if not i and method not in ("fit","dose","intervals","two_post","three","pearson","spearman","cluster","pca","deseq2","limma","limma_log","edger",*MODEL_SCRIPTS,"joint","expr_qc","ora","gsea","volcano","forest","enrich"):
            for name,t in zip(names,ax.get_xticklabels()):
                add("group",name,t.get_window_extent(renderer).extents)
            for patch in ax.patches:
                bounds = patch.get_window_extent(renderer).extents
                index = round(ax.transData.inverted().transform(((bounds[0]+bounds[2])/2,bounds[1]))[0])
                if 0<=index<len(names):
                    add("group",names[index],bounds)
        if method in ("fit","dose"):
            for band in ax.collections:
                if not isinstance(band,PathCollection):
                    for path_data in band.get_paths():
                        vertices = band.get_transform().transform(path_data.vertices)
                        for x0,y0 in vertices[::max(1,len(vertices)//140)]:
                            if ax.bbox.contains(x0,y0):
                                add("error","",(x0-3,y0-3,x0+3,y0+3))
        for item in ax.containers:
            if isinstance(item,ErrorbarContainer):
                for bar in item.lines[2]:
                    for seg in bar.get_segments():
                        if len(seg):
                            xy = bar.get_transform().transform(seg)
                            add("error","",[*xy.min(axis=0),*xy.max(axis=0)])
        for line in ax.lines:
            gid = line.get_gid() or ""
            if gid.startswith("ci-"):
                add("error","",line.get_window_extent(renderer).extents)
            if gid.startswith("sig-bracket-") and line.get_visible():
                target = gid.replace("bracket","label")
                key = getattr(fig,"sf_bindings",{}).get(target,(target,))[0]
                add("sig",key,line.get_window_extent(renderer).extents,"显著性括号")
    from native_render import hit_boxes
    for role,name,bounds in hit_boxes(fig):
        add("native",role+":"+name,bounds,name)
    for col,name in dots:
        for x,y in col.get_offset_transform().transform(col.get_offsets()):
            if col.axes.bbox.contains(x,y):
                add("point",name,(x-3,y-3,x+3,y+3))
    for t,kind,key,label in targets:
        if t.get_visible():
            add(kind,key,t.get_window_extent(renderer).extents,label)
    if method in ("describe","games","tukey","welch","oneway","welch_anova"):
        ax = fig.axes[0]
        positions = {}
        for a in ax.get_children():
            if hasattr(a,"sf_group") and hasattr(a,"group_name"):
                positions[a.group_name] = float(ax.transData.transform((a.sf_group,0))[0])
        if not positions:
            for tick in ax.get_xticklabels():
                name = tick.get_text().rsplit("\n(n",1)[0]
                positions[name] = float(tick.get_transform().transform(tick.get_position())[0])
        ordered = sorted(positions,key=positions.get)
        xs = [positions[n] for n in ordered]
        x,y,r,b = map(float,ax.bbox.extents)
        edges = [x]+[(l+u)/2 for l,u in zip(xs,xs[1:])]+[r]
        slots = {n:[edges[i]/w,1-b/h,(edges[i+1]-edges[i])/w,min(1,(b-y+35)/h)]
                 for i,n in enumerate(ordered) if edges[i]<=xs[i]<=edges[i+1]}
        if len(set(xs))==len(xs):
            path.with_name("slots.json").write_text(json.dumps(slots),"utf8")
    path.write_text(json.dumps(hits,ensure_ascii=False,allow_nan=False),"utf8")
