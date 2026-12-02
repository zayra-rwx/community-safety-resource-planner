"""Hallmark themes for Streamlit: deal three themes, or print one theme's tokens.

    python hs_theme.py deal --prompt "crime dashboard for a city lighting manager"
    python hs_theme.py tokens almanac

Standard library only. Reads the sibling `hallmark` skill's theme files.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
THEMES = HERE.parent.parent / 'hallmark' / 'references' / 'themes'

# Words that make a theme fit a working data screen, weighted on top of prompt matches.
DATA_WORDS = {'dashboard', 'data', 'analytics', 'tables', 'statistics', 'research', 'dataset', 'records',
              'figures', 'reference', 'report', 'map', 'civic', 'government', 'public', 'tool', 'admin',
              'b2b', 'platform', 'enterprise', 'index', 'directory', 'infra', 'finance', 'audit'}


def load_index():
    path = THEMES / 'index.json'
    if not path.exists():
        sys.exit(f'Hallmark theme index not found at {path}. Install the hallmark skill beside this one.')
    return json.loads(path.read_text(encoding='utf-8'))['themes']


def deal(prompt, count=3):
    words = set(re.findall(r'[a-z0-9]+', prompt.lower()))
    scored = []
    for t in load_index():
        keys = {k.lower() for k in t.get('keywords', [])}
        key_words = {w for k in keys for w in k.split()}
        score = 3 * len(words & key_words) + len(DATA_WORDS & key_words)
        if t.get('posture') == 'restrained':
            score += 1  # app screens keep the accent as a signal
        if t.get('paper', {}).get('band') == 'dark':
            score -= 1  # dark dashboards read as costume unless asked for
        scored.append((score, t['slug'], t))
    scored.sort(key=lambda s: (-s[0], s[1]))
    for score, _, t in scored[:count]:
        print(f"{t['name']} ({t['slug']}) · score {score} · genre {t['genre']} · {t['posture']}")
        print(f"  material: {t['material']}")
        print(f"  picture:  {THEMES / (t['slug'] + '.jpg')}")
        print(f"  file:     {THEMES / (t['slug'] + '.md')}")


# --- OKLCH -> sRGB hex (Björn Ottosson's OKLab matrices) ---
def oklch_to_hex(L, C, H):
    a, b = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
           -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
           -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)

    def gamma(x):
        x = min(max(x, 0.0), 1.0)
        return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055

    return '#' + ''.join(f'{round(gamma(c) * 255):02x}' for c in rgb)


OKLCH = re.compile(r'oklch\(\s*([\d.]+)%\s+([\d.]+)\s+([\d.]+)\s*\)')


def theme_tokens(slug):
    path = THEMES / f'{slug}.md'
    if not path.exists():
        sys.exit(f'No theme {slug!r} in {THEMES}')
    src = path.read_text(encoding='utf-8')
    block = re.search(r'## Tokens\s*```css\s*(.*?)```', src, re.S)
    if not block:
        sys.exit(f'{path} has no Tokens block')
    tokens = {}
    for name, value in re.findall(r'--([\w-]+)\s*:\s*([^;]+);', block.group(1)):
        m = OKLCH.fullmatch(value.strip())
        tokens[name] = oklch_to_hex(float(m[1]) / 100, float(m[2]), float(m[3])) if m else value.strip()
    return tokens


def font_spec(stack):
    """'"Hanken Grotesk", ui-sans-serif, ...' -> 'Hanken Grotesk:<google css url>, sans-serif'."""
    m = re.match(r'\s*"([^"]+)"', stack or '')
    if not m:
        return None
    face = m[1]
    generic = 'monospace' if 'mono' in stack else 'serif' if 'serif' in stack and 'sans' not in stack else 'sans-serif'
    url = f"https://fonts.googleapis.com/css2?family={face.replace(' ', '+')}:wght@400;500;600;700&display=swap"
    return f'{face}:{url}, {generic}'


def print_tokens(slug):
    t = theme_tokens(slug)
    radius = t.get('radius-card', '0.5rem')
    radius = '0px' if radius in ('0', '0px') else radius
    print('# --- .streamlit/config.toml ---')
    print('[theme]')
    paper = t.get('color-paper', '#f7f7f5')
    dark = int(paper[1:3], 16) < 0x60
    pairs = [('base', 'dark' if dark else 'light'),
             ('primaryColor', t.get('color-accent')),
             ('backgroundColor', paper),
             ('secondaryBackgroundColor', t.get('color-paper-2')),
             ('textColor', t.get('color-ink')),
             ('linkColor', t.get('color-ink')),
             ('borderColor', t.get('color-rule')),
             ('showWidgetBorder', True),
             ('font', font_spec(t.get('font-body'))),
             ('headingFont', font_spec(t.get('font-display'))),
             ('codeFont', font_spec(t.get('font-outlier'))),
             ('baseFontSize', 16),
             ('baseRadius', radius),
             ('buttonRadius', t.get('radius-pill', radius)),
             ('dataframeHeaderBackgroundColor', t.get('color-paper-2')),
             ('dataframeHeaderTextColor', t.get('color-muted')),
             ('dataframeBorderColor', t.get('color-rule'))]
    for key, value in pairs:
        if value is None:
            continue
        print(f'{key} = {str(value).lower() if isinstance(value, bool) else value if isinstance(value, int) else json.dumps(value)}')
    print('\n[theme.sidebar]')
    print(f'backgroundColor = {json.dumps(t.get("color-paper-2", paper))}')
    print('\n# --- Python token dict (one source for CSS and Plotly) ---')
    print('T = {')
    for k, v in t.items():
        if k.startswith('color-'):
            print(f"    {k[6:]!r}: {v!r},")
    print('}')
    print('\n# --- other tokens (fonts, radius, tracking) ---')
    for k, v in t.items():
        if not k.startswith('color-'):
            print(f'--{k}: {v};')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('deal')
    d.add_argument('--prompt', required=True)
    d.add_argument('--count', type=int, default=3)
    k = sub.add_parser('tokens')
    k.add_argument('slug')
    args = p.parse_args()
    if args.cmd == 'deal':
        deal(args.prompt, args.count)
    else:
        print_tokens(args.slug)


if __name__ == '__main__':
    main()
