"""The header's city map: a self-contained deck.gl page rendered in a Streamlit component iframe.

It opens flat (2D): every ~100 m cell as a point of light sized in screen pixels, so zooming in shows where the
reports fall and zooming out shows where they gather by brightness. A toggle tilts it into 3D columns of ~1 km. Input is ``mapping.monthly_cells`` output (rounded coordinates, a month and a count) and
``mapping.area_labels``, so no offense IDs, case numbers or precise locations reach the browser. Cells are
pre-aggregated here, so the browser never re-aggregates and the month play-through only animates heights.
deck.gl draws the basemap from Esri's free Dark Gray Canvas raster tiles itself: MapLibre's vector basemap never finishes loading
inside Streamlit's srcdoc iframe. Libraries load from a CDN at a pinned version; if they cannot load, the page
says so in place.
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


def page(monthly, period, areas=None, fine=None):
    """HTML for the component, or None when there is nothing to draw."""
    if monthly is None or monthly.empty:
        return None
    grid = monthly.pivot_table(index=['lon', 'lat'], columns='month', values='offenses', aggfunc='sum', fill_value=0)
    months = list(grid.columns)
    cells = [[round(lon, 3), round(lat, 3), [int(v) for v in row]]
             for (lon, lat), row in zip(grid.index, grid.to_numpy())]
    index = {m: i for i, m in enumerate(months)}
    points = [] if fine is None else [[round(lon, 3), round(lat, 3), index[m], int(k)]
                                      for lon, lat, m, k in zip(fine['lon'], fine['lat'], fine['month'], fine['offenses'])
                                      if m in index]
    data = json.dumps({
        'cells': cells, 'fine': points, 'labels': [m.strftime('%b %Y') for m in months],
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
/* critique: the basemap's own labels are CARTO's and cannot take the theme face; the area names and figures carry it. */
:root {{ --paper: {paper}; --paper-2: {paper_2}; --paper-3: {paper_3}; --ink: {ink}; --ink-2: {ink_2};
  --muted: {muted}; --rule-2: {rule_2}; --accent: {accent}; --accent-ink: {accent_ink}; --focus: {focus};
  --font: "Mona Sans", ui-sans-serif, system-ui, sans-serif; --ease: cubic-bezier(.16, 1, .3, 1); }}
html, body {{ margin: 0; height: 100%; background: var(--paper-2); color: var(--ink); font-family: var(--font);
  overflow: clip; overflow-x: clip; }}
#map {{ position: absolute; inset: 0; z-index: 0; }}
.figure, .controls, .hint, .attrib {{ z-index: 1; }}  /* above deck's canvas, which takes pointer events */
.figure {{ position: absolute; top: 20px; left: 24px; pointer-events: none; }}
.figure b {{ display: block; font-weight: 300; font-stretch: 125%; font-size: 64px; line-height: 0.95;
  letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }}
.figure span {{ display: block; margin-top: 8px; font-size: 14px; font-weight: 500; color: var(--ink-2); }}
.controls {{ position: absolute; left: 24px; right: 24px; bottom: 20px; display: flex; align-items: center; gap: 16px;
  background: var(--paper-3); padding: 12px 16px; }}
button {{ font: 500 14px/1 var(--font); border-radius: 0; padding: 10px 16px; cursor: pointer;
  transition: background-color 120ms var(--ease), color 120ms var(--ease); }}
#play {{ color: var(--accent-ink); background: var(--accent); border: 1px solid var(--accent); min-width: 128px; }}
#play:hover {{ background: var(--focus); }}
.views {{ display: flex; }}
.views button {{ color: var(--ink); background: transparent; border: 1px solid var(--rule-2); min-width: 52px; }}
.views button + button {{ border-left: 0; }}
.views button[aria-pressed="true"] {{ background: var(--ink); color: var(--paper); border-color: var(--ink); }}
.views button:hover:not([aria-pressed="true"]) {{ background: var(--paper-2); }}
button:focus-visible, input:focus-visible {{ outline: 2px solid var(--focus); outline-offset: 2px; }}
input[type=range] {{ flex: 1; min-width: 0; accent-color: var(--accent); }}
.month {{ min-width: 92px; text-align: right; font-size: 14px; font-weight: 500; font-variant-numeric: tabular-nums; }}
.note {{ position: absolute; inset: 0; display: grid; place-items: center; color: var(--muted); font-size: 15px; }}
.attrib {{ position: absolute; right: 24px; bottom: 84px; font-size: 11px; color: var(--muted);
  background: var(--paper-3); padding: 2px 6px; }}
.attrib a {{ color: var(--muted); }}
.hint {{ position: absolute; right: 24px; top: 24px; font-size: 12px; color: var(--muted); background: var(--paper-3);
  padding: 4px 8px; }}
@media (prefers-reduced-motion: reduce) {{ button {{ transition: none; }} }}
</style></head>
<body>
<div id="map" role="img" aria-label="Map of mapped nighttime reported offenses by approximate 1 km area, {period}"></div>
<div class="figure" aria-live="polite"><b id="total">0</b><span id="caption">mapped nighttime reported offenses, all months</span></div>
<p class="hint">Drag to move, scroll to zoom, right-drag to tilt and turn</p>
<p class="attrib">Basemap: Esri, HERE, Garmin, &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors</p>
<div class="controls">
  <div class="views" role="group" aria-label="Map view">
    <button type="button" id="flat" aria-pressed="true">2D</button><button type="button" id="tall" aria-pressed="false">3D</button>
  </div>
  <button id="play" type="button">Play the months</button>
  <input id="slider" type="range" min="0" value="0" step="1" aria-label="Month">
  <span class="month" id="month">All months</span>
</div>
<script>
const D = {data};
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const fmt = new Intl.NumberFormat('en-US');
const $ = id => document.getElementById(id);
const n = D.labels.length;
$('slider').max = n;  // 0 = all months, 1..n = one month

if (!window.deck) {{
  $('map').innerHTML = '<p class="note">The map needs the deck.gl library, which could not load. '
    + 'The tables below are unaffected.</p>';
  throw new Error('libraries unavailable');
}}

// Every cell carries all months; "all months" is their sum. Heights and colours share one scale per mode,
// so a taller column in May means more than a shorter one in March.
for (const c of D.cells) c.push(c[2].reduce((a, b) => a + b, 0));
const q = (xs, p) => {{ const s = xs.slice().sort((a, b) => a - b); return s[Math.floor(p * (s.length - 1))] || 1; }};
const topAll = q(D.cells.map(c => c[3]), 0.995), topMonth = q(D.cells.flatMap(c => c[2]), 0.995);
const ramp = D.colors;
function colour(v, top, linear = false) {{
  // columns: square-root colour so the middle separates (heights stay linear); points: linear, so only the
  // densest places burn bright when they pile up at low zoom
  const r = Math.min(1, v / top), t = (linear ? r : Math.sqrt(r)) * (ramp.length - 1), i = Math.floor(t), f = t - i;
  const a = ramp[i], b = ramp[Math.min(i + 1, ramp.length - 1)];
  return [0, 1, 2].map(k => Math.round(a[k] + (b[k] - a[k]) * f)).concat(v ? 225 : 0);
}}

// The 2D layer: ~100 m cells, all months summed or one month, faintest drawn first so bright ones sit on top.
const fineAll = (() => {{
  const m = new Map();
  for (const [lon, lat, , k] of D.fine) {{ const key = lon + ',' + lat, c = m.get(key); if (c) c[2] += k; else m.set(key, [lon, lat, k]); }}
  return [...m.values()].sort((a, b) => a[2] - b[2]);
}})();
const fineByMonth = D.labels.map(() => []);
for (const [lon, lat, i, k] of D.fine) fineByMonth[i].push([lon, lat, k]);
fineByMonth.forEach(a => a.sort((x, y) => x[2] - y[2]));
const topFineAll = q(fineAll.map(p => p[2]), 0.995), topFineMonth = q(D.fine.map(r => r[3]), 0.995);

let month = 0, tall = false, rising = false, shown = 0, timer = null, ready = false;  // no transitions on the first draw
const value = c => month === 0 ? c[3] : c[2][month - 1];
const scaleTop = () => month === 0 ? topAll : topMonth;  // not `top`: that is window.top

function columns() {{
  const t = scaleTop();
  return new deck.ColumnLayer({{
    id: 'nights', data: D.cells, getPosition: c => [c[0], c[1]],
    diskResolution: 6, radius: 430, angle: 30, coverage: 0.92, extruded: true, pickable: true,
    getElevation: c => rising ? 0 : Math.min(1, value(c) / t) * 9000,  // rising: drawn at 0 for one frame, then grows
    getFillColor: c => colour(value(c), t),
    material: {{ ambient: 0.6, diffuse: 0.5, shininess: 8 }},
    updateTriggers: {{ getElevation: [month, rising], getFillColor: [month] }},
    transitions: still || !ready ? {{}} : {{ getElevation: {{ duration: 650, easing: t => 1 - Math.pow(1 - t, 3) }},
                                   getFillColor: {{ duration: 450 }} }}
  }});
}}
function points() {{
  const data = month === 0 ? fineAll : fineByMonth[month - 1], t = month === 0 ? topFineAll : topFineMonth;
  return new deck.ScatterplotLayer({{
    id: 'points', data, getPosition: p => [p[0], p[1]], radiusUnits: 'pixels', stroked: false, pickable: true,
    getRadius: p => 1.5 + 5 * Math.sqrt(Math.min(1, p[2] / t)), getFillColor: p => colour(p[2], t, true),
    updateTriggers: {{ getRadius: [month], getFillColor: [month] }}
  }});
}}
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
const map = new deck.DeckGL({{
  parent: $('map'), initialViewState: flatView, controller: true,
  getTooltip: ({{ object, layer }}) => object && layer && (layer.id === 'nights' || layer.id === 'points') && {{
    text: fmt.format(layer.id === 'points' ? object[2] : value(object)) + ' mapped nighttime reported offenses, about '
      + (layer.id === 'points' ? '100 m' : '1 km') + ' area, '
      + (month === 0 ? 'all months' : D.labels[month - 1]),
    style: {{ background: '{paper_3}', color: '{ink}', font: '13px ' + getComputedStyle(document.body).fontFamily }}
  }}
}});
const draw = () => map.setProps({{ layers: [basemap, placeNames, tall ? columns() : points(), labels] }});

function countTo(target) {{  // the figure runs to its new value; instant under reduced motion
  const from = shown, start = performance.now(), ms = still ? 0 : 600;
  (function step(now) {{
    const t = ms ? Math.min(1, (now - start) / ms) : 1;
    shown = Math.round(from + (target - from) * (1 - Math.pow(1 - t, 3)));
    $('total').textContent = fmt.format(shown);
    if (t < 1) requestAnimationFrame(step);
  }})(start);
}}

function show(i) {{
  month = i; $('slider').value = i;
  const name = i === 0 ? 'all months' : D.labels[i - 1];
  $('month').textContent = i === 0 ? 'All months' : D.labels[i - 1];
  $('caption').textContent = 'mapped nighttime reported offenses, ' + name;
  countTo(D.cells.reduce((s, c) => s + value(c), 0));
  draw();
}}
function setView(next) {{
  tall = next;
  $('flat').setAttribute('aria-pressed', String(!tall)); $('tall').setAttribute('aria-pressed', String(tall));
  map.setProps({{ initialViewState: {{ ...(tall ? tallView : flatView),
    transitionDuration: still ? 0 : 1400, transitionInterpolator: new deck.LinearInterpolator({{ transitionProps: ['pitch', 'bearing', 'zoom'] }}) }} }});
  rising = tall && !still;  // columns start flat and grow as the camera tilts
  draw();
  if (rising) requestAnimationFrame(() => {{ rising = false; draw(); }});
}}
function stop() {{ clearInterval(timer); timer = null; $('play').textContent = 'Play the months'; }}

$('flat').addEventListener('click', () => setView(false));
$('tall').addEventListener('click', () => setView(true));
$('play').addEventListener('click', () => {{
  if (timer) return stop();
  $('play').textContent = 'Pause';
  if (month >= n) show(0);
  timer = setInterval(() => month >= n ? stop() : show(month + 1), 900);
}});
$('slider').addEventListener('input', () => {{ stop(); show(Number($('slider').value)); }});

show(0);
ready = true;
</script>
</body></html>
"""
