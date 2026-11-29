// Restore two one-to-one committee-to-map aliases omitted by the generic matcher.
// County labels come from the 2026 committee returns; map labels are in the
// existing precinct inventory. Recheck a changed inventory before relinking.
// Usage: node war_map/tools/committee/link-pa-exact-aliases.mjs dauphin|york
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const aliases = {
  dauphin: {count: 158, countyName: 'WILLIAMS', mapName: 'Williams D 1', mapId: '420431400'},
  york: {count: 161, countyName: 'Jackson Township 1', mapName: 'Jackson P 1 (Usc 10)', mapId: '421330420'},
};
const slug = process.argv[2];
const rule = aliases[slug];
if (!rule || process.argv.length !== 3) throw Error('Expected dauphin or york');
const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee', `${slug}.json`);
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(join(root, 'data', `${slug}.json`), 'utf8'));
if (county.county.toLowerCase() !== slug || map.county.toLowerCase() !== slug ||
    county.precincts.length !== rule.count || map.precincts.length !== rule.count)
  throw Error(`${slug} inventories changed; re-audit the alias`);
const target = county.precincts.filter(p => p.name === rule.countyName);
const shape = map.precincts.filter(p => p.name === rule.mapName && p.id === rule.mapId);
if (target.length !== 1 || shape.length !== 1 ||
    (target[0].map_id && target[0].map_id !== rule.mapId) ||
    county.precincts.some(p => p !== target[0] && p.map_id === rule.mapId))
  throw Error(`${slug} exact alias missing, ambiguous or already claimed`);
target[0].map_id = rule.mapId;
county.precincts = county.precincts.map(({name, map_id, ...rest}) =>
  ({name, ...(map_id ? {map_id} : {}), ...rest}));
const indent = (original.match(/\n( +)"/) || [, '  '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`${slug}: linked ${rule.countyName} to ${rule.mapName}`);
