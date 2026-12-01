// Builds war_map/committee/summary.json from the per-county committee files and
// war_map/tools/committee/counties.json (election cycles).
// Usage (from the repository root): node war_map/tools/build-committee-summary.mjs [--check]
import {readFileSync, writeFileSync, readdirSync} from 'node:fs';
import {join} from 'node:path';
const args = process.argv.slice(2);
if (args.some(a => a !== '--check')) throw Error('Usage: build-committee-summary.mjs [--check]');
const checkOnly = args.includes('--check');
function emit(path, value) {
  if (!checkOnly) return writeFileSync(path, value);
  let actual;
  try { actual = readFileSync(path, 'utf8'); } catch { actual = null; }
  if (actual !== value) {
    console.error(`${path} is stale; run node war_map/tools/build-committee-summary.mjs`);
    process.exitCode = 1;
  }
}
const dir = new URL('../committee/', import.meta.url).pathname;
const manifest = JSON.parse(readFileSync(new URL('committee/counties.json', import.meta.url)));
const cycleOf = Object.fromEntries(manifest.counties.map(c => [c.county, c.cycle_years]));

// Election schedule rules (checked 2026-11-25). The Department of State publishes the
// official calendar for each election year; these dates are computed from current law.
const SCHEDULE = {
  checked_at: '2026-11-25',
  rule: 'When county committee seats appear on a primary ballot, the Pennsylvania general primary is the third Tuesday of May in even-numbered years, or the fourth Tuesday of April in presidential years. Nomination petitions circulate from the 13th Tuesday through the 10th Tuesday before the primary. County party rules set committee election cycles and methods; vacancies between elections may be filled under those rules.',
  sources: [
    {url: 'https://www.pa.gov/agencies/vote/elections/types-of-elections', title: 'Pennsylvania Department of State: Types of Elections (primary dates)'},
    {url: 'https://www.pa.gov/content/dam/copapwp-pagov/en/dos/programs/voting-and-elections/running-for-office/2026/2026-general-election-calendar.pdf', title: 'Department of State 2026 election calendar (petition period ended March 10, 2026, the 10th Tuesday before the May 19 primary)'},
    {url: 'https://www.palegis.us/statutes/unconsolidated/law-information/view-statute?txtType=PDF&SessYr=2019&ActNum=0077.&SessInd=0', title: 'Pennsylvania Election Code as amended by Act 77 of 2019 (petition circulation period)'}
  ]
};
const iso = d => d.toISOString().slice(0, 10);
const TODAY = new Date().toLocaleDateString('en-CA', {timeZone: 'America/New_York'});
function nthTuesday(year, month, n) { // month 0-based
  const d = new Date(Date.UTC(year, month, 1));
  d.setUTCDate(1 + (2 - d.getUTCDay() + 7) % 7 + 7 * (n - 1));
  return d;
}
const primaryDate = year => year % 4 === 0 ? nthTuesday(year, 3, 4) : nthTuesday(year, 4, 3);
const weeksBefore = (d, w) => new Date(d.getTime() - w * 7 * 864e5);
function nextElection(d) {
  const confirmed = cycleOf[d.county] != null;
  const cycle = cycleOf[d.county];
  // Only an election string that starts with a date ("May 19, 2026 General Primary") names the last
  // committee election; text like "Not determined (... 2020 ...)" doesn't.
  const last = /^[A-Z][a-z]+ \d{1,2}, (20\d\d)\b/.test(d.election || '') ? Number(d.election.match(/(20\d\d)/)[1]) : null;
  // A general primary date alone does not establish a county committee cycle.
  // Publish a precise future date only with a dated election anchor AND a
  // cycle verified against that county party's rules.
  if (!last || !confirmed) return null;
  let year = last + cycle;
  // Never show a date that has passed: step forward a cycle at a time.
  while (iso(primaryDate(year)) <= TODAY) year += cycle;
  const p = primaryDate(year);
  return {year, date: iso(p), petitions_from: iso(weeksBefore(p, 13)), petitions_to: iso(weeksBefore(p, 10)),
    date_status: 'projected_from_current_law',
    cycle_years: cycle, cycle_confirmed: confirmed, last_election_year: last};
}
// Sanity check against the published 2026 calendar.
if (iso(primaryDate(2026)) !== '2026-05-19' || iso(weeksBefore(primaryDate(2026), 10)) !== '2026-03-10') throw Error('schedule rule no longer matches the 2026 calendar');

const counties = {};
const total = {seats: 0, filled: 0, empty: 0, empty_no_filer: 0, unknown: 0, named: 0, precincts: 0, mapped: 0};
const partialTotal = {...total};
for (const file of readdirSync(dir).filter(f => f.endsWith('.json') && !['summary.json', 'vacancies.json'].includes(f)).sort()) {
  const d = JSON.parse(readFileSync(join(dir, file)));
  const t = d.totals;
  const named = d.precincts.reduce((n, p) => n + p.seats.filter(s => s.holder).length, 0);
  const mapped = d.precincts.filter(p => p.map_id).length;
  const rosterDates = new Map((d.sources || []).filter(s => s.type === 'roster').map(s => [s.url, s.as_of]));
  const rosterUrls = new Set(rosterDates.keys());
  const laterRosterSeats = d.precincts.reduce((n, p) => n + p.seats.filter(s => s.source_checked_at && s.source_checked_at > d.as_of && rosterUrls.has(s.source_url)).length, 0);
  const rosterVacancies = {};
  const bothOpenRosters = {};
  let bothOpen = 0;
  for (const precinct of d.precincts) {
    const emptySeats = precinct.seats.filter(seat => seat.status === 'empty');
    const dates = emptySeats.map(seat => {
      const url = seat.source_url || precinct.source_url;
      return url ? rosterDates.get(url) : d.method === 'roster' ? d.as_of : null;
    });
    for (const date of dates) {
      if (date) rosterVacancies[date] = (rosterVacancies[date] || 0) + 1;
    }
    if (precinct.unit_type === 'at_large' || precinct.seats.length !== 2 || emptySeats.length !== 2) continue;
    bothOpen++;
    if (dates.every(Boolean)) {
      const [earliest] = dates.sort();
      bothOpenRosters[earliest] = (bothOpenRosters[earliest] || 0) + 1;
    }
  }
  const atLargeUnits = d.precincts.filter(p => p.unit_type === 'at_large');
  const next = nextElection(d);
  const target = d.coverage === 'partial' ? partialTotal : total;
  for (const k of ['seats', 'filled', 'empty', 'empty_no_filer', 'unknown', 'precincts']) target[k] += t[k] || 0;
  target.named += named; target.mapped += mapped;
  counties[d.county] = {
    method: d.method, election: d.election || null, as_of: d.as_of || null, checked_at: d.checked_at,
    coverage: d.coverage || (t.seats ? 'full' : 'partial'),
    ...(d.coverage_note ? {coverage_note: d.coverage_note} : {}),
    precincts: t.precincts, seats: t.seats, filled: t.filled, empty: t.empty,
    empty_no_filer: t.empty_no_filer || 0, unknown: t.unknown, named, mapped,
    ...(atLargeUnits.length ? {at_large_units: atLargeUnits.length, at_large_seats: atLargeUnits.reduce((n, p) => n + p.seats.length, 0)} : {}),
    ...(laterRosterSeats ? {later_roster_seats: laterRosterSeats} : {}),
    ...(Object.keys(rosterVacancies).length ? {roster_vacancies: rosterVacancies} : {}),
    ...(bothOpen ? {both_open: bothOpen} : {}),
    ...(Object.keys(bothOpenRosters).length ? {both_open_rosters: bothOpenRosters} : {}),
    ...(next ? {next_election: next} : {}),
    sources: (d.sources || []).map(s => ({url: s.url, title: s.title, type: s.type, as_of: s.as_of})), file
  };
}
emit(join(dir, 'summary.json'), JSON.stringify({built_from: 'war_map/committee/*.json', schedule: SCHEDULE,
  total, partial_total: partialTotal, counties_counted: Object.values(counties).filter(c => c.coverage === 'full' && c.seats).length,
  counties_total: Object.keys(counties).length, counties}, null, 1) + '\n');
console.log(Object.keys(counties).length + ' counties', total, 'partial', partialTotal);

// committee/vacancies.json: mapped precincts with at least one seat documented empty
// at the source date. A missing filer alone does not establish an empty seat.
const dataDir = new URL('../data/', import.meta.url).pathname;
function rings(path) { // the map's SVG path -> [[lon, lat], ...] rings (inverse of the projection in data/README.md)
  return path.split(/[MZ]/).map(part => {
    const n = part.match(/-?\d*\.?\d+/g) || [];
    const r = [];
    for (let i = 0; i + 1 < n.length; i += 2) r.push([n[i] / 760 - 80, 42 - n[i + 1] / 1000]);
    return r;
  }).filter(r => r.length >= 3);
}
const area = r => r.reduce((a, [x, y], i) => { const [u, v] = r[(i + 1) % r.length]; return a + x * v - u * y; }, 0) / 2;
// A point inside the precinct: on a horizontal line across its largest ring, the middle of the widest
// stretch that is inside under the even-odd rule over all rings (so holes are avoided).
function interior(all, r) {
  const ys = r.map(p => p[1]), lo = Math.min(...ys), hi = Math.max(...ys);
  for (const f of [.5, .4, .6, .3, .7, .2, .8]) {
    const y = lo + (hi - lo) * f, xs = [];
    for (const ring of all) ring.forEach(([x1, y1], i) => { const [x2, y2] = ring[(i + 1) % ring.length]; if ((y1 > y) !== (y2 > y)) xs.push(x1 + (y - y1) * (x2 - x1) / (y2 - y1)); });
    xs.sort((a, b) => a - b);
    let best = null;
    for (let i = 0; i + 1 < xs.length; i += 2) if (!best || xs[i + 1] - xs[i] > best[1] - best[0]) best = [xs[i], xs[i + 1]];
    if (best) return [(best[0] + best[1]) / 2, y];
  }
  return r[0];
}
const vacancies = [];
let unplaced = 0;
for (const file of readdirSync(dir).filter(f => f.endsWith('.json') && !['summary.json', 'vacancies.json'].includes(f)).sort()) {
  const d = JSON.parse(readFileSync(join(dir, file)));
  const open = d.precincts.filter(p => p.seats.some(s => s.status === 'empty'));
  if (!open.length) continue;
  const map = new Map(JSON.parse(readFileSync(join(dataDir, file))).precincts.map(p => [p.id, p]));
  for (const p of open) {
    const m = p.map_id && map.get(p.map_id);
    if (!m) { unplaced++; continue; }
    const all = rings(m.path), largest = [...all].sort((a, b) => Math.abs(area(b)) - Math.abs(area(a)))[0];
    const [lon, lat] = interior(all, largest);
    const n = p.seats.filter(s => s.status === 'empty').length;
    vacancies.push([d.county, m.id, m.name, m.municipality, n, p.seats.length, +lon.toFixed(5), +lat.toFixed(5)]);
  }
}
emit(join(dir, 'vacancies.json'), JSON.stringify({
  built_from: 'war_map/committee/*.json and war_map/data/*.json',
  about: 'Precincts with at least one Republican committee seat documented empty at the source date, placed at a point inside the precinct. No-filer seats are excluded because write-ins or appointments may have filled them. Precincts not matched to the map are counted in unplaced.',
  fields: ['county', 'map_id', 'precinct', 'municipality', 'open_seats', 'seats', 'lon', 'lat'],
  unplaced, rows: vacancies
}) + '\n');
console.log(vacancies.length + ' precincts with documented empty seats placed on the map, ' + unplaced + ' not matched to the map');
