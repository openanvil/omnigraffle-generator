"""
Tests for OmniGraffle Generator.

Run: python -m pytest tests/ -v
  or: python tests/test_builder.py
"""
import sys
import os
import tempfile
import plistlib
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from omnigraffle_generator.graffle_builder import GraffleBuilder, create_network_diagram, COLORS


def test_basic_generation():
    """Test that a basic diagram generates a valid .graffle file."""
    b = GraffleBuilder(title="Test", creator="Test")
    s1 = b.add_shape(100, 100, 120, 40, text="Shape1", fill_color="blue")
    s2 = b.add_shape(300, 100, 120, 40, text="Shape2", fill_color="red")
    b.add_line(from_id=s1, to_id=s2, color="blue")

    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name

    try:
        b.save(path)
        assert os.path.exists(path)
        assert os.path.getsize(path) > 0

        # Verify ZIP structure
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            assert "data.plist" in names
            assert "preview.jpeg" in names

            # Verify plist is readable
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)
                assert doc["GraphDocumentVersion"] == 16
                assert doc["FileType"] == "zipped"
                assert len(doc["Sheets"]) == 1
                assert len(doc["Sheets"][0]["GraphicsList"]) == 3  # 2 shapes + 1 line
    finally:
        os.unlink(path)

    print("  PASS: test_basic_generation")


def test_text_is_string_not_bytes():
    """RTF text must be stored as str (NSString), not bytes (NSData)."""
    b = GraffleBuilder()
    b.add_shape(0, 0, 100, 40, text="Hello")

    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name

    try:
        b.save(path)
        with zipfile.ZipFile(path) as zf:
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)

        for g in doc["Sheets"][0]["GraphicsList"]:
            if "Text" in g and "Text" in g["Text"]:
                assert isinstance(g["Text"]["Text"], str), \
                    f"Text.Text must be str, got {type(g['Text']['Text'])}"
    finally:
        os.unlink(path)

    print("  PASS: test_text_is_string_not_bytes")


def test_layer_ordering():
    """Graphics must be sorted by layer index."""
    b = GraffleBuilder()
    b._layers = []
    b.add_layer("layer-0")
    b.add_layer("layer-1")
    b.add_layer("layer-2")

    # Add in mixed layer order
    b.add_shape(0, 0, 50, 50, text="L2", layer=2)
    b.add_shape(0, 0, 50, 50, text="L0", layer=0)
    b.add_shape(0, 0, 50, 50, text="L1", layer=1)
    b.add_shape(0, 0, 50, 50, text="L0b", layer=0)

    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name

    try:
        b.save(path)
        with zipfile.ZipFile(path) as zf:
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)

        layers = [g.get("Layer", 0) for g in doc["Sheets"][0]["GraphicsList"]]
        assert layers == sorted(layers), \
            f"Graphics not sorted by layer: {layers}"
    finally:
        os.unlink(path)

    print("  PASS: test_layer_ordering")


def test_connections():
    """Lines should reference correct Head/Tail shape IDs."""
    b = GraffleBuilder()
    s1 = b.add_shape(0, 0, 50, 50, text="A")
    s2 = b.add_shape(200, 0, 50, 50, text="B")
    b.add_line(from_id=s1, to_id=s2, head_arrow="FilledArrow")

    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name

    try:
        b.save(path)
        with zipfile.ZipFile(path) as zf:
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)

        lines = [g for g in doc["Sheets"][0]["GraphicsList"]
                 if g["Class"] == "LineGraphic"]
        assert len(lines) == 1
        assert lines[0]["Tail"]["ID"] == s1
        assert lines[0]["Head"]["ID"] == s2
        assert lines[0]["Style"]["stroke"]["HeadArrow"] == "FilledArrow"
    finally:
        os.unlink(path)

    print("  PASS: test_connections")


def test_named_colors():
    """All named colors should resolve to valid RGB tuples."""
    for name, rgb in COLORS.items():
        assert len(rgb) == 3, f"Color {name} has {len(rgb)} components"
        for v in rgb:
            assert isinstance(v, (int, float)), \
                f"Color {name} component {v} is not numeric"

    print("  PASS: test_named_colors")


def test_network_diagram_convenience():
    """High-level create_network_diagram should work."""
    builder = create_network_diagram(
        title="Test Net",
        nodes=[
            {"name": "A", "x": 0, "y": 0, "color": "blue"},
            {"name": "B", "x": 200, "y": 0, "color": "red"},
        ],
        connections=[
            {"from_name": "A", "to_name": "B", "arrow": True},
        ],
    )

    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name

    try:
        builder.save(path)
        assert os.path.getsize(path) > 0
    finally:
        os.unlink(path)

    print("  PASS: test_network_diagram_convenience")


def test_groups():
    """Groups should contain child graphics."""
    b = GraffleBuilder()
    s1 = b.add_shape(0, 0, 50, 50, text="A")
    s2 = b.add_shape(60, 0, 50, 50, text="B")
    gid = b.add_group([s1, s2])

    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name

    try:
        b.save(path)
        with zipfile.ZipFile(path) as zf:
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)

        groups = [g for g in doc["Sheets"][0]["GraphicsList"]
                  if g["Class"] == "Group"]
        assert len(groups) == 1
        assert len(groups[0]["Graphics"]) == 2
    finally:
        os.unlink(path)

    print("  PASS: test_groups")


def _roundtrip(builder, **save_kwargs):
    """save() to a temp file, reopen it, and return the parsed sheet dict."""
    with tempfile.NamedTemporaryFile(suffix=".graffle", delete=False) as f:
        path = f.name
    try:
        builder.save(path, **save_kwargs)
        with zipfile.ZipFile(path) as zf:
            with zf.open("data.plist") as pf:
                doc = plistlib.load(pf)
    finally:
        os.unlink(path)
    return doc


def test_orthogonal_and_hop():
    """orthogonal=True routes at right angles; hop= sets the line-hop style."""
    b = GraffleBuilder()
    s1 = b.add_shape(0, 0, 50, 50, text="A")
    s2 = b.add_shape(300, 200, 50, 50, text="B")
    b.add_line(from_id=s1, to_id=s2, orthogonal=True, hop="round")
    b.add_line(from_id=s1, to_id=s2, orthogonal=True, hop="square")
    b.add_line(from_id=s1, to_id=s2)  # plain straight line, no hop

    doc = _roundtrip(b)
    lines = [g for g in doc["Sheets"][0]["GraphicsList"]
             if g["Class"] == "LineGraphic"]
    assert len(lines) == 3

    ortho_round, ortho_square, straight = lines

    # LineType 2 == orthogonal routing, plus the orthogonal bar hints
    assert ortho_round["Style"]["stroke"]["LineType"] == 2
    assert ortho_round["OrthogonalBarAutomatic"] is True
    assert ortho_round["OrthogonalBarPosition"] == -1.0
    assert ortho_round["hopType"] == 1          # round
    assert ortho_square["hopType"] == 2         # square

    # A plain line must stay straight and hop-free
    assert "LineType" not in straight["Style"]["stroke"]
    assert "hopType" not in straight
    assert "OrthogonalBarAutomatic" not in straight

    print("  PASS: test_orthogonal_and_hop")


def test_connection_sides():
    """from_side/to_side pin the ends to edge magnets and edge midpoints."""
    from omnigraffle_generator.graffle_builder import SIDE_INFO16

    b = GraffleBuilder()
    s1 = b.add_shape(0, 0, 100, 40, text="A")       # bottom mid = (50, 40)
    s2 = b.add_shape(200, 300, 100, 40, text="B")   # top mid    = (250, 300)
    b.add_line(from_id=s1, to_id=s2, from_side="bottom", to_side="top")
    b.add_line(from_id=s1, to_id=s2)  # no sides -> centers, default Info

    doc = _roundtrip(b)
    lines = [g for g in doc["Sheets"][0]["GraphicsList"]
             if g["Class"] == "LineGraphic"]
    sided, plain = lines

    assert sided["Tail"] == {"ID": s1, "Info": SIDE_INFO16["bottom"]}
    assert sided["Head"] == {"ID": s2, "Info": SIDE_INFO16["top"]}
    # Points start at the edge midpoints, not the shape centers
    assert sided["Points"] == ["{50.0, 40.0}", "{250.0, 300.0}"]

    # Without sides, fall back to centers and the legacy Info values
    assert plain["Tail"]["Info"] == -1
    assert plain["Points"] == ["{50.0, 20.0}", "{250.0, 320.0}"]

    print("  PASS: test_connection_sides")


def test_z_order_back_first():
    """z_order='back_first' flips painter order into OmniGraffle's front-first."""
    b = GraffleBuilder()
    b._layers = []
    b.add_layer("background")   # drawn first == meant to be BEHIND
    b.add_layer("boxes")
    b.add_layer("title")        # drawn last == meant to be IN FRONT
    b.add_shape(0, 0, 400, 300, text="bg", layer=0)
    b.add_shape(10, 10, 50, 50, text="box", layer=1)
    b.add_shape(20, 20, 50, 20, text="title", layer=2)

    # Default: order is preserved as given (already front-first)
    doc = _roundtrip(b)
    assert [l["Name"] for l in doc["Sheets"][0]["Layers"]] == \
        ["background", "boxes", "title"]

    # back_first: reversed so index 0 (the front) is the title, background last
    doc = _roundtrip(b, z_order="back_first")
    sheet = doc["Sheets"][0]
    assert [l["Name"] for l in sheet["Layers"]] == \
        ["title", "boxes", "background"]

    by_layer = {g["Layer"]: g for g in sheet["GraphicsList"]}
    assert "title" in by_layer[0]["Text"]["Text"], "title must be frontmost"
    assert "bg" in by_layer[2]["Text"]["Text"], "background must be backmost"

    # Graphics still grouped by non-decreasing layer index (OmniGraffle requires it)
    layers = [g["Layer"] for g in sheet["GraphicsList"]]
    assert layers == sorted(layers), f"Graphics not sorted by layer: {layers}"

    # Non-destructive: the builder can still be saved again
    assert [l["Name"] for l in b._layers] == ["background", "boxes", "title"]

    print("  PASS: test_z_order_back_first")


def test_magnets_functional_but_hidden():
    """Shapes carry magnets, but the pink magnet dots stay hidden."""
    b = GraffleBuilder()
    b.add_shape(0, 0, 100, 40, text="A")

    doc = _roundtrip(b)
    assert doc["MagnetsVisible"] == "NO"

    shapes = [g for g in doc["Sheets"][0]["GraphicsList"]
              if g["Class"] == "ShapedGraphic"]
    assert shapes[0]["Magnets"], "shapes must still have magnets to snap to"

    print("  PASS: test_magnets_functional_but_hidden")


def _bounds(doc):
    """Parse the canvas background bounds into (x, y, w, h)."""
    text = doc["Sheets"][0]["BackgroundGraphic"]["Bounds"]
    return [float(n.strip())
            for n in text.replace("{", "").replace("}", "").split(",")]


def test_layer_names_resolve_to_indices():
    """A layer name is resolved to an integer index, never written verbatim."""
    b = GraffleBuilder()
    b._layers = []
    b.add_layer("hardware")
    b.add_layer("network")

    sid = b.add_shape(0, 0, 50, 50, text="A", layer="network")
    b.add_line(from_id=sid, to_point=(90, 90), layer="hardware")

    doc = _roundtrip(b)
    for g in doc["Sheets"][0]["GraphicsList"]:
        assert isinstance(g["Layer"], int), \
            f"Layer must be an int, got {type(g['Layer']).__name__}"
    assert {g["Layer"] for g in doc["Sheets"][0]["GraphicsList"]} == {0, 1}

    # The same via the high-level helper, which documented names all along
    builder = create_network_diagram(
        title="T", layers=["servers", "db"],
        nodes=[{"name": "A", "x": 0, "y": 0, "layer": "db"}], connections=[])
    doc = _roundtrip(builder)
    assert doc["Sheets"][0]["GraphicsList"][0]["Layer"] == 1

    # Unknown names and out-of-range indices fail loudly rather than silently
    for bad, needle in [("nope", "unknown layer name"), (7, "out of range")]:
        try:
            b.add_shape(0, 0, 10, 10, layer=bad)
            assert False, f"expected ValueError for layer={bad!r}"
        except ValueError as e:
            assert needle in str(e), f"{needle!r} not in {str(e)!r}"

    print("  PASS: test_layer_names_resolve_to_indices")


def test_canvas_bounds_include_groups_and_lines():
    """Grouped shapes and lines must not fall outside the canvas."""
    plain = GraffleBuilder()
    plain.add_shape(2000, 1500, 200, 100, text="far")
    expected = _bounds(_roundtrip(plain))
    assert expected[2] > 1200 and expected[3] > 800, "sanity: canvas grew"

    # Grouping the same shape must not shrink the canvas back to the default
    grouped = GraffleBuilder()
    sid = grouped.add_shape(2000, 1500, 200, 100, text="far")
    grouped.add_group([sid])
    assert _bounds(_roundtrip(grouped)) == expected

    # A line-only diagram must be measured from its Points
    lines = GraffleBuilder()
    lines.add_line(from_point=(3000, 2000), to_point=(3500, 2500))
    w, h = _bounds(_roundtrip(lines))[2:]
    assert w >= 3600 and h >= 2600, f"line ignored in canvas bounds: {w}x{h}"

    print("  PASS: test_canvas_bounds_include_groups_and_lines")


def test_group_children_follow_z_order():
    """Reversing z-order must recurse into a group's nested children."""
    b = GraffleBuilder()
    b._layers = []
    b.add_layer("back")
    b.add_layer("front")
    s1 = b.add_shape(0, 0, 50, 50, text="c1", layer=1)
    s2 = b.add_shape(60, 0, 50, 50, text="c2", layer=1)
    b.add_group([s1, s2], layer=1)

    doc = _roundtrip(b, z_order="back_first")
    groups = [g for g in doc["Sheets"][0]["GraphicsList"] if g["Class"] == "Group"]
    assert len(groups) == 1
    group = groups[0]
    assert group["Layer"] == 0, "group should be remapped to the front"
    for child in group["Graphics"]:
        assert child["Layer"] == group["Layer"], \
            f"child kept stale layer {child['Layer']} vs group {group['Layer']}"

    print("  PASS: test_group_children_follow_z_order")


def test_unknown_color_raises():
    """A mistyped colour name fails loudly instead of silently changing colour."""
    b = GraffleBuilder()
    for kwargs in ({"fill_color": "chartreuse"},
                   {"stroke": True, "stroke_color": "chartreuse"}):
        try:
            b.add_shape(0, 0, 10, 10, **kwargs)
            assert False, f"expected ValueError for {kwargs}"
        except ValueError as e:
            assert "unknown colour name" in str(e)

    try:
        b.add_line(from_point=(0, 0), to_point=(1, 1), color="chartreuse")
        assert False, "expected ValueError for a bad line colour"
    except ValueError as e:
        assert "unknown colour name" in str(e)

    # Valid names and raw RGB tuples still work
    b.add_shape(0, 0, 10, 10, fill_color="blue")
    b.add_shape(0, 0, 10, 10, fill_color=(0.5, 0.8, 0.2))

    print("  PASS: test_unknown_color_raises")


def test_shape_geometry():
    """shape= emits the Shape key; omitting it leaves OmniGraffle's Rectangle."""
    from omnigraffle_generator.graffle_builder import SHAPES

    b = GraffleBuilder()
    for i, name in enumerate(SHAPES):
        b.add_shape(i * 60, 0, 50, 50, text=name, shape=name)
    b.add_shape(0, 100, 50, 50, text="default")

    graphics = _roundtrip(b)["Sheets"][0]["GraphicsList"]
    assert [g.get("Shape") for g in graphics[:len(SHAPES)]] == list(SHAPES)
    assert "Shape" not in graphics[-1], \
        "omitting shape must omit the key, so old documents render unchanged"

    print("  PASS: test_shape_geometry")


if __name__ == "__main__":
    print("Running OmniGraffle Generator tests...\n")
    test_basic_generation()
    test_text_is_string_not_bytes()
    test_layer_ordering()
    test_connections()
    test_named_colors()
    test_network_diagram_convenience()
    test_groups()
    test_orthogonal_and_hop()
    test_connection_sides()
    test_z_order_back_first()
    test_magnets_functional_but_hidden()
    test_layer_names_resolve_to_indices()
    test_canvas_bounds_include_groups_and_lines()
    test_group_children_follow_z_order()
    test_unknown_color_raises()
    test_shape_geometry()
    print("\nAll tests passed!")
