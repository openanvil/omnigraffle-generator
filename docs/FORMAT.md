# OmniGraffle `.graffle` Format — Deep Analysis Report

**Analyzed Files:** two real-world HPC network architecture diagrams produced in
OmniGraffle 7 (468 KB / 340 graphics and 413 KB / 260 graphics). The source files
are not redistributed here; all structural findings below are reproducible against
any comparable `.graffle` document.

**Content:** data-centre network architecture — compute, storage, Ethernet and
InfiniBand fabrics across 14 named layers.

---

## 1. File Container Structure

The `.graffle` file is a **ZIP archive** containing:

| File | Purpose |
|------|---------|
| `data.plist` | Apple **binary plist** containing the entire document model |
| `preview.jpeg` | Thumbnail preview image (2048×1366 px) |

The binary plist can be converted to XML using Python's `plistlib`. Once decoded, it's a clean, hierarchical dictionary structure.

---

## 2. Document-Level Keys (40+ keys)

### Essential Metadata
- `GraphDocumentVersion`: 16
- `FileType`: "zipped"
- `graffleDocumentFormatKey`: 3
- `Creator` / `Modifier`: Author strings
- `CreationDate` / `ModificationDate`: Timestamps
- `ApplicationVersion`: ["com.omnigroup.OmniGraffle7.MacAppStore", "205.45.15"]

### Document Settings
- `useMarginKey`, `marginWidthKey`, `UseEntirePage`
- `SmartDistanceGuidesActive`, `SmartAlignmentGuidesActive`
- `GuidesVisible`, `GuidesLocked`, `MagnetsVisible`
- `PageBreaks`, `ReadOnly`
- Export settings: `resolutionForPNGKey`, `exportQualityKey`, etc.

### Color Profiles
- `ColorProfiles`: Array of ICC profile data (sRGB + Apple Display P3)
- Each profile has a `space` hash key and raw `data` bytes

### Window/Print Info
- `WindowInfo`: Frame, zoom, sidebar, visible region
- `PrintInfo`: Paper size (A4 landscape), margins, orientation

---

## 3. Sheet Structure

Each document has a `Sheets` array. Your files have **1 sheet** with:

| Key | Value | Purpose |
|-----|-------|---------|
| `SheetTitle` | "Canvas 1" | Canvas name |
| `Layers` | 14 layers | Named layer stack |
| `GraphicsList` | 340 / 260 items | All shapes + lines |
| `BackgroundGraphic` | Special shape | Canvas background |
| `GridInfo` | ShowsGrid, spacing | Grid configuration |
| `LayoutInfo` | Engine settings | Auto-layout (neato, circo, twopi) |
| `Orientation` | 2 | Landscape |
| `HPages` / `VPages` | 2 / 2 | Print page tiling |
| `CanvasOrigin` | {0, 0} | Origin point |
| `DisplayScale` | "1.0000 cm = 1.0000 cm" | Scale string |

---

## 4. Layer Architecture

The analyzed diagrams use **14 named layers** — one per logical plane of the
network, so any single plane can be toggled on its own. A representative shape:

| Index | Name | Purpose |
|-------|------|---------|
| 0 | hardware | Physical server/storage boxes |
| 1 | storage VMs | Virtual machines on the storage appliance |
| 2 | IP addresses | IP address labels |
| 3 | user-net-2 | User network segment 2 |
| 4 | user-net-1 | User network segment 1 |
| 5 | mgmt-pxe | Management-server PXE boot network |
| 6 | wlm-net | Workload manager network |
| 7 | mgmt-ipmi | Management-server IPMI |
| 8 | storage-mgmt | Storage management network |
| 9 | admin-net | Site admin network |
| 10 | provisioning-ipmi | Provisioning IPMI network |
| 11 | provisioning-pxe | Provisioning PXE boot network |
| 12 | ethernet switches | Switch boxes |
| 13 | infiniband | InfiniBand fabric |

Each layer has: `Name`, `Lock` (bool), `Print` (bool), `View` (bool).

---

## 5. Graphic Classes

Only **3 classes** are used across both files:

### 5.1 ShapedGraphic (196 / 153 instances)

**All keys found:**
`Bounds`, `Class`, `FitText`, `Flow`, `FontInfo`, `ID`, `Layer`, `Magnets`, `Name`, `Rotation`, `Style`, `Text`, `TextRotation`, `Wrap`

**Shape types:** All are `DEFAULT/Rectangle` (no circles, ovals, etc.)

**Bounds format:** `{{x, y}, {width, height}}` as a string

**Style structure:**
```
Style:
  fill:
    Color: {r, g, b, space: "srgb"}   # or Draws: "NO"
  shadow:
    Draws: "NO"                        # most shadows disabled
  stroke:
    (usually absent for shapes)
```

**9 unique fill colors used** (mapped to network segments):
- Blue `(0.279, 0.635, 0.945)` — LNET nodes, GFX nodes
- Red `(1.011, 0.149, -0.023)` — Insight, alerts
- Yellow/Orange `(0.899, 0.727, 0.191)` — highlights
- Green `(0.5, 1.0, 0.5)` — active/ok
- Cyan `(0.75, 1.0, 1.0)` — switch VLANs
- Brown `(0.579, 0.322, -0.008)` — DRAC indicators
- White `(1.0, 1.0, 1.0)` — background shapes
- Light blue `(-0.073, 0.59, 1.001)` — network segments
- Pink `(1.0, 0.75, 0.75)` — warnings

**Text structure:**
```
Text:
  TextAlongPathGlyphAnchor: "center" | "left"
  Text: RTF data (bytes)
```

RTF format follows macOS Cocoa RTF:
```rtf
{\rtf1\ansi\ansicpg1252\cocoartf2761
\cocoatextscaling0\cocoaplatform0{\fonttbl\f0\fnil\fcharset0 HelveticaNeue;}
{\colortbl;\red255\green255\blue255;}
{\*\expandedcolortbl;;}
\pard\tx560...\pardirnatural\qc\partightenfactor0
\f0\fs16 \cf1 AIDE}
```

**FontInfo:** `{Color: {r,g,b} or {space,w}, Size: float}`

**Magnets:** 16-point magnet array for connection snapping (custom positions)

**Rotation:** 90.0 degrees (used for vertical labels on narrow boxes)

**Named shapes:** Used for important nodes: `VM1`, `VM2`, storage controllers,
switch ports, IP addresses — anything worth finding in OmniGraffle's sidebar

### 5.2 LineGraphic (144 / 106 instances)

**All keys found:**
`AllowLabelDrop`, `Class`, `ControlPoints`, `FontInfo`, `Head`, `ID`, `Layer`, `LogicalPath`, `Name`, `OrthogonalBarAutomatic`, `OrthogonalBarPoint`, `OrthogonalBarPosition`, `Points`, `Style`, `Tail`

**Connection model:**
```
Head: {ID: <target_shape_id>, Info: <magnet_index>}
Tail: {ID: <source_shape_id>, Position: <float>, Info: <magnet_index>}
```
- `Head`/`Tail` can be `None` for unconnected endpoints
- `Info` field maps to magnet index (-1 = auto)

**Points:** Array of `{x, y}` strings defining the path

**LogicalPath:** Explicit path elements:
```
elements: [
  {element: "MOVETO", point: "{x, y}"},
  {element: "LINETO", point: "{x, y}"}
]
```

**Stroke variations found:**
- Simple: `{Width: 2.0, Legacy: False}`
- Colored: `{Color: {r,g,b,space}, Legacy: False, Width: float}`
- Arrowed: `{HeadArrow: "FilledArrow", HeadScale: 0.5}`
- Dashed: `{GapRatio: 0.5, GapColor: {...}, Color: {...}}`
- Bezier: `{Bezier: True, LineType: 1, ControlPoints: [...]}`

**Arrow types used:** Only `FilledArrow` on Head (8 instances), no tail arrows

### 5.3 Group (1 instance, in "after" file only)

```
Group:
  ID: 683
  Layer: 1
  Graphics: [list of child ShapedGraphics]
  Style: {fill: {Draws: NO}, shadow: {Draws: NO}, stroke: {Draws: NO}}
```
Groups contain nested `Graphics` arrays with the same shape/line structures.

---

## 6. Feasibility Assessment for Skill Development

### What we CAN generate programmatically (HIGH confidence):

| Feature | Complexity | Notes |
|---------|-----------|-------|
| Document skeleton (metadata, settings) | Low | Template-based, copy from reference |
| Sheets with named layers | Low | Simple dict/array structure |
| Rectangle shapes with fills | Low | Bounds + Color + Class |
| Text labels (RTF) | Medium | Need RTF template generator |
| Simple straight lines | Low | Two-point paths |
| Connected lines (Head/Tail) | Medium | Need ID tracking for connections |
| Line colors and widths | Low | Style dict |
| Shape magnets | Low | Copy standard 16-point array |
| Named shapes | Low | Simple string key |
| Groups | Medium | Nested Graphics arrays |
| Rotation | Low | Single float key |
| Preview JPEG | Medium | Could use PIL to render or use placeholder |
| ZIP packaging | Low | Python zipfile module |
| Binary plist output | Low | Python plistlib handles this natively |

### What's TRICKY but possible:

| Feature | Complexity | Notes |
|---------|-----------|-------|
| Bezier curves with control points | High | Curve math needed |
| Orthogonal routing | High | Auto-routing algorithm |
| Dashed lines with gap colors | Medium | Needs NSKeyedArchiver binary data |
| Embedded ICC color profiles | Medium | Can copy from reference file |
| Auto-layout | N/A | OmniGraffle-only feature, skip |

### What we CANNOT do:

| Feature | Reason |
|---------|--------|
| Stencil references | Requires external `.gstencil` files |
| Smart/auto-layout recalculation | OmniGraffle runtime feature |
| Undo history | Not stored in file |
| Image fills | Binary image embedding complexity |

---

## 7. Recommended Skill Architecture

```
omnigraffle/
├── SKILL.md                    # Main instructions
├── scripts/
│   ├── graffle_builder.py      # Core plist assembler
│   ├── rtf_helper.py           # RTF text generator
│   └── package_graffle.py      # ZIP packager
├── references/
│   ├── format_reference.md     # Plist key documentation
│   └── color_profiles.bin      # Extracted ICC profiles
└── assets/
    └── template_plist.py       # Base document template
```

### Build approach:
1. Python `plistlib` for binary plist generation
2. Python `zipfile` for ZIP packaging
3. RTF template strings for text content
4. Coordinate system: origin top-left, units in points (1/72 inch)
5. ID management: auto-incrementing integer IDs for all graphics

---

## 8. What I Need From You to Build the Skill

1. **Confirm scope:** Network diagrams only, or general-purpose?
2. **Sample use cases:** What types of diagrams would you generate? (e.g., "I give you a list of servers and networks, you make the diagram")
3. **Text input format:** Would you provide data as JSON, YAML, plain text description?
4. **Additional .graffle samples:** If you have files with circles, images, or other shape types, those would help expand coverage.
5. **Priority features:** Which features matter most? (layers, colors, connections, labels, groups?)
