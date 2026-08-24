"""OmniGraffle Generator - Create native .graffle files programmatically."""

from .graffle_builder import (
    COLORS,
    SHAPES,
    GraffleBuilder,
    create_network_diagram,
    resolve_color,
)
from .rtf_helper import make_rtf
from .svg_to_graffle import (
    add_connections,
    build_document,
    build_sheet,
    fix_z_order,
    parse_svg,
    safe_parse,
)

__version__ = "0.2.0"
__all__ = [
    # Builder
    "GraffleBuilder",
    "create_network_diagram",
    "COLORS",
    "SHAPES",
    "resolve_color",
    "make_rtf",
    # SVG -> .graffle converter
    "parse_svg",
    "safe_parse",
    "fix_z_order",
    "add_connections",
    "build_sheet",
    "build_document",
]
