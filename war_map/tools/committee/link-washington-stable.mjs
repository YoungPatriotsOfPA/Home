// Keep 2026 Washington committee seats off 2024 polygons in municipalities
// named in the county's precinct-consolidation announcement. Exact East
// Bethlehem and Canonsburg labels are stable in both the old map and 2026
// polling list; neither municipality is in the county's affected list.
// Usage: node war_map/tools/committee/link-washington-stable.mjs
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee/washington.json');
const mapPath = join(root, 'data/washington.json');
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(mapPath, 'utf8'));
const news = 'https://www.washcopa.gov/news/wc-voting';
if (county.county !== 'Washington' || map.county !== 'Washington' ||
    county.precincts.length !== 156 || map.precincts.length !== 180 ||
    !county.sources.some(source => source.url === news))
  throw Error('Washington sources changed; re-audit precinct geography');

const affected = new Set([
  'California borough', 'Charleroi borough', 'Cross Creek township',
  'Donora borough', 'Fallowfield township', 'Independence township',
  'Monongahela city', 'Mount Pleasant township', 'Peters township',
  'Robinson township', 'Smith township', 'Union township',
  'Washington city', 'West Finley township',
]);
const mapById = new Map(map.precincts.map(p => [p.id, p]));
const mapByName = new Map(map.precincts.map(p => [p.name, p]));
if (mapById.size !== 180 || mapByName.size !== 180) throw Error('Duplicate map record');
let removed = 0, added = 0;
for (const precinct of county.precincts) {
  if (!precinct.map_id) continue;
  const record = mapById.get(precinct.map_id);
  if (!record) throw Error(`Unknown map ID on ${precinct.name}`);
  if (affected.has(record.municipality)) { delete precinct.map_id; removed++; }
}
for (let ward = 1; ward <= 4; ward++) {
  const name = `EAST BETHLEHEM ${ward}W`;
  const precinct = county.precincts.find(p => p.name === name);
  const record = mapByName.get(`East Bethlehem W ${ward}`);
  if (!precinct || !record || record.municipality !== 'East Bethlehem township')
    throw Error(`East Bethlehem ward ${ward} changed; re-audit`);
  if (precinct.map_id && precinct.map_id !== record.id) throw Error(`Conflicting map ID on ${name}`);
  if (!precinct.map_id) { precinct.map_id = record.id; added++; }
}
for (const [name, mapName] of [
  ['CANONSBURG 1W 3', 'Canonsburg W 1 P 3'],
  ['CANONSBURG 1W 4', 'Canonsburg W 1 P 4'],
  ['CANONSBURG 2W 1', 'Canonsburg W 2 P 1'],
  ['CANONSBURG 2W 2', 'Canonsburg W 2 P 2'],
  ['CANONSBURG 3W 1', 'Canonsburg W 3 P 1'],
  ['CANONSBURG 3W 3', 'Canonsburg W 3 P 3'],
]) {
  const precinct = county.precincts.find(p => p.name === name);
  const record = mapByName.get(mapName);
  if (!precinct || !record || record.municipality !== 'Canonsburg borough')
    throw Error(`Canonsburg district changed: ${name}`);
  if (precinct.map_id && precinct.map_id !== record.id) throw Error(`Conflicting map ID on ${name}`);
  if (!precinct.map_id) { precinct.map_id = record.id; added++; }
}
const linked = county.precincts.filter(p => p.map_id).length;
if (linked !== 107 || county.precincts.some(p => p.map_id && affected.has(mapById.get(p.map_id)?.municipality)))
  throw Error(`Unexpected Washington map coverage: ${linked}/156`);
county.precincts = county.precincts.map(({name, map_id, ...rest}) =>
  ({name, ...(map_id ? {map_id} : {}), ...rest}));
const indent = (original.match(/\n( +)"/) || [, '  '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`Washington stable map links: ${linked}/156; ${removed} stale removed, ${added} exact added`);
