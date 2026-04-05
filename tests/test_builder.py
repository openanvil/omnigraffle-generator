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

from src.graffle_builder import GraffleBuilder, create_network_diagram, COLORS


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


if __name__ == "__main__":
    print("Running OmniGraffle Generator tests...\n")
    test_basic_generation()
    test_text_is_string_not_bytes()
    test_layer_ordering()
    test_connections()
    test_named_colors()
    test_network_diagram_convenience()
    test_groups()
    print("\nAll tests passed!")
