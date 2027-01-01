"""Native-layer editing geometry in categorical units. Never change quantitative Y."""
from matplotlib.collections import PathCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.transforms import Affine2D


def pack_side(a,spec):
    """Choose lanes in display units after styling, within the user's categorical width."""
    import numpy as np
    offsets = a.get_offsets().copy()
    if not len(offsets) or not len(a.get_sizes()):
        return
    transform = a.get_offset_transform()
    origin = a.sf_group
    span = .31
    if hasattr(a,"sf_slot"):
        origin = (min if spec["packing"]=="right" else max)(offsets[:,0])
        span *= a.sf_slot[1]*spec.get("scale",100)/100
    xy = transform.transform(offsets)
    width = abs(transform.transform((origin+span,offsets[0,1]))[0]-
                transform.transform((origin,offsets[0,1]))[0])
    diameter = (np.sqrt(max(a.get_sizes()))+max(a.get_linewidths(),default=0)+.35)*a.figure.dpi/72
    if not np.isfinite(xy).all() or not width or diameter<=0:
        return
    # Reuse the first free lane. Compress only when all lanes cannot fit.
    import heapq
    busy,free = [],[]
    count = 0
    lanes = np.zeros(len(offsets))
    for i in np.argsort(xy[:,1],kind="stable"):
        y = xy[i,1]
        while busy and busy[0][0]<=y:
            heapq.heappush(free,heapq.heappop(busy)[1])
        if free:
            lane = heapq.heappop(free)
        else:
            lane = count
            count += 1
        heapq.heappush(busy,(y+diameter,lane))
        lanes[i] = lane
    direction = 1 if spec["packing"]=="right" else -1
    offsets[:,0] = origin+direction*span*lanes*min(diameter/width,1/max(1,count-1))
    a.set_offsets(offsets)


def place(a,spec):
    """Legacy group plots have their own default offsets. Transform around the group tick."""
    scale = spec.get("scale",100)/100
    shift = spec.get("shift",0)/100
    center = a.sf_group
    anchor = getattr(a,"sf_anchor",center) if spec.get("aligned") else center
    if isinstance(a,PathCollection) and spec.get("packing") and spec.get("aligned"):
        from graph_worker import template
        points = a.get_offsets().copy()
        points[:,0] = center+.31*template("series_plot.py")["spread"](points[:,1],spec["packing"],center)
        a.set_offsets(points)
        if spec["packing"] in ("left","right"):
            if len(a.get_facecolors()):
                a.set_edgecolor(a.get_facecolors())
            a.set_facecolor("none")
            a.set_linewidth(.85)
        anchor = center
    if scale==1 and not shift and anchor==center:
        return
    transform = Affine2D().translate(-anchor,0).scale(scale,1).translate(center+shift,0)
    if isinstance(a,PathCollection):
        a.set_offset_transform(transform+a.get_offset_transform())
    elif isinstance(a,Rectangle):
        a.set_transform(transform+a.get_data_transform())
    else:
        a.set_transform(transform+a.get_transform())
        if isinstance(a,Line2D) and a.sf_role in ("error","center"):
            a.set_markersize(a.get_markersize()*scale)


def handles(fig,folder):
    """Isolated transparent layer previews, only requested by interactive native editing."""
    import json
    from matplotlib.backends.backend_agg import RendererAgg
    from PIL import Image
    w,h = fig.canvas.get_width_height()
    records = {}
    renderer = None
    for ax in fig.axes:
        groups = {}
        for a in ax.get_children():
            if not hasattr(a,"sf_role") or not hasattr(a,"group_name") or not a.get_visible():
                continue
            role = "copy"+str(a.sf_copy) if hasattr(a,"sf_copy") else a.sf_role
            groups.setdefault(role+":"+a.group_name,[]).append(a)
        for key,parts in groups.items():
            a = parts[0]
            origin,unit = getattr(a,"sf_slot",(a.sf_group,1))
            left,right = ax.transData.transform([(origin,0),(origin+unit,0)])[:,0]
            if key in records or right<=left:
                continue
            if renderer is None:
                renderer = RendererAgg(w,h,fig.dpi)
            renderer.clear()
            for artist in sorted(parts,key=lambda t:t.get_zorder()):
                artist.draw(renderer)
            image = Image.frombuffer("RGBA",(w,h),renderer.buffer_rgba(),"raw","RGBA",0,1)
            box = image.getbbox()
            if not box:
                continue
            path = "mark-"+str(len(records))+".png"
            image.crop(box).save(folder/path,compress_level=1)
            x,y,r,b = box
            records[key] = [left/w,(right-left)/w,[x/w,y/h,(r-x)/w,(b-y)/h],path]
    (folder/"marks.json").write_text(json.dumps(records,allow_nan=False),"utf8")
