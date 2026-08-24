#!/usr/bin/env python3
"""
SVG -> OmniGraffle converter (companion to graffle_builder.py).

Converts one or more layered SVGs into ONE native OmniGraffle 7 .graffle file:
one canvas per SVG, SVG layer groups preserved as independently togglable
OmniGraffle layers, every rect/line/text a native editable OmniGraffle object
(no rasterization).

Shares with graffle_builder.py:
  - the data.plist document skeleton (generalized here to N sheets)
  - ZIP(data.plist + preview.jpeg) container, GraphDocumentVersion 16

Adds:
  - an SVG parser for the rect / line / text / <g inkscape:groupmode="layer">
    vocabulary produced by Inkscape and hand-authored diagram SVGs
  - multi-Sheet (multi-canvas) assembly
  - hex / named colour parsing + fill/stroke opacity (alpha)
  - Unicode-safe Cocoa RTF (handles  x  --  *  ->  ~  etc.)
  - LABEL MERGE: a box's text lines become that box ShapedGraphic's own
    multi-line Text (the native OmniGraffle pattern) so labels always render
    with their box and never hide behind a fill. Free-standing text (titles,
    zone headers, legend, notes, line tags on tiny rects) stays as its own
    text graphic.
  - Z-ORDER FIX: SVG paints back-first, OmniGraffle front-first; fix_z_order()
    reverses layers so OmniGraffle renders like the SVG preview.
  - connected + orthogonal connectors from a *.connections.json sidecar

Usage:
  python3 svg_to_graffle.py rack.svg network.svg \\
      --titles "1. Rack Elevation,2. Network" \\
      --output diagram.graffle --version 1.1
"""

import argparse
import datetime
import io
import json
import os
import plistlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

SVG_NS = "http://www.w3.org/2000/svg"
INK_NS = "http://www.inkscape.org/namespaces/inkscape"

# Matches the opening <svg> tag (with or without a namespace prefix), used to
# find where the XML prolog ends.
_SVG_ROOT_RE = re.compile(rb"<\s*(?:[A-Za-z_][\w.-]*:)?svg\b")


def safe_parse(path):
    """Parse an SVG, refusing documents that declare XML entities.

    Custom entities can only be declared in a document's DTD, and they are the
    vehicle for entity-expansion ("billion laughs") attacks: a file of a few
    hundred bytes can expand to gigabytes and exhaust memory. Python's expat
    binding already refuses to resolve *external* entities — so no file
    disclosure or SSRF is possible — but it does expand internal ones.

    A diagram SVG has no legitimate reason to declare entities, so reject any
    that does. A plain `<!DOCTYPE svg PUBLIC ...>` with no entity declarations
    is still accepted, since older Illustrator/Inkscape exports include one and
    the external DTD it points at is never fetched.
    """
    with open(path, "rb") as f:
        data = f.read()

    match = _SVG_ROOT_RE.search(data)
    prolog = data[:match.start()] if match else data
    if b"<!ENTITY" in prolog:
        raise ValueError(
            "refusing to parse %s: it declares XML entities, which are a "
            "denial-of-service vector and are never needed in a diagram SVG"
            % path)

    return ET.parse(path)

NAMED_COLORS = {
    "white": (1.0, 1.0, 1.0), "black": (0.0, 0.0, 0.0),
    "red": (1.0, 0.0, 0.0), "green": (0.0, 0.5, 0.0),
    "blue": (0.0, 0.0, 1.0), "gray": (0.5, 0.5, 0.5),
    "grey": (0.5, 0.5, 0.5), "none": None,
}

# A rect is a "label box" (its inside text gets merged into it) when it is
# opaque and not taller than this. Excludes the translucent plane/zone
# backgrounds (opacity 0.35) and the tall legend container (h=140).
LABEL_BOX_MAX_H = 130
LABEL_BOX_MIN_OPACITY = 0.9

# Standard rectangle connection magnets (unit coords; x→right, y→down).
# side_magnet() maps a side name to a 1-based Info index into this array.
STD_MAGNETS = ["{0, -1}", "{0, 1}", "{-1, 0}", "{1, 0}",
               "{-1, -1}", "{1, -1}", "{-1, 1}", "{1, 1}"]
SIDE_INFO = {"top": 1, "bottom": 2, "left": 3, "right": 4}  # 1-based magnet index


# ---- colour -------------------------------------------------------------
def parse_color(value):
    if value is None:
        return None
    v = value.strip().lower()
    if v in ("none", "transparent", ""):
        return None
    if v in NAMED_COLORS:
        return NAMED_COLORS[v]
    if v.startswith("#"):
        h = v[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            return (int(h[0:2], 16) / 255.0,
                    int(h[2:4], 16) / 255.0,
                    int(h[4:6], 16) / 255.0)
    return None


def color_dict(rgb, alpha=1.0):
    d = {"r": rgb[0], "g": rgb[1], "b": rgb[2], "space": "srgb"}
    if alpha is not None and alpha < 0.999:
        d["a"] = float(alpha)
    return d


# ---- RTF (Unicode-safe Cocoa RTF) --------------------------------------
def _rtf_escape(text):
    out = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == "{":
            out.append("\\{")
        elif ch == "}":
            out.append("\\}")
        elif ord(ch) < 128:
            out.append(ch)
        else:
            cp = ord(ch)
            if cp > 32767:
                cp -= 65536
            out.append("\\u%d ?" % cp)
    return "".join(out)


def _rtf_header(font, color_table):
    # color_table: list of (r,g,b) 0-255 ; index in RTF is 1-based
    ctbl = "".join("\\red%d\\green%d\\blue%d;" % c for c in color_table)
    return (
        "{\\rtf1\\ansi\\ansicpg1252\\cocoartf2822\n"
        "\\cocoatextscaling0\\cocoaplatform0"
        "{\\fonttbl\\f0\\fnil\\fcharset0 " + font + ";}\n"
        "{\\colortbl;" + ctbl + "}\n"
        "{\\*\\expandedcolortbl;" + ";" * len(color_table) + "}\n"
        "\\pard\\tx560\\tx1120\\tx1680\\tx2240\\tx2800\\tx3360\\tx3920"
        "\\tx4480\\tx5040\\tx5600\\tx6160\\tx6720"
        "\\pardirnatural"
    )


def make_rtf(text, font="HelveticaNeue", font_size=10,
             color_rgb=(0, 0, 0), alignment="center", bold=False):
    align = {"center": "\\qc", "left": "\\ql",
             "right": "\\qr"}.get(alignment, "\\qc")
    fs = int(round(font_size * 2))
    body = _rtf_escape(text)
    return (_rtf_header(font, [color_rgb]) + align + "\\partightenfactor0\n\n"
            "\\f0" + ("\\b" if bold else "") + "\\fs" + str(fs) +
            " \\cf1 " + body + "}")


def make_multiline_rtf(lines, font="HelveticaNeue", alignment="center"):
    """lines: list of dicts {text, fs, bold, rgb(0-255)}.

    One ShapedGraphic label with each SVG text line preserved (own size,
    weight, colour). OmniGraffle vertically centres it inside the box.
    """
    align = {"center": "\\qc", "left": "\\ql",
             "right": "\\qr"}.get(alignment, "\\qc")
    palette = []
    for ln in lines:
        if ln["rgb"] not in palette:
            palette.append(ln["rgb"])
    body = []
    for i, ln in enumerate(lines):
        cf = palette.index(ln["rgb"]) + 1
        fs = int(round(ln["fs"] * 2))
        seg = ("\\f0" + ("\\b" if ln["bold"] else "\\b0") +
               "\\fs" + str(fs) + " \\cf" + str(cf) + " " +
               _rtf_escape(ln["text"]))
        body.append(seg)
    joined = "\\\n".join(body)  # RTF hard line break between label lines
    return (_rtf_header(font, palette) + align + "\\partightenfactor0\n\n" +
            joined + "}")


# ---- helpers ------------------------------------------------------------
def fnum(el, attr, default=0.0):
    v = el.get(attr)
    if v is None or v == "":
        return float(default)
    try:
        return float(v)
    except ValueError:
        return float(default)


def localname(tag):
    return tag.split("}")[-1] if "}" in tag else tag


def is_bold(font_weight):
    if font_weight is None:
        return False
    fw = str(font_weight).strip().lower()
    if fw in ("bold", "bolder"):
        return True
    try:
        return int(fw) >= 600
    except ValueError:
        return False


def to255(rgb):
    return (int(round(rgb[0] * 255)),
            int(round(rgb[1] * 255)),
            int(round(rgb[2] * 255)))


# ---- element -> OmniGraffle graphic ------------------------------------
def rect_to_graphic(el, gid, layer_idx):
    """Returns (graphic_dict, (x,y,w,h), is_label_box)."""
    x, y = fnum(el, "x"), fnum(el, "y")
    w, h = fnum(el, "width"), fnum(el, "height")
    opacity = fnum(el, "opacity", 1.0)
    fill = parse_color(el.get("fill", "#000000"))
    stroke = parse_color(el.get("stroke"))
    sw = fnum(el, "stroke-width", 1.0)

    style = {}
    if fill is not None:
        style["fill"] = {"Color": color_dict(fill, opacity)}
    else:
        style["fill"] = {"Draws": "NO"}
    style["shadow"] = {"Draws": "NO"}
    if stroke is not None:
        st = {"Color": color_dict(stroke, opacity), "Width": float(sw),
              "Legacy": False}
        if el.get("stroke-dasharray"):
            st["Pattern"] = 1
        style["stroke"] = st
    else:
        style["stroke"] = {"Draws": "NO"}

    g = {
        "Class": "ShapedGraphic",
        "ID": gid,
        "Layer": layer_idx,
        "Shape": "Rectangle",
        "Bounds": "{{%s, %s}, {%s, %s}}" % (x, y, w, h),
        "Style": style,
    }
    # connection magnets on every visible box (so lines snap to box edges)
    if fill is not None and w > 8 and h > 8:
        g["Magnets"] = list(STD_MAGNETS)
    is_label_box = (fill is not None and opacity >= LABEL_BOX_MIN_OPACITY
                    and 0 < h <= LABEL_BOX_MAX_H and w > 0)
    return g, (x, y, w, h), is_label_box


# ---- connected orthogonal line (native OmniGraffle connector) ----------
def connected_ortho_line(gid, layer_idx, tail, head, color_rgb,
                         width=1.8, dashed=False, arrow=True, hop=True):
    """tail/head: dict {ID, point(x,y), side}. Builds a LineGraphic whose ends
    are CONNECTED to those shapes (magnets) and routed orthogonally."""
    st = {"Color": color_dict(color_rgb), "Width": float(width),
          "LineType": 2, "Legacy": False}     # LineType 2 = orthogonal
    if dashed:
        st["Pattern"] = 1
    if arrow:
        st["HeadArrow"] = "FilledArrow"
        st["HeadScale"] = 0.9
    tp = "{%s, %s}" % (tail["point"][0], tail["point"][1])
    hp = "{%s, %s}" % (head["point"][0], head["point"][1])
    g = {
        "Class": "LineGraphic",
        "ID": gid,
        "Layer": layer_idx,
        "Points": [tp, hp],
        "OrthogonalBarAutomatic": True,
        "OrthogonalBarPosition": -1.0,
        "Tail": {"ID": tail["ID"], "Info": SIDE_INFO.get(tail.get("side"), -1)},
        "Head": {"ID": head["ID"], "Info": SIDE_INFO.get(head.get("side"), -1)},
        "Style": {"fill": {"Draws": "NO"}, "shadow": {"Draws": "NO"}, "stroke": st},
        "FontInfo": {"Color": {"space": "gg22", "w": "0"}, "Font": "Helvetica",
                     "Size": 12.0},
    }
    if hop:
        g["hopType"] = 1   # round line-hop where connectors cross (best-effort)
    return g


def standalone_text_graphic(info, gid):
    fs = info["fs"]
    text = info["text"]
    anchor = info["anchor"]
    bold = info["bold"]
    color = info["rgb01"]

    factor = 0.60 if bold else 0.56
    w = max(len(text) * fs * factor + 6.0, 8.0)
    h = fs * 1.40
    x, y = info["x"], info["y"]
    if anchor == "middle":
        bx, align = x - w / 2.0, "center"
    elif anchor == "end":
        bx, align = x - w, "right"
    else:
        bx, align = x, "left"
    if info["baseline"] in ("middle", "central"):
        by = y - h / 2.0
    else:
        by = y - 1.02 * fs

    return {
        "Class": "ShapedGraphic",
        "ID": gid,
        "Layer": info["layer"],
        "Shape": "Rectangle",
        "Bounds": "{{%s, %s}, {%s, %s}}" % (round(bx, 2), round(by, 2),
                                            round(w, 2), round(h, 2)),
        "Wrap": "NO",
        "Style": {"fill": {"Draws": "NO"},
                  "shadow": {"Draws": "NO"},
                  "stroke": {"Draws": "NO"}},
        "FontInfo": {"Color": {"r": str(color[0]), "g": str(color[1]),
                               "b": str(color[2])}, "Size": float(fs)},
        "Text": {"TextAlongPathGlyphAnchor": align,
                 "Text": make_rtf(text, font_size=fs, color_rgb=to255(color),
                                  alignment=align, bold=bold)},
    }


def attach_label(box_graphic, label_lines):
    """Set a box ShapedGraphic's own multi-line Text from its label lines."""
    fs0 = max(ln["fs"] for ln in label_lines)
    rgb0 = label_lines[0]["rgb01"]
    rtf_lines = [{"text": ln["text"], "fs": ln["fs"], "bold": ln["bold"],
                  "rgb": to255(ln["rgb01"])} for ln in label_lines]
    box_graphic["Text"] = {
        "TextAlongPathGlyphAnchor": "center",
        "Text": make_multiline_rtf(rtf_lines, alignment="center"),
    }
    box_graphic["Wrap"] = "NO"
    box_graphic["FontInfo"] = {
        "Color": {"r": str(rgb0[0]), "g": str(rgb0[1]), "b": str(rgb0[2])},
        "Size": float(fs0),
    }


def line_to_graphic(el, gid, layer_idx):
    x1, y1 = fnum(el, "x1"), fnum(el, "y1")
    x2, y2 = fnum(el, "x2"), fnum(el, "y2")
    stroke = parse_color(el.get("stroke")) or (0.42, 0.45, 0.5)
    sw = fnum(el, "stroke-width", 1.0)

    st = {"Color": color_dict(stroke), "Width": float(sw), "Legacy": False}
    if el.get("stroke-dasharray"):
        st["Pattern"] = 1
    if el.get("marker-end"):
        st["HeadArrow"] = "FilledArrow"
        st["HeadScale"] = 0.5
    if el.get("marker-start"):
        st["TailArrow"] = "FilledArrow"
        st["TailScale"] = 0.5

    p1 = "{%s, %s}" % (x1, y1)
    p2 = "{%s, %s}" % (x2, y2)
    return {
        "Class": "LineGraphic",
        "ID": gid,
        "Layer": layer_idx,
        "Points": [p1, p2],
        "LogicalPath": {"elements": [
            {"element": "MOVETO", "point": p1},
            {"element": "LINETO", "point": p2}]},
        "Style": {"fill": {"Draws": "NO"},
                  "shadow": {"Draws": "NO"},
                  "stroke": st},
        "FontInfo": {"Color": {"space": "gg22", "w": "0"},
                     "Font": "Helvetica", "Size": 12.0},
    }


# ---- SVG file -> (canvas size, layers[], graphics[]) --------------------
def parse_svg(path, debug=False):
    root = safe_parse(path).getroot()
    vb = root.get("viewBox")
    if vb:
        p = [float(v) for v in vb.replace(",", " ").split()]
        cw, ch = p[2], p[3]
    else:
        cw, ch = fnum(root, "width", 1920.0), fnum(root, "height", 1400.0)

    layers = []
    graphics = []
    gid = [1]
    named_boxes = {}   # "cbox:NAME" id -> {"ID", "bounds"(x,y,w,h)}

    for g in root:
        if localname(g.tag) != "g":
            continue
        if g.get("{%s}groupmode" % INK_NS) != "layer":
            continue
        layer_name = (g.get("id") or g.get("{%s}label" % INK_NS)
                      or "L%d" % len(layers))
        layer_idx = len(layers)
        layers.append(layer_name)

        boxes = []          # [(bounds(x,y,w,h), graphic_dict, [labels])]
        deferred_text = []  # text info dicts, resolved after rects known
        merged = standalone = 0

        for el in g.iter():
            if el is g:
                continue
            tag = localname(el.tag)
            if tag == "rect":
                gd, bnds, is_box = rect_to_graphic(el, gid[0], layer_idx)
                rid = el.get("id") or ""
                if rid.startswith("cbox:"):
                    named_boxes[rid[5:]] = {"ID": gid[0], "bounds": bnds}
                gid[0] += 1
                graphics.append(gd)
                if is_box:
                    boxes.append((bnds, gd, []))
            elif tag == "line":
                if el.get("data-preview") == "1":
                    continue   # preview-only elbow; real connector added later
                graphics.append(line_to_graphic(el, gid[0], layer_idx))
                gid[0] += 1
            elif tag == "text":
                txt = "".join(el.itertext()).strip()
                if not txt:
                    continue
                col = parse_color(el.get("fill", "#111827")) or \
                    (0.067, 0.094, 0.153)
                deferred_text.append({
                    "text": txt,
                    "x": fnum(el, "x"), "y": fnum(el, "y"),
                    "fs": fnum(el, "font-size", 12.0),
                    "anchor": (el.get("text-anchor") or "start").strip(),
                    "baseline": (el.get("dominant-baseline") or "").strip(),
                    "bold": is_bold(el.get("font-weight")),
                    "rgb01": col, "layer": layer_idx,
                })

        # assign each text to the tightest opaque box it sits in, else keep
        for info in deferred_text:
            px, py = info["x"], info["y"]
            best = None
            best_area = None
            for bnds, gd, labels in boxes:
                bx, by, bw, bh = bnds
                if bx <= px <= bx + bw and by <= py <= by + bh:
                    area = bw * bh
                    if best_area is None or area < best_area:
                        best, best_area = (bnds, gd, labels), area
            if best is not None:
                best[2].append(info)
                merged += 1
            else:
                graphics.append(standalone_text_graphic(info, gid[0]))
                gid[0] += 1
                standalone += 1

        for bnds, gd, labels in boxes:
            if labels:
                labels.sort(key=lambda i: i["y"])  # top-to-bottom
                attach_label(gd, labels)

        if debug:
            print("  layer[%d] %-20s boxes=%-3d merged_lines=%-3d "
                  "standalone_text=%-3d" %
                  (layer_idx, layer_name, len(boxes), merged, standalone))

    graphics.sort(key=lambda x: x["Layer"])  # stable: keeps z-order
    return cw, ch, layers, graphics, named_boxes


# ---- document assembly --------------------------------------------------
def build_sheet(title, uid, cw, ch, layers, graphics):
    layer_defs = [{"Name": n, "Lock": False, "Print": True, "View": True}
                  for n in layers]
    background = {
        "ID": 0,
        "Bounds": "{{0, 0}, {%s, %s}}" % (cw, ch),
        "Style": {"shadow": {"Draws": "NO"}, "stroke": {"Draws": "NO"}},
        "Text": {"TextAlongPathGlyphAnchor": "center"},
        "Class": "GraffleShapes.CanvasBackgroundGraphic",
    }
    return {
        "SheetTitle": title,
        "UniqueID": uid,
        "ActiveLayerIndex": 0,
        "Layers": layer_defs,
        "GraphicsList": graphics,
        "BackgroundGraphic": background,
        "CanvasOrigin": "{0, 0}",
        "CanvasDimensionsOrigin": "{0, 0}",
        "CanvasSizingMode": 2,
        "Orientation": 2,
        "HPages": 2,
        "VPages": 2,
        "AutoAdjust": 15,
        "BaseZoom": 0,
        "PrintOnePage": False,
        "DisplayScale": "1.0000 cm = 1.0000 cm",
        "KeepToScale": False,
        "VisibleVoidKey": 1.0,
        "RowAlign": 1,
        "ColumnAlign": 1,
        "RowSpacing": 36.0,
        "ColumnSpacing": 36.0,
        "AutosizingMargin": 28,
        "GridInfo": {"ShowsGrid": False, "MajorGridSpacing": 72,
                     "GridSpacing": 14.17322826385498},
        "LayoutInfo": {"layoutEngine": "dot", "Animate": False,
                       "neatoSeparation": 0.0, "neatoLineLength": 0.0,
                       "circoSeparation": 0.0, "circoMinDist": 0.0,
                       "twopiSeparation": 0.0},
    }


def build_document(sheets, version, creator="omnigraffle-generator",
                   doc_label=None):
    """Assemble the full plist document.

    Args:
        sheets: list of sheet dicts from build_sheet()
        version: document version string, e.g. "1.1"
        creator: value for the Creator/Modifier metadata fields
        doc_label: OmniGraffle's DocumentVersionLabel. Defaults to "v<version>";
            pass your own (e.g. "Acme HLD v1.1") to label the document.
    """
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S +0000")
    return {
        "GraphDocumentVersion": 16,
        "FileType": "zipped",
        "graffleDocumentFormatKey": 3,
        "Creator": creator,
        "Modifier": creator,
        "CreationDate": now,
        "ModificationDate": now,
        "ApplicationVersion": ["com.omnigroup.OmniGraffle7.MacAppStore",
                               "205.45.15"],
        "useArtboardsKey": False,
        "compressOnDiskKey": False,
        "UseEntirePage": False,
        "useMarginKey": True,
        "marginWidthKey": 0.0,
        "copyLinkedImagesKey": False,
        "readOnlyKey": False,
        "ReadOnly": "NO",
        "SmartDistanceGuidesActive": "YES",
        "SmartAlignmentGuidesActive": "YES",
        "GuidesVisible": "YES",
        "GuidesLocked": "NO",
        "MagnetsVisible": "NO",
        "LinksVisible": "NO",
        "NotesVisible": "NO",
        "MovementHandleVisible": "NO",
        "OriginVisible": "NO",
        "PageBreaks": "NO",
        "useNotesKey": False,
        "ImageCounter": 1,
        "lastExportTypeKey": 8,
        "exportAreaKey": 1,
        "exportQualityKey": 100.0,
        "includeBackgroundGraphicKey": True,
        "includeNonPrintingLayersKey": False,
        "createSinglePDFKey": 1,
        "htmlImageTypeKey": 0,
        "fileFormatKey": 0,
        "resolutionForPNGKey": 1.0,
        "resolutionForJPGKey": 1.0,
        "resolutionForGIFKey": 1.0,
        "resolutionForBMPKey": 1.0,
        "resolutionForTIFFKey": 1.0,
        "resolutionForHTMLKey": 1.0,
        "resolutionUnitsKey": 0,
        "exportSizesKey": [1.0, ""],
        "MasterSheets": [],
        "PrintInfo": {
            "NSPaperSize": ["size", "{841.89, 595.28}"],
            "NSLeftMargin": ["float", "18"],
            "NSRightMargin": ["float", "18"],
            "NSTopMargin": ["float", "18"],
            "NSBottomMargin": ["float", "41"],
            "NSOrientation": ["coded", "BAtzdHJlYW10eXBlZIHoA4QBQISEhAhOU051bWJlcgCEhAdOU1ZhbHVlAISECE5TT2JqZWN0AIWEASqEhAFxlwGG"],
            "NSHorizonalPagination": ["coded", "BAtzdHJlYW10eXBlZIHoA4QBQISEhAhOU051bWJlcgCEhAdOU1ZhbHVlAISECE5TT2JqZWN0AIWEASqEhAFxlwCG"],
            "NSPrintReverseOrientation": ["coded", "BAtzdHJlYW10eXBlZIHoA4QBQISEhAhOU051bWJlcgCEhAdOU1ZhbHVlAISECE5TT2JqZWN0AIWEASqEhAFxlwCG"],
        },
        "WindowInfo": {
            "WindowInfo_InspectorTab": ["com.omnigroup.OmniGraffle.inspectorGroup.object"],
            "Sidebar_Tab": 0,
            "CurrentSheet": 0,
            "ShowInfo": False,
            "Sidebar": True,
            "VisibleRegion": "{{0, 0}, {1400, 800}}",
            "Frame": "{{0, 92}, {1512, 852}}",
            "ZoomValues": [[s["SheetTitle"], 1.0, 1.0] for s in sheets],
            "ShowRuler": True,
            "SidebarWidth": 246,
        },
        "Sheets": sheets,
        "DocumentVersionLabel": doc_label or ("v%s" % version),
    }


def make_preview_jpeg():
    try:
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (1024, 768), (255, 255, 255)).save(
            buf, format="JPEG", quality=50)
        return buf.getvalue()
    except Exception:
        return (
            b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01'
            b'\x00\x00\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07'
            b'\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13'
            b'\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c'
            b'(7),01444\x1f\'9=82<.342\xff\xc0\x00\x0b\x08\x00\x01\x00'
            b'\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01'
            b'\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01'
            b'\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xc4\x00\xb5\x10'
            b'\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04\x04\x00\x00'
            b'\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa\x07'
            b'"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br\x82'
            b'\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcde'
            b'fghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94'
            b'\x95\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9'
            b'\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5'
            b'\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda'
            b'\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4'
            b'\xf5\xf6\xf7\xf8\xf9\xfa\xff\xda\x00\x08\x01\x01\x00\x00?'
            b'\x00\xfb\xd2\x8a(\x03\xff\xd9'
        )


# ---- z-order + connectors (the "applies to next diagram" upgrades) ------
def fix_z_order(layers, graphics):
    """SVG paint order (index 0 = BACK) -> OmniGraffle order (index 0 = FRONT).
    Author SVG layers back-first; this makes OmniGraffle render like the SVG."""
    k = len(layers)
    graphics.sort(key=lambda g: g["Layer"])   # parse-layer asc, position asc
    graphics.reverse()                          # -> front-first
    for g in graphics:
        g["Layer"] = (k - 1) - g["Layer"]       # 0 = front
    return list(reversed(layers)), graphics


def _side_point(b, side):
    x, y, w, h = b
    return {"top": (x + w / 2.0, y), "bottom": (x + w / 2.0, y + h),
            "left": (x, y + h / 2.0), "right": (x + w, y + h / 2.0)}[side]


def add_connections(graphics, layers, named, spec):
    """Append native connected+orthogonal connectors from a JSON sidecar:
    {"lineLayer": "<layer id>", "connections": [{from,fromSide,to,toSide,color,
    width,dashed,arrow,hop}, ...]}. Boxes are matched by SVG id='cbox:NAME'."""
    if "lineLayer" not in spec:
        raise ValueError("connections sidecar is missing the 'lineLayer' key")
    if spec["lineLayer"] not in layers:
        raise ValueError(
            "connections sidecar names layer %r, which is not in this SVG. "
            "Available layers: %s" % (spec["lineLayer"], ", ".join(layers)))

    layer_idx = layers.index(spec["lineLayer"])
    gid = max((g["ID"] for g in graphics), default=0) + 1
    added = 0
    for i, c in enumerate(spec.get("connections", [])):
        missing = [k for k in ("from", "fromSide", "to", "toSide") if k not in c]
        if missing:
            raise ValueError("connection %d is missing required key(s): %s"
                             % (i, ", ".join(missing)))
        for key in ("fromSide", "toSide"):
            if c[key] not in SIDE_INFO:
                raise ValueError(
                    "connection %d has %s=%r; expected one of: %s"
                    % (i, key, c[key], ", ".join(sorted(SIDE_INFO))))

        a, b = named.get(c["from"]), named.get(c["to"])
        if not a or not b:
            print("  WARN connector skipped, unknown box:", c.get("from"), "->", c.get("to"))
            continue
        tail = {"ID": a["ID"], "side": c["fromSide"],
                "point": _side_point(a["bounds"], c["fromSide"])}
        head = {"ID": b["ID"], "side": c["toSide"],
                "point": _side_point(b["bounds"], c["toSide"])}
        graphics.append(connected_ortho_line(
            gid, layer_idx, tail, head, parse_color(c["color"]),
            width=c.get("width", 1.8), dashed=c.get("dashed", False),
            arrow=c.get("arrow", True), hop=c.get("hop", True)))
        gid += 1
        added += 1
    return added


def _title_from(path):
    base = os.path.splitext(os.path.basename(path))[0]
    return base.replace("_", " ").replace("-", " ").strip().title()


def main():
    ap = argparse.ArgumentParser(
        description="Convert layered SVG(s) -> one native OmniGraffle .graffle "
                    "(one canvas per SVG). Reverses z-order to OmniGraffle's "
                    "front-first convention and turns *.connections.json sidecars "
                    "into connected orthogonal connectors.")
    ap.add_argument("svgs", nargs="+", help="input SVG file(s); one canvas each")
    ap.add_argument("--output", required=True)
    ap.add_argument("--titles", help="comma-separated canvas titles (default: from filenames)")
    ap.add_argument("--version", default="1.0")
    ap.add_argument("--creator", default="omnigraffle-generator",
                    help="Creator/Modifier metadata (default: %(default)s)")
    ap.add_argument("--doc-label",
                    help="OmniGraffle DocumentVersionLabel (default: 'v<version>')")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    if os.path.exists(args.output):
        sys.exit("ERROR: %s already exists. Bump the version / rotate first." % args.output)
    titles = (args.titles.split(",") if args.titles
              else [_title_from(p) for p in args.svgs])

    sheets, total = [], 0
    for uid, (path, title) in enumerate(zip(args.svgs, titles), start=1):
        if not os.path.isfile(path):
            sys.exit("ERROR: missing input SVG: %s" % path)
        cw, ch, layers, graphics, named = parse_svg(path, debug=args.debug)
        sidecar = os.path.splitext(path)[0] + ".connections.json"
        nconn = 0
        if os.path.isfile(sidecar):
            try:
                with open(sidecar, encoding="utf-8") as f:
                    spec = json.load(f)
            except ValueError as e:      # JSONDecodeError
                sys.exit("ERROR: %s is not valid JSON: %s" % (sidecar, e))
            nconn = add_connections(graphics, layers, named, spec)
        layers, graphics = fix_z_order(layers, graphics)
        print("Parsed %s -> '%s': %d layers, %d graphics (+%d connectors)"
              % (os.path.basename(path), title.strip(), len(layers), len(graphics), nconn))
        sheets.append(build_sheet(title.strip(), uid, cw, ch, layers, graphics))
        total += len(graphics)

    doc = build_document(sheets, args.version, creator=args.creator,
                         doc_label=args.doc_label)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("data.plist", plistlib.dumps(doc, fmt=plistlib.FMT_BINARY))
        zf.writestr("preview.jpeg", make_preview_jpeg())
    print("\nBuilt %s  (%d canvases, %d graphics total)" % (args.output, len(sheets), total))


if __name__ == "__main__":
    main()
