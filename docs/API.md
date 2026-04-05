# API Reference

## GraffleBuilder

Main class for building OmniGraffle documents.

### Constructor

```python
GraffleBuilder(title="Canvas 1", creator="Claude", orientation="landscape", paper_size="A4")
```

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `title` | str | `"Canvas 1"` | Canvas/sheet title |
| `creator` | str | `"Claude"` | Author name in metadata |
| `orientation` | str | `"landscape"` | `"landscape"` or `"portrait"` |
| `paper_size` | str | `"A4"` | `"A4"`, `"letter"`, or `"A3"` |

### add_layer()

```python
add_layer(name, locked=False, visible=True, printable=True) → int
```

Add a named layer. Returns layer index (0-based).

### add_shape()

```python
add_shape(x, y, w, h, text="", fill_color=None, ...) → int
```

Add a rectangle shape. Returns shape ID for use in connections.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `x`, `y` | float | required | Position (top-left, in points) |
| `w`, `h` | float | required | Size (width, height, in points) |
| `text` | str | `""` | Text label inside shape |
| `fill_color` | tuple/str | `None` | RGB `(0-1)` or color name. `None` = no fill |
| `text_color` | tuple | `(255,255,255)` | RGB `(0-255)` for text |
| `font_size` | float | `10` | Font size in points |
| `font` | str | `"HelveticaNeue"` | Font family |
| `layer` | int | `0` | Layer index |
| `name` | str | `None` | Shape identifier (visible in OmniGraffle sidebar) |
| `rotation` | float | `None` | Rotation in degrees |
| `magnets` | bool | `True` | Add 16 connection snap points |
| `stroke` | bool | `False` | Draw border |
| `stroke_color` | tuple/str | `None` | Border color RGB `(0-1)` or name |
| `stroke_width` | float | `1.0` | Border thickness |
| `bold` | bool | `False` | Bold text |
| `fit_text` | bool | `False` | Auto-resize shape to fit text |

### add_text_label()

```python
add_text_label(x, y, text, font_size=10, text_color=(0,0,0), ...) → int
```

Convenience method for borderless/fillless text labels. Width is auto-estimated from text length.

### add_line()

```python
add_line(from_id=None, to_id=None, from_point=None, to_point=None, ...) → int
```

Add a line or connection between shapes.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `from_id` | int | `None` | Source shape ID (connected line) |
| `to_id` | int | `None` | Target shape ID (connected line) |
| `from_point` | tuple | `None` | `(x, y)` for unconnected start |
| `to_point` | tuple | `None` | `(x, y)` for unconnected end |
| `color` | tuple/str | `None` | RGB `(0-1)` or color name |
| `width` | float | `1.0` | Line width in points |
| `layer` | int | `0` | Layer index |
| `head_arrow` | str | `None` | `"FilledArrow"` for arrowhead |
| `tail_arrow` | str | `None` | `"FilledArrow"` for tail arrow |
| `dashed` | bool | `False` | Dashed line style |
| `name` | str | `None` | Line identifier |

### add_line_multi_point()

```python
add_line_multi_point(points, color=None, width=1.0, ...) → int
```

Add a multi-segment line. `points` is a list of `(x, y)` tuples.

### add_group()

```python
add_group(shape_ids, layer=0) → int
```

Group existing shapes. Removes them from main list and nests them under a group container.

### save()

```python
save(filepath) → str
```

Write the `.graffle` ZIP file to disk. Returns the filepath.

---

## create_network_diagram()

High-level convenience function for network-style diagrams.

```python
create_network_diagram(title, nodes, connections, layers=None) → GraffleBuilder
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `title` | str | Diagram title |
| `nodes` | list[dict] | Node definitions (see below) |
| `connections` | list[dict] | Connection definitions (see below) |
| `layers` | list[str] | Layer names (optional) |

**Node dict keys:** `name` (required), `x`, `y`, `w`, `h`, `color`, `text_color`, `font_size`, `layer`

**Connection dict keys:** `from_name` (required), `to_name` (required), `color`, `width`, `arrow`, `layer`

Returns a `GraffleBuilder` instance — call `.save()` to write the file.

---

## COLORS

Predefined color palette dictionary. Keys are color name strings, values are RGB tuples `(0-1)`.

Available colors: `blue`, `red`, `green`, `yellow`, `orange`, `purple`, `cyan`, `pink`, `brown`, `white`, `lightgray`, `darkgray`, `black`, `lightblue`, `lightgreen`, `lightcyan`, `lightpink`, `lightyellow`, `darkblue`, `darkgreen`, `darkred`

Use with any color parameter: `fill_color="blue"` or `fill_color=(0.3, 0.6, 0.9)`
