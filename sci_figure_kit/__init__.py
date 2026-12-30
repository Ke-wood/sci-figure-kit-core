"""Public Python SDK for the installed sci-figure-kit source tree."""
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
for directory in (CORE/"scripts",CORE/"desktop"):
    if str(directory) not in sys.path:
        sys.path.insert(0,str(directory))

from operations import (table,from_csv,analyze,analyze_request,graph,custom,layout,
                        capabilities,verify)
from composition import default_group,split
from hybrid import image_layer,svg_layer,import_layer
from svg_model import edit_svg,svg_elements,export_svg
from .adapter import discover,dispatch,render_layout,from_project,graph_intervals,extension_analysis,remix

from .analyzer import Analyzer

from .live import live,watch

__version__ = "2.6.0"
