"""
Tests for the SVG -> OmniGraffle converter (omnigraffle_generator/svg_to_graffle.py).

Run: python -m pytest tests/ -v
  or: python tests/test_svg_to_graffle.py
"""
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from omnigraffle_generator.svg_to_graffle import (
    SIDE_INFO, add_connections, build_document, build_sheet, fix_z_order,
    make_rtf, parse_color, parse_svg,
)

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "omnigraffle_generator", "svg_to_graffle.py")

# A minimal layered SVG: background plane, two connectable boxes with labels,
# a links layer, and a title. Layers are authored BACK-FIRST (SVG paint order).
SAMPLE_SVG = """<svg xmlns="http://www.w3.org/2000/svg"
     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
     viewBox="0 0 400 300">
  <g inkscape:groupmode="layer" id="L0_bg" inkscape:label="Background">
    <rect x="0" y="0" width="400" height="300" fill="#f3f4f6" opacity="0.35"/>
  </g>
  <g inkscape:groupmode="layer" id="L1_boxes" inkscape:label="Boxes">
    <rect id="cbox:client" x="40" y="40" width="120" height="40" fill="#2563eb"/>
    <text x="100" y="58" font-size="12" font-weight="bold"
          fill="#ffffff" text-anchor="middle">Client</text>
    <text x="100" y="72" font-size="9" fill="#ffffff" text-anchor="middle">10 GbE</text>
    <rect id="cbox:firewall" x="240" y="200" width="120" height="40" fill="#16a34a"/>
    <text x="300" y="225" font-size="12" fill="#ffffff" text-anchor="middle">Firewall</text>
  </g>
  <g inkscape:groupmode="layer" id="L2_links" inkscape:label="Links">
    <line x1="100" y1="80" x2="300" y2="200" stroke="#999" data-preview="1"/>
    <line x1="10" y1="290" x2="60" y2="290" stroke="#dc2626"
          stroke-width="2" stroke-dasharray="4 2" marker-end="url(#a)"/>
  </g>
  <g inkscape:groupmode="layer" id="L3_title" inkscape:label="Title">
    <text x="200" y="20" font-size="16" font-weight="bold"
          fill="#111827" text-anchor="middle">Reference Diagram</text>
  </g>
</svg>
"""

SAMPLE_CONNECTIONS = {
    "lineLayer": "L2_links",
    "connections": [
        {"from": "client", "fromSide": "bottom", "to": "firewall",
         "toSide": "top", "color": "#2563eb", "width": 2,
         "dashed": False, "arrow": True, "hop": True},
    ],
}


def _write_fixture(tmpdir, with_sidecar=True):
    """Write the sample SVG (+ optional connections sidecar); return the path."""
    svg_path = os.path.join(tmpdir, "sample.svg")
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(SAMPLE_SVG)
    if with_sidecar:
        with open(os.path.join(tmpdir, "sample.connections.json"), "w",
                  encoding="utf-8") as f:
            json.dump(SAMPLE_CONNECTIONS, f)
    return svg_path


def test_parse_color():
    """Hex (3 and 6 digit), named, and no-fill values all resolve correctly."""
    assert parse_color("#ffffff") == (1.0, 1.0, 1.0)
    assert parse_color("#000000") == (0.0, 0.0, 0.0)
    assert parse_color("#FFF") == (1.0, 1.0, 1.0)      # short form, uppercase
    assert parse_color("white") == (1.0, 1.0, 1.0)
    assert parse_color("  #FFFFFF  ") == (1.0, 1.0, 1.0)  # whitespace tolerated

    r, g, b = parse_color("#2563eb")
    assert abs(r - 37 / 255.0) < 1e-9
    assert abs(g - 99 / 255.0) < 1e-9
    assert abs(b - 235 / 255.0) < 1e-9

    # "no colour" spellings and unparseable input all mean "don't draw"
    for empty in (None, "none", "transparent", "", "url(#grad)", "#12345"):
        assert parse_color(empty) is None, f"{empty!r} should be None"

    print("  PASS: test_parse_color")


def test_fix_z_order():
    """SVG back-first paint order must flip to OmniGraffle's front-first."""
    layers = ["bg", "boxes", "title"]
    graphics = [{"ID": 1, "Layer": 0}, {"ID": 2, "Layer": 1},
                {"ID": 3, "Layer": 2}]

    layers, graphics = fix_z_order(layers, graphics)

    assert layers == ["title", "boxes", "bg"], "backgrounds must end up last"
    by_id = {g["ID"]: g["Layer"] for g in graphics}
    assert by_id[3] == 0, "the title (drawn last in SVG) must be frontmost"
    assert by_id[1] == 2, "the background (drawn first) must be backmost"

    order = [g["Layer"] for g in graphics]
    assert order == sorted(order), f"graphics not grouped by layer: {order}"

    print("  PASS: test_fix_z_order")


def test_label_merge_and_standalone_text():
    """Text inside an opaque box merges into it; free text stays its own graphic."""
    with tempfile.TemporaryDirectory() as tmp:
        svg_path = _write_fixture(tmp, with_sidecar=False)
        cw, ch, layers, graphics, named = parse_svg(svg_path)

    assert (cw, ch) == (400.0, 300.0), "canvas size comes from the viewBox"
    assert layers == ["L0_bg", "L1_boxes", "L2_links", "L3_title"]

    # Both connectable boxes were registered by their cbox: id
    assert set(named) == {"client", "firewall"}
    assert named["client"]["bounds"] == (40.0, 40.0, 120.0, 40.0)

    boxes = {g["ID"]: g for g in graphics if g["Class"] == "ShapedGraphic"}
    client = boxes[named["client"]["ID"]]

    # The box's two text lines became its own multi-line label
    assert "Client" in client["Text"]["Text"]
    assert "10 GbE" in client["Text"]["Text"]
    assert client["Magnets"], "connectable boxes need magnets"

    # The title sits outside every box, so it stays a standalone text graphic
    titles = [g for g in graphics
              if g.get("Text") and "Reference Diagram" in g["Text"]["Text"]]
    assert len(titles) == 1
    assert titles[0]["Style"]["fill"]["Draws"] == "NO", "text has no fill"

    # The translucent background rect is NOT a label box (opacity 0.35)
    bg = [g for g in graphics if g["Layer"] == 0][0]
    assert "Text" not in bg

    # data-preview="1" lines are dropped; the real dashed line survives
    lines = [g for g in graphics if g["Class"] == "LineGraphic"]
    assert len(lines) == 1, "the preview-only elbow must be skipped"
    assert lines[0]["Style"]["stroke"]["Pattern"] == 1, "dasharray -> dashed"
    assert lines[0]["Style"]["stroke"]["HeadArrow"] == "FilledArrow"

    print("  PASS: test_label_merge_and_standalone_text")


def test_add_connections_sidecar():
    """A connections sidecar becomes a connected, orthogonal, hopping line."""
    with tempfile.TemporaryDirectory() as tmp:
        svg_path = _write_fixture(tmp, with_sidecar=False)
        cw, ch, layers, graphics, named = parse_svg(svg_path)

    added = add_connections(graphics, layers, named, SAMPLE_CONNECTIONS)
    assert added == 1

    conn = graphics[-1]
    assert conn["Class"] == "LineGraphic"
    assert conn["Style"]["stroke"]["LineType"] == 2, "must route orthogonally"
    assert conn["hopType"] == 1, "hop=True -> round line-hop"
    assert conn["Layer"] == layers.index("L2_links")

    # Ends are genuinely connected to the boxes, pinned to the named sides
    assert conn["Tail"] == {"ID": named["client"]["ID"], "Info": SIDE_INFO["bottom"]}
    assert conn["Head"] == {"ID": named["firewall"]["ID"], "Info": SIDE_INFO["top"]}
    # ...and start at those edge midpoints
    assert conn["Points"] == ["{100.0, 80.0}", "{300.0, 200.0}"]

    # An unknown box name is skipped, not fatal
    bad = {"lineLayer": "L2_links",
           "connections": [{"from": "nope", "fromSide": "top",
                            "to": "firewall", "toSide": "top",
                            "color": "#000000"}]}
    assert add_connections(graphics, layers, named, bad) == 0

    print("  PASS: test_add_connections_sidecar")


def test_document_metadata_is_caller_supplied():
    """Identifying metadata is configuration — never baked into the source.

    Regression guard: this project is public, so no organisation, project or
    person may be hard-coded into generated output. Rather than blacklisting
    real names (which would republish them here), assert the positive property:
    every human-readable metadata field is either the neutral default or
    exactly what the caller passed, and the defaults do not survive an override.
    """
    sheet = build_sheet("Canvas 1", 1, 400, 300, ["only"], [])

    defaults = build_document([sheet], "1.1")
    assert defaults["Creator"] == "omnigraffle-generator"
    assert defaults["Modifier"] == "omnigraffle-generator"
    assert defaults["DocumentVersionLabel"] == "v1.1"

    custom = build_document([sheet], "2.0", creator="Example Org",
                            doc_label="Example HLD v2.0")
    assert custom["Creator"] == "Example Org"
    assert custom["Modifier"] == "Example Org"
    assert custom["DocumentVersionLabel"] == "Example HLD v2.0"

    # No default leaks through once overridden, anywhere in the document
    blob = json.dumps(custom, default=str)
    assert "omnigraffle-generator" not in blob
    assert "v1.1" not in blob

    # Free-text fields are confined to the known, caller-controlled set: any
    # new hard-coded string would have to show up here first.
    assert {s["SheetTitle"] for s in custom["Sheets"]} == {"Canvas 1"}

    print("  PASS: test_document_metadata_is_caller_supplied")


def test_unicode_rtf_is_escaped():
    """Non-ASCII characters must be RTF-escaped, and braces/backslashes too."""
    rtf = make_rtf("A — B × C → D")
    assert isinstance(rtf, str)
    assert rtf.isascii(), "RTF payload must be pure ASCII"
    assert "\\u8212 ?" in rtf, "em dash should become a \\uN escape"

    rtf = make_rtf("a{b}c\\d")
    assert "\\{" in rtf and "\\}" in rtf and "\\\\" in rtf

    print("  PASS: test_unicode_rtf_is_escaped")


def test_rejects_xml_entity_declarations():
    """Entity-expansion ('billion laughs') input is refused, valid SVG is not."""
    # Four nesting levels already expand ~300 bytes into 100k chars; each extra
    # level multiplies by ten, so an unguarded parse is a memory-exhaustion DoS.
    bomb = ['<?xml version="1.0"?>\n<!DOCTYPE svg [\n<!ENTITY a "AAAAAAAAAA">']
    for i in range(1, 5):
        prev = "a" if i == 1 else "e%d" % (i - 1)
        bomb.append('<!ENTITY e%d "%s">' % (i, ("&%s;" % prev) * 10))
    bomb.append(']>\n<svg xmlns="http://www.w3.org/2000/svg" '
                'viewBox="0 0 10 10"><text>&e4;</text></svg>')
    bomb = "\n".join(bomb)

    # A legacy export carrying a plain DOCTYPE but no entities must still work.
    legacy = ('<?xml version="1.0"?>\n'
              '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN"'
              ' "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
              '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
              '<rect x="1" y="1" width="2" height="2" fill="#ffffff"/></svg>')

    with tempfile.TemporaryDirectory() as tmp:
        bomb_path = os.path.join(tmp, "bomb.svg")
        with open(bomb_path, "w", encoding="utf-8") as f:
            f.write(bomb)
        try:
            parse_svg(bomb_path)
            assert False, "entity-declaring SVG must be rejected"
        except ValueError as e:
            assert "entities" in str(e)

        legacy_path = os.path.join(tmp, "legacy.svg")
        with open(legacy_path, "w", encoding="utf-8") as f:
            f.write(legacy)
        cw, ch, layers, graphics, named = parse_svg(legacy_path)
        assert (cw, ch) == (10.0, 10.0), "a plain DOCTYPE must still parse"

    print("  PASS: test_rejects_xml_entity_declarations")


def test_malformed_sidecar_errors_clearly():
    """A bad sidecar raises an explanatory error, not a raw KeyError."""
    with tempfile.TemporaryDirectory() as tmp:
        svg_path = _write_fixture(tmp, with_sidecar=False)
        cw, ch, layers, graphics, named = parse_svg(svg_path)

    def expect(spec, needle):
        try:
            add_connections(list(graphics), layers, named, spec)
            assert False, "expected ValueError for %r" % (spec,)
        except ValueError as e:
            assert needle in str(e), f"{needle!r} not in {str(e)!r}"

    expect({"connections": []}, "missing the 'lineLayer' key")
    expect({"lineLayer": "nope", "connections": []}, "not in this SVG")
    expect({"lineLayer": "L2_links",
            "connections": [{"from": "client", "to": "firewall"}]},
           "missing required key")
    expect({"lineLayer": "L2_links",
            "connections": [{"from": "client", "fromSide": "sideways",
                             "to": "firewall", "toSide": "top"}]},
           "expected one of")

    print("  PASS: test_malformed_sidecar_errors_clearly")


def test_cli_end_to_end():
    """The CLI produces a valid multi-canvas .graffle and refuses to overwrite."""
    with tempfile.TemporaryDirectory() as tmp:
        svg_path = _write_fixture(tmp, with_sidecar=True)
        out = os.path.join(tmp, "out.graffle")

        r = subprocess.run(
            [sys.executable, SCRIPT, svg_path, svg_path,
             "--titles", "1. First,2. Second", "--output", out],
            capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert os.path.getsize(out) > 0

        with zipfile.ZipFile(out) as zf:
            assert set(zf.namelist()) == {"data.plist", "preview.jpeg"}
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)

        assert doc["GraphDocumentVersion"] == 16
        assert doc["FileType"] == "zipped"
        assert doc["MagnetsVisible"] == "NO"
        assert len(doc["Sheets"]) == 2, "one canvas per input SVG"
        assert [s["SheetTitle"] for s in doc["Sheets"]] == ["1. First", "2. Second"]

        sheet = doc["Sheets"][0]
        # Layers came back front-first: title at index 0, background last
        assert [l["Name"] for l in sheet["Layers"]] == \
            ["L3_title", "L2_links", "L1_boxes", "L0_bg"]

        layer_idx = [g["Layer"] for g in sheet["GraphicsList"]]
        assert layer_idx == sorted(layer_idx), "graphics must be grouped by layer"

        # The sidecar connector made it in, connected and orthogonal
        conns = [g for g in sheet["GraphicsList"]
                 if g.get("Style", {}).get("stroke", {}).get("LineType") == 2]
        assert len(conns) == 1
        assert conns[0]["Tail"]["ID"] and conns[0]["Head"]["ID"]

        # RTF text must be str (NSString), never bytes (NSData)
        for g in sheet["GraphicsList"]:
            if g.get("Text", {}).get("Text") is not None:
                assert isinstance(g["Text"]["Text"], str)

        # Re-running against an existing output is refused, not silently clobbered
        r = subprocess.run(
            [sys.executable, SCRIPT, svg_path, "--output", out],
            capture_output=True, text=True)
        assert r.returncode != 0
        assert "already exists" in r.stderr

    print("  PASS: test_cli_end_to_end")


if __name__ == "__main__":
    print("Running SVG -> OmniGraffle converter tests...\n")
    test_parse_color()
    test_fix_z_order()
    test_label_merge_and_standalone_text()
    test_add_connections_sidecar()
    test_document_metadata_is_caller_supplied()
    test_unicode_rtf_is_escaped()
    test_rejects_xml_entity_declarations()
    test_malformed_sidecar_errors_clearly()
    test_cli_end_to_end()
    print("\nAll tests passed!")
