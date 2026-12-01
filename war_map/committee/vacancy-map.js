'use strict';

const ROSTER_CUTOFF = '2026-11-01';
const DATA_VERSION = '?v=20261201-allegheny-precincts';
const SVG = 'http://www.w3.org/2000/svg';
const format = new Intl.NumberFormat('en-US');
const byId = id => document.getElementById(id);
const number = value => value == null ? '—' : format.format(value);
const evidenceDate = iso => iso
  ? new Date(iso + 'T12:00:00Z').toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'})
  : 'Date unverified';
const metricInfo = {
  recent: {label: 'Recent roster openings', note: 'Explicit vacancies in county or party rosters dated or checked Nov. 1, 2026 or later.', colors: ['#f4dcda', '#eab4b2', '#d68b88', '#c47976']},
  earlier: {label: 'Earlier gaps', note: 'Seats recorded empty in election results or earlier rosters. Later appointments or rulings may change these figures.', colors: ['#f7e7c8', '#f2d49a', '#e9bb74', '#dfab62']},
  both_recent: {label: 'Both seats open in recent rosters', note: 'Both positions have explicit vacancy evidence from rosters dated or checked Nov. 1, 2026 or later.', colors: ['#ebdff3', '#dbc5e8', '#cdb0df', '#b897cc']},
  both: {label: 'Two-seat precincts with both open', note: 'Both positions were documented empty at the source date. Select a county to see precincts and their dated sources.', colors: ['#ebdff3', '#dbc5e8', '#cdb0df', '#b897cc']},
  unverified: {label: 'Unverified occupancy', note: 'The sum of unknown seats and seats with no filed candidate. Counties without a verified inventory may have additional uncounted seats.', colors: ['#e0e9f3', '#ccdced', '#aec6df', '#94b2d3']}
};
const labelOffsets = {Delaware: [-11, 11], Philadelphia: [24, 12], Montour: [3, -6]};
const sourceType = {roster: 'Roster', election_results: 'Election results', candidate_listing: 'Candidate listing', seat_allocation: 'Seat allocation', none_found: 'No record'};
const primarySourceTypes = {
  roster: ['roster'], election_results: ['results'], candidate_listing: ['candidate_listing', 'results'],
  seat_allocation: ['district_allocation', 'results', 'rules'], none_found: ['results']
};
const evidenceGroup = record => {
  if (record.coverage === 'partial') return 'partial';
  if (record.method === 'roster' && record.as_of >= ROSTER_CUTOFF) return 'roster';
  if (record.later_roster_seats && record.method !== 'roster') return 'local';
  return 'remaining';
};
const project = ([lon, lat]) => [(lon + 80.65) * 160 + 23, (42.43 - lat) * 193 + 15];
const countyURL = county => '../?layer=chairs&county=' + encodeURIComponent(county);
const municipalGuideCounties = new Set(['Allegheny', 'Montgomery', 'Berks']);
const precinctURL = (county, id) => countyURL(county) + '&precinct=' + encodeURIComponent(id);
const phillyWardURL = ward => '?metric=both&county=Philadelphia&ward=' + ward + '#appointment-philadelphia';

function recentRosterCount(counts = {}) {
  return Object.entries(counts).filter(([date]) => date >= ROSTER_CUTOFF)
    .reduce((total, [, count]) => total + count, 0);
}

function metricValues(record) {
  const recent = recentRosterCount(record.roster_vacancies);
  return {recent, earlier: record.empty - recent, unverified: record.unknown + record.empty_no_filer,
    both: record.both_open || 0, both_recent: recentRosterCount(record.both_open_rosters)};
}

function countyGeometry(geometry) {
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
  const points = polygons.map(polygon => polygon.map(ring => ring.map(project)));
  const path = points.flatMap(polygon => polygon.map(ring => 'M' + ring.map(point => point.map(n => n.toFixed(1)).join(',')).join('L') + 'Z')).join('');
  // Use horizontal slices to put the label inside the widest part of the county, avoiding holes.
  const ys = points.flatMap(polygon => polygon[0].map(point => point[1]));
  const min = Math.min(...ys), max = Math.max(...ys);
  let center = points[0][0][0], best = -Infinity;
  for (const fraction of [.50, .42, .58, .34, .66]) {
    const y = min + (max - min) * fraction;
    for (const polygon of points) {
      const cuts = [];
      for (const ring of polygon) {
        for (let i = 1; i < ring.length; i++) {
          const [[ax, ay], [bx, by]] = [ring[i - 1], ring[i]];
          if ((ay > y) !== (by > y)) cuts.push(ax + (bx - ax) * (y - ay) / (by - ay));
        }
      }
      cuts.sort((a, b) => a - b);
      for (let i = 0; i + 1 < cuts.length; i += 2) {
        const width = cuts[i + 1] - cuts[i];
        const score = width - Math.abs(fraction - .5) * (max - min);
        if (score > best) {
          center = [(cuts[i] + cuts[i + 1]) / 2, y];
          best = score;
        }
      }
    }
  }
  return {path, center};
}

function svgElement(tag, attributes, value) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, attr] of Object.entries(attributes)) node.setAttribute(key, attr);
  if (value != null) node.textContent = value;
  return node;
}

function countFill(value, colors) {
  if (!value) return value == null ? '#e2e0da' : '#f0eee7';
  return colors[value >= 500 ? 3 : value >= 100 ? 2 : value >= 25 ? 1 : 0];
}

function td(value) {
  const cell = document.createElement('td');
  cell.textContent = number(value);
  return cell;
}

async function loadJSON(url) {
  const result = await fetch(url);
  if (!result.ok) throw new Error(url + ' returned ' + result.status);
  return result.json();
}

function setupAlleghenyWriteInReview() {
  const review = byId('allegheny-roster-review');
  const note = byId('allegheny-roster-status');
  let loaded = false;
  review.addEventListener('toggle', async () => {
    if (!review.open || loaded) return;
    loaded = true;
    try {
      const [county, records] = await Promise.all([
        loadJSON('allegheny.json' + DATA_VERSION),
        loadJSON('../data/allegheny-write-in-review.json' + DATA_VERSION)
      ]);
      const rows = [];
      for (const precinct of county.precincts) {
        const sources = records.precincts[precinct.map_id];
        if (!sources) continue;
        const row = document.createElement('tr');
        const heading = document.createElement('th');
        heading.scope = 'row';
        const mapLink = document.createElement('a');
        mapLink.href = precinctURL('Allegheny', precinct.map_id);
        mapLink.textContent = precinct.name;
        heading.append(mapLink);
        const evidence = document.createElement('td');
        for (const seat of precinct.seats.filter(seat => seat.write_in)) {
          const line = document.createElement('div');
          line.textContent = seat.seat + ' · ' + number(seat.write_in.votes) + ' votes · ' +
            (seat.status === 'filled' ? 'Occupant corroborated by roster' : 'Occupant unverified');
          evidence.append(line);
        }
        const links = document.createElement('td');
        for (const [label, url] of [['County district PDF', sources.district_map], ['Local GOP source', sources.local_source]]) {
          const link = document.createElement('a');
          link.href = url;
          link.textContent = label;
          if (links.hasChildNodes()) links.append(' · ');
          links.append(link);
        }
        row.append(heading, evidence, links);
        rows.push(row);
      }
      byId('allegheny-roster-rows').replaceChildren(...rows);
      note.textContent = number(rows.length) + ' precincts checked on ' + evidenceDate(records.checked_at) + '. Individual election certification remains unverified.';
    } catch {
      loaded = false;
      note.textContent = 'The precinct review could not load. Close and reopen this section to retry.';
    }
  });
  function openLinkedReview() {
    if (location.hash === '#allegheny-roster-review') review.open = true;
  }
  window.addEventListener('hashchange', openLinkedReview);
  openLinkedReview();
}

async function setupPhiladelphiaWards() {
  const picker = byId('philly-ward');
  const evidence = byId('philly-ward-evidence');
  const [contacts, doc] = await Promise.all([
    loadJSON('../data/philly-ward-contacts.json' + DATA_VERSION),
    loadJSON('philadelphia.json' + DATA_VERSION)
  ]);
  const sources = new Map(doc.sources.map(source => [source.url, source]));
  const wards = Object.keys(contacts.wards).sort();
  for (const ward of wards) picker.add(new Option('Ward ' + Number(ward), ward));
  const requested = new URLSearchParams(location.search).get('ward')?.padStart(2, '0');
  picker.value = wards.includes(requested) ? requested : '30';
  picker.disabled = false;

  function renderWard() {
    const ward = picker.value;
    const {source, leaders} = contacts.wards[ward];
    const records = doc.precincts.filter(precinct => precinct.name.startsWith(ward + '-'));
    const pairs = records.filter(precinct => precinct.seats.length === 2 &&
      precinct.seats.every(seat => seat.status === 'empty'));
    const rosterPairs = pairs.filter(precinct => precinct.seats.every(seat => {
      const record = sources.get(seat.source_url);
      return record?.type === 'roster' && record.as_of >= ROSTER_CUTOFF;
    }));
    const earlier = pairs.filter(precinct => !rosterPairs.includes(precinct));
    const unknown = records.filter(precinct => precinct.seats.some(seat => seat.status === 'unknown')).length;
    const parts = [];
    if (rosterPairs.length) {
      const dates = new Set(rosterPairs.flatMap(precinct =>
        precinct.seats.map(seat => evidenceDate(sources.get(seat.source_url).as_of))));
      parts.push(number(rosterPairs.length) + ' divisions with both seats open in the roster (' + [...dates].join(', ') + ').');
    } else {
      parts.push('Current vacancy pairs are unverified.');
    }
    if (earlier.length) parts.push(number(earlier.length) + ' divisions with two empty seats in the June records.');
    if (unknown) parts.push(number(unknown) + ' divisions with at least one unverified seat.');
    evidence.textContent = parts.join(' ');

    byId('philly-ward-divisions').replaceChildren(...[...rosterPairs, ...earlier].map(precinct => {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = precinctURL('Philadelphia', precinct.map_id);
      link.textContent = precinct.name;
      link.setAttribute('aria-label', 'Division ' + precinct.name + ' · ' +
        (rosterPairs.includes(precinct) ? 'recent roster' : 'June election record'));
      item.append(link);
      return item;
    }));

    const addContact = (row, label, href) => {
      const link = document.createElement('a');
      link.href = href;
      link.textContent = label;
      row.append(' · ', link);
    };
    const rows = leaders.map(leader => {
      const item = document.createElement('li');
      item.textContent = leader.name + (leader.section ? ' (' + leader.section +
        (leader.section === '39A' ? ', divisions 25–46' : ', divisions 1–24') + ')' : '');
      if (leader.email) addContact(item, leader.email, 'mailto:' + leader.email);
      if (leader.phone) addContact(item, leader.phone.replace(/^\+1(\d{3})(\d{3})(\d{4})$/, '$1-$2-$3'), 'tel:' + leader.phone);
      return item;
    });
    if (!rows.length || ward === '40') {
      const item = document.createElement('li');
      item.textContent = ward === '40'
        ? 'Ward 40 is split. The party publishes one contact. Confirm the correct section with the city committee.'
        : 'The party lists the ward leader position as open. Ask the city committee to route your request.';
      addContact(item, 'Email the Republican City Committee', 'mailto:' + contacts.central_contact);
      rows.push(item);
    }
    if (ward === '39' || ward === '40') {
      const splitSource = document.createElement('li');
      const link = document.createElement('a');
      link.href = contacts.split_wards_source;
      link.textContent = 'Ward section boundaries';
      splitSource.append(link);
      rows.push(splitSource);
    }
    byId('philly-ward-leaders').replaceChildren(...rows);
    const details = byId('philly-ward-contact-source');
    details.href = source;
    details.textContent = 'Ward ' + Number(ward) + ' contact page · checked ' + evidenceDate(contacts.checked_at);
  }

  picker.addEventListener('change', () => {
    const url = new URL(location.href);
    url.searchParams.set('ward', picker.value);
    history.replaceState(null, '', url);
    renderWard();
  });
  renderWard();
}

async function start() {
  const [summary, geo] = await Promise.all([loadJSON('summary.json' + DATA_VERSION), loadJSON('../counties.geojson')]);
  const counties = Object.entries(summary.counties).map(([name, record]) => ({name, record, values: metricValues(record)}));
  const totals = Object.fromEntries(Object.keys(metricInfo).map(key => [key, counties.reduce((sum, county) => sum + county.values[key], 0)]));
  const shapes = new Map(geo.features.map(feature => [feature.properties.county, countyGeometry(feature.geometry)]));
  const map = byId('county-map');
  const rows = byId('county-rows');
  const sourceFilter = byId('source-filter');
  const countywideRosters = counties.filter(county => evidenceGroup(county.record) === 'roster');
  byId('roster-review').textContent = countywideRosters.length + ' counties have countywide roster evidence dated or checked in November: ' +
    countywideRosters.map(county => county.name).sort().join(', ') + '.';
  const stateCaption = byId('map-caption');
  const status = byId('county-status');
  const precinctLink = byId('precinct-link');
  const groups = new Map();
  const params = new URLSearchParams(location.search);
  const requestedMetric = params.get('metric');
  let selected = null;
  let metric = Object.hasOwn(metricInfo, requestedMetric) ? requestedMetric : 'recent';
  byId('metrics').querySelector('[value="' + metric + '"]').checked = true;

  for (const key of ['recent', 'earlier', 'unverified']) byId(key + '-total').textContent = number(totals[key]);
  byId('coverage').textContent = summary.counties_counted + ' complete county inventories · ' +
    counties.filter(county => county.record.coverage === 'partial').map(county => county.name).join(', ') +
    ' have partial coverage. Totals include available partial records. A dash means the selected measure has no verified seat inventory.';

  async function renderBothOpen(county) {
    const panel = byId('both-open-panel');
    const list = byId('both-open-list');
    const {name, record, values} = county;
    const recentOnly = metric === 'both_recent';
    const count = recentOnly ? values.both_recent : values.both;
    panel.hidden = !count;
    byId('both-open-heading').textContent = name + ' County · ' + number(count) +
      ' precincts with both seats open ' + (recentOnly ? 'in recent rosters' : 'at source date');
    if (!count) {
      list.replaceChildren();
      return;
    }
    if (metric === 'both' || recentOnly) panel.open = true;
    list.textContent = 'Loading precincts…';
    try {
      const doc = await loadJSON(record.file + DATA_VERSION);
      if (selected !== county || recentOnly !== (metric === 'both_recent')) return;
      const sources = new Map(doc.sources.map(source => [source.url, source]));
      const baseSource = doc.sources.find(source => source.type === (doc.method === 'roster' ? 'roster' : 'results'));
      const precincts = doc.precincts.filter(p => p.unit_type !== 'at_large' &&
        p.seats.length === 2 && p.seats.every(seat => seat.status === 'empty'));
      const entries = precincts.map(precinct => {
        const evidence = precinct.seats.map(seat => {
          const url = seat.source_url || precinct.source_url;
          return url ? sources.get(url) : baseSource;
        });
        const freshRoster = evidence.every(source => source?.type === 'roster' && source.as_of >= ROSTER_CUTOFF);
        return {precinct, evidence, freshRoster};
      }).filter(entry => !recentOnly || entry.freshRoster);
      entries.sort((a, b) => Number(b.freshRoster) - Number(a.freshRoster));
      list.replaceChildren(...entries.map(({precinct: p, evidence, freshRoster}) => {
        const li = document.createElement('li');
        if (p.map_id) {
          const link = document.createElement('a');
          link.href = countyURL(name) + '&precinct=' + encodeURIComponent(p.map_id);
          link.textContent = p.name;
          li.append(link);
        } else li.append(p.name);
        const distinct = [...new Set(evidence)];
        li.append(' · ' + (freshRoster ? 'Recent roster' : 'Historical evidence') + ' · ');
        distinct.forEach((source, i) => {
          if (i) li.append(' / ');
          const date = evidenceDate(source?.as_of || doc.as_of);
          if (source) {
            const link = document.createElement('a');
            link.href = source.url;
            link.textContent = date;
            li.append(link);
          } else li.append(date);
        });
        if (name === 'Philadelphia') {
          const link = document.createElement('a');
          const ward = p.name.slice(0, 2);
          link.href = ward === '30' ? '#appointment-ward-30' : phillyWardURL(ward);
          link.textContent = 'Appointment steps';
          link.setAttribute('aria-label', 'Appointment steps for Philadelphia division ' + p.name);
          li.append(' · ', link);
        } else if (municipalGuideCounties.has(name)) {
          const link = document.createElement('a');
          link.href = '?metric=' + metric + '&county=' + name + '&division=' + encodeURIComponent(p.name) + '#municipal-appointments';
          link.textContent = 'Local contact';
          li.append(' · ', link);
        }
        return li;
      }));
    } catch {
      if (selected === county && recentOnly === (metric === 'both_recent')) list.textContent = 'Precinct evidence could not load. Try selecting the county again.';
    }
  }

  function chooseCounty(county) {
    selected = county;
    for (const [name, {group}] of groups) group.classList.toggle('selected', name === county.name);
    for (const row of rows.rows) row.classList.toggle('selected', row.dataset.county === county.name);
    const {values, record, name} = county;
    const counts = record.seats
      ? number(values.recent) + ' recent openings · ' + number(values.earlier) + ' earlier gaps · ' + number(values.unverified) + ' unverified · ' + number(values.both_recent) + ' precincts with both open in recent rosters · ' + number(values.both) + ' at any source date'
      : 'No verified seat inventory';
    status.textContent = name + ' County · ' + counts;
    precinctLink.href = countyURL(name);
    precinctLink.textContent = 'Explore ' + name + ' precinct seats →';
    const countyGuide = document.getElementById('appointment-' + name.toLowerCase());
    byId('appointment-link').href = municipalGuideCounties.has(name)
      ? '?county=' + name + '#municipal-appointments'
      : '#' + (countyGuide?.id || 'appointment-other');
    renderBothOpen(county);
  }

  for (const county of counties) {
    const shape = shapes.get(county.name);
    if (!shape) continue;
    const {path, center: [x, y]} = shape;
    const [dx, dy] = labelOffsets[county.name] || [0, 0];
    const group = svgElement('g', {class: 'county-target', role: 'button', tabindex: '0'});
    const title = svgElement('title', {});
    const boundary = svgElement('path', {d: path, class: 'county-shape', 'fill-rule': 'evenodd'});
    const label = svgElement('text', {class: 'county-count', x: x + dx, y: y + dy, 'aria-hidden': 'true'});
    group.append(title, boundary);
    if (dx || dy) group.append(svgElement('path', {d: 'M' + x + ',' + y + 'L' + (x + dx) + ',' + (y + dy), class: 'county-leader'}));
    group.append(label);
    group.addEventListener('click', () => chooseCounty(county));
    group.addEventListener('keydown', event => {
      if (!['Enter', ' '].includes(event.key)) return;
      event.preventDefault();
      chooseCounty(county);
    });
    groups.set(county.name, {group, title, boundary, label});
    map.append(group);
  }

  function renderMetric() {
    const info = metricInfo[metric];
    stateCaption.textContent = 'County labels show ' + info.label.toLowerCase() + '. ' + info.note;
    if (metric === 'both' || metric === 'both_recent') stateCaption.textContent += ' ' + number(totals[metric]) + ' recorded statewide.';
    byId('svg-title').textContent = 'Pennsylvania county map showing ' + info.label.toLowerCase();
    for (const county of counties) {
      const mark = groups.get(county.name);
      if (!mark) continue;
      const value = county.record.seats ? county.values[metric] : null;
      const label = county.name + ' County · ' + (value == null ? 'seat inventory unverified' : number(value) + ' ' + info.label.toLowerCase());
      mark.group.setAttribute('aria-label', label);
      mark.title.textContent = label;
      mark.boundary.setAttribute('fill', countFill(value, info.colors));
      mark.label.classList.toggle('missing', value == null);
      mark.label.textContent = number(value);
    }
    const ordered = [...counties].sort((a, b) => b.values[metric] - a.values[metric] || a.name.localeCompare(b.name));
    const shown = ordered.filter(({record}) => sourceFilter.value === 'all' || evidenceGroup(record) === sourceFilter.value);
    byId('source-filter-count').textContent = shown.length + ' of ' + counties.length + ' counties';
    rows.replaceChildren(...shown.map(county => {
      const {record, name, values} = county;
      const row = document.createElement('tr');
      row.dataset.county = name;
      row.classList.toggle('selected', selected === county);
      const heading = document.createElement('th');
      heading.scope = 'row';
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = name;
      button.addEventListener('click', () => chooseCounty(county));
      heading.append(button);
      if (record.coverage === 'partial') {
        const badge = document.createElement('small');
        badge.textContent = 'Partial';
        badge.title = record.coverage_note || 'Some committee seats or precincts have no verified inventory.';
        heading.append(badge);
      }
      const source = document.createElement('td');
      const primary = (primarySourceTypes[record.method] || []).map(type =>
        record.sources.find(s => s.type === type && s.as_of === record.as_of) ||
        record.sources.find(s => s.type === type)).find(Boolean);
      const base = (sourceType[record.method] || 'Record') + ' · ' + evidenceDate(record.as_of);
      if (primary) {
        const link = document.createElement('a');
        link.href = primary.url;
        link.textContent = base;
        link.title = primary.title;
        source.append(link);
      } else source.textContent = base;
      if (evidenceGroup(record) === 'local') source.append(document.createElement('br'), 'Later roster evidence');
      const valuesToShow = [values.recent, values.earlier, values.both, record.unknown, record.empty_no_filer, record.filled, record.seats];
      row.append(heading, ...valuesToShow.map(value => td(record.seats ? value : null)), source);
      return row;
    }));
  }

  sourceFilter.addEventListener('change', renderMetric);
  byId('metrics').addEventListener('change', event => {
    if (!Object.hasOwn(metricInfo, event.target.value)) return;
    metric = event.target.value;
    renderMetric();
    if (selected) renderBothOpen(selected);
  });
  byId('screenshot').addEventListener('click', event => {
    const on = document.body.classList.toggle('screenshot-mode');
    event.currentTarget.setAttribute('aria-pressed', String(on));
    event.currentTarget.textContent = on ? 'Exit screenshot mode' : 'Screenshot mode';
  });
  renderMetric();
  const initialCounty = counties.find(county => county.name === params.get('county'));
  if (initialCounty) chooseCounty(initialCounty);
}

setupAlleghenyWriteInReview();
start().catch(error => {
  byId('map-caption').textContent = 'The county map could not load. Open the county data below or try reloading this page.';
  console.error(error);
});

setupPhiladelphiaWards().catch(error => {
  byId('philly-ward-evidence').textContent = 'Ward records could not load. Use the city party directory below.';
  console.error(error);
});
