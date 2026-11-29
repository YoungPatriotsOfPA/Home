// Link 2026 Fayette committee precincts to 2024 map shapes only where the
// county's 2026 consolidation notice leaves an exact one-to-one counterpart.
// Eleven merged precincts stay unlinked: assigning an old shape would omit
// territory from the current district. Two renumbered but unchanged districts
// use the old shape identified explicitly by the county notice.
// Usage: node war_map/tools/committee/link-fayette-map.mjs
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee/fayette.json');
const mapPath = join(root, 'data/fayette.json');
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(mapPath, 'utf8'));
if (county.county !== 'Fayette' || map.county !== 'Fayette' ||
    county.precincts.length !== 66 || map.precincts.length !== 77)
  throw Error('Fayette source inventories changed; re-audit consolidations');

const consolidationUrl = 'https://www.fayettecountypa.org/230/Election-Bureau';
const merged = new Set([
  'Brownsville Boro 1', 'Connellsville City 2',
  'German Twp. 1', 'German Twp. 2', 'Luzerne Twp. 2',
  'Menallen Twp. 2', 'North Union Twp. 1',
  'Redstone Twp. 1', 'Redstone Twp. 2',
  'Uniontown City 1', 'Uniontown City 2',
]);
if (merged.size !== 11) throw Error('Fayette merge inventory changed');
const renumbered = new Map([
  ['Connellsville City 3', 4], // old City 4 kept its boundaries
  ['Uniontown City 5', 7], // old City 7 kept its boundaries
]);
const claimed = new Set();
let added = 0, removed = 0;
for (const precinct of county.precincts) {
  if (merged.has(precinct.name)) {
    // The generic matcher can select an old shape with the same label. The
    // county notice says that shape omits territory from the new district.
    if (precinct.map_id) { delete precinct.map_id; removed++; }
    continue;
  }
  const match = precinct.name.match(/^(.+?) (Boro|City|Twp\.)(?: (\d+))?$/);
  if (!match) throw Error(`Unparsed Fayette precinct: ${precinct.name}`);
  const [, place, kind, number] = match;
  const municipality = `${place} ${{Boro: 'borough', City: 'city', 'Twp.': 'township'}[kind]}`.toLowerCase();
  const district = renumbered.get(precinct.name) || (number ? Number(number) : null);
  let candidates = map.precincts.filter(p => p.municipality.toLowerCase() === municipality);
  if (district !== null) candidates = candidates.filter(p =>
    new RegExp(`\\b[WD] ${district}$`).test(p.name));
  if (candidates.length !== 1) throw Error(`No exact one-to-one map shape for ${precinct.name}`);
  const id = candidates[0].id;
  if (precinct.map_id && precinct.map_id !== id) {
    if (!renumbered.has(precinct.name)) throw Error(`Conflicting map ID for ${precinct.name}`);
    delete precinct.map_id;
    removed++;
  }
  if (claimed.has(id)) throw Error(`Map ID used twice: ${id}`);
  claimed.add(id);
  if (!precinct.map_id) { precinct.map_id = id; added++; }
}
if (claimed.size !== 55 || county.precincts.filter(p => !p.map_id).length !== 11)
  throw Error('Fayette one-to-one map coverage changed');
county.sources = county.sources.filter(source => source.url !== consolidationUrl);
county.sources.push({
  url: consolidationUrl,
  title: 'Fayette County Election Bureau 2026 precinct-consolidation list, including unchanged-boundary renumberings; checked November 28, 2026',
  type: 'election_districts',
  as_of: '2026-11-28',
});
const old = 'Precinct map IDs are omitted because 2026 consolidations and renumbering make the older geometries unreliable.';
const replacement = 'The county Election Bureau lists the 2026 consolidations and two unchanged-boundary renumberings. Fifty-five current precincts have exact one-to-one counterparts in the older map and are linked. Eleven merged precincts remain unlinked because an old single-precinct shape would omit territory; no 2026 combined geometry is available in this map.';
if (!county.notes.includes(old) && !county.notes.includes(replacement))
  throw Error('Fayette mapping note changed; reconcile manually');
county.notes = county.notes.replace(old, replacement);
county.precincts = county.precincts.map(({name, map_id, ...rest}) =>
  ({name, ...(map_id ? {map_id} : {}), ...rest}));
const indent = (original.match(/\n( +)"/) || [, '  '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`Fayette map links: 55 of 66; ${added} added, ${removed} stale removed, 11 merged unlinked`);
