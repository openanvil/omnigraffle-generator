# OmniGraffle Generator

Generate native OmniGraffle `.graffle` files programmatically — no macOS or OmniGraffle installation required.

Built as a [Claude Skill](https://docs.anthropic.com/) and also usable as a standalone Python library.

## What It Does

- Generates `.graffle` files that open natively in OmniGraffle 7+ (macOS & iOS)
- Supports: rectangles, text labels, colored fills, named layers, line connections, arrows, groups, rotation
- Zero dependencies beyond Python 3.8+ standard library (PIL optional for preview images)
- Two APIs: low-level builder for full control, high-level helper for quick network diagrams

## Quick Start

### As a Python Library

```python
from src.graffle_builder import GraffleBuilder

b = GraffleBuilder(title="My Network", creator="Your Name")

server = b.add_shape(100, 100, 120, 40, text="Web Server",
                     fill_color="blue", name="web-1")
db = b.add_shape(100, 250, 120, 40, text="Database",
                 fill_color="green", name="db-1")

b.add_line(from_id=server, to_id=db, color="blue",
           width=2.0, head_arrow="FilledArrow")

b.save("my_diagram.graffle")
```

### As a Claude Skill

Copy `SKILL.md` and the `src/` directory to your Claude skill path. Claude will automatically use the skill when you ask it to generate OmniGraffle diagrams.

### High-Level Network Diagram

```python
from src.graffle_builder import create_network_diagram

builder = create_network_diagram(
    title="Data Center",
    layers=["servers", "switches", "storage"],
    nodes=[
        {"name": "Web-1", "x": 100, "y": 50, "color": "blue"},
        {"name": "Web-2", "x": 250, "y": 50, "color": "blue"},
        {"name": "LB",    "x": 175, "y": 150, "w": 140, "color": "green"},
        {"name": "DB",    "x": 175, "y": 250, "color": "red", "layer": 2},
    ],
    connections=[
        {"from_name": "Web-1", "to_name": "LB", "color": "yellow", "width": 2},
        {"from_name": "Web-2", "to_name": "LB", "color": "yellow", "width": 2},
        {"from_name": "LB", "to_name": "DB", "arrow": True, "width": 2},
    ],
)
builder.save("datacenter.graffle")
```

## API Reference

See [docs/API.md](docs/API.md) for full documentation.

### Available Colors

Use color names or RGB tuples `(0.0-1.0)`:

`blue` `red` `green` `yellow` `orange` `purple` `cyan` `pink` `brown`
`white` `lightgray` `darkgray` `black` `lightblue` `lightgreen` `lightcyan`
`lightpink` `lightyellow` `darkblue` `darkgreen` `darkred`

## File Format

OmniGraffle `.graffle` files are ZIP archives containing:

| File | Format | Purpose |
|------|--------|---------|
| `data.plist` | Apple Binary Plist | Document model (shapes, lines, layers, styles) |
| `preview.jpeg` | JPEG | Thumbnail preview |

This library uses Python's built-in `plistlib` and `zipfile` modules — no external tools needed.

## Examples

See the [`examples/`](examples/) directory:

- `basic_diagram.py` — Simple shapes and connections
- `network_architecture.py` — HPC/data center network diagram
- `multi_layer.py` — Working with multiple named layers

## Project Structure

```
omnigraffle-generator/
├── SKILL.md                 # Claude Skill definition
├── src/
│   ├── graffle_builder.py   # Core builder module
│   └── rtf_helper.py        # RTF text generation
├── examples/
│   ├── basic_diagram.py
│   ├── network_architecture.py
│   └── multi_layer.py
├── docs/
│   ├── API.md               # Full API reference
│   └── FORMAT.md            # .graffle format documentation
├── assets/
│   └── icons/               # (future) embedded icon library
└── tests/
    └── test_builder.py
```

## Roadmap

- [x] Core shape and line generation
- [x] Named layers with correct ordering
- [x] RTF text with fonts, sizes, colors
- [x] Connected lines with arrows
- [x] Groups
- [x] Rotation
- [ ] Embedded PNG/SVG icons (server, switch, router, rack)
- [ ] Circle/oval shapes
- [ ] Gradient fills
- [ ] Auto-layout algorithms
- [ ] `.gstencil` stencil file generation

## How It Was Built

This library was built by reverse-engineering the OmniGraffle 7 `.graffle` file format from real-world network architecture diagrams. The format analysis and initial code generation were done collaboratively with [Claude](https://claude.ai) (Anthropic).

See [docs/FORMAT.md](docs/FORMAT.md) for the complete format specification.

## Contributing

Contributions welcome! If you have `.graffle` files with features not yet supported (circles, images, gradients), opening an issue with the file attached helps us expand coverage.

## License

MIT License — see [LICENSE](LICENSE).

## Credits

Created by [Irfan Tamboli](https://github.com/irfantamboli) under the [OpenAnvil](https://github.com/openanvil) organization.

Built with insights from:
- OmniGraffle 7 by [The Omni Group](https://www.omnigroup.com/omnigraffle)
- [`omnigraffle-stencil`](https://github.com/m-radzikowski/omnigraffle-stencil) by Maciej Radzikowski
- [`graffle2svg`](https://github.com/axilleas/graffle2svg)
