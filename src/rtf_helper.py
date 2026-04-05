"""
RTF Helper for OmniGraffle text generation.
Generates Cocoa-compatible RTF strings that OmniGraffle can render.
"""


def make_rtf(text, font="HelveticaNeue", font_size=10, color_rgb=(255, 255, 255),
             alignment="center", bold=False):
    """
    Generate a Cocoa RTF string compatible with OmniGraffle.

    Args:
        text: Plain text string (supports \\n for line breaks)
        font: Font name (default: HelveticaNeue)
        font_size: Font size in points
        color_rgb: Tuple of (r, g, b) in 0-255 range
        alignment: "center", "left", or "right"
        bold: Whether to make text bold

    Returns:
        bytes: RTF data as bytes
    """
    r, g, b = color_rgb
    fs = font_size * 2  # RTF uses half-points

    align_map = {"center": "\\qc", "left": "\\ql", "right": "\\qr"}
    align_cmd = align_map.get(alignment, "\\qc")

    bold_cmd = "\\b" if bold else ""
    font_entry = f"\\f0\\fnil\\fcharset0 {font};"

    # Escape special RTF characters and handle newlines
    escaped = text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    escaped = escaped.replace("\n", "\\\n")

    rtf = (
        "{\\rtf1\\ansi\\ansicpg1252\\cocoartf2822\n"
        "\\cocoatextscaling0\\cocoaplatform0"
        "{\\fonttbl" + font_entry + "}\n"
        "{\\colortbl;\\red" + str(r) + "\\green" + str(g) + "\\blue" + str(b) + ";}\n"
        "{\\*\\expandedcolortbl;;}\n"
        "\\pard\\tx560\\tx1120\\tx1680\\tx2240\\tx2800\\tx3360\\tx3920"
        "\\tx4480\\tx5040\\tx5600\\tx6160\\tx6720"
        "\\pardirnatural" + align_cmd + "\\partightenfactor0\n\n"
        "\\f0" + bold_cmd + "\\fs" + str(fs) + " \\cf1 " + escaped + "}"
    )
    # CRITICAL: Return str, not bytes. OmniGraffle expects NSString for RTF text.
    # If we return bytes, plistlib writes NSData, and OmniGraffle crashes with
    # "-[__NSCFData dataUsingEncoding:]: unrecognized selector"
    return rtf


def make_rtf_multicolor(segments, font="HelveticaNeue", font_size=10, alignment="center"):
    """
    Generate RTF with multiple colored text segments.

    Args:
        segments: List of (text, (r,g,b)) tuples
        font: Font name
        font_size: Font size in points
        alignment: Text alignment

    Returns:
        bytes: RTF data
    """
    # Build color table
    colors = []
    for _, color in segments:
        colors.append(f"\\red{color[0]}\\green{color[1]}\\blue{color[2]}")
    colortbl = ";".join([""] + colors) + ";"

    fs = font_size * 2
    align_map = {"center": "\\qc", "left": "\\ql", "right": "\\qr"}
    align_cmd = align_map.get(alignment, "\\qc")

    body_parts = []
    for i, (text, _) in enumerate(segments):
        escaped = text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
        escaped = escaped.replace("\n", "\\\n")
        body_parts.append(f"\\cf{i+1} {escaped}")

    rtf = (
        "{\\rtf1\\ansi\\ansicpg1252\\cocoartf2822\n"
        "\\cocoatextscaling0\\cocoaplatform0"
        "{\\fonttbl\\f0\\fnil\\fcharset0 " + font + ";}\n"
        "{\\colortbl" + colortbl + "}\n"
        "{\\*\\expandedcolortbl" + ";" * (len(colors) + 1) + "}\n"
        "\\pard\\tx560\\tx1120\\tx1680\\tx2240\\tx2800\\tx3360\\tx3920"
        "\\tx4480\\tx5040\\tx5600\\tx6160\\tx6720"
        "\\pardirnatural" + align_cmd + "\\partightenfactor0\n\n"
        "\\f0\\fs" + str(fs) + " " + "".join(body_parts) + "}"
    )
    return rtf
