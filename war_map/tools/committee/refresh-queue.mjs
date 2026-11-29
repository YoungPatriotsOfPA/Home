// Read-only work queue after a county committee election or roster refresh.
// Usage: node war_map/tools/committee/refresh-queue.mjs --after YYYY-MM-DD [--json]
// The operator supplies the date of a relevant committee election. Different
// counties use different cycles; this script does not assume a statewide cycle.
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';

const args = process.argv.slice(2);
const at = args.indexOf('--after');
if (at < 0 || !args[at + 1] || args.filter(x => x === '--after').length !== 1 ||
    args.some((x, i) => x.startsWith('--') && !['--after', '--json'].includes(x)) ||
    args.length !== (args.includes('--json') ? 3 : 2))
  throw Error('usage: refresh-queue.mjs --after YYYY-MM-DD [--json]');
const cutoff = args[at + 1];
const realDate = value => {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return !Number.isNaN(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === value;
};
if (!realDate(cutoff)) throw Error('--after must be a real YYYY-MM-DD date');

const root = fileURLToPath(new URL('../../', import.meta.url));
const manifest = JSON.parse(readFileSync(new URL('./counties.json', import.meta.url)));
const today = new Date().toLocaleDateString('en-CA', {timeZone: 'America/New_York'});
const rows = [], errors = [];
for (const entry of manifest.counties) {
  const doc = JSON.parse(readFileSync(join(root, 'committee', entry.slug + '.json')));
  const sources = new Map((doc.sources || []).map(s => [s.url, s]));
  // County-level exports often establish an election's results without a URL
  // repeated on every seat. Count those sources separately from seat links;
  // their presence does not certify every seat's occupancy.
  const datedResultsSinceCutoff = (doc.sources || []).filter(s =>
    s.type === 'results' && realDate(s.as_of) && s.as_of >= cutoff).length;
  const datedRostersSinceCutoff = (doc.sources || []).filter(s =>
    s.type === 'roster' && realDate(s.as_of) && s.as_of >= cutoff).length;
  const count = {filled: 0, empty: 0, empty_no_filer: 0, unknown: 0};
  let rosterObservedAfterCutoff = 0, resultDatedAfterCutoff = 0;
  let olderSourceRechecked = 0, noLaterIndividualEvidence = 0;
  for (const precinct of doc.precincts) for (const seat of precinct.seats) {
    count[seat.status]++;
    if (seat.source_url || seat.source_checked_at) {
      const location = `${entry.slug}/${precinct.name}/${seat.seat}`;
      if (!seat.source_url || !seat.source_checked_at || !realDate(seat.source_checked_at))
        errors.push(`${location}: seat evidence needs a URL and real check date`);
      else {
        const source = sources.get(seat.source_url);
        if (!source) errors.push(`${location}: seat evidence URL is absent from county sources`);
        if (seat.source_checked_at > doc.checked_at || seat.source_checked_at > today)
          errors.push(`${location}: seat evidence check is after the county check or today`);
        // A late *inspection* of an old result is not new occupancy evidence.
        // Only a dated source event on/after the cutoff can enter the first two
        // buckets. An undated roster check remains a check, not a date claim.
        if (seat.source_checked_at >= cutoff && source?.type === 'roster' &&
            realDate(source.as_of) && source.as_of >= cutoff)
          rosterObservedAfterCutoff++;
        else if (seat.source_checked_at >= cutoff && source?.type === 'results' &&
                 realDate(source.as_of) && source.as_of >= cutoff)
          resultDatedAfterCutoff++;
        else if (seat.source_checked_at >= cutoff) olderSourceRechecked++;
        else noLaterIndividualEvidence++;
      }
    } else noLaterIndividualEvidence++;
  }
  const seats = Object.values(count).reduce((a, b) => a + b, 0);
  if (seats !== doc.totals.seats || Object.entries(count).some(([k, v]) => v !== (doc.totals[k] || 0)))
    errors.push(`${entry.slug}: seat recount differs from stored totals`);
  if (!realDate(doc.as_of) || !realDate(doc.checked_at)) errors.push(`${entry.slug}: invalid base evidence/check date`);
  const baseBeforeCutoff = realDate(doc.as_of) && doc.as_of < cutoff;
  const coverage = doc.coverage || (seats ? 'full' : 'partial');
  const review = [];
  if (!seats) review.push('seat inventory unresolved');
  else if (coverage === 'partial') review.push('seat inventory partial');
  if (baseBeforeCutoff) review.push('base evidence predates cutoff');
  if (count.unknown) review.push('unknown occupancy');
  if (count.empty_no_filer) review.push('no-filer is not a vacancy finding');
  // Roster observations and result events are different. Neither proves the
  // current state after subsequent appointments, departures, or elections.
  rows.push({county: entry.county, slug: entry.slug, coverage, base_evidence_date: doc.as_of,
    checked_at: doc.checked_at, totals: count, seats,
    county_result_sources_dated_since_cutoff: datedResultsSinceCutoff,
    county_roster_sources_dated_since_cutoff: datedRostersSinceCutoff,
    individual_roster_observed_since_cutoff: rosterObservedAfterCutoff,
    individual_result_dated_since_cutoff: resultDatedAfterCutoff,
    older_or_undated_source_rechecked_since_cutoff: olderSourceRechecked,
    // This counts missing *seat-level links*, not seats without evidence: a
    // county-wide certified export may cover a seat without its own URL.
    seats_without_individual_source_links_since_cutoff: noLaterIndividualEvidence,
    review});
}
if (args.includes('--json')) console.log(JSON.stringify({cutoff, rows, errors}, null, 2));
else {
  console.log(`PA committee refresh queue after ${cutoff}: ${rows.length}/67 counties`);
  console.log('County | Coverage | Base evidence | Filled | Empty at source date | No filer | Unknown | Dated county results | Dated county rosters | Linked roster seats | Linked result seats | Old seat source rechecked | Seat links absent | Review');
  for (const row of rows)
    console.log(`${row.county} | ${row.coverage} | ${row.base_evidence_date} | ${row.totals.filled} | ${row.totals.empty} | ${row.totals.empty_no_filer} | ${row.totals.unknown} | ${row.county_result_sources_dated_since_cutoff} | ${row.county_roster_sources_dated_since_cutoff} | ${row.individual_roster_observed_since_cutoff} | ${row.individual_result_dated_since_cutoff} | ${row.older_or_undated_source_rechecked_since_cutoff} | ${row.seats_without_individual_source_links_since_cutoff} | ${row.review.join('; ') || '—'}`);
  for (const error of errors) console.error('ERROR ' + error);
  console.log(`Errors: ${errors.length}`);
}
if (errors.length) process.exitCode = 1;
