# Pipeline Scripts

Three reusable scripts for the design-agent snapshot pipeline. No third-party Python dependencies; just `python3` and `curl`.

See [DESIGN-AGENT-PIPELINE-PLAYBOOK.md](../../DESIGN-AGENT-PIPELINE-PLAYBOOK.md) at the repo root for the full guided walkthrough.

| Script | Phase | What it does |
|---|---|---|
| `01-snapshot-build.py` | Phase 3 | Builds a pixel-faithful snapshot folder from a SingleFile HTML capture. Extracts data: URIs, inlines lazy-loaded CDN CSS, mirrors remaining assets, rewrites paths, pretty-prints HTML. |
| `02-extract-template.py` | Phase 4 | Extracts one component section from a snapshot as a standalone verbatim template. Preserves DOM + all inlined CSS + body-wrapper ancestor context so it renders identical to live. |
| `03-audit-tokens.py` | Phase 5 | Reports computed CSS values (background, color, radius, height, font, etc.) for a list of element classes across one or more snapshots. Also prints a border-radius distribution so the design-system scale falls out naturally. |

## Quick start

```bash
# Capture: SingleFile extension saves to ~/Downloads/Page.html, move it:
mkdir -p /tmp/captures
mv ~/Downloads/Page.html /tmp/captures/bayut-lpv.html

# Phase 3 — build the snapshot folder
python 01-snapshot-build.py \
    --input  /tmp/captures/bayut-lpv.html \
    --output design-agent-bayut-ksa-strat/snapshots/lpv/ \
    --origin https://www.bayut.sa \
    --cdn-cache ~/.cache/design-agent-cdn

# Verify it renders:
open design-agent-bayut-ksa-strat/snapshots/lpv/index.html

# Phase 4 — extract a section as a verbatim template
python 02-extract-template.py \
    --snapshot design-agent-bayut-ksa-strat/snapshots/lpv/index.html \
    --output   design-agent-bayut-ksa-strat/templates/strat-lpv-pagination.html \
    --selector '<div class="f909e473 dca43059" role=navigation>' \
    --tag div \
    --title "Bayut KSA — LPV Pagination — Extracted Template" \
    --assets-rel '../snapshots/lpv/assets/'

# Phase 5 — audit tokens against the snapshot
cat > audit-classes.txt <<EOF
d6adc216   LPV listing card lead CTA base
e8075b27   LPV tinted variant override
a4f288ba   LPV listing card root
e0450598   Post a Listing button
EOF

python 03-audit-tokens.py \
    --snapshots design-agent-bayut-ksa-strat/snapshots/lpv/index.html \
    --classes   audit-classes.txt
```

## Customizing for a different product

The scripts are product-agnostic. Two things to know:

1. **REM base.** `03-audit-tokens.py` assumes `1rem = 10px` (Bayut/Dubizzle's `html { font-size: 62.5% }` convention). If your product uses a different base, edit `REM_BASE_PX` near the top of the script. Run the script once to see if the values look right; if `border-radius: 6.4px` keeps appearing where you expect 8px, your base is wrong.

2. **CDN origin.** Pass it via `--origin` to `01-snapshot-build.py`. The script fetches `data-href` CSS bundles and missing `/assets/` references from there.

That's all. Drop these scripts into any product's design-agent skill folder and they work.
