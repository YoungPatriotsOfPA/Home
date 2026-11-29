// Link Chester's official 2026 committee precinct labels to the 2024 map IDs.
// The two 230-precinct inventories differ only in directional abbreviations
// for these 71 entries (e.g. "E Bradford N-1" / "EAST BRADFORD NORTH 1").
// All mappings must be exact and unique after expansion; this script never
// guesses from proximity or changes seat status.
// Usage: node war_map/tools/committee/link-chester-cardinals.mjs
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee/chester.json');
const mapPath = join(root, 'data/chester.json');
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(mapPath, 'utf8'));
if (county.county !== 'Chester' || county.precincts.length !== 230 || map.precincts.length !== 230) {
  throw Error('Chester source inventories changed; re-audit before linking');
}
const byName = new Map();
const mapIds = new Set(map.precincts.map(p => p.id));
for (const p of map.precincts) {
  if (byName.has(p.name)) throw Error('Duplicate map precinct name: ' + p.name);
  byName.set(p.name, p.id);
}
const direction = {E: 'EAST', W: 'WEST', N: 'NORTH', S: 'SOUTH', M: 'MIDDLE'};
function expanded(name) {
  let n = name.replace(/^\d+ /, '').toUpperCase();
  if (/^WEST CHESTER 2-[EW]$/.test(n)) return n.replace('-', '');
  n = n.replace(/\b([EWNSM])-(\d+)\b/g, (_, d, number) => direction[d] + ' ' + number);
  return n.replace(/^([EWNS])\b/, (_, d) => direction[d]);
}
let added = 0;
const used = new Set();
for (const p of county.precincts) {
  const name = p.map_id ? null : expanded(p.name);
  const id = p.map_id || byName.get(name);
  if (!id || !mapIds.has(id)) throw Error('No exact map counterpart for ' + p.name + ' (' + name + ')');
  if (used.has(id)) throw Error('Multiple committee precincts claim ' + id);
  used.add(id);
  if (!p.map_id) { p.map_id = id; added++; }
}
if (used.size !== 230 || (added !== 71 && added !== 0)) {
  throw Error(`Unexpected Chester link count: ${used.size} mapped, ${added} added`);
}
county.precincts = county.precincts.map(({name, map_id, ...rest}) => ({name, map_id, ...rest}));
const indent = (original.match(/\n( +)"/) || [, ' '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`Chester map links: 230/230; ${added} new, ${230 - added} already linked`);
