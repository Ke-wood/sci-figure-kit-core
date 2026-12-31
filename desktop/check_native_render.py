"""Run with figkit Python. Exercise both Mod and Core frozen-result paths."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from graph_worker import template,plt
from graph_style import defaults
from publication_render import descriptive
from native_render import grouped,finish
from studio_chart import from_snapshot
from matplotlib.container import ErrorbarContainer

data = dict(A=[1,2,4,5,8],B=[7,8,10,11,14])
layers = {"A":["points","box","density","bar"],"B":["points","no_center","no_error"]}
fine = dict(layers=layers,native=dict(groups=dict(A=dict(box=dict(alpha=51),error=dict(ink="#992255")))))


def check(fig):
    finish(fig,fine,"")
    ax = fig.axes[0]
    assert {a.sf_role for a in ax.get_children() if getattr(a,"group_name",None)=="B"}=={"points"}
    artists = [a for a in ax.get_children() if getattr(a,"group_name",None)=="A"]
    assert {a.sf_role for a in artists}=={"points","box","density","center","error","bar"}
    assert all(a.get_alpha()==.51 for a in artists if a.sf_role=="box")
    assert all(a.get_alpha()!=.51 for a in artists if a.sf_role!="box")
    assert sum(isinstance(c,ErrorbarContainer) for c in ax.containers)==1
    fig.canvas.draw()
    from native_geometry import place
    from native_render import hit_boxes
    from numpy.testing import assert_allclose
    def snapshot():
        return [(r,name,list(b)) for r,name,b in hit_boxes(fig)]
    fig.set_layout_engine("none")
    before = snapshot()
    for a in artists:
        place(a,dict(shift=10,scale=80))
    fig.canvas.draw()
    after = snapshot()
    assert len(before)==len(after)
    for (role,name,b),(_,_,c) in zip(before,after):
        if name=="B":
            assert_allclose(c,b)
        elif role=="center" or (role=="error" and b[2]>b[0]):
            assert_allclose(c[1]+c[3],b[1]+b[3])
        else:
            assert_allclose(c[1::2],b[1::2])
    plt.close(fig)


def run(folder):
    from native_render import bind_pairs
    from types import SimpleNamespace
    def identities(pairs,method="welch"):
        obj = SimpleNamespace(sf_pairs={f"sig-label-{i}":p for i,p in enumerate(pairs)})
        return [v[0] for v in bind_pairs(obj,method).values()]
    old = identities([("A","B"),("A","C")])
    assert identities([("C","A")])==[old[1]]
    assert identities([("C","A"),("B","A")])==old[::-1]
    assert old[0] not in identities([("A","B")],"tukey")
    assert identities([])==[]
    print("PASS comparison identity on reorder, removal, return and method change")
    mod = template("group_effects.py")
    for pooled in (True,False):
        result = mod["analyze"](data,pooled)
        saved = deepcopy(result)
        fig = mod["plot"](data,result,None,"Response",layers=layers)
        check(fig)
        assert result==saved
    groups = [[k,v,sum(v)/len(v),1] for k,v in data.items()]
    check(descriptive(dict(groups=groups,chart="dot",points=True,error="SD"),
                      dict(theme="color",fine=fine),mod["distribution"]))
    (folder/"estimates.csv").write_text("series,x,n,mean,lower,upper\ns,A,5,4,1,7\ns,B,5,10,7,13\n")
    for method in ("oneway","welch_anova"):
        req = dict(plan=dict(method=method,interval="SD"),columns=["Group","Response"],
                   rows=[[name,v] for name,vs in data.items() for v in vs])
        render = grouped(dict(defaults(req["plan"]),fine=fine),template("series_plot.py")["draw"])
        check(from_snapshot(req,{},folder,draw_groups=render))
        partial = dict(defaults(req["plan"]),fine=dict(layers={"A":["box","points"]}))
        custom = grouped(partial,template("series_plot.py")["draw"])
        before = from_snapshot(req,{},folder)
        after = from_snapshot(req,{},folder,draw_groups=custom)
        from matplotlib.collections import PathCollection
        def last_dots(fig):
            return [a for a in fig.axes[0].collections if isinstance(a,PathCollection)][-1]
        assert (last_dots(before).get_offsets()==last_dots(after).get_offsets()).all()
        assert (last_dots(before).get_facecolors()==last_dots(after).get_facecolors()).all()
        req["rows"].pop()
        try:
            from_snapshot(req,{},folder,draw_groups=render)
        except ValueError as exc:
            assert "样本量" in str(exc)
        else:
            raise AssertionError("Inconsistent observations accepted")
        finally:
            plt.close("all")
    print("PASS describe, Tukey, Games-Howell, one-way and Welch ANOVA; mismatches rejected")


if __name__=="__main__":
    with TemporaryDirectory() as folder:
        run(Path(folder))
