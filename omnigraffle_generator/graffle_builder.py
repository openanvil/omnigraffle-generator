"""
OmniGraffle .graffle file builder.

Generates native OmniGraffle 7 documents as zipped binary plist packages.
Supports: rectangles, lines, connections, layers, groups, colors, text, rotation.

Usage:
    builder = GraffleBuilder(title="My Diagram", creator="Claude")
    builder.add_layer("network")
    shape_id = builder.add_shape(x=100, y=100, w=120, h=40,
                                  text="Server1", fill_color=(0.3, 0.6, 0.9),
                                  layer=0)
    builder.add_line(from_id=shape_id, to_id=other_id, layer=0)
    builder.save("output.graffle")
"""

import plistlib
import zipfile
import os
import io
import datetime
from .rtf_helper import make_rtf


# Standard 16-point magnet array (extracted from reference OmniGraffle files)
STANDARD_MAGNETS_16 = [
    "{-0.68599434057003528, -1.1433239009500586}",
    "{-0.26148818018424508, -1.3074409009212271}",
    "{0.26148818018424563, -1.3074409009212269}",
    "{0.68599434057003528, -1.1433239009500586}",
    "{1.1433239009500588, -0.68599434057003517}",
    "{1.3074409009212271, -0.26148818018424469}",
    "{1.3074409009212271, 0.26148818018424469}",
    "{1.1433239009500588, 0.68599434057003517}",
    "{0.68599434057003528, 1.1433239009500586}",
    "{0.26148818018424563, 1.3074409009212271}",
    "{-0.26148818018424508, 1.3074409009212271}",
    "{-0.68599434057003528, 1.1433239009500586}",
    "{-1.1433239009500586, 0.68599434057003528}",
    "{-1.3074409009212271, 0.26148818018424508}",
    "{-1.3074409009212271, -0.26148818018424508}",
    "{-1.1433239009500586, -0.68599434057003528}",
]

# Approx edge-centre magnet index (1-based, into STANDARD_MAGNETS_16) per side,
# used as the connection "Info" so a line pins to a specific edge of a shape.
SIDE_INFO16 = {"top": 2, "right": 6, "bottom": 10, "left": 14}

# Values verified present in real OmniGraffle documents. The Shape key is passed
# through verbatim, so any name OmniGraffle understands works -- this list is the
# confirmed set, not an exhaustive one. Omitting Shape entirely yields a
# Rectangle, which is why documents written before this option still open fine.
SHAPES = ("Rectangle", "Circle", "RoundRect", "Octagon", "Star")


def resolve_color(value):
    """Resolve a colour name or RGB tuple to an RGB tuple, or None for no colour.

    Raises on an unknown name rather than silently substituting a default: a
    typo used to produce a wrong-coloured diagram with no indication anything
    had gone wrong.
    """
    if value is None:
        return None
    if isinstance(value, str):
        if value not in COLORS:
            raise ValueError(
                "unknown colour name %r -- pass an RGB tuple in the 0-1 range, "
                "or one of: %s" % (value, ", ".join(sorted(COLORS))))
        return COLORS[value]
    return value

# Predefined color palette for common diagram use cases
COLORS = {
    "blue":       (0.279, 0.635, 0.945),
    "red":        (0.9, 0.15, 0.05),
    "green":      (0.3, 0.75, 0.3),
    "yellow":     (0.95, 0.85, 0.2),
    "orange":     (0.95, 0.55, 0.1),
    "purple":     (0.55, 0.3, 0.75),
    "cyan":       (0.2, 0.75, 0.85),
    "pink":       (0.9, 0.4, 0.55),
    "brown":      (0.58, 0.32, 0.1),
    "white":      (1.0, 1.0, 1.0),
    "lightgray":  (0.85, 0.85, 0.85),
    "darkgray":   (0.4, 0.4, 0.4),
    "black":      (0.1, 0.1, 0.1),
    "lightblue":  (0.6, 0.8, 1.0),
    "lightgreen": (0.5, 1.0, 0.5),
    "lightcyan":  (0.75, 1.0, 1.0),
    "lightpink":  (1.0, 0.75, 0.75),
    "lightyellow":(1.0, 1.0, 0.7),
    "darkblue":   (0.1, 0.3, 0.6),
    "darkgreen":  (0.1, 0.45, 0.15),
    "darkred":    (0.6, 0.1, 0.05),
}


class GraffleBuilder:
    """Builds OmniGraffle .graffle documents programmatically."""

    def __init__(self, title="Canvas 1", creator="Claude",
                 orientation="landscape", paper_size="A4"):
        """
        Initialize a new OmniGraffle document.

        Args:
            title: Canvas/sheet title
            creator: Creator name metadata
            orientation: "landscape" or "portrait"
            paper_size: "A4", "letter", or "A3"
        """
        self._next_id = 1  # 0 is reserved for background
        self._layers = []
        self._graphics = []
        self._title = title
        self._creator = creator
        self._orientation = orientation
        self._paper_size = paper_size
        self._shape_lookup = {}  # id -> shape dict for connection lookups

        # Add a default layer
        self.add_layer("Default")

    def _get_id(self):
        """Get the next unique graphic ID."""
        gid = self._next_id
        self._next_id += 1
        return gid

    def _resolve_layer(self, layer):
        """Resolve a layer name or index to a valid integer index.

        Accepting a name is what the high-level helper always claimed to
        support; passing the name straight through wrote a string into the
        plist where OmniGraffle expects an integer.
        """
        if isinstance(layer, str):
            for i, existing in enumerate(self._layers):
                if existing.get("Name") == layer:
                    return i
            raise ValueError(
                "unknown layer name %r -- add_layer() it first, or use an "
                "index. Existing layers: %s"
                % (layer, ", ".join(repr(l.get("Name")) for l in self._layers)))

        index = int(layer)
        if not 0 <= index < len(self._layers):
            raise ValueError(
                "layer index %d is out of range -- this document has %d "
                "layer(s), so valid indices are 0..%d"
                % (index, len(self._layers), len(self._layers) - 1))
        return index

    # ─── LAYERS ──────────────────────────────────────────────

    def add_layer(self, name, locked=False, visible=True, printable=True):
        """
        Add a named layer.

        Z-ORDER: layer index 0 renders in FRONT, the last layer at the BACK
        (OmniGraffle is front-first). Add layers FRONT-to-BACK — title/labels
        first, backgrounds/zone-tints/frames LAST — or build naturally and call
        save(z_order="back_first"). See build_plist() for details.

        Args:
            name: Layer name
            locked: Whether the layer is locked
            visible: Whether the layer is visible
            printable: Whether the layer prints

        Returns:
            int: Layer index (0-based)
        """
        layer = {
            "Name": name,
            "Lock": locked,
            "Print": printable,
            "View": visible,
        }
        self._layers.append(layer)
        return len(self._layers) - 1

    # ─── SHAPES ──────────────────────────────────────────────

    def add_shape(self, x, y, w, h, text="", fill_color=None,
                  text_color=(255, 255, 255), font_size=10,
                  font="HelveticaNeue", layer=0, name=None,
                  rotation=None, magnets=True, stroke=False,
                  stroke_color=None, stroke_width=1.0,
                  text_alignment="center", bold=False,
                  fit_text=False, shape=None):
        """
        Add a rectangle shape to the diagram.

        Args:
            x, y: Position (top-left corner, in points)
            w, h: Size (width, height, in points)
            text: Text label inside the shape
            fill_color: RGB tuple (0-1 range) or color name string
            text_color: RGB tuple (0-255 range) for text
            font_size: Text size in points
            font: Font name
            layer: Layer index
            name: Optional shape name (for referencing)
            rotation: Rotation in degrees (e.g., 90.0)
            magnets: Whether to add connection magnets
            stroke: Whether to draw border
            stroke_color: RGB tuple (0-1 range) for border
            stroke_width: Border width in points
            text_alignment: "center", "left", or "right"
            bold: Bold text
            fit_text: Auto-fit text to shape
            shape: Geometry name, e.g. "Circle", "RoundRect", "Octagon",
                "Star" (see SHAPES). None omits the key, which OmniGraffle
                renders as a Rectangle.

        Returns:
            int: Shape ID (use for connections)
        """
        gid = self._get_id()
        layer = self._resolve_layer(layer)

        # Resolve named colors (raises on an unknown name)
        fill_color = resolve_color(fill_color)
        stroke_color = resolve_color(stroke_color)

        graphic = {
            "Class": "ShapedGraphic",
            "ID": gid,
            "Layer": layer,
            "Bounds": "{{%s, %s}, {%s, %s}}" % (x, y, w, h),
        }
        if shape:
            graphic["Shape"] = shape

        # Style
        style = {}
        if fill_color:
            style["fill"] = {
                "Color": {"r": fill_color[0], "g": fill_color[1],
                           "b": fill_color[2], "space": "srgb"}
            }
        else:
            style["fill"] = {"Draws": "NO"}

        style["shadow"] = {"Draws": "NO"}

        if stroke:
            sc = stroke_color or (0.4, 0.4, 0.4)
            style["stroke"] = {
                "Color": {"r": sc[0], "g": sc[1], "b": sc[2], "space": "srgb"},
                "Width": stroke_width,
                "Legacy": False,
            }
        else:
            style["stroke"] = {"Draws": "NO"}

        graphic["Style"] = style

        # Text
        if text:
            rtf_data = make_rtf(text, font=font, font_size=font_size,
                                color_rgb=text_color, alignment=text_alignment,
                                bold=bold)
            graphic["Text"] = {
                "TextAlongPathGlyphAnchor": text_alignment,
                "Text": rtf_data,
            }
            graphic["FontInfo"] = {
                "Color": {"r": str(text_color[0]/255.0),
                          "g": str(text_color[1]/255.0),
                          "b": str(text_color[2]/255.0)},
                "Size": float(font_size),
            }

        # Magnets
        if magnets:
            graphic["Magnets"] = STANDARD_MAGNETS_16.copy()

        # Optional properties
        if name:
            graphic["Name"] = name
        if rotation:
            graphic["Rotation"] = float(rotation)
        if fit_text:
            graphic["FitText"] = "YES"
            graphic["Flow"] = "Resize"
            graphic["Wrap"] = "NO"

        self._graphics.append(graphic)
        self._shape_lookup[gid] = graphic
        return gid

    def add_text_label(self, x, y, text, font_size=10, text_color=(0, 0, 0),
                       font="HelveticaNeue", layer=0, bold=False,
                       alignment="left"):
        """
        Add a borderless, fillless text label.

        Args:
            x, y: Position
            text: Label text
            font_size: Size in points
            text_color: RGB (0-255)
            font: Font name
            layer: Layer index
            bold: Bold text
            alignment: Text alignment

        Returns:
            int: Shape ID
        """
        # Estimate width from text length
        char_width = font_size * 0.6
        w = max(len(text) * char_width, 40)
        h = font_size * 1.8

        return self.add_shape(
            x, y, w, h, text=text,
            fill_color=None, text_color=text_color,
            font_size=font_size, font=font, layer=layer,
            magnets=False, stroke=False, bold=bold,
            text_alignment=alignment, fit_text=True
        )

    # ─── LINES ───────────────────────────────────────────────

    def add_line(self, from_id=None, to_id=None,
                 from_point=None, to_point=None,
                 color=None, width=1.0, layer=0,
                 head_arrow=None, tail_arrow=None,
                 arrow_scale=0.5, name=None, dashed=False,
                 orthogonal=False, hop=None,
                 from_side=None, to_side=None):
        """
        Add a line/connection.

        Args:
            from_id: Source shape ID (for connected lines — line snaps to its magnets)
            to_id: Target shape ID (for connected lines)
            from_point: (x, y) tuple for unconnected start
            to_point: (x, y) tuple for unconnected end
            color: RGB tuple (0-1) or color name
            width: Line width in points
            layer: Layer index
            head_arrow: Arrow at head end ("FilledArrow" or None)
            tail_arrow: Arrow at tail end
            arrow_scale: Arrow size scale
            name: Optional line name
            dashed: Whether the line is dashed
            orthogonal: Route as a right-angle (orthogonal) connector instead of
                a straight line. Use for professional network/flow diagrams.
            hop: Line-hop style where connectors cross other connectors:
                None (off), "round" (arc), or "square".
            from_side/to_side: Optional "top"/"bottom"/"left"/"right" — pins the
                connection to that edge magnet of the from/to shape.

        Returns:
            int: Line ID
        """
        gid = self._get_id()
        layer = self._resolve_layer(layer)
        color = resolve_color(color)

        # Determine points (use a specific edge if a side was given)
        if from_id and from_id in self._shape_lookup:
            p1 = self._get_shape_side(from_id, from_side)
        elif from_point:
            p1 = from_point
        else:
            p1 = (0, 0)

        if to_id and to_id in self._shape_lookup:
            p2 = self._get_shape_side(to_id, to_side)
        elif to_point:
            p2 = to_point
        else:
            p2 = (100, 100)

        line = {
            "Class": "LineGraphic",
            "ID": gid,
            "Layer": layer,
            "Points": [
                "{%s, %s}" % (p1[0], p1[1]),
                "{%s, %s}" % (p2[0], p2[1]),
            ],
            "LogicalPath": {
                "elements": [
                    {"element": "MOVETO", "point": "{%s, %s}" % (p1[0], p1[1])},
                    {"element": "LINETO", "point": "{%s, %s}" % (p2[0], p2[1])},
                ]
            },
        }

        # Style
        stroke = {"Legacy": False}
        if width != 1.0:
            stroke["Width"] = float(width)
        if color:
            stroke["Color"] = {"r": color[0], "g": color[1],
                                "b": color[2], "space": "srgb"}
        if head_arrow:
            stroke["HeadArrow"] = head_arrow
            stroke["HeadScale"] = arrow_scale
        if tail_arrow:
            stroke["TailArrow"] = tail_arrow
            stroke["TailScale"] = arrow_scale
        if dashed:
            stroke["Pattern"] = 1
        if orthogonal:
            stroke["LineType"] = 2   # 2 = orthogonal (right-angle) routing

        line["Style"] = {
            "fill": {"Draws": "NO"},
            "shadow": {"Draws": "NO"},
            "stroke": stroke,
        }
        if orthogonal:
            line["OrthogonalBarAutomatic"] = True
            line["OrthogonalBarPosition"] = -1.0
        if hop:
            line["hopType"] = {"round": 1, "square": 2}.get(hop, 1)

        # Connections (snap ends to shape magnets; pin to an edge if given)
        if from_id and from_id in self._shape_lookup:
            line["Tail"] = {"ID": from_id, "Info": SIDE_INFO16.get(from_side, -1)}
        if to_id and to_id in self._shape_lookup:
            line["Head"] = {"ID": to_id, "Info": SIDE_INFO16.get(to_side, 4)}

        # Font info for potential labels
        line["FontInfo"] = {
            "Color": {"space": "gg22", "w": "0"},
            "Font": "Helvetica",
            "Size": 12.0,
        }

        if name:
            line["Name"] = name

        self._graphics.append(line)
        return gid

    def add_line_multi_point(self, points, color=None, width=1.0, layer=0,
                              head_arrow=None, name=None):
        """
        Add a multi-segment line with explicit waypoints.

        Args:
            points: List of (x, y) tuples
            color: RGB tuple (0-1) or color name
            width: Line width
            layer: Layer index
            head_arrow: Arrow at end
            name: Optional name

        Returns:
            int: Line ID
        """
        gid = self._get_id()
        layer = self._resolve_layer(layer)
        color = resolve_color(color)

        point_strings = ["{%s, %s}" % (p[0], p[1]) for p in points]

        elements = [{"element": "MOVETO", "point": point_strings[0]}]
        for ps in point_strings[1:]:
            elements.append({"element": "LINETO", "point": ps})

        stroke = {"Legacy": False}
        if width != 1.0:
            stroke["Width"] = float(width)
        if color:
            stroke["Color"] = {"r": color[0], "g": color[1],
                                "b": color[2], "space": "srgb"}
        if head_arrow:
            stroke["HeadArrow"] = head_arrow
            stroke["HeadScale"] = 0.5

        line = {
            "Class": "LineGraphic",
            "ID": gid,
            "Layer": layer,
            "Points": point_strings,
            "LogicalPath": {"elements": elements},
            "Style": {
                "fill": {"Draws": "NO"},
                "shadow": {"Draws": "NO"},
                "stroke": stroke,
            },
            "FontInfo": {"Color": {"space": "gg22", "w": "0"},
                          "Font": "Helvetica", "Size": 12.0},
        }
        if name:
            line["Name"] = name

        self._graphics.append(line)
        return gid

    # ─── GROUPS ──────────────────────────────────────────────

    def add_group(self, shape_ids, layer=0):
        """
        Group existing shapes together.

        Args:
            shape_ids: List of shape IDs to group
            layer: Layer index

        Returns:
            int: Group ID
        """
        gid = self._get_id()
        layer = self._resolve_layer(layer)

        # Collect the graphics and remove from main list
        children = []
        for sid in shape_ids:
            for g in self._graphics:
                if g.get("ID") == sid:
                    children.append(g)
                    break

        # Remove children from main graphics list
        self._graphics = [g for g in self._graphics if g.get("ID") not in shape_ids]

        group = {
            "Class": "Group",
            "ID": gid,
            "Layer": layer,
            "Graphics": children,
            "Style": {
                "fill": {"Draws": "NO"},
                "shadow": {"Draws": "NO"},
                "stroke": {"Draws": "NO"},
            },
        }

        self._graphics.append(group)
        return gid

    # ─── HELPERS ─────────────────────────────────────────────

    def _get_shape_center(self, shape_id):
        """Get the center point of a shape by its ID."""
        shape = self._shape_lookup.get(shape_id)
        if not shape:
            return (0, 0)
        bounds = shape["Bounds"]
        # Parse "{{x, y}, {w, h}}"
        nums = bounds.replace("{", "").replace("}", "").split(",")
        x, y, w, h = [float(n.strip()) for n in nums]
        return (x + w / 2, y + h / 2)

    def _get_shape_side(self, shape_id, side=None):
        """Edge-midpoint of a shape ('top'/'bottom'/'left'/'right'), else center."""
        shape = self._shape_lookup.get(shape_id)
        if not shape:
            return (0, 0)
        nums = shape["Bounds"].replace("{", "").replace("}", "").split(",")
        x, y, w, h = [float(n.strip()) for n in nums]
        return {
            "top": (x + w / 2, y), "bottom": (x + w / 2, y + h),
            "left": (x, y + h / 2), "right": (x + w, y + h / 2),
        }.get(side, (x + w / 2, y + h / 2))

    @staticmethod
    def _parse_point(text):
        """Parse a '{x, y}' point string."""
        return [float(n.strip())
                for n in text.replace("{", "").replace("}", "").split(",")]

    @classmethod
    def _iter_extents(cls, graphics):
        """Yield (x0, y0, x1, y1) for every graphic, recursing into groups.

        Groups carry no Bounds of their own and lines carry Points rather than
        Bounds, so a Bounds-only scan silently ignored both -- grouping shapes
        or drawing lines used to collapse the canvas back to its default size.
        """
        for g in graphics:
            if "Bounds" in g:
                x, y, w, h = cls._parse_point(g["Bounds"])
                yield (x, y, x + w, y + h)
            if g.get("Class") == "Group":
                for extent in cls._iter_extents(g.get("Graphics", [])):
                    yield extent
            for point in g.get("Points", []):
                px, py = cls._parse_point(point)
                yield (px, py, px, py)

    def _make_background(self):
        """Create the canvas background graphic."""
        # Calculate bounds from all graphics
        min_x, min_y = 0, 0
        max_x, max_y = 1200, 800

        for x0, y0, x1, y1 in self._iter_extents(self._graphics):
            min_x = min(min_x, x0 - 100)
            min_y = min(min_y, y0 - 100)
            max_x = max(max_x, x1 + 100)
            max_y = max(max_y, y1 + 100)

        bg_w = max_x - min_x
        bg_h = max_y - min_y

        return {
            "ID": 0,
            "Bounds": "{{%s, %s}, {%s, %s}}" % (min_x, min_y, bg_w, bg_h),
            "Style": {
                "shadow": {"Draws": "NO"},
                "stroke": {"Draws": "NO"},
            },
            "Text": {"TextAlongPathGlyphAnchor": "center"},
            "Class": "GraffleShapes.CanvasBackgroundGraphic",
        }

    def _make_paper_size(self):
        """Get paper size string based on settings."""
        sizes = {
            "A4": {"landscape": "{841.89, 595.28}", "portrait": "{595.28, 841.89}"},
            "letter": {"landscape": "{792, 612}", "portrait": "{612, 792}"},
            "A3": {"landscape": "{1190.55, 841.89}", "portrait": "{841.89, 1190.55}"},
        }
        return sizes.get(self._paper_size, sizes["A4"]).get(
            self._orientation, "{841.89, 595.28}"
        )

    # ─── DOCUMENT ASSEMBLY ───────────────────────────────────

    def build_plist(self, z_order="front_first"):
        """
        Assemble the complete plist document structure.

        Args:
            z_order: How your add_layer()/add_shape() call order maps to depth.
                "front_first" (default): you added the FRONT layer/shape first
                    (OmniGraffle's native convention — layer index 0 and the
                    first graphic in a layer render in FRONT).
                "back_first": you added things BACK-to-FRONT (the intuitive
                    painter order, e.g. when mirroring an SVG). The builder
                    reverses layers + graphics so OmniGraffle renders them the
                    way you drew them.

        Returns:
            dict: The full plist document dictionary

        Z-ORDER (READ THIS): OmniGraffle paints FRONT-FIRST — layer index 0 and
        the first graphic within a layer are the FRONTMOST. This is the reverse
        of SVG / typical painter order. Backgrounds, zone tints and rack/frame
        outlines must therefore be the LAST layer (highest index) or they hide
        everything. Either add front content first (z_order="front_first") or
        build naturally and pass z_order="back_first".
        """
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S +0000")
        orient_val = 2 if self._orientation == "landscape" else 0

        graphics = list(self._graphics)
        layers = self._layers
        if z_order == "back_first":
            # User drew back-to-front; reverse so OmniGraffle (front-first) matches.
            k = len(self._layers)
            graphics = [dict(g) for g in graphics]
            graphics.sort(key=lambda g: g.get("Layer", 0))   # original layer asc
            graphics.reverse()                                # -> front-first
            for g in graphics:
                g["Layer"] = (k - 1) - g.get("Layer", 0)      # remap: 0 = front
                if g.get("Class") == "Group":
                    # Children are nested, so the top-level remap misses them
                    # and they keep a now-meaningless original index.
                    g["Graphics"] = [dict(c, Layer=g["Layer"])
                                     for c in g.get("Graphics", [])]
            layers = list(reversed(self._layers))

        # OmniGraffle wants graphics grouped by layer (non-decreasing index);
        # a stable sort preserves the front-first within-layer order set above.
        sorted_graphics = sorted(graphics, key=lambda g: g.get("Layer", 0))

        doc = {
            # Document metadata
            "GraphDocumentVersion": 16,
            "FileType": "zipped",
            "graffleDocumentFormatKey": 3,
            "Creator": self._creator,
            "Modifier": self._creator,
            "CreationDate": now,
            "ModificationDate": now,
            "ApplicationVersion": [
                "com.omnigroup.OmniGraffle7.MacAppStore",
                "205.45.15"
            ],

            # Document settings
            "useArtboardsKey": False,
            "compressOnDiskKey": False,
            "UseEntirePage": False,
            "useMarginKey": True,
            "marginWidthKey": 0.0,
            "copyLinkedImagesKey": False,
            "readOnlyKey": False,
            "ReadOnly": "NO",

            # Guides and alignment
            "SmartDistanceGuidesActive": "YES",
            "SmartAlignmentGuidesActive": "YES",
            "GuidesVisible": "YES",
            "GuidesLocked": "NO",
            "MagnetsVisible": "NO",   # keep magnets functional but hide the pink dots
            "LinksVisible": "NO",
            "NotesVisible": "NO",
            "MovementHandleVisible": "NO",
            "OriginVisible": "NO",
            "PageBreaks": "NO",
            "useNotesKey": False,

            # Export settings
            "ImageCounter": 1,
            "lastExportTypeKey": 8,
            "exportAreaKey": 1,
            "exportQualityKey": 100.0,
            "includeBackgroundGraphicKey": True,
            "includeNonPrintingLayersKey": False,
            "createSinglePDFKey": 0,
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

            # Master sheets (empty)
            "MasterSheets": [],

            # Print info
            "PrintInfo": {
                "NSPaperSize": ["size", self._make_paper_size()],
                "NSLeftMargin": ["float", "18"],
                "NSRightMargin": ["float", "18"],
                "NSTopMargin": ["float", "18"],
                "NSBottomMargin": ["float", "41"],
                "NSOrientation": ["coded", "BAtzdHJlYW10eXBlZIHoA4QBQISEhAhOU051bWJlcgCEhAdOU1ZhbHVlAISECE5TT2JqZWN0AIWEASqEhAFxlwGG"],
                "NSHorizonalPagination": ["coded", "BAtzdHJlYW10eXBlZIHoA4QBQISEhAhOU051bWJlcgCEhAdOU1ZhbHVlAISECE5TT2JqZWN0AIWEASqEhAFxlwCG"],
                "NSPrintReverseOrientation": ["coded", "BAtzdHJlYW10eXBlZIHoA4QBQISEhAhOU051bWJlcgCEhAdOU1ZhbHVlAISECE5TT2JqZWN0AIWEASqEhAFxlwCG"],
            },

            # Window info
            "WindowInfo": {
                "WindowInfo_InspectorTab": ["com.omnigroup.OmniGraffle.inspectorGroup.object"],
                "Sidebar_Tab": 0,
                "CurrentSheet": 0,
                "ShowInfo": False,
                "Sidebar": True,
                "VisibleRegion": "{{-100, -30}, {1200, 700}}",
                "Frame": "{{0, 92}, {1512, 852}}",
                "ZoomValues": [[self._title, 1.0, 1.0]],
                "ShowRuler": True,
                "SidebarWidth": 246,
            },

            # Sheets
            "Sheets": [
                {
                    "SheetTitle": self._title,
                    "UniqueID": 1,
                    "ActiveLayerIndex": 0,
                    "Layers": layers,
                    "GraphicsList": sorted_graphics,
                    "BackgroundGraphic": self._make_background(),

                    # Canvas settings
                    "CanvasOrigin": "{0, 0}",
                    "CanvasDimensionsOrigin": "{0, 0}",
                    "CanvasSizingMode": 2,
                    "Orientation": orient_val,
                    "HPages": 2,
                    "VPages": 2,
                    "AutoAdjust": 15,
                    "BaseZoom": 0,
                    "PrintOnePage": False,
                    "DisplayScale": "1.0000 cm = 1.0000 cm",
                    "KeepToScale": False,
                    "VisibleVoidKey": 1.0,

                    # Spacing and alignment
                    "RowAlign": 1,
                    "ColumnAlign": 1,
                    "RowSpacing": 36.0,
                    "ColumnSpacing": 36.0,
                    "AutosizingMargin": 28,

                    # Grid
                    "GridInfo": {
                        "ShowsGrid": False,
                        "MajorGridSpacing": 72,
                        "GridSpacing": 14.17322826385498,
                    },

                    # Layout engine
                    "LayoutInfo": {
                        "layoutEngine": "dot",
                        "Animate": False,
                        "neatoSeparation": 0.0,
                        "neatoLineLength": 0.0,
                        "circoSeparation": 0.0,
                        "circoMinDist": 0.0,
                        "twopiSeparation": 0.0,
                    },
                }
            ],
        }

        return doc

    def _make_preview_jpeg(self):
        """Generate a minimal preview JPEG image."""
        try:
            from PIL import Image
            img = Image.new("RGB", (800, 600), (255, 255, 255))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=50)
            return buf.getvalue()
        except ImportError:
            # Minimal valid JPEG if PIL not available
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

    def save(self, filepath, z_order="front_first"):
        """
        Save the document as a .graffle file (zipped package).

        Args:
            filepath: Output file path (should end in .graffle)
            z_order: "front_first" (default) or "back_first" — see build_plist().
        """
        doc = self.build_plist(z_order=z_order)

        # Serialize to binary plist
        plist_data = plistlib.dumps(doc, fmt=plistlib.FMT_BINARY)

        # Create preview
        preview_data = self._make_preview_jpeg()

        # Package as ZIP
        with zipfile.ZipFile(filepath, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("data.plist", plist_data)
            zf.writestr("preview.jpeg", preview_data)

        return filepath


# ─── CONVENIENCE FUNCTIONS ───────────────────────────────────

def create_network_diagram(title, nodes, connections, layers=None):
    """
    High-level function to create a network-style diagram.

    Layer values may be either a name from `layers` or an integer index; names
    are resolved to indices (a name used to be written into the file verbatim,
    where OmniGraffle expects an integer).

    Args:
        title: Diagram title
        nodes: List of dicts with keys:
            - name: Node label
            - x, y: Position
            - w, h: Size (optional, defaults to 100x30)
            - color: Fill color name or RGB tuple
            - shape: Optional geometry name, e.g. "Circle" (see SHAPES)
            - layer: Layer name or index
            - font_size: Text size (optional)
        connections: List of dicts with keys:
            - from_name: Source node name
            - to_name: Target node name
            - color: Line color (optional)
            - width: Line width (optional)
            - arrow: Whether to add arrowhead (optional)
            - layer: Layer index (optional)
        layers: List of layer name strings (optional)

    Returns:
        GraffleBuilder: The builder (call .save() to write file)
    """
    builder = GraffleBuilder(title=title)

    # Remove default layer and add custom ones
    builder._layers = []
    if layers:
        for lname in layers:
            builder.add_layer(lname)
    else:
        builder.add_layer("Default")

    # Add nodes
    name_to_id = {}
    for node in nodes:
        sid = builder.add_shape(
            x=node.get("x", 0),
            y=node.get("y", 0),
            w=node.get("w", 100),
            h=node.get("h", 30),
            text=node["name"],
            fill_color=node.get("color", "blue"),
            text_color=node.get("text_color", (255, 255, 255)),
            font_size=node.get("font_size", 10),
            layer=node.get("layer", 0),
            name=node["name"],
            shape=node.get("shape"),
        )
        name_to_id[node["name"]] = sid

    # Add connections
    for conn in connections:
        from_id = name_to_id.get(conn["from_name"])
        to_id = name_to_id.get(conn["to_name"])
        if from_id and to_id:
            builder.add_line(
                from_id=from_id,
                to_id=to_id,
                color=conn.get("color"),
                width=conn.get("width", 1.0),
                layer=conn.get("layer", 0),
                head_arrow="FilledArrow" if conn.get("arrow") else None,
            )

    return builder
