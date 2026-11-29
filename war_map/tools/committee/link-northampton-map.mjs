// Restore seven exact Northampton committee-to-map aliases that the generic
// matcher cannot expand. The committee labels are from the official 2026
// county return; map names and IDs are from the existing 2024 map inventory.
// Changed/split precincts (Bangor, Bethlehem, Forks, Palmer, etc.) stay
// unlinked because the two inventories do not establish a one-to-one shape.
// Usage: node war_map/tools/committee/link-northampton-map.mjs
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee/northampton.json');
const mapPath = join(root, 'data/northampton.json');
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(mapPath, 'utf8'));
if (county.county !== 'Northampton' || map.county !== 'Northampton' ||
    county.precincts.length !== 155 || map.precincts.length !== 154)
  throw Error('Northampton inventories changed; re-audit aliases before linking');

const aliases = [
  ['060001-1 BUSHKILL TWSP BUSHKILL CENTER', 'Bushkill X Centre'],
  ['160001-1 LEHIGH TWSP CENTRAL', 'Lehigh D Central'],
  ['160002-1 LEHIGH TWSP DANIELSVILLE', 'Lehigh D Danielsville'],
  ['160004-1 LEHIGH TWSP TREICHLERS', 'Lehigh D Treichlers'],
  ['160005-1 LEHIGH TWSP NORTHWESTERN', 'Lehigh D Northwest'],
  ['170001-1 LOWER MT. BETHEL TWSP LOWER', 'Lower Mt. Bethel D Lower'],
  ['170002-1 LOWER MT. BETHEL TWSP UPPER', 'Lower Mt. Bethel D Upper'],
];
const byCountyName = new Map(county.precincts.map(p => [p.name, p]));
const byMapName = new Map();
for (const precinct of map.precincts) {
  if (!byMapName.has(precinct.name)) byMapName.set(precinct.name, []);
  byMapName.get(precinct.name).push(precinct.id);
}
if (aliases.length !== 7 || byCountyName.size !== county.precincts.length)
  throw Error('Northampton committee name inventory changed');
const claimed = new Set(county.precincts.map(p => p.map_id).filter(Boolean));
let added = 0;
for (const [countyName, mapName] of aliases) {
  const precinct = byCountyName.get(countyName);
  const ids = byMapName.get(mapName) || [];
  if (!precinct || ids.length !== 1) throw Error(`Missing/ambiguous exact alias: ${countyName} / ${mapName}`);
  const id = ids[0];
  if (precinct.map_id && precinct.map_id !== id) throw Error(`Conflicting ID: ${countyName}`);
  if (!precinct.map_id) {
    if (claimed.has(id)) throw Error(`Map ID already claimed: ${id}`);
    precinct.map_id = id;
    claimed.add(id);
    added++;
  }
}
county.precincts = county.precincts.map(({name, map_id, ...rest}) =>
  ({name, ...(map_id ? {map_id} : {}), ...rest}));
const indent = (original.match(/\n( +)"/) || [, '  '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`Northampton map links: ${county.precincts.filter(p => p.map_id).length}/155; ${added} new`);
