# RESUME — omnigraffle-generator

**Last updated:** 2026-08-24
**Repo:** `openanvil/omnigraffle-generator` — **PUBLIC** on GitHub (MIT)
**Branch:** `main` · last commit `b36a1b1` "Initial release"

---

## Status

Feature work is **complete and verified but UNCOMMITTED**. Nothing has been pushed since the
initial release. The working tree adds orthogonal connectors to the builder plus a new
SVG → `.graffle` converter, and scrubs client identifiers out of a public repo.

## Done

**1. Builder upgrades — `src/graffle_builder.py`**
- `add_line(..., orthogonal=True, hop="round"|"square", from_side=…, to_side=…)`
  — right-angle routing (`stroke.LineType = 2`), line-hops at crossings, and ends pinned to a
  specific edge magnet via `SIDE_INFO16`.
- `save(path, z_order="back_first")` / `build_plist(z_order=…)` — reverses layers and graphics so
  content authored back-to-front renders correctly.
- `MagnetsVisible: "NO"` — magnets stay functional, the pink dots stay hidden.

**2. New converter — `src/svg_to_graffle.py` (CLI, ~700 lines)**
One canvas per input SVG; SVG layer groups become togglable OmniGraffle layers; every
`rect`/`line`/`text` stays a native editable object. Includes label-merge (text inside an opaque
box ≤130 pt becomes that box's own multi-line RTF label), Unicode-safe Cocoa RTF, `fix_z_order()`,
and connectors from a `<basename>.connections.json` sidecar matched by `id="cbox:NAME"`.

**3. Client-identifier scrub (the reason nothing was committed earlier)**
This is a *public* repo, and `docs/FORMAT.md` had already leaked client detail in the initial
release; the uncommitted converter would have added more. Now removed:
- `docs/FORMAT.md` — source filenames, a named third-party author, the client/vendor/site names,
  and the real 14-layer network segmentation table (generalized, technical value kept).
- `src/svg_to_graffle.py` — client names out of the module docstring; `creator` now defaults to
  `"omnigraffle-generator"` and `DocumentVersionLabel` to `"v<version>"`, both overridable via
  `--creator` / `--doc-label` (configuration, not hard-coded values).
- `examples/network_architecture.py` — vendor model numbers → generic node names.
- `tests/test_svg_to_graffle.py::test_document_metadata_is_generic` is the **regression guard**;
  it fails if any of those identifiers reappear in generated output. It is the only place those
  strings still legitimately appear.

**4. Docs + tests**
- `SKILL.md` — "Native-quality conventions" (5 rules; z-order-is-front-first is the big one) + the
  SVG converter workflow.
- `README.md` + `docs/API.md` — new line options, `z_order`, converter CLI/sidecar reference,
  test instructions, updated project tree and roadmap.
- **18 tests, all passing** — 11 in `tests/test_builder.py` (4 new), 7 in the new
  `tests/test_svg_to_graffle.py`.

## Verified

```bash
python3 tests/test_builder.py          # 11 PASS
python3 tests/test_svg_to_graffle.py   #  7 PASS
```
All three `examples/*.py` run clean. The CLI was smoke-tested end-to-end: the generated binary
plist has layers front-first (`title` at index 0, background last), and the sidecar connector comes
back connected + orthogonal (`Tail`/`Head` IDs set, `LineType: 2`, `hopType: 1`, side magnet Info).

## NEXT ACTION

**Review the working tree, then commit and push.** Suggested split:

1. `fix: remove client identifiers from public repo` — `docs/FORMAT.md`,
   `examples/network_architecture.py`, README provenance note.
2. `feat: orthogonal connectors, line-hops, edge pinning, z_order control` — `graffle_builder.py`
   + its tests.
3. `feat: SVG -> multi-canvas .graffle converter` — `svg_to_graffle.py` + its tests.
4. `docs: SKILL.md conventions, API + README updates`.

Note the leak in `docs/FORMAT.md` was **public since 2026-04-05** — the commit removes it going
forward, but it stays in git history. Decide whether history rewriting is warranted.

## Open / not done

- `src/__init__.py` does not export anything from `svg_to_graffle` — CLI-only by design so far.
- `pytest` is not installed locally; tests run via their `__main__` blocks.
- No CI — `.github/` is empty.
- Roadmap remainder: embedded icons, circle/oval shapes, gradient fills, auto-layout, `.gstencil`.
