// Restore exact Lancaster committee-to-map links after the generic pass.
// The committee return labels wards as "LANCASTER CITY 8-3" while the 2024
// map labels the same coded district "803 CITY OF LANCASTER 8 WARD".
// Ward 7 district 8 has two map pieces (708.2 and 708.3), so it is left
// unlinked rather than assigning one piece or duplicating its seats.
// Usage: node war_map/tools/committee/link-lancaster-map.mjs
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee/lancaster.json');
const mapPath = join(root, 'data/lancaster.json');
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(mapPath, 'utf8'));
if (county.county !== 'Lancaster' || map.county !== 'Lancaster' ||
    county.precincts.length !== 240 || map.precincts.length !== 241)
  throw Error('Lancaster source inventories changed; re-audit before linking');

const mapByWard = new Map();
const mapByName = new Map(map.precincts.map(p => [p.name, p.id]));
if (mapByName.size !== map.precincts.length) throw Error('Duplicate map precinct name');
for (const entry of map.precincts) {
  const m = entry.name.match(/^(\d+(?:\.\d+)?) CITY OF LANCASTER (\d+) WARD$/);
  if (!m) continue;
  const ward = Number(m[2]);
  const code = m[1];
  if (!mapByWard.has(ward)) mapByWard.set(ward, []);
  mapByWard.get(ward).push({code, id: entry.id});
}
const claimed = new Set(county.precincts.map(p => p.map_id).filter(Boolean));
let added = 0, split = 0, city = 0;
function assign(precinct, id) {
  if (!id) throw Error(`No exact map record for ${precinct.name}`);
  if (precinct.map_id && precinct.map_id !== id) throw Error(`Conflicting map ID for ${precinct.name}`);
  if (!precinct.map_id) {
    if (claimed.has(id)) throw Error(`Map ID already claimed: ${id}`);
    precinct.map_id = id;
    claimed.add(id);
    added++;
  }
}
for (const precinct of county.precincts) {
  const m = precinct.name.match(/^LANCASTER CITY (\d+)-(\d+)$/);
  if (!m) continue;
  city++;
  const ward = Number(m[1]), district = Number(m[2]);
  const records = mapByWard.get(ward) || [];
  const code = String(ward * 100 + district);
  const matches = records.filter(record => record.code === code);
  if (matches.length === 0 && records.length === 1 && district === 1 &&
      records[0].code === String(ward * 100)) matches.push(records[0]);
  if (ward === 7 && district === 8) {
    if (precinct.map_id || records.filter(record => record.code.startsWith('708.')).length !== 2)
      throw Error('Lancaster 7-8 map split changed; review geometry');
    split++;
    continue;
  }
  if (matches.length !== 1) throw Error(`No unique map record for ${precinct.name}`);
  assign(precinct, matches[0].id);
}
if (city !== 39 || split !== 1)
  throw Error(`Lancaster inventory changed: ${city} city districts, ${split} split, ${added} linked`);

// The remaining aliases have an exact one-to-one municipality and district
// counterpart in the older map. The right-hand labels are copied from its
// source inventory, including its CAENARVON spelling and shortened WILLOW.
const aliases = [
  ['ADAMSTOWN BOROUGH', '1000 ADAMSTOWN BOROUGH ADAMSTOWN BOROUGH'],
  ['CHRISTIANA BOROUGH', '1200 CHRISTIANA BOROUGH CHRISTIANA BOROUGH'],
  ['DENVER BOROUGH', '1400 DENVER BOROUGH DENVER BOROUGH'],
  ['MOUNTVILLE BOROUGH', '2400 MOUNTVILLE BOROUGH MOUNTVILLE BOROUGH'],
  ['QUARRYVILLE BOROUGH', '2600 QUARRYVILLE BOROUGH QUARRYVILLE BOROUGH'],
  ['TERRE HILL BOROUGH', '2800 TERRE HILL BOROUGH TERRE HILL BOROUGH'],
  ['BART TWP', '2900 BART TOWNSHIP BART TOWNSHIP'],
  ['CAERNARVON TWP', '3100 CAERNARVON TOWNSHIP CAENARVON TOWNSHIP'],
  ['CLAY TWP - North District', '3201 CLAY TOWNSHIP CLAY TOWNSHIP - NORTH'],
  ['CLAY TWP - South District', '3202 CLAY TOWNSHIP CLAY TOWNSHIP - SOUTH'],
  ['COLERAIN TWP', '3500 COLERAIN TOWNSHIP COLERAIN TOWNSHIP'],
  ['CONESTOGA TWP', '3600 CONESTOGA TOWNSHIP CONESTOGA TOWNSHIP'],
  ['CONOY TWP', '3700 CONOY TOWNSHIP CONOY TOWNSHIP'],
  ['DRUMORE TWP', '4000 DRUMORE TOWNSHIP DRUMORE TOWNSHIP'],
  ['EAST DRUMORE TWP', '4100 EAST DRUMORE TOWNSHIP EAST DRUMORE TOWNSHIP'],
  ['WEST EARL TWP North District', '4403 WEST EARL TOWNSHIP WEST EARL NORTH'],
  ['EDEN TWP', '4500 EDEN TOWNSHIP EDEN TOWNSHIP'],
  ['ELIZABETH TWP', '4600 ELIZABETH TOWNSHIP ELIZABETH TOWNSHIP'],
  ['FULTON TWP', '4800 FULTON TOWNSHIP FULTON TOWNSHIP'],
  ...Array.from({length: 8}, (_, i) =>
    [`EAST LAMPETER TWP ${i + 1}`, `${5101 + i} EAST LAMPETER TOWNSHIP ${5101 + i}`]),
  ['WEST LAMPETER TWP Willow Street District', '5203 WEST LAMPETER TOWNSHIP WILLOW'],
  ['WEST LAMPETER TWP Windy Hill District', '5207 WEST LAMPETER TOWNSHIP WINDYHILL'],
  ['LEACOCK TWP', '5400 LEACOCK TOWNSHIP LEACOCK TOWNSHIP'],
  ['LITTLE BRITAIN TWP', '5600 LITTLE BRITAIN TOWNSHIP LITTLE BRITAIN TOWNSHIP'],
  ['PARADISE TWP', '6100 PARADISE TOWNSHIP PARADISE TOWNSHIP'],
  ['RAPHO TWP - Elm Tree I District', '6502 RAPHO TOWNSHIP ELM TREE 1'],
  ['RAPHO TWP - Elm Tree II District', '6504 RAPHO TOWNSHIP ELM TREE 2'],
  ['SADSBURY TWP', '6600 SADSBURY TOWNSHIP SADSBURY TOWNSHIP'],
  ['STRASBURG TWP', '6800 STRASBURG TOWNSHIP STRASBURG TOWNSHIP'],
];
if (aliases.length !== 36) throw Error('Lancaster alias inventory changed');
const countyByName = new Map(county.precincts.map(p => [p.name, p]));
for (const [name, mapName] of aliases) {
  const precinct = countyByName.get(name);
  if (!precinct) throw Error(`Missing committee precinct ${name}`);
  assign(precinct, mapByName.get(mapName));
}
if (county.precincts.filter(p => !p.map_id).length !== 1 ||
    county.precincts.find(p => !p.map_id)?.name !== 'LANCASTER CITY 7-8')
  throw Error('Lancaster map coverage changed; review unmatched districts');
county.precincts = county.precincts.map(({name, map_id, ...rest}) =>
  ({name, ...(map_id ? {map_id} : {}), ...rest}));
const indent = (original.match(/\n( +)"/) || [, '  '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`Lancaster map links: 239 of 240; ${added} new, one split district unlinked`);
