// War Map for one state (?st=nj): 2024 presidential results by precinct or town, loaded
// county by county, and the state's Republican committee structure where documented.
'use strict';

const STYLE = 'https://tiles.openfreemap.org/styles/dark';
const COUNTIES = 'https://cdn.jsdelivr.net/npm/us-atlas@3.0.1/counties-10m.json';
const SUPPORTED = 'al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok or ri sc sd tn tx ut vt va wa wv wi wy'.split(' ');
const LOAD_ALL = 2500;
const LOAD_ZOOM = 7.4;          // otherwise counties load once zoomed in this far
const COLORS = {r: ['#e8a29b', '#d4605a', '#a8302f'], d: ['#9cc3e4', '#4f8fc9', '#245f9e'], tie: '#9b7bb5', none: '#5b6676'};
const UNKNOWN_SEAT = '#6b7891';
const CHAIR_SHADES = ['#4a3440', '#7a3040', '#a8333f', '#d9434c'], CHAIR_STEPS = [.10, .25, .50];   // share of seats open, as on the PA map
const METHOD_LABEL = {roster: 'Committee roster', election_results: 'Committee election results', candidate_listing: 'Candidate filings', seat_allocation: 'Seat allocation', none_found: 'No public record found'};

const $ = id => document.getElementById(id);
const fmt = n => n.toLocaleString('en-US');
const pct = (a, b) => b ? (100 * a / b).toFixed(1) + '%' : '—';
const st = (new URLSearchParams(location.search).get('st') || '').toLowerCase();
let info, committee = null, map, layer = 'results', popup;
const loaded = new Map(), features = [];
let updateTimer;

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'text') el.textContent = v; else if (k.startsWith('on')) el.addEventListener(k.slice(2), v); else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) el.append(kid);
  return el;
}
const margin = p => p.total ? (p.rep - p.dem) / p.total : null;
function colorFor(m) {
  if (m == null) return COLORS.none;
  if (m === 0) return COLORS.tie;
  const s = Math.abs(m) >= .3 ? 2 : Math.abs(m) >= .1 ? 1 : 0;
  return (m > 0 ? COLORS.r : COLORS.d)[s];
}
const marginText = m => m == null ? 'Counts unavailable' : m === 0 ? 'Tied' : (m > 0 ? 'Trump +' : 'Harris +') + (Math.abs(m) * 100).toFixed(1);
const unitWord = (n = 2) => info.unit === 'town' ? (n === 1 ? 'town' : 'towns') : (n === 1 ? 'precinct' : 'precincts');

function voteBlock(p) {
  const other = Math.max(0, p.total - p.rep - p.dem);
  return [
    h('div', {class: 'vbar'}, h('span', {style: `width:${100 * p.rep / p.total || 0}%`}), h('span', {style: `width:${100 * p.dem / p.total || 0}%`})),
    h('div', {class: 'vrow'}, h('span', {text: `Trump ${fmt(p.rep)} (${pct(p.rep, p.total)})`}), h('span', {text: `Harris ${fmt(p.dem)} (${pct(p.dem, p.total)})`})),
    h('div', {class: 'kv'}, h('span', {text: 'Margin'}), h('span', {text: marginText(margin(p))}), h('span', {text: 'Other and write-ins'}), h('span', {text: fmt(other)}),
      h('span', {text: 'Total votes'}), h('span', {text: fmt(p.total)}))];
}

const countySeats = slug => committee?.counties?.find(c => c.slug === slug);
const committeeFiles = new Map();
function committeeSeatRecords(c, count) {
  const details = h('details', {class: 'committee-records'});
  const content = h('div', {class: 'committee-record-content'});
  details.append(h('summary', {text: `Explore ${fmt(count)} committee seat records`}), content);
  details.addEventListener('toggle', async () => {
    if (!details.open || details.dataset.loaded) return;
    details.dataset.loaded = 'true';
    content.textContent = 'Loading seat records…';
    try {
      if (!committeeFiles.has(c.slug)) committeeFiles.set(c.slug,
        fetch(`../states/${st}/committee/${c.slug}.json`).then(response => {
          if (!response.ok) throw Error(`HTTP ${response.status}`);
          return response.json();
        }));
      const data = await committeeFiles.get(c.slug);
      const rows = (data.precincts || []).flatMap(unit => (unit.seats || []).map(seat => ({unit: unit.name, seat})));
      if (rows.length !== count) throw Error(`listed ${rows.length} seats; county summary says ${count}`);
      const rank = seat => seat.holder ? 0 : seat.status === 'filled' ? 1
        : seat.status === 'empty' ? 2 : seat.status === 'empty_no_filer' ? 3 : 4;
      rows.sort((a, b) => rank(a.seat) - rank(b.seat)
        || a.unit.localeCompare(b.unit, undefined, {numeric: true})
        || String(a.seat.seat).localeCompare(String(b.seat.seat), undefined, {numeric: true}));
      const list = h('ol', {class: 'committee-record-list'});
      const more = h('button', {type: 'button', class: 'committee-more'});
      let shown = 0;
      const showMore = () => {
        for (const {unit, seat} of rows.slice(shown, shown + 100)) {
          const status = seat.status === 'filled' ? (seat.holder || 'Filled at source date; name unverified')
            : seat.status === 'empty' ? 'Empty at source date'
              : seat.status === 'empty_no_filer' ? 'No filed candidate; occupancy unverified' : 'Occupancy unverified';
          list.append(h('li', {}, h('strong', {text: `${unit} · ${seat.seat}`}),
            h('span', {text: status}),
            seat.source_url ? h('a', {href: seat.source_url, target: '_blank', rel: 'noopener noreferrer',
              text: `Source${seat.source_checked_at ? ` · checked ${seat.source_checked_at}` : ''}`}) : null));
        }
        shown = Math.min(rows.length, shown + 100);
        more.hidden = shown >= rows.length;
        more.textContent = `Show more (${fmt(rows.length - shown)} remaining)`;
      };
      more.addEventListener('click', showMore);
      content.replaceChildren(h('p', {text: 'Statuses reflect the cited election or roster date; later appointments may have changed them.'}), list, more);
      showMore();
    } catch (error) {
      details.dataset.loaded = '';
      content.textContent = `Could not load seat records: ${error.message}`;
      committeeFiles.delete(c.slug);
    }
  });
  return details;
}
function openShare(t) { return t && t.seats ? t.empty / t.seats : null; }
function chairColor(slug) {
  const r = countySeats(slug);
  const complete = r && r.coverage !== 'partial' && r.method !== 'none_found' &&
    r.totals.seats > 0 && r.totals.unknown === 0 && (r.totals.empty_no_filer || 0) === 0;
  const v = complete ? openShare(r.totals) : null;
  if (v == null) return UNKNOWN_SEAT;
  return CHAIR_SHADES[CHAIR_STEPS.filter(x => v >= x).length];
}
function seatBlock(t, label) {
  const doc = t.filled + t.empty;
  return h('div', {class: 'kv'},
    h('span', {text: label}), h('span', {text: fmt(t.seats)}),
    h('span', {text: 'Filled'}), h('span', {text: `${fmt(t.filled)} (${pct(t.filled, t.seats)})`}),
    h('span', {text: 'Empty at source date'}), h('span', {text: `${fmt(t.empty)} (${pct(t.empty, t.seats)})`}),
    h('span', {text: 'No filed candidate; occupancy unverified'}), h('span', {text: `${fmt(t.empty_no_filer || 0)} (${pct(t.empty_no_filer || 0, t.seats)})`}),
    h('span', {text: 'Not known'}), h('span', {text: `${fmt(t.unknown)} (${pct(t.unknown, t.seats)})`}),
    h('span', {text: 'Empty, of verified statuses'}), h('span', {text: pct(t.empty, doc)}));
}
function crossCountyCommitteeBlock(cross) {
  if (!cross?.districts?.length) return null;
  const details = h('details', {class: 'committee-records'});
  details.append(h('summary', {text: `Explore ${fmt(cross.totals.seats)} cross-county party seats`}));
  for (const district of cross.districts) {
    const list = h('ol', {class: 'committee-record-list'});
    for (const seat of district.seats) list.append(h('li', {},
      h('strong', {text: seat.seat}),
      h('span', {text: seat.holder || 'Current occupant unverified'}),
      seat.source_url ? h('a', {href: seat.source_url, target: '_blank', rel: 'noopener noreferrer',
        text: `Official source · checked ${seat.source_checked_at}`}) : null));
    details.append(h('div', {class: 'committee-record-content'},
      h('p', {text: `${district.name} · ${district.counties.join(' and ')}`}), list));
  }
  return h('div', {style: 'margin-top:8px'},
    h('div', {text: `${fmt(cross.totals.seats)} cross-county party seats listed separately from county totals.`}),
    seatBlock(cross.totals, 'Cross-county party seats'), details,
    h('p', {text: cross.notes}));
}
function committeeNote() {
  if (committee?.structure) {
    const c = committee.structure;
    const partial = (committee.counties || []).filter(row => row.coverage === 'partial' && row.totals.seats);
    const partialTotals = partial.reduce((totals, row) => {
      for (const field of ['seats', 'filled', 'empty', 'empty_no_filer', 'unknown'])
        totals[field] += row.totals[field] || 0;
      return totals;
    }, {seats: 0, filled: 0, empty: 0, empty_no_filer: 0, unknown: 0});
    return h('div', {class: 'note'}, h('b', {text: 'Republican committee seats'}),
      h('div', {text: c.summary}),
      c.source ? h('div', {}, h('a', {href: c.source, text: c.source_title || 'Official source'}), ` · checked ${committee.checked_at}`) : null,
      c.law_source ? h('div', {}, h('a', {href: c.law_source, text: c.law_title || 'State law'})) : null,
      c.membership_filing_law ? h('div', {}, h('a', {href: c.membership_filing_law, text: 'Committee membership filing law'}), ' · filed lists are a potential roster source') : null,
      c.membership_filing_form ? h('div', {}, h('a', {href: c.membership_filing_form, text: 'Official membership filing form'}), ' · form only; no seat count established') : null,
      c.county_directory ? h('div', {}, h('a', {href: c.county_directory, text: 'Official county party directory'})) : null,
      c.source_directory ? h('div', {}, h('a', {href: c.source_directory, text: 'Party and election source directory'}), ' · links are sources to check, not verified seats') : null,
      c.apportionment_source ? h('div', {}, h('a', {href: c.apportionment_source, text: 'Committee apportionment source'})) : null,
      c.party_reorganization_source ? h('div', {}, h('a', {href: c.party_reorganization_source, text: 'Party reorganization records'})) : null,
      c.state_database ? h('div', {}, h('a', {href: c.state_database, text: 'Statewide election results database'}), ' · district results only when published; no committee inventory verified here') : null,
      c.committee_registration_directory ? h('div', {}, h('a', {href: c.committee_registration_directory, text: 'Official town-committee registry'}), ' · treasurer contacts only; committee seats and membership unverified') : null,
      c.ward_data_source ? h('div', {}, h('a', {href: c.ward_data_source, text: 'Official municipal ward GIS'}), ' · geography only; committee seats and occupancy unverified') : null,
      h('div', {style: 'margin-top:8px', text: `Complete county inventories: ${committee.counties_counted || 0} of ${committee.counties_total || info.counties.length}.`}),
      committee.totals?.seats ? seatBlock(committee.totals, 'Seats in complete inventories') : null,
      partial.length ? [h('div', {style: 'margin-top:8px', text: `${fmt(partialTotals.seats)} seats listed across ${partial.length} partial county inventories. These are a documented lower bound, not a statewide capacity or vacancy count.`}),
        seatBlock(partialTotals, 'Seats in partial inventories')] : null,
      crossCountyCommitteeBlock(committee.cross_county),
      committee.notes ? h('div', {style: 'margin-top:6px;color:var(--muted)', text: committee.notes}) : null);
  }
  return h('div', {class: 'note warn'}, h('b', {text: 'Committee seats not yet documented'}),
    h('div', {text: `Who holds each Republican committee seat in ${info.name} hasn't been collected from official rosters or results yet. The Empty chairs layer shows every ${info.counties.some(c => c.unit_type === 'county') ? 'mapped area' : unitWord(1)} as not known until it is.`}));
}

function renderHome() {
  const list = [...info.counties].sort((a, b) => a.name.localeCompare(b.name));
  const countyResults = info.counties.filter(c => c.unit_type === 'county').length;
  if (info.unavailable) {
    $('panel').replaceChildren(
      h('p', {class: 'eyebrow', text: 'War Map coverage'}), h('h2', {text: info.name}),
      h('p', {class: 'lede', text: info.unavailable}),
      h('p', {}, h('a', {href: info.source, text: 'Read the source and state caveat'})));
    return;
  }
  $('panel').replaceChildren(
    h('p', {class: 'eyebrow', text: 'War Map'}), h('h2', {text: info.name}),
    h('p', {class: 'lede', text: countyResults
      ? `${info.election}: ${fmt(info.totals.units)} mapped result areas in ${info.counties.length} counties. ${countyResults} counties show county totals where precinct results cannot be mapped. Zoom in or pick a county to explore.`
      : `${info.election}: ${fmt(info.totals.units)} ${unitWord()} in ${info.counties.length} counties. Zoom in or pick a county to see ${unitWord()}.`}),
    ...voteBlock(info.totals),
    ...(info.coverage_note ? [h('div', {class: 'note warn', text: info.coverage_note})] : []),
    committeeNote(),
    h('h3', {text: 'Counties'}),
    h('ul', {class: 'clist'}, list.map(c => h('li', {onclick: () => openCounty(c)}, h('span', {text: c.name}), h('small', {text: marginText(margin(c))})))));
}

function renderCounty(c) {
  const units = features.filter(f => f.properties.county === c.slug).sort((a, b) => a.properties.name.localeCompare(b.properties.name, undefined, {numeric: true}));
  const countyResult = c.unit_type === 'county';
  $('panel').replaceChildren(
    h('button', {class: 'back', onclick: () => { renderHome(); fitBox(info.bbox); }, text: '← ' + info.name}),
    h('p', {class: 'eyebrow', text: 'County'}), h('h2', {text: c.name}),
    h('p', {class: 'lede', text: countyResult ? 'County result mapped; precinct totals are not assigned to this area.' : `${fmt(c.units)} ${unitWord(c.units)} mapped.`}), ...voteBlock(c), countyCommittee(c),
    h('h3', {text: countyResult ? 'County result' : info.unit === 'town' ? 'Towns' : 'Precincts'}),
    h('ul', {class: 'clist'}, units.map(f => h('li', {onclick: () => openUnit(f)}, h('span', {text: f.properties.name}), h('small', {text: marginText(margin(f.properties))})))));
}

function countyCommittee(c) {
  const r = countySeats(c.slug);
  if (!r) return h('div', {class: 'note warn'}, h('b', {text: 'Committee seats'}), h('div', {text: 'Not yet documented for this county.'}));
  return h('div', {class: 'note'}, h('b', {text: 'Republican committee seats'}),
    h('div', {style: 'color:var(--muted)', text: `${METHOD_LABEL[r.method]}${r.election ? ' · ' + r.election : ''} · checked ${r.checked_at}`}),
    r.coverage === 'partial' ? h('div', {style: 'margin-top:6px', text: r.coverage_note || 'Partial seat list.'}) : null,
    r.totals.seats ? seatBlock(r.totals, r.coverage === 'partial' ? 'Seats listed (partial)' : 'Seats') : h('div', {text: 'No seat list could be established from public records.'}),
    r.verified_leadership?.length ? h('div', {style: 'margin-top:8px'},
      h('b', {text: 'Party leadership (separate from seat counts)'}),
      h('ul', {}, r.verified_leadership.map(v => h('li', {}, v.role + ': ',
        h('a', {href: v.source_url, text: v.name}), ` · checked ${v.checked_at}`)))) : null,
    r.totals.seats ? committeeSeatRecords(c, r.totals.seats) : null,
    h('a', {href: `../states/${st}/committee/${c.slug}.json`, text: 'Sources and seat list (JSON)'}));
}
function renderUnit(f) {
  const p = f.properties, c = info.counties.find(x => x.slug === p.county);
  const countyResult = c?.unit_type === 'county';
  $('panel').replaceChildren(
    h('button', {class: 'back', onclick: () => c ? openCounty(c) : renderHome(), text: '← ' + (c ? c.name : info.name)}),
    h('p', {class: 'eyebrow', text: p.unit_label || (info.unit === 'town' ? 'Town' : 'Precinct')}), h('h2', {text: p.name}),
    h('p', {class: 'lede', text: `${c ? c.name + ', ' : ''}${info.name} · ${p.boundary_note || (p.official ? 'official boundary' : 'boundary estimated by the publisher')}`}),
    ...(p.result_note ? [h('p', {class: 'note', text: p.result_note})] : []),
    ...voteBlock(p),
    ...(p.source_url ? [h('p', {class: 'note'}, h('a', {href: p.source_url, target: '_blank', rel: 'noopener noreferrer', text: countyResult ? 'Certified county results' : 'Certified precinct results'}),
      ` · checked ${p.source_checked_at}`)] : []),
    h('div', {class: 'note'}, h('b', {text: 'Committee seats here'}), h('div', {text: countySeats(p.county) ? 'Documented for the county as a whole; see the county panel. Precinct-by-precinct seats are not matched to this map yet.' : 'Not yet documented from an official roster or results.'})));
}

function fitBox(b) { map.fitBounds([[b[0], b[1]], [b[2], b[3]]], {padding: {top: 70, bottom: 60, left: innerWidth > 900 ? 400 : 20, right: 30}, maxZoom: 12}); }
function openCounty(c) { fitBox(c.bbox); loadCounty(c).then(() => renderCounty(c)).catch(err => { $('panel').textContent = err.message; }); }
function openUnit(f) {
  const b = bboxOf(f.geometry); fitBox(b); renderUnit(f);
  map.setFilter('units-hi', ['==', ['get', 'id'], f.properties.id]);
}
function bboxOf(g) {
  let a = [180, 90, -180, -90];
  for (const poly of g.type === 'Polygon' ? [g.coordinates] : g.coordinates) for (const [x, y] of poly[0]) a = [Math.min(a[0], x), Math.min(a[1], y), Math.max(a[2], x), Math.max(a[3], y)];
  return a;
}

async function loadCounty(c) {
  if (!loaded.has(c.slug)) loaded.set(c.slug, fetch(`../states/${st}/${c.slug}.json`).then(r => {
    if (!r.ok) throw Error(`Could not load ${c.name}: HTTP ${r.status}`);
    return r.json();
  }).then(fc => {
    for (const f of fc.features) { f.properties.county = c.slug; f.properties.fill = colorFor(margin(f.properties)); f.properties.chair = chairColor(c.slug); features.push(f); }
    clearTimeout(updateTimer);
    updateTimer = setTimeout(() => map.getSource('units').setData({type: 'FeatureCollection', features}), 80);
  }).catch(err => { loaded.delete(c.slug); throw err; }));
  return loaded.get(c.slug);
}
function loadVisible() {
  if (info.totals.units > LOAD_ALL && map.getZoom() < LOAD_ZOOM) return;
  const b = map.getBounds();
  for (const c of info.counties) if (c.bbox[2] >= b.getWest() && c.bbox[0] <= b.getEast() && c.bbox[3] >= b.getSouth() && c.bbox[1] <= b.getNorth()) loadCounty(c).catch(console.error);
}

function applyLayer() {
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.layer === layer)));
  map.setPaintProperty('units-fill', 'fill-color', layer === 'results' ? ['get', 'fill'] : ['get', 'chair']);
  map.setPaintProperty('units-fill', 'fill-opacity', layer === 'results' ? .78 : .55);
  if (map.getLayer('county-fill')) map.setPaintProperty('county-fill', 'fill-color', ['get', layer === 'results' ? 'fill' : 'chair']);
  const legend = layer === 'results'
    ? [h('span', {}, h('i', {style: 'background:' + COLORS.r[2]}), 'Trump 30+'), h('span', {}, h('i', {style: 'background:' + COLORS.r[1]}), '10–30'), h('span', {}, h('i', {style: 'background:' + COLORS.r[0]}), '0–10'),
       h('span', {}, h('i', {style: 'background:' + COLORS.d[0]}), 'Harris 0–10'), h('span', {}, h('i', {style: 'background:' + COLORS.d[1]}), '10–30'), h('span', {}, h('i', {style: 'background:' + COLORS.d[2]}), '30+'),
       info.totals.units > LOAD_ALL ? h('span', {style: 'color:var(--muted)', text: `Zoom in to load ${unitWord()}`}) : null]
    : [h('span', {text: 'County share of seats open:'}), ...['Under 10%', '10–25%', '25–50%', '50%+'].map((t, i) => h('span', {}, h('i', {style: 'background:' + CHAIR_SHADES[i]}), t)),
       h('span', {}, h('i', {style: 'background:' + UNKNOWN_SEAT}), 'Not fully verified')];
  $('legend').replaceChildren(...legend.filter(Boolean));
}

async function main() {
  if (!SUPPORTED.includes(st)) { location.replace('../anatomy/'); return; }
  info = await (await fetch(`../states/${st}/index.json`)).json();
  try { committee = await (await fetch(`../states/${st}/committee.json`)).json(); } catch { committee = null; }
  document.title = `${info.name} War Map | Young Patriots of Pennsylvania`;
  $('title').textContent = `${info.name} War Map`;
  $('credit').textContent = info.credit;
  if (info.counties?.some(c => c.unit_type === 'county'))
    document.querySelector('.tabs button[data-layer="results"]').textContent = 'Election results';
  renderHome();
  if (info.unavailable) document.querySelector('.tabs').hidden = true;
  map = new maplibregl.Map({container: 'map', style: STYLE, bounds: [[info.bbox[0], info.bbox[1]], [info.bbox[2], info.bbox[3]]],
    fitBoundsOptions: {padding: {top: 70, bottom: 60, left: innerWidth > 900 ? 400 : 20, right: 30}}, attributionControl: {compact: true}});
  map.addControl(new maplibregl.NavigationControl({showCompass: false}), 'top-right');
  popup = new maplibregl.Popup({closeButton: false, closeOnClick: false, offset: 8});
  map.on('load', async () => {
    const empty = {type: 'FeatureCollection', features: []};
    map.addSource('units', {type: 'geojson', data: empty, tolerance: .3});
    map.addLayer({id: 'units-fill', type: 'fill', source: 'units', paint: {'fill-color': ['get', 'fill'], 'fill-opacity': .78}});
    map.addLayer({id: 'units-line', type: 'line', source: 'units', minzoom: 8, paint: {'line-color': '#0a1424', 'line-width': .4, 'line-opacity': .7}});
    map.addLayer({id: 'units-hi', type: 'line', source: 'units', filter: ['==', ['get', 'id'], ''], paint: {'line-color': '#fff', 'line-width': 2.4}});
    applyLayer();
    if (info.totals.units <= LOAD_ALL) info.counties.forEach(c => loadCounty(c).catch(console.error)); else loadVisible();
    try {
      const us = await (await fetch(COUNTIES)).json();
      const byFips = new Map(info.counties.map(c => [c.fips, c]));
      const cs = topojson.feature(us, us.objects.counties).features.filter(f => String(f.id).startsWith(info.fips));
      for (const f of cs) {
        const c = byFips.get(String(f.id));
        f.properties.county = c?.slug || '';
        f.properties.fill = c ? colorFor(margin(c)) : COLORS.none;
        f.properties.chair = c ? chairColor(c.slug) : UNKNOWN_SEAT;
      }
      map.addSource('counties', {type: 'geojson', data: {type: 'FeatureCollection', features: cs}});
      map.addLayer({id: 'county-fill', type: 'fill', source: 'counties', paint: {'fill-color': ['get', layer === 'results' ? 'fill' : 'chair'], 'fill-opacity': .55}}, 'units-fill');
      map.addLayer({id: 'county-line', type: 'line', source: 'counties', paint: {'line-color': '#c9d4e6', 'line-width': ['interpolate', ['linear'], ['zoom'], 6, .6, 10, 1.6], 'line-opacity': .7}});
      map.on('click', 'county-fill', e => {
        if (map.queryRenderedFeatures(e.point, {layers: ['units-fill']}).length) return;
        const c = byFips.get(String(e.features[0].id));
        if (c) openCounty(c);
      });
    } catch { /* county outlines are decoration only */ }
  });
  map.on('moveend', loadVisible);
  map.on('mousemove', 'units-fill', e => {
    map.getCanvas().style.cursor = 'pointer';
    const p = e.features[0].properties;
    popup.setLngLat(e.lngLat).setHTML(`<b>${p.name}</b>${p.unit_label ? ` · ${p.unit_label}` : ''}<br>${layer === 'results' ? marginText(margin(p)) + ` · ${fmt(p.total)} votes` : (countySeats(p.county) ? 'County seats documented; see panel' : 'Committee seats: not known')}`).addTo(map);
  });
  map.on('mouseleave', 'units-fill', () => { map.getCanvas().style.cursor = ''; popup.remove(); });
  map.on('click', 'units-fill', e => openUnit(features.find(f => f.properties.id === e.features[0].properties.id)));
  document.querySelectorAll('.tabs button').forEach(b => b.addEventListener('click', () => { layer = b.dataset.layer; applyLayer(); }));
}
main().catch(err => { $('panel').textContent = 'The map could not load: ' + err.message; });
