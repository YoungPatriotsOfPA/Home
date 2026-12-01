// Read-only post-election evidence audit for all 67 Pennsylvania county files.
// Usage: node war_map/tools/committee/audit.mjs [--since YYYY-MM-DD] [--json] [--fail-on-review] [--check-urls]
// --since is the date after which committee evidence must have been checked; it
// is supplied by the operator because county committee election cycles differ.
import {readFileSync, readdirSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';
import {validate} from './lib/validate.mjs';

const root = new URL('../../', import.meta.url).pathname;
const manifest = JSON.parse(readFileSync(new URL('./counties.json', import.meta.url)));
const args = process.argv.slice(2);
const flag = name => args.includes(name);
const value = name => {
  const i = args.indexOf(name);
  if (i < 0) return null;
  if (!args[i + 1] || args[i + 1].startsWith('--')) throw Error(`${name} requires a value`);
  return args[i + 1];
};
const allowed = new Set(['--since', '--json', '--fail-on-review', '--check-urls']);
for (let i = 0; i < args.length; i++) {
  if (!allowed.has(args[i])) throw Error(`unknown option ${args[i]}`);
  if (args[i] === '--since') i++;
}
const date = s => {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s + 'T00:00:00Z');
  return !Number.isNaN(d.valueOf()) && d.toISOString().slice(0, 10) === s;
};
const sourceDate = s => date(s) || (typeof s === 'string' &&
  (/^\d{4}$/.test(s) || (/^\d{4}-(0[1-9]|1[0-2])$/.test(s))));
const iso = d => d.toISOString().slice(0, 10);
const primaryDate = year => {
  const month = year % 4 === 0 ? 3 : 4;
  const nth = year % 4 === 0 ? 4 : 3;
  const first = new Date(Date.UTC(year, month, 1));
  const tuesday = 1 + (2 - first.getUTCDay() + 7) % 7;
  return iso(new Date(Date.UTC(year, month, tuesday + 7 * (nth - 1))));
};
// A non-null cycle_years is reserved in counties.json for a cycle confirmed
// against party rules. Never apply the statewide four-year display default here.
function latestExpectedElection(entry, doc, today) {
  if (entry.cycle_years == null) return null;
  if (!Number.isInteger(entry.cycle_years) || entry.cycle_years < 1 || entry.cycle_years > 20)
    throw Error('verified cycle_years must be an integer from 1 to 20');
  const match = /^(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, (20\d{2})\b/.exec(doc.election || '');
  if (!match) return {cycle_years: entry.cycle_years, date: null, reason: 'no dated committee election anchor'};
  let year = Number(match[1]);
  if (primaryDate(year) > today) return {cycle_years: entry.cycle_years, date: null, reason: 'anchor election has not occurred'};
  while (primaryDate(year + entry.cycle_years) <= today) year += entry.cycle_years;
  return {cycle_years: entry.cycle_years, date: primaryDate(year), reason: null};
}
const since = value('--since');
if (since && !date(since)) throw Error('--since must be a real YYYY-MM-DD date');
if (flag('--fail-on-review') && !since) throw Error('--fail-on-review requires --since');

const rows = [], errors = [];
const expected = new Set(manifest.counties.map(c => c.slug));
if (expected.size !== 67) errors.push(`manifest has ${expected.size} unique counties, expected 67`);
for (const file of readdirSync(join(root, 'committee')).filter(f => f.endsWith('.json') && !['summary.json', 'vacancies.json'].includes(f)))
  if (!expected.has(file.slice(0, -5))) errors.push(`county file ${file} is not in manifest`);
const today = new Date().toLocaleDateString('en-CA', {timeZone: 'America/New_York'});
for (const entry of manifest.counties) {
  const file = join(root, 'committee', entry.slug + '.json');
  let doc;
  try { doc = JSON.parse(readFileSync(file)); }
  catch (error) { errors.push(`${entry.slug}: cannot read county file (${error.message})`); continue; }
  const mapFile = join(root, 'data', entry.slug + '.json');
  let mapPrecincts = null;
  try { mapPrecincts = JSON.parse(readFileSync(mapFile)).precincts; }
  catch (error) { errors.push(`${entry.slug}: cannot read map precincts (${error.message})`); }
  let checked;
  try { checked = validate(doc, {mapPrecincts}); }
  catch (error) { errors.push(`${entry.slug}: malformed county data (${error.message})`); continue; }
  for (const problem of checked.errors) errors.push(`${entry.slug}: ${problem}`);
  if (doc.county !== entry.county) errors.push(`${entry.slug}: county name differs from manifest`);
  if (entry.current_method !== doc.method)
    errors.push(`${entry.slug}: manifest current_method ${entry.current_method} differs from county method ${doc.method}`);
  if (entry.election !== doc.election)
    errors.push(`${entry.slug}: manifest election description differs from county file`);
  for (const [label, timestamp] of [['checked_at', doc.checked_at], ['as_of', doc.as_of]]) {
    if (!date(timestamp)) errors.push(`${entry.slug}: ${label} must be a real YYYY-MM-DD date`);
  }
  if (date(doc.as_of) && date(doc.checked_at) && doc.as_of > doc.checked_at)
    errors.push(`${entry.slug}: evidence date is after checked date`);
  if (date(doc.checked_at) && doc.checked_at > today)
    errors.push(`${entry.slug}: checked date is in the future`);
  for (const source of doc.sources || []) {
    // Some official directories do not print a publication date. The document
    // still carries checked_at; treat an absent source date as review work.
    if (source.as_of && !sourceDate(source.as_of))
      errors.push(`${entry.slug}: source ${source.url || '(no URL)'} has an invalid as_of date`);
    if (date(source.as_of) && date(doc.checked_at) && source.as_of > doc.checked_at)
      errors.push(`${entry.slug}: source date is after checked date (${source.url})`);
  }
  // A linked seat claim must trace to a source in this county file. A check
  // date only proves that the source was inspected, not that an older election
  // or roster describes current occupancy.
  const sourcesByUrl = new Map((doc.sources || []).map(source => [source.url, source]));
  for (const precinct of doc.precincts || []) for (const seat of precinct.seats || []) {
    const location = `${entry.slug}/${precinct.name}/${seat.seat}`;
    if (Object.hasOwn(seat, 'write_in')) {
      const writeIn = seat.write_in;
      if (!Number.isSafeInteger(writeIn?.votes) || writeIn.votes < 1 ||
          typeof writeIn.filing_date_recorded !== 'boolean' ||
          sourcesByUrl.get(writeIn.source_url)?.type !== 'results' ||
          !date(writeIn.checked_at) || writeIn.checked_at > doc.checked_at ||
          !['filled', 'unknown'].includes(seat.status))
        errors.push(`${location}: invalid write-in evidence`);
    }
    if (!seat.source_url && !seat.source_checked_at) continue;
    if (!seat.source_url || !date(seat.source_checked_at)) {
      errors.push(`${location}: seat source needs a URL and real check date`);
      continue;
    }
    const source = sourcesByUrl.get(seat.source_url);
    if (!source) errors.push(`${location}: seat source URL is absent from county sources`);
    if (date(doc.checked_at) && seat.source_checked_at > doc.checked_at)
      errors.push(`${location}: seat check date is after county check date`);
    if (seat.source_checked_at > today)
      errors.push(`${location}: seat check date is in the future`);
    if (source && date(source.as_of) && seat.source_checked_at < source.as_of)
      errors.push(`${location}: seat check date predates source event`);
    if (source && ['filled', 'empty'].includes(seat.status) && !['results', 'roster'].includes(source.type))
      errors.push(`${location}: ${seat.status} status needs results or roster evidence`);
    if (source && seat.status === 'empty' && !date(source.as_of))
      errors.push(`${location}: empty status needs a dated result or roster`);
  }
  const t = doc.totals || {};
  if (doc.method === 'none_found' && (t.filled || t.empty || t.empty_no_filer))
    errors.push(`${entry.slug}: none_found cannot assert a filled or empty seat`);
  if (doc.method === 'candidate_listing' && (t.filled || t.empty))
    errors.push(`${entry.slug}: candidate listing cannot certify a winner or vacancy`);
  if (doc.method === 'seat_allocation') {
    const sourceTypes = new Set((doc.sources || []).map(s => s.type));
    if ((t.filled || t.empty) && !['roster', 'results'].some(type => sourceTypes.has(type)))
      errors.push(`${entry.slug}: seat allocation needs roster or results evidence for filled/empty seats`);
    if (t.empty_no_filer && !sourceTypes.has('candidate_listing'))
      errors.push(`${entry.slug}: seat allocation needs candidate-list evidence for no-filer seats`);
  }
  const review = [];
  if (doc.coverage === 'partial') review.push('partial seat inventory');
  if (doc.method === 'none_found') review.push('no seat evidence');
  if (!t.seats) review.push('seat inventory unresolved');
  if (since && date(doc.as_of) && doc.as_of < since) review.push('evidence before ' + since);
  if ((doc.sources || []).some(s => !s.as_of)) review.push('source publication date not recorded');
  let expectedElection = null;
  try { expectedElection = latestExpectedElection(entry, doc, today); }
  catch (error) { errors.push(`${entry.slug}: ${error.message}`); }
  if (expectedElection?.reason) review.push(`verified cycle: ${expectedElection.reason}`);
  else if (expectedElection?.date && date(doc.as_of) && doc.as_of < expectedElection.date)
    review.push(`evidence before expected ${expectedElection.date} committee primary`);
  rows.push({county: entry.county, slug: entry.slug, method: doc.method,
    coverage: doc.coverage || (t.seats ? 'full' : 'partial'),
    election: doc.election, evidence_date: doc.as_of, checked_at: doc.checked_at,
    expected_election: expectedElection,
    seats: t.seats || 0, filled: t.filled || 0, empty: t.empty || 0,
    empty_no_filer: t.empty_no_filer || 0, unknown: t.unknown || 0,
    sources: (doc.sources || []).map(s => ({url: s.url, as_of: s.as_of, type: s.type})),
    review, map_warnings: checked.warnings});
}

// County files are the source of truth. A published summary or vacancy map
// left stale after an import is a data error, even when every county validates.
try {
  execFileSync(process.execPath, [join(root, 'tools/build-committee-summary.mjs'), '--check'], {stdio: 'pipe'});
} catch (error) {
  errors.push('derived PA summary or vacancy map is stale: ' + (error.stderr?.toString().trim() || error.message));
}

// Link checks are deliberately informational: public county sites frequently
// deny scripts even when a URL works in a browser. A failed probe never changes
// a seat status or the local validation result.
const probe = async url => {
  try {
    const response = await fetch(url, {headers: {Range: 'bytes=0-0'}, signal: AbortSignal.timeout(4000)});
    await response.body?.cancel();
    return {url, status: response.status, result: response.ok ? 'reachable' :
      [401, 403, 429].includes(response.status) ? 'access denied or throttled' :
      [404, 410].includes(response.status) ? 'not found' : 'HTTP response', final_url: response.url};
  } catch (error) {
    return {url, status: null, result: 'network or timeout', detail: error.cause?.code || error.name};
  }
};
const urlChecks = [];
if (flag('--check-urls')) {
  const urls = [...new Set(rows.flatMap(r => r.sources.map(s => s.url)).filter(Boolean))];
  let next = 0;
  await Promise.all(Array.from({length: Math.min(12, urls.length)}, async () => {
    while (next < urls.length) {
      const index = next++;
      urlChecks[index] = await probe(urls[index]);
    }
  }));
}

if (flag('--json')) console.log(JSON.stringify({since, rows, errors, url_checks: urlChecks}, null, 2));
else {
  console.log(`Pennsylvania committee evidence audit: ${rows.length}/67 counties${since ? `; review evidence before ${since}` : ''}`);
  console.log('County | Method | Evidence | Checked | Seats | Unknown | Review');
  for (const row of rows) console.log(`${row.county} | ${row.method} | ${row.evidence_date} | ${row.checked_at} | ${row.seats} | ${row.unknown} | ${row.review.join('; ') || '—'}`);
  console.log(`Errors: ${errors.length}; counties needing review: ${rows.filter(r => r.review.length).length}`);
  if (flag('--check-urls')) {
    console.log(`URL probes: ${urlChecks.filter(c => c.result === 'reachable').length}/${urlChecks.length} reachable (4-second timeout each; access denial is not proof of a bad source)`);
    for (const check of urlChecks.filter(c => c.result !== 'reachable'))
      console.log(`URL ${check.status || '-'} ${check.result}: ${check.url}`);
  }
  for (const error of errors) console.error('ERROR ' + error);
}
if (errors.length) process.exitCode = 1;
else if (flag('--fail-on-review') && rows.some(r => r.review.length)) process.exitCode = 2;
