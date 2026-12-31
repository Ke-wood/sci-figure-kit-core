"""Label real artists after drawing. Link to a result fingerprint without embedding input rows."""
import hashlib
import json
import re


def mark(fig):
    from matplotlib.container import BarContainer,ErrorbarContainer
    from matplotlib.collections import PathCollection
    for i,ax in enumerate(fig.axes):
        seen = {}
        def tag(artist,role):
            if artist.get_gid():
                return
            idx = seen[role] = seen.get(role,0)+1
            group = getattr(artist,"sf_group",None)
            suffix = "" if group is None else "-group-"+str(group+1)
            if hasattr(artist,"sf_copy"):
                suffix += "-copy-"+str(artist.sf_copy+1)
            artist.set_gid(f"sfk-axis-{i+1}-{role}-{idx}{suffix}")
        for artist in ax.get_children():
            if hasattr(artist,"sf_role"):
                tag(artist,artist.sf_role)
        for c in ax.containers:
            if isinstance(c,BarContainer):
                for bar in c.patches:
                    tag(bar,"bar")
            if isinstance(c,ErrorbarContainer):
                center,caps,lines = c.lines
                if center is not None:
                    tag(center,"center")
                for line in [*caps,*lines]:
                    tag(line,"error")
        for obj in ax.collections:
            if isinstance(obj,PathCollection):
                tag(obj,"points")
        for text in ax.texts:
            tag(text,"label")
        for line in ax.lines:
            if hasattr(line,"sf_group"):
                tag(line,"line")


def link(path,method,source):
    if not re.fullmatch("[a-zA-Z0-9_]+",method):
        return
    token = hashlib.sha256(json.dumps(source,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    data = path.read_bytes()
    attrs = f'<svg data-sfk-method="{method}" data-sfk-source="{token}" '.encode()
    path.write_bytes(data.replace(b"<svg ",attrs,1))
