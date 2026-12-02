"""The header's 3D city map: a self-contained deck.gl page rendered in a Streamlit component iframe.

Columns of ~1 km rise when it opens; drag, zoom, tilt and turn it, and hover a column for its count. Input is
``mapping.monthly_cells`` output (rounded coordinates, a month and a count, summed here over the period) and
``mapping.area_labels``, so no offense IDs, case numbers or precise locations reach the browser. deck.gl draws
the basemap from Esri's free Dark Gray Canvas raster tiles itself: MapLibre's vector basemap never finishes
loading inside Streamlit's srcdoc iframe. The library loads from a CDN at a pinned version; if it cannot load,
the page says so in place.
"""
import json
from html import escape

from .style import SEQUENTIAL, T

DECK = 'https://unpkg.com/deck.gl@9.1.14/dist.min.js'
ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_{}/MapServer/tile/{{z}}/{{y}}/{{x}}'
BASEMAP, PLACE_NAMES = ESRI.format('Base'), ESRI.format('Reference')  # tile URLs keep {z}/{y}/{x}
FONT_CSS = 'https://fonts.googleapis.com/css2?family=Mona+Sans:wdth,wght@75..125,200..900&display=swap'


def _rgb(hex_colour):
    return [int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]


def page(monthly, period, areas=None):
    """HTML for the component, or None when there is nothing to draw."""
    if monthly is None or monthly.empty:
        return None
    totals = monthly.groupby(['lon', 'lat'], sort=False)['offenses'].sum()
    data = json.dumps({
        'cells': [[round(lon, 3), round(lat, 3), int(k)] for (lon, lat), k in totals.items()],
        'colors': [_rgb(c) for c in SEQUENTIAL],
        'center': [float(monthly['lon'].median()), float(monthly['lat'].median())],
        'areas': [] if areas is None else
        [[str(a), float(lon), float(lat), int(k)]
         for a, lat, lon, k in zip(areas['area'], areas['lat'], areas['lon'], areas['offenses'])],
    }, separators=(',', ':')).replace('</', '<\\/')
    rgb = {'ink_rgb': ', '.join(map(str, _rgb(T['ink']))), 'paper_rgb': ', '.join(map(str, _rgb(T['paper'])))}
    return _TEMPLATE.format(deck=DECK, basemap=BASEMAP, place_names=PLACE_NAMES, font_css=FONT_CSS, data=data,
                            period=escape(period), **rgb, **{k.replace('-', '_'): v for k, v in T.items()})


_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="{font_css}">
<script src="{deck}"></script>
<style>
/* hallmark-streamlit v0.1 · theme: midnight (by request) · shape: app screen · posture: committed · genre: atmospheric */
/* critique: the basemap's own labels are Esri's and cannot take the theme face; the area names and figures carry it. */
:root {{ --paper: {paper}; --paper-2: {paper_2}; --paper-3: {paper_3}; --ink: {ink}; --ink-2: {ink_2};
  --muted: {muted}; --rule-2: {rule_2}; --focus: {focus};
  --font: "Mona Sans", ui-sans-serif, system-ui, sans-serif; --ease: cubic-bezier(.16, 1, .3, 1); }}
html, body {{ margin: 0; height: 100%; background: var(--paper-2); color: var(--ink); font-family: var(--font);
  overflow: clip; overflow-x: clip; }}
.figure, .hint, .attrib, #reset {{ position: absolute; z-index: 1; }}  /* above the canvas deck adds to the body */
.figure {{ top: 20px; left: 24px; pointer-events: none; }}
.figure b {{ display: block; font-weight: 300; font-stretch: 125%; font-size: 64px; line-height: 0.95;
  letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }}
.figure span {{ display: block; margin-top: 8px; font-size: 14px; font-weight: 500; color: var(--ink-2); }}
.hint {{ right: 24px; top: 24px; margin: 0; font-size: 12px; color: var(--muted); background: var(--paper-3);
  padding: 4px 8px; pointer-events: none; }}
.attrib {{ right: 24px; bottom: 20px; margin: 0; font-size: 11px; color: var(--muted); background: var(--paper-3);
  padding: 2px 6px; }}
.attrib a {{ color: var(--muted); }}
#reset {{ left: 24px; bottom: 20px; font: 500 14px/1 var(--font); color: var(--ink); background: var(--paper-3);
  border: 1px solid var(--rule-2); border-radius: 0; padding: 10px 16px; cursor: pointer;
  transition: background-color 120ms var(--ease); }}
#reset:hover {{ background: var(--paper-2); }}
#reset:focus-visible {{ outline: 2px solid var(--focus); outline-offset: 2px; }}
.note {{ position: absolute; inset: 0; display: grid; place-items: center; margin: 0; color: var(--muted); font-size: 15px; }}
@media (prefers-reduced-motion: reduce) {{ #reset {{ transition: none; }} }}
</style></head>
<body>
<div class="figure" aria-live="polite"><b id="total">0</b><span>mapped nighttime reported offenses, {period}</span></div>
<p class="hint">Drag to move, scroll to zoom, right-drag or Ctrl-drag to tilt and turn</p>
<button id="reset" type="button">Reset view</button>
<p class="attrib">Basemap: Esri, HERE, Garmin, &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors</p>
<script>
const D = {data};
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const fmt = new Intl.NumberFormat('en-US');
const $ = id => document.getElementById(id);

if (!window.deck) {{
  document.body.insertAdjacentHTML('beforeend', '<p class="note">The map needs the deck.gl library, which could '
    + 'not load. The tables below are unaffected.</p>');
  throw new Error('library unavailable');
}}

// Heights are linear in the count; colour is square-root so the middle of the range separates.
const q = (xs, p) => {{ const s = xs.slice().sort((a, b) => a - b); return s[Math.floor(p * (s.length - 1))] || 1; }};
const top99 = q(D.cells.map(c => c[2]), 0.995), ramp = D.colors;
function colour(v) {{
  const t = Math.sqrt(Math.min(1, v / top99)) * (ramp.length - 1), i = Math.floor(t), f = t - i;
  const a = ramp[i], b = ramp[Math.min(i + 1, ramp.length - 1)];
  return [0, 1, 2].map(k => Math.round(a[k] + (b[k] - a[k]) * f)).concat(225);
}}

let rising = true;  // columns are drawn flat once, then grow
const columns = () => new deck.ColumnLayer({{
  id: 'nights', data: D.cells, getPosition: c => [c[0], c[1]],
  diskResolution: 6, radius: 430, angle: 30, coverage: 0.92, extruded: true, pickable: true,
  getElevation: c => rising ? 0 : Math.min(1, c[2] / top99) * 9000, getFillColor: c => colour(c[2]),
  material: {{ ambient: 0.6, diffuse: 0.5, shininess: 8 }}, updateTriggers: {{ getElevation: [rising] }},
  transitions: still ? {{}} : {{ getElevation: {{ duration: 1400, easing: t => 1 - Math.pow(1 - t, 3) }} }}
}});
const labels = new deck.TextLayer({{
  id: 'areas', data: D.areas, getPosition: a => [a[1], a[2]], getText: a => a[0],
  getSize: 14, getColor: [{ink_rgb}], fontFamily: 'Mona Sans, sans-serif', fontWeight: 600,
  background: true, getBackgroundColor: [{paper_rgb}, 210], backgroundPadding: [6, 3], billboard: true,
  parameters: {{ depthCompare: 'always' }},
  extensions: [new deck.CollisionFilterExtension()], collisionTestProps: {{ sizeScale: 1.5 }},
  getCollisionPriority: a => Math.min(1000, a[3] / 20)  // busier areas keep their name when labels collide
}});
const tiles = (id, url) => new deck.TileLayer({{
  id, data: url, minZoom: 0, maxZoom: 16, tileSize: 256,
  renderSubLayers: props => {{
    const {{ west, south, east, north }} = props.tile.bbox;
    return new deck.BitmapLayer(props, {{ data: null, image: props.data, bounds: [west, south, east, north] }});
  }}
}});
const basemap = tiles('basemap', '{basemap}'), placeNames = tiles('place-names', '{place_names}');

const flatView = {{ longitude: D.center[0], latitude: D.center[1], zoom: 9.3, pitch: 0, bearing: 0 }};
const tallView = {{ ...flatView, zoom: 9.5, pitch: 50, bearing: -15 }};
const glide = ms => ({{ transitionDuration: still ? 0 : ms,
  transitionInterpolator: new deck.LinearInterpolator({{ transitionProps: ['longitude', 'latitude', 'pitch', 'bearing', 'zoom'] }}) }});
// deck makes its own canvas. Handing it a canvas or a parent in 9.1 stacks a second drawing canvas over the one
// it listens on, and drag, zoom and tilt never arrive.
const map = new deck.DeckGL({{
  initialViewState: flatView,
  controller: {{ dragRotate: true, touchRotate: true, keyboard: true }},
  getTooltip: ({{ object, layer }}) => object && layer && layer.id === 'nights' && {{
    text: fmt.format(object[2]) + ' mapped nighttime reported offenses in this ~1 km area',
    style: {{ background: '{paper_3}', color: '{ink}', font: '13px ' + getComputedStyle(document.body).fontFamily }}
  }}
}});
const draw = () => map.setProps({{ layers: [basemap, placeNames, columns(), labels] }});
document.querySelectorAll('canvas').forEach(c => {{ c.setAttribute('role', 'img');
  c.setAttribute('aria-label', '3D map of mapped nighttime reported offenses by approximate 1 km area, {period}'); }});

$('reset').addEventListener('click', () => map.setProps({{ initialViewState: {{ ...tallView, ...glide(900) }} }}));

// The opening, once: the figure counts up, the city tilts up from flat while the columns grow.
(function countTo(target) {{
  const start = performance.now(), ms = still ? 0 : 900;
  (function step(now) {{
    const t = ms ? Math.min(1, (now - start) / ms) : 1;
    $('total').textContent = fmt.format(Math.round(target * (1 - Math.pow(1 - t, 3))));
    if (t < 1) requestAnimationFrame(step);
  }})(start);
}})(D.cells.reduce((s, c) => s + c[2], 0));
draw();
map.setProps({{ initialViewState: {{ ...tallView, ...glide(1400) }} }});
requestAnimationFrame(() => {{ rising = false; draw(); }});
</script>
</body></html>
"""
