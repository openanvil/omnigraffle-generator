# RESUME — omnigraffle-generator

**Last updated:** 2026-08-24
**Repo:** `openanvil/omnigraffle-generator` — **PUBLIC** on GitHub (MIT)
**Branch:** `main` · last commit `b36a1b1` "Initial release"

---

## Status

**Shipped.** PR #1 (features) and PR #2 (review fixes) are both merged into `main` and pushed.
The working tree is clean and 20 tests pass. One maintainer decision remains open — see
[Open / not done](#open--not-done).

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

**5. Full code + security review (PR #2, `e284a27`)**
- **Privacy:** the regression guard added in PR #1 was itself a leak — it blacklisted real
  organisation and person names as string literals, republishing what PR #1 had just removed.
  Rewritten as a positive assertion (metadata is the neutral default or exactly what the caller
  passed); it now names nobody.
- **Security:** the converter parsed untrusted SVGs with `ET.parse`. Verified on Python 3.12 —
  XXE/external entities are *already* blocked by expat (no file disclosure or SSRF), but internal
  entity expansion is not: 343 bytes → 100,000 chars at 4 nesting levels, ×10 per further level.
  `safe_parse()` now refuses entity declarations in the prolog. A plain `<!DOCTYPE svg PUBLIC …>`
  with no entities still parses, so legacy Illustrator/Inkscape exports keep working.
- **Robustness:** sidecar read leaked a file handle and used the platform locale; malformed input
  raised raw `KeyError`/`ValueError`. Now an explicit-encoding context manager plus validation
  with actionable messages.
- Input-trust model documented in a README **Security** section.

## NEXT ACTION

**Nothing is pending.** Both PRs are merged; `main` is clean and verified. Pick up the roadmap
items below, or resolve the open history question.

**6. History rewrite (2026-08-24, force-pushed)**
`git filter-repo` replaced the pre-scrub blobs with their clean versions and rewrote every author
address to `12798883+arushai@users.noreply.github.com` (same GitHub account, so attribution is
preserved). Every blob in the rewritten history was scanned and is clean. The now-redundant scrub
commit became empty and was pruned, so history is 9 commits instead of 10; all SHAs changed.
Backups of the pre-rewrite repo (bundle + mirror) were taken and verified first.

## ⚠️ REMEDIATION IS INCOMPLETE — action required outside git

The force-push did **not** actually remove the exposure. Verified after pushing: the old content is
still served by GitHub at the old SHA, e.g.
`GET repos/openanvil/omnigraffle-generator/contents/docs/FORMAT.md?ref=b36a1b1` still returns the
pre-scrub file.

Two things keep the old objects alive, and neither can be fixed with git:

1. **Pull-request refs.** `refs/pull/1|2|3/head` pin the old commits. PRs cannot be deleted on
   GitHub — closing them does not drop the ref.
2. **A fork exists** (1 fork). Forks share object storage in the fork network and retain objects
   independently.

**To finish this, contact GitHub Support** and ask them to garbage-collect unreachable objects and
purge cached views for `openanvil/omnigraffle-generator`. That is the only supported way to remove
data reachable through PR refs and the fork network. Note the repo has been public since
2026-04-05 (7 stars, 1 fork), so assume the content may already have been copied — treat the
identifiers as disclosed and handle it as a disclosure question, not just a cleanup one.

## Open / not done
- `src/__init__.py` does not export anything from `svg_to_graffle` — CLI-only by design so far.
- `pytest` is not installed locally; tests run via their `__main__` blocks.
- No CI — `.github/` is empty. Wiring the two test files into a workflow would catch regressions
  in the privacy and security guards automatically.
- Roadmap remainder: embedded icons, circle/oval shapes, gradient fills, auto-layout, `.gstencil`.
