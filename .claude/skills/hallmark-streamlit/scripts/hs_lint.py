"""Static Hallmark checks for a Streamlit app's injected CSS, copy and theme.

    python hs_lint.py src/dashboard/style.py --app app.py --config .streamlit/config.toml --contrast

The style file may be a .css file or a Python module holding the CSS inside
<style>...</style>. Prints `FAIL|REFLEX <gate> file:line message`; exits 1 on
any FAIL. Standard library only. It covers the mechanical gates; the judged
ones stay a reading in the browser (SKILL.md § Sweep).
"""
import argparse
import re
import sys
from pathlib import Path

findings = []


def report(tier, gate, path, line, msg):
    findings.append((tier, gate, f'{path}:{line}', msg))


def css_regions(text):
    """(start_offset, css) for each <style> block, or the whole file for .css."""
    blocks = [(m.start(1), m.group(1)) for m in re.finditer(r'<style[^>]*>(.*?)</style>', text, re.S)]
    return blocks


def line_of(text, offset):
    return text.count('\n', 0, offset) + 1


def root_spans(css):
    spans = []
    for m in re.finditer(r':root\s*(\{\{|\{)', css):
        close = '}}' if m.group(1) == '{{' else '}'
        end = css.find(close, m.end())
        spans.append((m.start(), len(css) if end < 0 else end + len(close)))
    return spans


def in_spans(pos, spans):
    return any(a <= pos < b for a, b in spans)


EMOJI = re.compile('[\U0001F300-\U0001FAFF☀-➿\U0001F000-\U0001F2FF]')


def lint_css(path, text, base, css):
    at = lambda i: line_of(text, base + i)  # noqa: E731
    roots = root_spans(css)
    stripped = css.lstrip()
    if not stripped.startswith('/* hallmark-streamlit'):
        report('FAIL', '20', path, at(0), 'stamp missing: first line of the stylesheet must be the hallmark-streamlit stamp')
    for m in re.finditer(r'transition\s*:[^;}]*\ball\b', css):
        report('FAIL', '10a', path, at(m.start()), '`transition: all`; list the properties')
    for m in re.finditer(r'transition\s*:([^;}]*)', css):
        if re.search(r'\b(width|height|top|left)\b', m.group(1)):
            report('FAIL', '10a', path, at(m.start()), 'transition on width/height/top/left; use transform or opacity')
    has_motion = re.search(r'\b(animation|transition)\s*:', css)
    if has_motion and 'prefers-reduced-motion' not in css:
        report('FAIL', '27', path, at(has_motion.start()), 'motion without a prefers-reduced-motion block')
    for m in re.finditer(r'(stElementContainer|stTabPanel|stVerticalBlock)[^{]*\{\{?[^}]*animation\s*:', css):
        report('FAIL', 'F2', path, at(m.start()), 'entrance animation on a Streamlit container replays on every rerun')
    for m in re.finditer(r'text-transform\s*:\s*uppercase|font-variant(-caps)?\s*:\s*(all-)?small-caps', css):
        report('FAIL', '67', path, at(m.start()), 'tracked or small capitals on a label; sentence case, untracked')
    for m in re.finditer(r'letter-spacing\s*:\s*([\d.]+)(em|px)', css):
        v = float(m.group(1)) / (16 if m.group(2) == 'px' else 1)
        if v > 0.05:
            report('FAIL', '67', path, at(m.start()), f'letter-spacing {m.group(0).split(":")[1].strip()} tracks a label')
    for m in re.finditer(r'\.eyebrow\b|\.kicker\b|\.overline\b', css):
        report('FAIL', '54', path, at(m.start()), 'eyebrow class: a label above a heading')
    for m in re.finditer(r'#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)|oklch\([^)]*\)|\b(white|black)\b(?!-)', css):
        if in_spans(m.start(), roots) or re.match(r'rgba\(0,\s*0,\s*0,\s*0\)', m.group(0)):
            continue
        gate = '7a' if m.group(0).lower() in ('#fff', '#ffffff', '#000', '#000000', 'white', 'black') else '48'
        report('FAIL', gate, path, at(m.start()), f'colour literal {m.group(0)} outside :root; use a token')
    for m in re.finditer(r'font-family\s*:\s*["\']', css):
        if not in_spans(m.start(), roots):
            report('FAIL', '48', path, at(m.start()), 'font-family literal outside :root; use a token')
    for m in re.finditer(r'radial-gradient', css):
        report('FAIL', '29', path, at(m.start()), 'radial gradient: a glow or halo behind content')
    for m in re.finditer(r'linear-gradient', css):
        report('REFLEX', '2b', path, at(m.start()), 'gradient surface; a solid paper step reads as set')
    for m in re.finditer(r'overflow-x\s*:\s*hidden|\b100vw\b', css):
        report('FAIL', '34', path, at(m.start()), f'{m.group(0)}; use overflow-x: clip and width: 100%')
    if 'overflow-x: clip' not in css.replace('  ', ' '):
        report('REFLEX', '34', path, at(0), 'no `overflow-x: clip` on html and body')
    for m in re.finditer(r'outline\s*:\s*(none|0)\b', css):
        if ':focus-visible' not in css:
            report('FAIL', '26a', path, at(m.start()), 'outline removed with no :focus-visible replacement')
    for m in re.finditer(r'st-emotion-cache|\.css-[a-z0-9]+|\.e1[a-z0-9]{5,}', css):
        report('FAIL', 'SL', path, at(m.start()), f'generated class {m.group(0)}; select on data-testid')
    for m in re.finditer(r'border-left\s*:\s*([3-9]|\d{2,})px', css):
        report('REFLEX', '3', path, at(m.start()), 'thick side stripe on a box')
    for m in re.finditer(r':hover\s*\{\{?[^}]*transform\s*:\s*translateY\(-?[2-9]', css):
        report('REFLEX', '11', path, at(m.start()), 'hover lift on a card; raise contrast instead')
    shadows = {s.strip() for s in re.findall(r'box-shadow\s*:\s*([^;}]+)', css) if s.strip() not in ('none', '0')}
    if len(shadows) > 1:
        report('REFLEX', 'F24', path, at(css.find('box-shadow')), f'{len(shadows)} different shadows; one at most')
    for m in re.finditer(r'\b(Inter|Roboto|Open Sans|Poppins|Lato|Plus Jakarta Sans)\b', css):
        report('REFLEX', '1', path, at(m.start()), f'{m.group(1)}: the stock face; take the theme\'s')


def lint_text(path, text):
    """Python or CSS file: CSS regions plus copy and Streamlit calls."""
    regions = css_regions(text) if path.suffix == '.py' else [(0, text)]
    for base, css in regions:
        lint_css(path, text, base, css)
    if path.suffix != '.py':
        return
    for m in re.finditer(r'page_icon\s*=\s*([\'"])(.*?)\1', text):
        if EMOJI.search(m.group(2)):
            report('FAIL', '30a', path, line_of(text, m.start()), 'emoji as page_icon; use ":material/<name>:" or an image file')
    for m in re.finditer(r'(?<![\w])icon\s*=\s*([\'"])(.*?)\1', text):
        if EMOJI.search(m.group(2)):
            report('FAIL', '30a', path, line_of(text, m.start()), 'emoji as an icon')
    for m in re.finditer(r'([\'"])[^\'"\n]*?(\s·\s|\w→|\s→)[^\'"\n]*?\1', text):
        report('REFLEX', '63', path, line_of(text, m.start()), 'middle-dot meta string or arrow glued to text')
    for m in re.finditer(r'\b(seamless(ly)?|robust|empower|supercharge|elevate|effortless(ly)?|unlock|leverage|cutting-edge|game-changer)\b',
                         '\n'.join(re.findall(r'[\'"]([^\'"\n]{12,})[\'"]', text)), re.I):
        report('FAIL', '19', path, 0, f'buzzword "{m.group(0)}" in copy')


# --- contrast ---
def hex_rgb(h):
    h = h.lstrip('#')
    h = ''.join(c * 2 for c in h) if len(h) == 3 else h[:6]
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def luminance(h):
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in hex_rgb(h)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def lint_config(path, contrast):
    try:
        import tomllib
    except ModuleNotFoundError:
        report('REFLEX', 'cfg', path, 0, 'Python 3.11+ needed to read config.toml; skipped')
        return
    theme = tomllib.loads(path.read_text(encoding='utf-8')).get('theme', {})
    if not theme:
        report('FAIL', 'cfg', path, 0, 'no [theme] block: fonts, paper and accent stay Streamlit defaults')
        return
    for key in ('primaryColor', 'backgroundColor', 'textColor', 'font'):
        if key not in theme:
            report('REFLEX', 'cfg', path, 0, f'theme.{key} unset')
    bg = theme.get('backgroundColor', '#ffffff')
    if bg.lower() in ('#fff', '#ffffff', '#000', '#000000'):
        report('REFLEX', '7b', path, 0, f'backgroundColor {bg} is a pure absolute; tint the paper')
    if contrast:
        checks = [('textColor', bg, 4.5, '40'), ('primaryColor', bg, 3.0, '40'),
                  ('textColor', theme.get('secondaryBackgroundColor', bg), 4.5, '40')]
        for key, against, need, gate in checks:
            c = theme.get(key)
            if c and c.startswith('#') and against.startswith('#'):
                r = ratio(c, against)
                if r < need:
                    report('FAIL', gate, path, 0, f'{key} {c} on {against}: {r:.2f}:1, needs {need}:1')
        p = theme.get('primaryColor')
        if p and p.startswith('#'):
            best = max(ratio(p, '#ffffff'), ratio(p, '#000000'))
            if best < 4.5:
                report('FAIL', '41', path, 0, f'primaryColor {p} carries button text at {best:.2f}:1 at best')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('style', type=Path, help='style module (.py) or stylesheet (.css)')
    ap.add_argument('--app', type=Path, nargs='*', default=[], help='app files to check for copy and icon tells')
    ap.add_argument('--config', type=Path, help='.streamlit/config.toml')
    ap.add_argument('--contrast', action='store_true', help='check theme colour contrast')
    args = ap.parse_args()

    lint_text(args.style, args.style.read_text(encoding='utf-8'))
    for p in args.app:
        lint_text(p, p.read_text(encoding='utf-8'))
    if args.config:
        lint_config(args.config, args.contrast)

    order = {'FAIL': 0, 'REFLEX': 1}
    for tier, gate, where, msg in sorted(findings, key=lambda f: (order[f[0]], f[2])):
        print(f'{tier:6} {gate:4} {where}  {msg}')
    fails = sum(f[0] == 'FAIL' for f in findings)
    print(f'\n{fails} FAIL · {len(findings) - fails} REFLEX')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
