#!/usr/bin/env python3
"""
01-snapshot-build.py

Build a pixel-faithful snapshot folder from a SingleFile HTML capture.

Pipeline:
  1. Extract base64 + URL-encoded data: URIs to external files in <out>/assets/.
     Deduplicates by SHA1. CSS-unescapes URL-encoded SVGs.
  2. Fetch lazy-loaded CDN CSS bundles (anything referenced via `data-href=/assets/*.css`)
     and inline them as <style> blocks before <body>. Neutralizes the data-href so the
     JS loader does not double-fetch.
  3. Mirror all remaining /assets/<file> references (icons, fonts, images) into
     <out>/assets/cdn/ — reusing a shared local cache when available.
  4. Rewrite all /assets/<file> references in the HTML to relative `assets/cdn/<file>`.
  5. Pretty-print the HTML at block-level boundaries so the output is human-readable.

Usage:
    python 01-snapshot-build.py \\
        --input  /path/to/Page.html \\
        --output /path/to/skill/snapshots/lpv/ \\
        --origin https://www.bayut.sa \\
        --cdn-cache /tmp/bayut-cdn-cache/   # optional; speeds up multi-page runs

The script is intentionally a single file with no third-party dependencies — drop it
into a new product's pipeline and it just runs.
"""

import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys
from urllib.parse import unquote_to_bytes

# 1rem = 10px on most Bayut/Dubizzle frontends (html { font-size: 62.5% })
# If your product uses a different base, that does not affect THIS script — it only
# affects how you interpret rem values when reading the CSS later.

EXT = {
    'image/svg+xml': 'svg', 'image/webp': 'webp', 'image/png': 'png',
    'image/jpeg': 'jpg', 'image/jpg': 'jpg', 'image/gif': 'gif',
    'font/woff2': 'woff2', 'font/woff': 'woff',
    'application/font-woff2': 'woff2', 'application/font-woff': 'woff',
}

CSS_ESC = re.compile(r'\\([0-9a-fA-F]{1,6})\s?|\\(.)', re.DOTALL)
def css_unescape(s):
    """CSS string-level unescape: \\X -> X, \\HHHHHH -> codepoint. Applied to URL-
       encoded SVGs in CSS context before url-decoding."""
    def repl(m):
        if m.group(1):
            try: return chr(int(m.group(1), 16))
            except ValueError: return ''
        return m.group(2)
    return CSS_ESC.sub(repl, s)

def detect_wrapper(s, start):
    """For the data: URI starting at position `start` in `s`, find the closing
       delimiter and whether we are inside a CSS url(...) context (so the payload
       needs css_unescape before url-decode)."""
    lookback = s[max(0, start - 32):start]
    chosen = None
    for ch in reversed(lookback):
        if ch in ('"', "'", '(', ' ', '\t', '\n', '>'):
            chosen = ch
            break
    if chosen == '(': return ')', True
    if chosen == '"': return '"', 'url(' in lookback
    if chosen == "'": return "'", 'url(' in lookback
    return None, False

def extract_data_uris(html, assets_dir):
    """Walk the HTML, find every data: URI, write to external file, return new HTML
       with data: URIs replaced by relative `assets/<file>` references."""
    seen = {}
    manifest = []
    counter = {}
    skipped = 0

    def write_asset(raw, ext):
        h = hashlib.sha1(raw).hexdigest()[:12]
        if h in seen: return seen[h]
        n = counter.get(ext, 0) + 1
        counter[ext] = n
        fname = f'{ext}-{n:03d}-{h}.{ext}'
        with open(os.path.join(assets_dir, fname), 'wb') as fh:
            fh.write(raw)
        seen[h] = fname
        manifest.append({'file': fname, 'mime_ext': ext, 'bytes': len(raw)})
        return fname

    out = []
    i = 0
    n = len(html)
    DATA = 'data:'
    while True:
        j = html.find(DATA, i)
        if j == -1:
            out.append(html[i:])
            break
        out.append(html[i:j])
        k = j + len(DATA)
        comma = html.find(',', k)
        header = html[k:comma] if comma != -1 else ''
        if (not header) or ('/' not in header) or comma == -1 or comma - k > 80:
            out.append(DATA)
            i = k
            continue
        parts = header.lower().split(';')
        mime = parts[0].strip()
        is_b64 = any(p.strip() == 'base64' for p in parts[1:])
        term, is_css = detect_wrapper(html, j)
        p = comma + 1
        if term is not None:
            end = p
            while end < n:
                ch = html[end]
                if ch == '\\' and is_css and end + 1 < n: end += 2; continue
                if ch == term: break
                end += 1
            else: end = n
        else:
            end = p
            STOP = set('"\') \t\n\r;}>')
            while end < n and html[end] not in STOP:
                end += 1
        payload = html[p:end]
        if not payload or len(payload) < 4:
            out.append(html[j:end]); i = end; skipped += 1; continue
        ext = EXT.get(mime)
        if not ext:
            out.append(html[j:end]); i = end; skipped += 1; continue
        try:
            if is_b64:
                clean = re.sub(r'\s', '', payload)
                raw = base64.b64decode(clean + '=' * (-len(clean) % 4))
            else:
                text = css_unescape(payload) if is_css else payload
                raw = unquote_to_bytes(text)
        except Exception:
            out.append(html[j:end]); i = end; skipped += 1; continue
        fname = write_asset(raw, ext)
        out.append(f'assets/{fname}')
        i = end
    return ''.join(out), manifest, skipped

def pretty_print_html(html):
    """Insert newlines before block-level tag openings so the output is readable.
       Large <style> blocks get CSS-level formatting too."""
    BLOCKS = ['html','head','body','main','section','header','footer','nav','article',
             'aside','div','ul','ol','li','table','thead','tbody','tr','td','th','form',
             'fieldset','h1','h2','h3','h4','h5','h6','p','figure','figcaption','picture',
             'source','link','meta','title','style','script']
    placeholders = []
    def stash(m):
        placeholders.append(m.group(0))
        return f'\x00STYLE{len(placeholders)-1}\x00'
    html = re.sub(r'<style\b[^>]*>.*?</style>', stash, html, flags=re.DOTALL)
    pat = re.compile(r'(?<!\x00)<(/?)(' + '|'.join(BLOCKS) + r')(\b|>)', re.IGNORECASE)
    html = pat.sub(lambda m: '\n<' + m.group(1) + m.group(2) + m.group(3), html)
    html = re.sub(r'\n{2,}', '\n', html)
    def pretty_css(css):
        css = re.sub(r'\}\s*', '}\n', css)
        css = re.sub(r'\{\s*', ' {\n  ', css)
        css = re.sub(r';\s*(?=[^}])', ';\n  ', css)
        return css.strip()
    def unstash(m):
        orig = placeholders[int(m.group(1))]
        inner = re.match(r'<style\b[^>]*>(.*)</style>', orig, re.DOTALL)
        if inner and len(inner.group(1)) > 5000:
            opening = orig[:orig.index('>') + 1]
            return f'{opening}\n{pretty_css(inner.group(1))}\n</style>'
        return orig
    return re.sub(r'\x00STYLE(\d+)\x00', unstash, html)

def fetch(url, dest):
    """Curl wrapper. Returns True on 200, False otherwise."""
    p = subprocess.run(
        ['curl', '-sS', '-A', 'Mozilla/5.0', '-w', '%{http_code}', '-o', dest, url],
        capture_output=True, text=True)
    return p.stdout.strip() == '200' and os.path.exists(dest) and os.path.getsize(dest) > 0

def inline_cdn_css(html, origin, cdn_cache):
    """Find all lazy-loaded CSS bundles via `data-href=/assets/*.css`, fetch them,
       and inline as <style> blocks before <body>. Returns the new HTML and the
       list of bundles inlined."""
    cdn_css = sorted(set(re.findall(r'data-href="?/assets/([^"\s]+\.css)"?', html)))
    if not cdn_css:
        return html, []
    blocks = []
    for fn in cdn_css:
        cached = os.path.join(cdn_cache, fn)
        if not os.path.exists(cached):
            if not fetch(f'{origin}/assets/{fn}', cached):
                print(f'  ! failed to fetch /assets/{fn} — skipping inline', file=sys.stderr)
                continue
        with open(cached, 'r', encoding='utf-8') as fh:
            css = fh.read()
        blocks.append(
            f'<!-- inlined from /assets/{fn} (lazy-loaded via data-href on live page) -->\n'
            f'<style data-source="cdn:{fn}">\n{css}\n</style>')
    if blocks:
        inject = '\n'.join(blocks) + '\n'
        html = re.sub(r'(<body\b)', inject + r'\1', html, count=1)
        html = re.sub(
            r'data-href="?/assets/(' + '|'.join(re.escape(f) for f in cdn_css) + r')"?',
            r'data-inlined-href="/assets/\1"', html)
    return html, cdn_css

def mirror_remaining_assets(html, assets_cdn_dir, origin, cdn_cache):
    """Find all remaining /assets/<file> references (icons, fonts, images), mirror them
       to <out>/assets/cdn/ — reusing cdn_cache hits where possible."""
    refs = sorted(set(re.findall(
        r'(?:^|["\'\(=\s])/assets/([A-Za-z0-9._-]+\.(?:svg|png|jpg|jpeg|webp|woff2?))',
        html)))
    fetched = 0
    reused = 0
    failed = []
    for r in refs:
        dst = os.path.join(assets_cdn_dir, r)
        cached = os.path.join(cdn_cache, r)
        if os.path.exists(cached):
            shutil.copy(cached, dst)
            reused += 1
            continue
        if fetch(f'{origin}/assets/{r}', dst):
            shutil.copy(dst, cached)  # populate cache for future runs
            fetched += 1
        else:
            failed.append(r)
    return refs, fetched, reused, failed

def rewrite_paths(html):
    """Rewrite all /assets/<file> references to relative assets/cdn/<file>."""
    html = re.sub(
        r'(["\'\(=\s])/assets/([A-Za-z0-9._-]+\.(?:svg|png|jpg|jpeg|webp|woff2?))',
        r'\1assets/cdn/\2', html)
    html = re.sub(
        r'(["\'\(=\s])/assets/([A-Za-z0-9._-]+\.css)',
        r'\1assets/cdn/\2', html)
    return html

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input',  required=True, help='SingleFile HTML capture')
    ap.add_argument('--output', required=True, help='Destination snapshot folder')
    ap.add_argument('--origin', required=True, help='CDN origin, e.g. https://www.bayut.sa')
    ap.add_argument('--cdn-cache', default=os.path.expanduser('~/.cache/design-agent-cdn'),
                    help='Shared local cache for fetched CDN assets (reused across pages)')
    args = ap.parse_args()

    with open(args.input, 'r', encoding='utf-8') as f:
        html = f.read()
    print(f'Loaded {args.input} ({len(html)/1024/1024:.2f} MB)')

    if os.path.exists(args.output):
        shutil.rmtree(args.output)
    assets_dir = os.path.join(args.output, 'assets')
    assets_cdn_dir = os.path.join(args.output, 'assets', 'cdn')
    os.makedirs(assets_cdn_dir, exist_ok=True)
    os.makedirs(args.cdn_cache, exist_ok=True)

    print('\n[1/5] Extracting data: URIs to external files...')
    html, manifest, skipped = extract_data_uris(html, assets_dir)
    print(f'      Extracted {len(manifest)} unique assets (skipped {skipped})')

    print('\n[2/5] Inlining lazy-loaded CDN CSS bundles...')
    html, cdn_css = inline_cdn_css(html, args.origin, args.cdn_cache)
    print(f'      Inlined {len(cdn_css)} CSS bundle(s)')

    print('\n[3/5] Mirroring remaining /assets/ references...')
    refs, fetched, reused, failed = mirror_remaining_assets(html, assets_cdn_dir, args.origin, args.cdn_cache)
    print(f'      {len(refs)} visual refs: {reused} reused from cache, {fetched} newly fetched, {len(failed)} failed')
    if failed:
        for r in failed[:5]:
            print(f'      ! {r}')

    print('\n[4/5] Rewriting /assets/<file> → assets/cdn/<file>...')
    html = rewrite_paths(html)

    print('\n[5/5] Pretty-printing HTML...')
    html = pretty_print_html(html)

    out_html = os.path.join(args.output, 'index.html')
    with open(out_html, 'w', encoding='utf-8') as f: f.write(html)
    with open(os.path.join(args.output, 'assets-manifest.json'), 'w') as f:
        json.dump({'count_unique': len(manifest), 'assets': manifest}, f, indent=2)

    snap_size = os.path.getsize(out_html) / 1024
    asset_size = sum(os.path.getsize(os.path.join(dp, f))
                     for dp, _, fs in os.walk(assets_dir) for f in fs) / 1024 / 1024
    print(f'\n✓ Snapshot built: {out_html}')
    print(f'  HTML:   {snap_size:.0f} KB')
    print(f'  Assets: {asset_size:.2f} MB ({len(manifest)} unique inline + {len(refs)} CDN)')

if __name__ == '__main__':
    main()
