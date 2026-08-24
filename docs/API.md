# API Reference

> **Z-order runs front-first.** OmniGraffle paints layer index `0` — and the first graphic within
> a layer — at the **front**, the reverse of SVG/painter order. Backgrounds and frames must be the
> **last** layer, or they cover everything. Either add front content first, or build back-to-front
> and pass `save(z_order="back_first")`. See [`save()`](#save).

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
| `layer` | int/str | `0` | Layer index, or a layer name added via `add_layer()` |
| `shape` | str | `None` | Geometry name (see [SHAPES](#shapes)). `None` omits the key → Rectangle |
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
| `layer` | int/str | `0` | Layer index, or a layer name |
| `head_arrow` | str | `None` | `"FilledArrow"` for arrowhead |
| `tail_arrow` | str | `None` | `"FilledArrow"` for tail arrow |
| `dashed` | bool | `False` | Dashed line style |
| `name` | str | `None` | Line identifier |
| `orthogonal` | bool | `False` | Right-angle routing instead of a straight line |
| `hop` | str | `None` | Line-hop where connectors cross: `"round"` or `"square"` |
| `from_side` | str | `None` | Pin the tail to an edge: `"top"`/`"bottom"`/`"left"`/`"right"` |
| `to_side` | str | `None` | Pin the head to an edge: `"top"`/`"bottom"`/`"left"`/`"right"` |

Pass `from_id`/`to_id` to make a **connected** line — it snaps to the shape's magnets and follows
the shape when it moves. Adding `orthogonal=True` gives the right-angle routing expected in network
and flow diagrams; `hop="round"` makes crossing connectors hop rather than overlap.

```python
b.add_line(from_id=client, to_id=firewall,
           from_side="bottom", to_side="top",
           orthogonal=True, hop="round",
           color="blue", width=2, head_arrow="FilledArrow")
```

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
save(filepath, z_order="front_first")
```

Write the `.graffle` ZIP file to disk.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `filepath` | str | required | Output path (should end in `.graffle`) |
| `z_order` | str | `"front_first"` | How your call order maps to depth (see below) |

- `"front_first"` — you added the **front** layer/shape first. This is OmniGraffle's native
  convention: layer `0` and the first graphic in a layer render frontmost.
- `"back_first"` — you added things **back-to-front** (intuitive painter order, e.g. when mirroring
  an SVG). The builder reverses layers and graphics so OmniGraffle renders them the way you drew them.

```python
b.add_layer("background")   # drawn first, meant to be behind
b.add_layer("boxes")
b.add_layer("title")        # drawn last, meant to be in front
b.save("out.graffle", z_order="back_first")
```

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

An unrecognised name raises `ValueError` listing the valid names. It used to fall back silently to
blue (or darkgray for strokes and lines), so a typo produced a wrong-coloured diagram with no
indication anything was wrong.

---

## SHAPES

```python
SHAPES = ("Rectangle", "Circle", "RoundRect", "Octagon", "Star")
```

Passed to `add_shape(shape=…)` and written to the graphic's `Shape` key. Omitting `shape` omits the
key entirely, which OmniGraffle renders as a Rectangle — so documents written before this option
existed are unaffected.

```python
b.add_shape(0, 0, 60, 60, text="node", shape="Circle", fill_color="blue")
```

The value is passed through verbatim, so any geometry name OmniGraffle understands works. `SHAPES`
is the set confirmed present in real OmniGraffle documents, not an exhaustive enumeration.

---

## Layers

`add_layer(name)` returns an index, and any `layer=` parameter accepts either that index or the
layer's name:

```python
b.add_layer("hardware")
b.add_layer("network")
b.add_shape(0, 0, 50, 50, layer="network")   # same as layer=1
```

An unknown name or an out-of-range index raises `ValueError`. Previously a name was written into
the file verbatim, producing a string where OmniGraffle expects an integer.

---

## svg_to_graffle — SVG → multi-canvas `.graffle`

For large layered diagrams (rack elevations, multi-plane network maps), author **one SVG per
canvas** and convert. Every `rect`/`line`/`text` becomes a native editable OmniGraffle object; SVG
layer groups become togglable OmniGraffle layers.

```bash
python3 omnigraffle_generator/svg_to_graffle.py rack.svg network.svg \
    --titles "1. Rack Elevation,2. Network Connectivity" \
    --output diagram.graffle --version 1.1
```

| Flag | Default | Description |
|------|---------|-------------|
| `svgs` | required | One or more input SVGs — one canvas each |
| `--output` | required | Output `.graffle` path. Refuses to overwrite an existing file |
| `--titles` | from filenames | Comma-separated canvas titles |
| `--version` | `"1.0"` | Document version string |
| `--creator` | `"omnigraffle-generator"` | `Creator`/`Modifier` metadata |
| `--doc-label` | `"v<version>"` | OmniGraffle's `DocumentVersionLabel` |
| `--debug` | off | Per-layer box/label/text counts |

### Authoring the SVG

- One layer per plane: `<g inkscape:groupmode="layer" id="L0_bg" inkscape:label="Background"> … </g>`
- Emit layers **back-first** (background first, title last). `fix_z_order()` flips them into
  OmniGraffle's front-first order, so the SVG preview matches what OmniGraffle renders.
- Mark any box that takes a connector with `id="cbox:NAME"`.
- Text that falls inside an opaque box (≤130 pt tall) is merged into that box as a native
  multi-line label, so labels never hide behind a fill. Other text stays a standalone graphic.

### Connectors sidecar

Put connectors in `<same-basename>.connections.json`:

```json
{ "lineLayer": "L2_links",
  "connections": [
    {"from": "client", "fromSide": "bottom", "to": "firewall", "toSide": "top",
     "color": "#2563eb", "width": 2, "dashed": false, "arrow": true, "hop": true}
  ] }
```

Boxes are matched by their `cbox:NAME` id. Draw matching preview elbows in the SVG with
`data-preview="1"` — they're skipped during conversion, so the SVG/PNG preview shows the route
while OmniGraffle draws the real connected orthogonal line.

### Key functions

| Function | Purpose |
|----------|---------|
| `parse_svg(path, debug=False)` | → `(canvas_w, canvas_h, layers, graphics, named_boxes)` |
| `fix_z_order(layers, graphics)` | SVG back-first → OmniGraffle front-first |
| `add_connections(graphics, layers, named, spec)` | Append sidecar connectors; returns count added |
| `build_sheet(title, uid, cw, ch, layers, graphics)` | One canvas dict |
| `build_document(sheets, version, creator=…, doc_label=…)` | Full plist document |
| `parse_color(value)` | Hex (3/6-digit) or named → RGB `(0-1)`, or `None` for no fill |
