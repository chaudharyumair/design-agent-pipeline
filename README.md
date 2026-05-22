# Design Agent Pipeline

Tooling for building or upgrading product-specific design-agent skills so they work from real snapshots of the live product (not screenshots and guesses).

## What's in here

| File | Purpose |
|---|---|
| [`PLAYBOOK.md`](PLAYBOOK.md) | The full guided walkthrough. Drop into Claude and run interactively, or read top-to-bottom and execute manually. |
| [`scripts/01-snapshot-build.py`](scripts/01-snapshot-build.py) | Extracts data URIs, inlines CDN CSS, mirrors assets, rewrites paths, pretty-prints HTML. Turns a raw SingleFile capture into a pixel-faithful offline-renderable snapshot folder. |
| [`scripts/02-extract-template.py`](scripts/02-extract-template.py) | Extracts one component section from a snapshot as a verbatim, standalone HTML template. |
| [`scripts/03-audit-tokens.py`](scripts/03-audit-tokens.py) | Audits design tokens (Lead CTAs, border radius scale, fonts) against the snapshot's computed CSS so the brand-tokens doc reflects reality, not assumptions. |
| [`scripts/README.md`](scripts/README.md) | Quick start + customization for non-Bayut products. |

## Companion: the design-agent-creator skill

There's a separate `.skill` that wraps this playbook in an interactive, AskUserQuestion-driven flow. Drop it into Claude and say "build me a design agent for [product]" — it walks you through Phase 0 (Discovery) → Phase 7 (Verify) without you having to read 600 lines of markdown.

Look for `design-agent-creator.skill` in the DL Claude folder, or install via the Claude.ai skill upload UI.

## Companion: the canonical example

The Bayut KSA Strat SL design agent is the reference implementation built from this playbook. See:

- The skill itself: [`design-agent-bayut-ksa-strat.skill`](https://github.com/chaudharyumair/bayut-ksa-strat-snapshots-data) (lean upload, ~140 KB)
- The companion data repo: https://github.com/chaudharyumair/bayut-ksa-strat-snapshots-data (snapshots + verbatim templates, ~24 MB, hosted publicly)

Look at how its `SKILL.md` references the snapshot URLs, how `brand-tokens.md` documents the audited token scale, and how the verbatim section templates are structured. That's the target end state for any new product.

## Quick reference: full pipeline in 4 commands

```bash
# 1. Build snapshot from SingleFile capture
python scripts/01-snapshot-build.py \
    --input  ~/Downloads/Page.html \
    --output ./snapshots/<surface>/ \
    --origin https://www.<product>.com \
    --cdn-cache ~/.cache/design-agent-cdn

# 2. Extract a section as a verbatim template (run per section)
python scripts/02-extract-template.py \
    --snapshot ./snapshots/<surface>/index.html \
    --output   ./templates-verbatim/strat-<surface>-<section>.html \
    --selector '<div class="..." aria-label="...">' \
    --tag div \
    --title "<Product> — <Surface> <Section> — Extracted Template" \
    --assets-rel '../snapshots/<surface>/assets/'

# 3. Audit design tokens against the snapshot
python scripts/03-audit-tokens.py \
    --snapshots ./snapshots/home/index.html ./snapshots/lpv/index.html \
    --classes audit-classes.txt

# 4. Push snapshots to GitHub so the skill can WebFetch them
git init -b main && git add . && git commit -m "Initial" && \
  gh repo create <product>-snapshots-data --public --source=. --push
```

Then update the skill's `SKILL.md` with `SNAPSHOTS_BASE_URL = https://raw.githubusercontent.com/<USER>/<product>-snapshots-data/main` and repack.

See [`PLAYBOOK.md`](PLAYBOOK.md) for the guided version with AskUserQuestion checkpoints, decision trees, anti-patterns, and per-phase verification steps.

## Why this exists

When a PM says "add a home loan calculator to the DPV", a design agent that's built from screenshots and hand-claimed tokens will produce a prototype that drifts visually from production. Devs implementing it have to guess at the real markup. Edge cases slip in.

A design agent backed by a verbatim snapshot of the live page produces a prototype that renders identical to production — except for the change. Devs get unambiguous ground truth. PMs get pixel-faithful previews.

This pipeline gets you from "I have an existing design-agent skill" or "I have a product idea" to "I have a snapshot-augmented design agent that produces pixel-faithful prototypes" in a few hours per product.
