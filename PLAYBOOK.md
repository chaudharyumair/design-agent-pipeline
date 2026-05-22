# Design Agent Pipeline — Porting & Upgrade Playbook

> **A guided walkthrough for upgrading existing product-specific design-agent skills (or building new ones) so the agent works from real snapshots of the live product, not screenshots and guesses.**
>
> **How to use this:** drop this file into Claude and say "run this playbook for [product]". Claude will read the playbook, ask you the questions it needs answered, and walk you through each phase. You can also read top-to-bottom and execute manually — both modes are supported.
>
> **Bundled scripts:** see [`design-agent-pipeline/scripts/`](design-agent-pipeline/scripts/) for the three reusable Python scripts referenced throughout (`01-snapshot-build.py`, `02-extract-template.py`, `03-audit-tokens.py`). No third-party dependencies; just `python3` and `curl`.

---

## What this playbook produces

After running this playbook on a product, the product's design-agent skill will have:

1. **`snapshots/<surface>/index.html`** — pixel-faithful, fully offline-renderable, full-page captures of each key surface (home, listing page, detail page, etc.)
2. **`templates/strat-<surface>.html` + per-section `templates/strat-<surface>-<section>.html`** — drop-into-prototype templates with the original DOM and all CSS inlined (so prototypes render identical to live)
3. **`references/brand-tokens.md`** — design tokens AUDITED against the snapshots, not hand-claimed
4. **`SKILL.md`** rules that teach the agent to (a) prefer the right template for the situation, (b) ask the PM clarifying questions when the screen reference is missing, (c) preserve visual fidelity for existing-surface modifications

The agent's resulting behaviour: when the PM says "redesign the LPV filter bar," the agent reads the LPV snapshot, picks the verbatim LPV-filters template, modifies it in place, and ships an HTML prototype that renders identical to live — except for the modification. Devs implementing the prototype now have unambiguous ground truth.

---

## The problem this playbook solves

Design-agent skills are typically built like this:

1. Designer hand-writes brand tokens by inspecting screenshots
2. Designer hand-writes semantic component templates with their best guess at the markup
3. SKILL.md tells the agent to compose prototypes from those templates

That works fine for greenfield exploration. But the bulk of real PM requests are **modifications to existing surfaces**: "add a filter chip," "redesign the listing card on LPV," "change the agent sidebar layout on DPV." When the agent's templates only approximate the live page, the prototype it produces drifts from production. Devs receive a spec that looks like the product but isn't pixel-faithful. Edge cases are missed. Visual regressions slip in.

This playbook fixes that by giving the agent **two parallel artifact sets**:

| Artifact | Format | When the agent uses it |
|---|---|---|
| **Hand-written semantic templates** (existing approach, kept) | Small files, semantic class names, brand tokens, easy to compose | Greenfield prototypes — PM is designing something NEW |
| **Snapshot-extracted verbatim templates** (this playbook adds) | Large files, original Next.js / React hashed classes, ALL inlined CSS, renders identical to live | Modifications to existing surfaces — PM is changing what's live |

Plus a **page snapshot** per surface (the full live page, offline-renderable) for the agent to read as ground truth.

---

## Decision: upgrade or start fresh?

This playbook works for both. Pick the right entry point:

| Situation | Entry phase |
|---|---|
| You have an existing design-agent skill (e.g., `design-agent-bayut-ksa-strat`, `design-agent-zameen`) and want to add snapshot support | Phase 0 → Phase 2 (skip Phase 1's "build the skill from scratch") |
| You're building a new design agent for a product that doesn't have one yet (e.g., OLX PK, Hatla2ee) | Phase 1 first (scaffold the skill folder), then continue normally |
| You want to apply this approach to a new SURFACE inside a skill you already upgraded (e.g., add Agent Detail snapshot to a skill that already has Home/LPV/DPV) | Phase 2 only — capture + process + extract + update SKILL.md |

---

## Phase 0 — Discovery (Claude: ask the user these questions)

Before touching any files, get clarity. If running this playbook through Claude, Claude should ask the following with `AskUserQuestion`:

### Q0.1 — Which product?
*Asks*: "Which product is this design agent for? Bayut (KSA/EG/etc), Dubizzle, Zameen, OLX, Hatla2ee, or other?"
*Why*: Determines the CDN origin, the folder structure conventions, the brand-tokens starting point, and whether this is a port-from-existing or build-new.

### Q0.2 — Is there an existing skill to upgrade?
*Asks*: "Do you have an existing `.skill` file for this product, or are we building from scratch?"
*Why*: Determines whether we start from Phase 1 (scaffold) or Phase 2 (process snapshots into the existing skill).

### Q0.3 — Which surfaces will we capture?
*Asks (multi-select)*: "Which surfaces do you want to capture today? Home / LPV (search results) / DPV (property/item detail) / Agent or Seller directory / Agent or Seller detail / Other (specify)"
*Why*: Determines how many SingleFile captures the user needs to provide. Capture each one before starting; the pipeline assumes the HTML files are on disk.

### Q0.4 — What's the product's CDN origin?
*Asks*: "What's the production URL of the product? Examples: `https://www.bayut.sa`, `https://www.zameen.com`, `https://www.olx.com.pk`."
*Why*: The pipeline fetches lazy-loaded CSS bundles + missing icon/image assets from this origin. Required.

### Q0.5 — What font-size is set on `html`?
*Asks*: "Open the live product in a browser, devtools → Elements → `<html>` → Computed → font-size. What's the value?" Pre-fill the common cases: 10px (62.5% base), 16px (default), 14px, other.
*Why*: This determines the rem→px conversion. If `1rem = 10px` (Bayut/Dubizzle convention), `border-radius: 0.4rem` means 4px. If `1rem = 16px` (default), the same value means 6.4px. Mis-reading this is the #1 source of audit errors. Edit `REM_BASE_PX` in `03-audit-tokens.py` accordingly.

After Q0.5, Claude announces the plan: "I'll process N captures into snapshots, extract M section templates per surface, audit your design tokens, and update SKILL.md. About 30-90 min depending on number of surfaces. Ready to go?"

---

## Phase 1 — Scaffold the skill (only if building new)

Skip this phase if upgrading an existing skill.

Create the standard folder structure inside a new directory `<product>-design-agent/`:

```
<product>-design-agent/
├── SKILL.md
├── references/
│   ├── brand-tokens.md
│   ├── component-inventory.md
│   ├── page-anatomy.md
│   ├── html-prototype-protocol.md
│   ├── anti-patterns.md
│   ├── pm-conversation-protocol.md
│   └── jira-comment-protocol.md
├── snapshots/          ← top-level, parallel to references/templates
│   └── INDEX.md
├── templates/
│   └── README.md
└── screenshots/
    └── README.md
```

For each `.md` file in `references/`, start from the equivalent file in an existing well-structured skill (e.g., `design-agent-bayut-ksa-strat`) and adapt the content for your product. Don't write from scratch — the structure has been validated across multiple products.

---

## Phase 2 — Capture pages with SingleFile

### Step 2.1 — Install SingleFile

The SingleFile browser extension is the only reliable way to get a complete, offline HTML capture of a modern SPA. It walks the live DOM, inlines styles, base64-encodes images and fonts, and produces one `.html` file.

- Chrome / Edge: install [SingleFile from the Chrome Web Store](https://chromewebstore.google.com/detail/singlefile/mpiodijhokgodhhofbcjdecpffjipkle)
- Firefox: same name on Firefox Add-ons

### Step 2.2 — Capture each surface

For each surface from Q0.3:

1. Navigate to the live page (logged out, default state preferred — capture logged-in or alt states separately if needed)
2. Wait for the page to fully render (lazy-loaded carousels, below-the-fold widgets)
3. Click SingleFile extension → "Save page"
4. File saves to `~/Downloads/<page title>.html`

**Capture conventions:**
- One capture per surface variant (don't try to combine home-EN and home-AR — make them separate snapshots later if needed)
- Capture from a real production URL, not localhost or staging
- Don't scroll-load endless feeds — let the default initial paint render

### Step 2.3 — Move captures to a known directory

```
mkdir -p /tmp/captures
mv ~/Downloads/<page>.html /tmp/captures/<product>-<surface>.html
# e.g.
mv ~/Downloads/Property\ for\ Sale.html /tmp/captures/bayut-lpv.html
```

Claude checkpoint: "I have N captures ready at /tmp/captures/. Ready to process them?"

---

## Phase 3 — Process snapshots (run the pipeline)

For each capture, run `01-snapshot-build.py`:

```bash
python design-agent-pipeline/scripts/01-snapshot-build.py \
    --input  /tmp/captures/bayut-lpv.html \
    --output <product>-design-agent/snapshots/lpv/ \
    --origin https://www.bayut.sa \
    --cdn-cache ~/.cache/design-agent-cdn
```

What this does (described top-to-bottom in the script header):
1. Extracts every base64 + URL-encoded `data:` URI from inlined `<style>` blocks → external files in `snapshots/lpv/assets/`. Deduplicates by SHA1.
2. Finds lazy-loaded CSS bundles via `data-href=/assets/*.css`, fetches each from `--origin`, inlines as `<style>` blocks before `<body>`. (Without this, below-the-fold widgets render unstyled when you open the snapshot standalone.)
3. Mirrors remaining `/assets/<file>` references (icons, fonts, images) into `snapshots/lpv/assets/cdn/`, reusing `--cdn-cache` hits.
4. Rewrites `/assets/<file>` → `assets/cdn/<file>` so paths resolve when opened directly.
5. Pretty-prints the HTML.

Typical result for a Bayut-scale page:
```
[1/5] Extracting data: URIs to external files...
      Extracted 96 unique assets (skipped 0)
[2/5] Inlining lazy-loaded CDN CSS bundles...
      Inlined 6 CSS bundle(s)
[3/5] Mirroring remaining /assets/ references...
      51 visual refs: 0 reused from cache, 51 newly fetched, 0 failed
[4/5] Rewriting /assets/<file> → assets/cdn/<file>...
[5/5] Pretty-printing HTML...

✓ Snapshot built: snapshots/lpv/index.html
  HTML:   1.4 MB
  Assets: 9.1 MB (96 unique inline + 51 CDN)
```

### Step 3.1 — Verify each snapshot renders

```bash
open <product>-design-agent/snapshots/lpv/index.html
```

The page should render identical to live, in your browser, with all CSS / fonts / icons present. If anything looks unstyled, find the missing CDN ref (devtools network tab → look for 404s), add it to `--origin` or check the cache. The cache is shared across pages, so subsequent surfaces in the same product run get most of their assets for free.

### Step 3.2 — Update `snapshots/INDEX.md`

For each processed surface, add a row to the catalog:

```markdown
| Surface | Path | URL captured |
|---|---|---|
| Home (EN) | `home/index.html` | `https://www.bayut.sa/en/` |
| LPV — Properties for Sale, KSA (EN) | `lpv/index.html` | `https://www.bayut.sa/en/for-sale/properties/ksa/` |
| DPV — Sample office listing (EN) | `dpv/index.html` | `https://www.bayut.sa/en/property/details-XXXXX.html` |
```

Claude checkpoint: "All N snapshots built and rendering correctly. Move on to extracting component templates?"

---

## Phase 4 — Extract reusable component templates

Per surface, identify the sections worth templating. Use this checklist as a starting point and ask the PM which they want extracted (Claude: use `AskUserQuestion` with `multiSelect: true`).

### Q4.1 — Which sections of this surface to extract as templates?

For each surface, present a multi-select question with sensible defaults:

**For Home / Landing pages:**
- Top utility bar (above main nav)
- Main navigation
- Hero (often includes search widget)
- Each major content section (value-prop strips, feature cards, banners, carousels, popular searches widget, blog cards, featured agencies/dealers, SEO links)
- Footer

**For Listing / Search Results pages:**
- Top filter bar (dropdowns)
- Quick filters / sort row
- Location node links (above results)
- Single listing card (the primary repeating unit)
- Right sidebar SEO / Recommended Searches
- Pagination
- Bottom SEO link grid

**For Detail pages:**
- Photo gallery
- Price + share/save row
- Title + breadcrumb + specs block
- Description with Read More
- Property/item info table
- Features / Amenities grid
- Verification info (REGA for Bayut KSA, regulatory for other markets)
- Map / Location-nearby section
- Sticky agent / seller sidebar (the lead-gen card)
- Similar items carousel
- Bottom SEO

**For Agent / Seller pages:**
- Agent profile header
- About / Bio block
- Active listings (uses the listing-card template from LPV)
- Right sidebar (Agency info, About box)

**Skip sections that:** are already covered by an existing semantic template AND don't need pixel fidelity. Note: even if a semantic template exists, extracting the verbatim version is often valuable for existing-surface modifications.

### Step 4.2 — For each selected section, identify the wrapper selector

In the browser, with the snapshot open:
1. Right-click the section → "Inspect"
2. In devtools, hover the parent elements until the highlighted box matches exactly the section you want (no more, no less)
3. That element's opening tag — copy it verbatim (the whole `<div class="..." aria-label="..." ...>` string)
4. That's your `--selector` for the extractor

### Step 4.3 — Run the extractor

```bash
python design-agent-pipeline/scripts/02-extract-template.py \
    --snapshot <product>-design-agent/snapshots/lpv/index.html \
    --output   <product>-design-agent/templates/strat-lpv-pagination.html \
    --selector '<div class="f909e473 dca43059" role=navigation>' \
    --tag      div \
    --title    "Bayut KSA — LPV Pagination — Extracted Template" \
    --assets-rel '../snapshots/lpv/assets/'
```

For `<li>` cards (no closing tag), pass `--tag li` — the extractor slices to the next sibling `<li` or parent `</ul>`.

Repeat for each section.

### Step 4.4 — Also save the full-surface assembly

For each surface, produce a `templates/strat-<surface>.html` that's a copy of the snapshot's `index.html` with asset paths rewritten:

```bash
# Quick one-liner:
python -c "
import re
with open('snapshots/lpv/index.html') as f: h = f.read()
h = re.sub(r'([\"\\\'\\(=\\s])assets/', r'\\1../snapshots/lpv/assets/', h)
intro = '<!--\n  Full LPV assembly — starting point for whole-page prototypes.\n  Renders identical to live. Modify in place.\n-->\n'
h = h.replace('<title>', intro + '<title>', 1)
with open('templates/strat-lpv.html', 'w') as f: f.write(h)
"
```

### Step 4.5 — Update `templates/README.md`

Add the new templates to the README in a clearly labeled section (separate "hand-written semantic" vs "snapshot-extracted verbatim"). See the [Bayut KSA skill's README](#templates-readme-template) for a working example structure.

Claude checkpoint: "Extracted N section templates and the full assembly for each surface. Move on to auditing design tokens?"

---

## Phase 5 — Audit design tokens against the snapshots

This is the highest-value phase. Whatever the existing `brand-tokens.md` claims, verify it against the live snapshots' computed CSS.

### Step 5.1 — Build a class-token audit list

For each surface, identify the 8-15 most important element classes (Lead CTAs, primary buttons, cards, filter dropdowns, badges, pagination tiles, status pills). Put them in a text file, one per line:

```
# audit-classes.txt
d6adc216      LPV listing card lead CTA base (Email/Call)
c2b72779      LPV Call modifier
e8075b27      LPV tinted variant override
e0450598      Post a Listing nav button
a4f288ba      LPV listing card <article> root
bd066911      LPV main filter form wrapper
fb5f6f7a      LPV Location pills wrapper
b5f208bc      Utility nav root
```

To find class names: open the snapshot in browser → devtools → find the element → copy its `class=` value → pick the distinctive token (avoid generic utility classes like `ec122524` that appear everywhere).

### Step 5.2 — Run the auditor

```bash
python design-agent-pipeline/scripts/03-audit-tokens.py \
    --snapshots <product>-design-agent/snapshots/home/index.html \
                <product>-design-agent/snapshots/lpv/index.html \
                <product>-design-agent/snapshots/dpv/index.html \
    --classes audit-classes.txt
```

Output looks like:
```
.d6adc216  LPV listing card lead CTA base (Email/Call)
    background-color    #006169
    color               #fff
    border-radius       4px
    border              1px solid #006169
    height              40px
    font-size           12px
    font-weight         700
    text-transform      uppercase
```

This is **ground truth** — these are the computed values the live page uses.

The script also prints a border-radius distribution across both snapshots — your **radius scale** falls out naturally:
```
=== border-radius distribution (top 15) ===
   911  8px
   455  4px
   235  50%
    82  12px
    78  10px
    68  6px
    44  16px
    14  8px 8px 0 0
    12  8px 0 0 8px
```

The dominant 5 values (4 / 6 / 8 / 12 / 16 plus circle 50%) are your scale. Selective corner-rounding patterns (`8px 8px 0 0`, `8px 0 0 8px`) are explicit and should be documented as named variants.

### Step 5.3 — Compare output vs. existing `brand-tokens.md`

For each class you audited, ask: *Does the existing token table claim these values?*

Common findings (from real-world Bayut audit, 2026-05-22):

| Existing claim | Audited reality | Action |
|---|---|---|
| "Lead CTAs use `#e5eff0` bg" | **Two variants exist**: solid (`#006169` bg + white text) and tinted (`#e5eff0` bg + teal text), depending on context | Add a CTA variant matrix to the docs |
| "Lead CTA radius = 8px" | **4px** (verified `border-radius: 0.4rem`) | Correct the token |
| "Lead CTA font = 14px" | **12px UPPERCASE** | Correct the token + add the text-transform that was missing entirely |
| "Listing card radius = 8px" | **`8px 8px 0 0`** (top corners only) | Document selective corner rounding |
| "Post a Listing weight = 400" | **600** | Correct |

### Step 5.4 — Update `brand-tokens.md` intelligently

Don't just patch the wrong values — restructure the docs to teach the agent the WHY:

**Bad fix:** "I changed radius from 8 to 4."
**Good fix:** Add a **Border Radius Decision Tree** with a 5-value scale (4 / 6 / 8 / 12 / 16) and an element-type-to-radius mapping. Document anti-patterns ("don't introduce 5/10/15 — they're not in the scale"). Add named tokens like `--radius-cta: 4px` instead of generic `--radius-sm`.

**Bad fix:** "Email button is solid now."
**Good fix:** Add a **Lead CTA variants section** with three variants (Solid / Tinted / WhatsApp), shared geometry (height, radius, font), and a **situational pairing table** that tells the agent which variant to use on which surface. Capture that on the LPV listing card, Email = Solid and Call = Tinted because Email is higher-intent.

**Bad fix:** "Body font is 14px (verified)."
**Good fix:** Same value, but add a **Hard Rule** in SKILL.md that captures the underlying invariant: "Rem base is 10px because `html { font-size: 62.5% }`. Don't change the html font-size — every existing rule depends on it."

The agent doesn't need a list of values. It needs a system of rules that helps it make consistent decisions in new situations.

### Step 5.5 — Design-system principles to apply

When updating tokens, follow these principles to ensure new designs look like an integral part of the live ecosystem:

1. **The scale is finite.** Pick 5-7 values per dimension (radius, spacing, font size). Don't introduce intermediate values. The auditor's distribution output tells you what scale already exists.
2. **Same element type = same token across surfaces.** If LPV listing card uses `--radius-default: 8px` for cards, DPV similar-properties card should use the same. Variations should be explicit (`--radius-card-lpv: 8px 8px 0 0`), not implicit drift.
3. **Lead CTAs are a system, not individual buttons.** Variants (Solid/Tinted/WhatsApp) share geometry. Defining them together prevents the agent from inventing a 4th variant.
4. **Document the WHY.** "Email button is Solid because it's higher-intent than Call on a feed surface" beats "Email = `#006169` bg." The agent encounters new surfaces where it has to make the same kind of decision.
5. **Distinguish hard rules from preferences.** A hard rule is "Footer is `#000000`, never `#222`." A preference is "Property cards use 8px radius." When the agent is told to "make it edgier," it should know which it can flex.
6. **Reserve absolute statements for things that broke last quarter.** Hard rules cost the agent flexibility. Earn them.

Claude checkpoint: "brand-tokens.md updated against verified values. Move on to SKILL.md updates?"

---

## Phase 6 — Update SKILL.md

The skill's `SKILL.md` is the master orchestration file the agent reads first. Three changes are needed.

### Change 6.1 — Add a Snapshots section

Add a new top-level section explaining the snapshots and when the agent should read them:

```markdown
## Snapshots — Ground Truth for Existing Surfaces

`snapshots/<surface>/index.html` is a full page captured from live <product>, with all CSS inlined (page styles + lazy-loaded CDN bundles) and assets mirrored locally. Opens in a browser and renders identical to live.

**Read a snapshot whenever:** the PM brief mentions an existing surface (redesign, modify, add a section to, refactor). Examples:
- "Add a new chip to the Featured Agencies row" → read `snapshots/home/index.html`
- "Replace the hero with a video background" → read `snapshots/home/index.html`
- "Change the property card layout on LPV" → read `snapshots/lpv/index.html`

**Skip snapshots when:** building something that doesn't exist yet (new surface, new component, exploration). Greenfield prototypes use templates + brand tokens.

**Available snapshots:** see `snapshots/INDEX.md` for the current catalog.
```

### Change 6.2 — Update the Phase 3 (Context Loading) template loading matrix

Expand the matrix to TWO columns per surface — greenfield (semantic templates, small) vs. existing-surface modification (verbatim templates, ~1 MB):

```markdown
| Surface | Greenfield templates (semantic, ~50 KB each) | Existing-surface templates (verbatim, ~1 MB each) |
|---|---|---|
| Homepage | strat-navbar, strat-homepage-hero, strat-homepage-search, ... | strat-homepage (full assembly), plus per-section: strat-popular-searches, strat-trubroker-banner-home, ... |
| LPV | strat-navbar, strat-search-filters, strat-property-card, ... | strat-lpv (full assembly), plus per-section: strat-lpv-filters, strat-lpv-listing-card, strat-lpv-pagination, ... |
| DPV | strat-navbar, strat-dpv-layout, strat-agent-card, ... | strat-dpv (full assembly), plus per-section: strat-dpv-agent-sidebar, ... |
```

Plus a paragraph on **Choosing between greenfield vs. existing-surface templates**: greenfield = NEW thing; existing-surface = TWEAK to live.

### Change 6.3 — Add AskUserQuestion patterns for missing screen references

The agent should refuse to invent a screen reference. Add this section to SKILL.md (or to `references/pm-conversation-protocol.md`):

```markdown
## When the PM's brief is ambiguous about which screen

If the PM's request could touch multiple surfaces, or doesn't specify a surface at all, the agent MUST ask before producing a prototype. Use `AskUserQuestion` with the surfaces from the template loading matrix.

### Trigger conditions (any one is enough)

1. The brief uses generic words ("add a button to the page", "change the layout") without naming the page
2. The brief mentions a feature that exists on multiple surfaces (e.g., "property card" — LPV, Agent Detail, DPV similar properties all have cards; they differ)
3. The brief mentions a state or variant the agent doesn't have a snapshot for (e.g., "mobile view of LPV" when only desktop is captured)
4. The brief implies "fix" or "edit" without saying what to fix

### AskUserQuestion template

When triggered, the agent should send something like:

> Question: "Which surface is this for?"
> Header: "Surface"
> Options:
>   - Home page (`/`)
>   - LPV / Search Results (e.g., `/for-sale/properties/`)
>   - DPV / Property Detail (e.g., `/property/details-XXXX`)
>   - Agent Directory (`/brokers/`)
>   - Agent Detail (`/brokers/<slug>`)
>   - Other (describe in next message)

If the PM picks a surface where no snapshot exists yet, the agent should:
1. Say so honestly ("I don't have a snapshot of that surface yet")
2. Offer to proceed with the greenfield templates (semantic) instead, OR
3. Suggest the PM capture the surface with SingleFile and rerun the pipeline first
```

### Change 6.4 — Add Hard Rules informed by the audit

For every audit finding that materially changes behaviour, add or update a hard rule. Examples (from the Bayut audit):

```markdown
## Hard Rules (Never Violate)

1. Rem base is 10px — `html { font-size: 62.5% }`. Don't redefine.
2. Lead CTAs come in TWO variants (Solid + Tinted). Pick using the situational table.
3. Lead CTA dimensions are fixed: 40px height, 4px radius, 12px / 700 / UPPERCASE.
4. LPV listing card border-radius is `8px 8px 0 0` — top corners only.
5. Border radius scale is 4 / 6 / 8 / 12 / 16. No intermediate values.
... (continue with product-specific rules)
```

Bump the SKILL.md version (e.g., 1.0 → 1.5 after a snapshot+audit pass) and write a clear version history entry describing what changed and why.

Claude checkpoint: "SKILL.md updated with snapshots section, two-column template matrix, AskUserQuestion patterns, and corrected hard rules. Ready to repack and verify?"

---

## Phase 7 — Repack and verify

### Step 7.1 — Repack the `.skill` zip

```bash
cd <parent dir>
find <product>-design-agent -name '.DS_Store' -delete
zip -rq <product>-design-agent.skill <product>-design-agent
ls -lh <product>-design-agent.skill
```

Always keep the previous version as a backup before overwriting:
```bash
cp <product>-design-agent.skill "<product>-design-agent.skill.bak-$(date +%Y%m%d-%H%M%S)"
```

### Step 7.2 — Smoke-test the agent

Load the new `.skill` into Claude and run two prompts to verify it works:

**Prompt 1 — Existing-surface modification:**
> "Add a 'TruCheck™ verified only' toggle to the LPV filter row."

The agent should:
- Read `snapshots/lpv/index.html` for ground truth (or at least `templates/strat-lpv-filters.html`)
- Use `templates/strat-lpv-filters.html` as the starting point
- Produce a prototype that looks identical to LPV except for the new toggle
- Reference correct tokens for the toggle's styling

**Prompt 2 — Ambiguous brief:**
> "Make the page look more modern."

The agent should:
- NOT immediately produce a prototype
- Trigger `AskUserQuestion` to clarify: which page? what aspect of "modern"? scope?

If either prompt fails, the SKILL.md updates need iteration.

### Step 7.3 — Final checklist

- [ ] All N snapshots open standalone in a browser and render identical to live
- [ ] All extracted templates open standalone and render correctly (the section visible, rest hidden)
- [ ] `snapshots/INDEX.md` lists every captured surface with capture date + URL
- [ ] `templates/README.md` lists every template under "hand-written semantic" and "snapshot-extracted verbatim" sections
- [ ] `references/brand-tokens.md` lists computed values, no longer claimed values, for the audited classes
- [ ] `SKILL.md` template matrix has both columns populated for the surfaces you captured
- [ ] `SKILL.md` hard rules reflect the audit findings
- [ ] `SKILL.md` has an `AskUserQuestion` trigger documented for ambiguous briefs
- [ ] Backup of previous `.skill` saved
- [ ] Version bumped in SKILL.md history

---

## Anti-patterns (don't do these)

1. **Don't re-author the DOM in snapshot-extracted templates.** Rename hashed classes only if you're SURE you've captured every CSS rule that targets them — and you won't be. Leave hashed classes alone; add NEW classes for your own modifications alongside.
2. **Don't inline only some CDN CSS bundles.** Either all or none — partial inlining causes mysterious un-styled sections below the fold.
3. **Don't skip the auditor.** Hand-claimed tokens drift. Run the audit on every new surface added; refresh quarterly.
4. **Don't capture from staging.** Staging often has different CSS bundles, different feature flags, missing assets. Capture from production.
5. **Don't capture while logged in unless the agent explicitly needs logged-in surfaces.** Logged-in pages have CTAs replaced (e.g., "Sign In" → "Manage Account") and analytics-personalized content. Capture default state first.
6. **Don't ship a skill where the snapshots open broken in a browser.** If the snapshot renders unstyled, the agent will too. Verify rendering BEFORE running the auditor.
7. **Don't use absolute `https://<origin>/assets/...` URLs in templates** unless your skill is online-only. Mirror locally so prototypes survive offline review.
8. **Don't put product-knowledge in the playbook.** Brand tokens, hard rules, and component specs go in the product's skill, not here.

---

## Folder structure reference (what the final skill looks like)

```
<product>-design-agent/                       # zipped into <product>-design-agent.skill
├── SKILL.md                                  # Orchestration. Phases, hard rules, version history.
├── references/
│   ├── brand-tokens.md                       # Audited tokens. Decision trees. Anti-patterns.
│   ├── component-inventory.md                # Per-template anatomy + Lead CTA pairing matrix.
│   ├── page-anatomy.md                       # Per-surface layout descriptions.
│   ├── html-prototype-protocol.md            # How the agent assembles prototypes.
│   ├── anti-patterns.md                      # Things the agent must never produce.
│   ├── pm-conversation-protocol.md           # AskUserQuestion patterns, opening message.
│   └── jira-comment-protocol.md              # Final output format.
├── snapshots/                                # NEW (this playbook). Ground truth captures.
│   ├── INDEX.md                              # Catalog of all snapshots.
│   ├── home/
│   │   ├── index.html                        # ~1 MB. Pretty-printed. All CSS inlined.
│   │   ├── assets-manifest.json
│   │   └── assets/
│   │       ├── <hash-named svg/webp/png/jpg/woff2>  # extracted from data URIs, dedup'd
│   │       └── cdn/
│   │           └── <CDN files mirrored from origin>
│   ├── lpv/                                  # same shape
│   └── dpv/                                  # same shape
├── templates/
│   ├── README.md                             # Two sections: semantic + verbatim
│   ├── strat-navbar.html                     # semantic (hand-written)
│   ├── strat-footer.html                     # semantic
│   ├── strat-property-card.html              # semantic
│   ├── ... (other semantic templates)
│   ├── strat-homepage.html                   # verbatim (full assembly, ~1 MB)
│   ├── strat-popular-searches.html           # verbatim (section)
│   ├── strat-lpv.html                        # verbatim assembly
│   ├── strat-lpv-filters.html                # verbatim section
│   ├── strat-lpv-listing-card.html           # verbatim section
│   ├── strat-lpv-pagination.html             # verbatim section
│   ├── strat-dpv.html                        # verbatim assembly
│   └── strat-dpv-agent-sidebar.html          # verbatim section
└── screenshots/                              # optional. Image captures, not HTML.
    └── README.md
```

---

## AskUserQuestion patterns the agent should use

For Claude running the agent's PM-facing conversations, here are templates the agent should reach for. Include verbatim in `references/pm-conversation-protocol.md`.

### Pattern A — Surface clarification (ambiguous brief)

When the PM says something like "fix the page" or "improve the design":

```
Question: "Which page is this for?"
Header: "Surface"
multiSelect: false
Options:
  - Home / Landing page
  - LPV / Search Results (e.g., for-sale/properties)
  - DPV / Property Detail
  - Agent Directory
  - Agent Detail
  (use the surfaces actually captured for this product)
```

### Pattern B — Scope clarification (which sections)

When the PM has specified a surface but the change scope is unclear:

```
Question: "Which sections of the LPV are in scope?"
Header: "Sections"
multiSelect: true
Options:
  - Top filter bar (dropdowns)
  - Quick filters / sort row
  - Listing cards (the results)
  - Right sidebar (Recommended Searches)
  - Pagination
  - Bottom SEO links
  - All of it (full-page redesign)
```

### Pattern C — Reference confirmation (no snapshot available)

When the PM wants to modify a surface we haven't captured yet:

```
Question: "I don't have a captured snapshot of [surface] yet. How should we proceed?"
Header: "Approach"
multiSelect: false
Options:
  - Capture it first — I'll wait for you to SingleFile-capture the page and rerun
  - Proceed with hand-written templates only — risk of visual drift from live
  - Use the closest captured surface as a reference — describe the differences manually
```

### Pattern D — Variant pairing (Lead CTA on a new surface)

When the agent needs to decide Solid vs. Tinted CTA on a surface not in the situational table:

```
Question: "Which Lead CTA pairing for this surface?"
Header: "CTA variants"
multiSelect: false
Options:
  - Email = SOLID, Call = TINTED (default for feed/listing surfaces)
  - Email = TINTED, Call = SOLID (when Call is the higher-intent action)
  - Both SOLID (when the user is already deep-engaged, e.g., DPV)
  - Both TINTED (low-key surfaces)
```

---

## Appendix A — Templates README pattern

Save this in `templates/README.md` and adapt for your product:

```markdown
# Templates — <Product> Consumer Frontend

Pre-built HTML components. Two flavours — pick the right one.

## Two kinds of templates

### A. Hand-written semantic templates (under ~50 KB each)
Clean semantic class names. Hand-authored against brand tokens. Small files. Use when:
- Building a NEW prototype that doesn't exist on live yet
- The PM wants design exploration, not pixel-match
- Composing multiple sections together

### B. Snapshot-extracted verbatim templates (~1 MB each)
Original Next.js / React hashed class names. Lifted from `snapshots/<surface>/index.html`
with all CSS inlined and body-wrapper ancestor context preserved. Renders identical to live. Use when:
- The PM is modifying an EXISTING surface and wants pixel fidelity
- You need to add a widget next to existing components without visual drift
- You want to see exactly how live handles edge cases

## Files — semantic templates
(list, with file → surface → what-it-contains columns)

## Files — verbatim templates
(list, grouped by surface)

## Critical reminders
- Never edit hashed class names in verbatim templates — they're load-bearing
- Verbatim templates reference assets via `../snapshots/<surface>/assets/...`
- (product-specific hard rules — pull from SKILL.md)
```

---

## Appendix B — Required disk + time per product

Rough numbers from the Bayut KSA pilot:

| Step | Time | Disk |
|---|---|---|
| SingleFile capture per page | ~2 min | 4-10 MB per page |
| Run `01-snapshot-build.py` per page | ~30 sec | 1-2 MB HTML + 5-10 MB assets |
| Identify section wrappers + run `02-extract-template.py` per section | ~5 min per section | ~1 MB per template (heavy due to inlined CSS, compresses ~5x in .skill zip) |
| Run `03-audit-tokens.py` | ~10 sec | (output is stdout) |
| Update brand-tokens.md + component-inventory.md from audit | ~30 min | (markdown edits) |
| Update SKILL.md (snapshots section + matrix + hard rules) | ~20 min | (markdown edits) |
| Repack `.skill` | ~5 sec | 8-20 MB zip |
| **Total per product, 3 surfaces, 6 sections per surface** | **~3 hours** | **~50 MB before zip, ~15 MB after** |

Subsequent products that share CDN assets with an already-processed product (e.g., Dubizzle EG sharing with Bayut KSA on the Strat SL frontend) get most of the assets for free via `--cdn-cache`.

---

## Appendix C — Per-product notes (extend as you go)

| Product | CDN origin | Stack | Rem base | Notes |
|---|---|---|---|---|
| Bayut KSA | `https://www.bayut.sa` | React + SSR (Strat SL) | 10px (62.5%) | Lazy-loaded CSS bundles via `data-href`. 6 bundles for home, 4 different ones for DPV. |
| Bayut EG / UAE | _TBC_ | Toblerone (DL) for seller, Strat SL for search | _TBC_ | _Capture first to verify_ |
| Dubizzle EG / UAE | _TBC_ | Strat DL (consumer + backend) | _TBC_ | _Capture first to verify_ |
| Zameen PK | _TBC_ | Legion (seller), TBC (search) | _TBC_ | _Capture first to verify_ |
| OLX PK | _TBC_ | Strat DL | _TBC_ | _Capture first to verify_ |
| Hatla2ee | _TBC_ | Legion (full-stack) | _TBC_ | _Capture first to verify_ |

When you process a new product, fill in this row.

---

## Version

| Version | Date | Notes |
|---|---|---|
| 1.0.0 | 2026-05-22 | Initial release. Validated against Bayut KSA Strat SL (home + LPV + DPV). Three reusable scripts: snapshot-build, extract-template, audit-tokens. |
