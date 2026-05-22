#!/usr/bin/env python3
"""
03-audit-tokens.py

Audit a list of element class names against the snapshots' inlined CSS.
Reports computed values for: background-color, color, border-radius, border,
height, width, padding, font-size, font-weight, text-transform, min-width,
box-shadow, letter-spacing.

Converts rem values to px assuming Bayut/Dubizzle convention (1rem = 10px from
html { font-size: 62.5% }). Adjust REM_BASE_PX if your product uses a different
base.

Usage:
    python 03-audit-tokens.py \\
        --snapshots /path/to/skill/snapshots/home/index.html /path/to/skill/snapshots/lpv/index.html \\
        --classes lead-cta-classes.txt

Where lead-cta-classes.txt is one class token per line, optionally with a
description after a space. Example:
    d6adc216      LPV listing card CTA base (Email/Call)
    c2b72779      LPV Call modifier
    e8075b27      LPV tinted variant override
    e0450598      Post a Listing nav button
"""

import argparse, re, sys

REM_BASE_PX = 10  # Bayut/Dubizzle default. Change if your product uses html font-size 100%/etc.
KEY_PROPS = [
    'background-color', 'color', 'border-radius', 'border', 'height', 'width',
    'padding', 'font-size', 'font-weight', 'text-transform', 'min-width',
    'box-shadow', 'letter-spacing', 'line-height',
]

REM_RE = re.compile(r'(\d*\.?\d+)rem\b')
def rem2px(s):
    return REM_RE.sub(lambda m: f'{float(m.group(1)) * REM_BASE_PX:g}px', s)

def get_prop(body, prop):
    """Return the last (cascade-winning) value for `prop` in `body`."""
    pat = re.compile(r'(?:^|[\s;])' + re.escape(prop) + r'\s*:\s*([^;]+?)(?=[;}]|$)')
    matches = list(pat.finditer(body))
    if not matches: return None
    return rem2px(matches[-1].group(1).strip())

def parse_rules(css):
    """Quick top-level rule parser. Returns [(selector, body), ...]."""
    css = re.sub(r'/\*[\s\S]*?\*/', '', css)
    flat = re.findall(r'([^{}]+)\{([^{}]+)\}', css)
    return [(s.strip(), re.sub(r'\s+', ' ', b).strip()) for s, b in flat]

def merged_styles(rules, token):
    """Merge all rules whose selector mentions `token`, returning the union of
       cascade-winning KEY_PROPS values."""
    pat = re.compile(r'\.' + re.escape(token.lstrip('_')) + r'(?![A-Za-z0-9_-])')
    out = {}
    for sel, body in rules:
        if pat.search(sel):
            for prop in KEY_PROPS:
                v = get_prop(body, prop)
                if v: out[prop] = v
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--snapshots', nargs='+', required=True, help='Snapshot HTML files to scan')
    ap.add_argument('--classes',   required=True, help='Text file of class tokens (one per line)')
    args = ap.parse_args()

    all_css = ''
    for snap in args.snapshots:
        with open(snap, 'r', encoding='utf-8') as f:
            h = f.read()
        all_css += '\n' + '\n'.join(re.findall(r'<style\b[^>]*>([\s\S]*?)</style>', h))
    rules = parse_rules(all_css)
    print(f'Parsed {len(rules)} rules across {len(args.snapshots)} snapshot(s).')

    with open(args.classes, 'r', encoding='utf-8') as f:
        lines = [l.rstrip() for l in f if l.strip() and not l.startswith('#')]

    print()
    for line in lines:
        parts = line.split(maxsplit=1)
        tok = parts[0]
        desc = parts[1] if len(parts) > 1 else ''
        styles = merged_styles(rules, tok)
        if not styles:
            print(f'.{tok}  ⊥  {desc}  (no CSS rules found — likely in dynamic chunk)')
            continue
        print(f'.{tok}  {desc}')
        for k, v in styles.items():
            print(f'    {k:18s}  {v}')
        print()

    # Bonus: distribution of border-radius values across the snapshot set
    print('=== border-radius distribution (top 15) ===')
    radii = []
    for sel, body in rules:
        for m in re.finditer(r'border-radius\s*:\s*([^;]+)', body):
            radii.append(rem2px(m.group(1).strip()))
    from collections import Counter
    for v, c in Counter(radii).most_common(15):
        print(f'  {c:4d}  {v}')

if __name__ == '__main__':
    main()
