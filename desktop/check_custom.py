"""An unrestricted polar renderer and a frozen inset reusable in Figure Studio."""
import operations as op
from pathlib import Path
from hybrid import image_layer
from io import BytesIO
import sys


def free(ctx):
    from matplotlib.figure import Figure
    fig = Figure(figsize=(3,3),layout="constrained")
    ax = fig.subplots(subplot_kw={"projection":"polar"})
    ax.plot([0,1,2,3],[1,2,1,2])
    return fig


def render(ctx):
    fig = free(ctx)
    stream = BytesIO()
    fig.savefig(stream,format="png",transparent=True)
    return [image_layer(stream.getvalue(),(.66,.94,.65,.94)),
            dict(kind="band",space="axes",x=[.1,.95],y=[.1,.1],upper=[.2,.2],alpha=.2),
            dict(kind="text",text="Reference",space="axes",x=.03,y=.88)]


if __name__=="__main__":
    root = Path(sys.argv[1])
    op.custom(root/"oneway",root/"free",free)
    op.graph(root/"oneway",root/"polar",renderer=render)
    assert "data:image/png" in (root/"polar/out.svg").read_text("utf8")
    print("custom and hybrid OK")
