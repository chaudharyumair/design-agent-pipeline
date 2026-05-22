#!/usr/bin/env python3
"""
02-extract-template.py

Extract one component section from a snapshot folder as a standalone HTML template.
Verbatim DOM (original hashed class names preserved) + all snapshot CSS inlined
+ body-wrapper ancestor context preserved. Renders identical to live.

Usage:
    python 02-extract-template.py \\
        --snapshot /path/to/skill/snapshots/lpv/index.html \\
        --output   /path/to/skill/templates/strat-lpv-pagination.html \\
        --selector '<div class="f909e473 dca43059" role=navigation>' \\
        --tag      div \\
        --title    "Bayut KSA — LPV Pagination — Extracted Template" \\
        --intro-file /path/to/intro.txt

Selector strategy:
  - Open in browser, right-click the section you want, "Inspect"
  - Find the OUTERMOST wrapper div whose contents are EXACTLY this section
  - Copy its opening tag verbatim (including all classes + aria attributes)
  - That string is your --selector

For elements without explicit closing tags (e.g. <li>), use --tag li, the script
will walk until the next sibling open or the parent close (UL/OL).
"""

import argparse, os, re, sys

def extract_div(html, selector):
    m = re.search(re.escape(selector), html)
    if not m: raise ValueError(f'selector not found: {selector!r}')
    start = m.start()
    depth = 0
    i = start
    n = len(html)
    while i < n:
        if html[i:i+4] == '<div' and (i+4 == n or html[i+4] in ' \t\n>'):
            depth += 1
            i = html.find('>', i) + 1
            continue
        if html[i:i+6] == '</div>':
            depth -= 1
            i += 6
            if depth == 0: return start, i
            continue
        i += 1
    raise ValueError('no matching </div> for selector')

def extract_li(html, selector):
    """For <li> elements without explicit </li>, slice from opening to next <li or </ul>."""
    m = re.search(re.escape(selector), html)
    if not m: raise ValueError(f'selector not found: {selector!r}')
    start = m.start()
    next_li = re.search(r'<li\b', html[start + 1:])
    next_ul_close = re.search(r'</ul>', html[start + 1:])
    candidates = []
    if next_li: candidates.append(start + 1 + next_li.start())
    if next_ul_close: candidates.append(start + 1 + next_ul_close.start())
    if not candidates: raise ValueError('no terminator found')
    return start, min(candidates)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--snapshot', required=True)
    ap.add_argument('--output',   required=True)
    ap.add_argument('--selector', required=True, help='Exact opening tag of section wrapper')
    ap.add_argument('--tag', default='div', choices=['div', 'li'], help='Tag type for extraction')
    ap.add_argument('--title', required=True)
    ap.add_argument('--intro-file', help='Optional path to a comment block to insert before <title>')
    ap.add_argument('--assets-rel', default='../snapshots/<surface>/assets/',
                    help='Relative path prefix to rewrite assets/ refs to. Default assumes templates/ sibling to snapshots/<surface>/. Replace <surface> with the actual surface name.')
    args = ap.parse_args()

    with open(args.snapshot, 'r', encoding='utf-8') as f:
        h = f.read()

    m_body = re.search(r'<body\b[^>]*>', h)
    body_open = m_body.group(0)
    m_wrap = re.search(r'<div\s+id=body-wrapper[^>]*>', h)
    if not m_wrap:
        # Fall back: use the first <div after <body
        m_wrap = re.search(r'<div\b[^>]*>', h[m_body.end():])
        wrap_open = m_wrap.group(0) if m_wrap else '<div>'
    else:
        wrap_open = m_wrap.group(0)
    head_html = h[:m_body.start()]

    if args.tag == 'div':
        s, e = extract_div(h, args.selector)
    else:
        s, e = extract_li(h, args.selector)
        # Wrap in parent <ul> so grid styles apply
        ul_m = re.search(r'<ul[^>]*>', h[max(0, s - 200):s])
        ul_open = ul_m.group(0) if ul_m else '<ul>'
        section_html = f'{ul_open}\n{h[s:e].rstrip()}\n</ul>'

    if args.tag == 'div':
        section_html = h[s:e]

    intro_comment = ''
    if args.intro_file and os.path.exists(args.intro_file):
        with open(args.intro_file, 'r', encoding='utf-8') as f:
            intro_comment = f.read()

    tpl = (head_html + body_open + '\n' + wrap_open + '\n'
           + section_html + '\n</div>\n</body>\n</html>\n')
    # Rewrite asset paths
    tpl = re.sub(r'(["\'\(=\s])assets/', r'\1' + args.assets_rel, tpl)
    # Replace <title>
    tpl = re.sub(r'<title>[^<]*</title>', f'<title>{args.title}</title>', tpl, count=1)
    # Insert intro comment before <title>
    if intro_comment:
        tpl = tpl.replace(f'<title>{args.title}</title>', intro_comment.rstrip() + f'\n<title>{args.title}</title>', 1)

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(tpl)
    size = os.path.getsize(args.output)
    section_size = e - s
    print(f'✓ {args.output}: {size/1024:.0f} KB total (section {section_size/1024:.1f} KB)')

if __name__ == '__main__':
    main()
