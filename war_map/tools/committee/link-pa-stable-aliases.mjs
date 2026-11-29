// Restore one-to-one PA committee/map names the generic matcher cannot parse.
// Every link is pinned to both source labels and map ID. Recheck an inventory
// change before updating a rule; this never bridges a split or merged district.
// Usage: node war_map/tools/committee/link-pa-stable-aliases.mjs county
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const rules = {
  // These 26 Berks municipalities each have exactly one map district. Opaque
  // multi-district names ("Precinct 0192", etc.) remain unlinked.
  berks: [202, 202, [
    ['Bally Boro', 'Bally D 1', '420110060'],
    ['Bechtelsville Boro', 'Bechtelsville D 1', '420110070'],
    ['Bernville Boro', 'Bernville D 1', '420110110'],
    ['Centerport Boro', 'Centerport D 1', '420110200'],
    ['District Twp', 'District D 1', '420110299'],
    ['Heidelberg Twp', 'Heidelberg D 1', '420110450'],
    ['Jefferson Twp', 'Jefferson D 1', '420110480'],
    ['Leesport Boro', 'Leesport P 1', '420110545'],
    ['Lenhartsville Boro', 'Lenhartsville D 1', '420110570'],
    ['Lyons Boro', 'Lyons D 1', '420110640'],
    ['Marion Twp', 'Marion D 1', '420110670'],
    ['Mohnton Boro', 'Mohnton D 1', '420110710'],
    ['Mt Penn Boro', 'Mt. Penn D 1', '420110720'],
    ['North Heidelberg Twp', 'North Heidelberg D 1', '420110790'],
    ['Ontelaunee Twp', 'Ontelaunee D 1', '420110820'],
    ['Perry Twp', 'Perry (Usc 9)', '420110840'],
    ['Pike Twp', 'Pike D 1', '420110850'],
    ['Richmond Twp', 'Richmond D 1', '420111390'],
    ['Robesonia Boro', 'Robesonia D 1', '420111430'],
    ['Shoemakersville Boro', 'Shoemakersville D 1', '420111480'],
    ['Upper Bern Twp', 'Upper Bern D 1', '420111670'],
    ['Upper Tulpehocken Twp', 'Upper Tulpehocken D 1', '420111680'],
    ['Wernersville Boro', 'Wernersville D 1', '420111700'],
    ['Windsor Twp', 'Windsor D 1', '420111750'],
    ['Womelsdorf Boro', 'Womelsdorf D 1', '420111760'],
    ['Reading 5-1', 'Reading W 5', '420110930'],
    ['Reading 7-1', 'Reading W 7', '420110970'],
    ['Reading 8-1', 'Reading W 8', '420110980'],
  ]],
  cambria: [125, 125, [
    ['ASHVILLE BORORGH', 'Ashville', '420210090'],
    ['EBENSBURG BOROUGH - CENTER', 'Ebensburg W Center', '420210520'],
    ['EBENSBURG BOROUGH - EAST', 'Ebensburg W East', '420210530'],
    ['EBENSBURG BOROUGH - WEST', 'Ebensburg W West', '420210540'],
    ['NORTHERN CAMBRIA BOROUGH - NORTH', 'Northern Cambria W North', '420211332'],
    ['NORTHERN CAMBRIA BOROUGH - CENTER', 'Northern Cambria W Center', '420211338'],
    ['NORTHERN CAMBRIA BOROUGH - SOUTH', 'Northern Cambria W South', '420211342'],
    ['JOHNSTOWN - SEVENTEENTH WARD NO.1', 'Johnstown W 17 X 1', '420211035'],
    ['JOHNSTOWN - SEVENTEENTH WARD NO.2', 'Johnstown W 17 X 2', '420211041'],
    ['JOHNSTOWN - SEVENTEENTH WARD NO.3', 'Johnstown W 17 X 3', '420211055'],
    ['JOHNSTOWN - SEVENTEENTH WARD NO.4', 'Johnstown W 17 X 4', '420211060'],
    ['JOHNSTOWN - EIGHTEENTH WARD', 'Johnstown W 18', '420211105'],
    ['JOHNSTOWN - NINETEENTH WARD', 'Johnstown W 19', '420211125'],
    ['JOHNSTOWN - TWENTIETH WARD NO.1', 'Johnstown W 20 X 1', '420211146'],
    ['JOHNSTOWN - TWENTIETH WARD NO.2', 'Johnstown W 20 X 2', '420211155'],
    ['JOHNSTOWN - TWENTY-FIRST WARD', 'Johnstown W 21', '420211190'],
  ]],
  cumberland: [118, 117, [
    ['DICKINSON NORTH', 'Dickinson P North', '420410160'],
    ['DICKINSON SOUTH', 'Dickinson P South', '420410170'],
    ['NEWVILLE NORTH', 'Newville W North', '420410580'],
    ['NEWVILLE SOUTH', 'Newville W South', '420410590'],
    ['SHIPPENSBURG EAST', 'Shippensburg W East', '420410660'],
    ['SHIPPENSBURG MIDDLE', 'Shippensburg W Middle', '420410670'],
    ['SOUTHAMPTON LOWER', 'Southampton P Lower', '420410770'],
    ['WEST PENNSBORO LOWER', 'West Pennsboro P Lower', '420410870'],
    ['WEST PENNSBORO UPPER', 'West Pennsboro P Upper', '420410880'],
  ]],
  lycoming: [80, 81, [
    ['McHenry', 'Mc Henry', '420810350'],
    ['McIntyre', 'Mc Intyre', '420810360'],
    ['McNett', 'Mc Nett', '420810370'],
  ]],
  snyder: [25, 25, [['McClure Borough', 'Mc Clure', '421090100']]],
  juniata: [18, 18, [['TUSCARORA TOWNSHIP/TUSC DISTRICT', 'Tuscarora', '420670180']]],
  wyoming: [28, 28, [['WINDHAM TOWNSHIP', 'Windham   School District 1', '421310300']]],
  sullivan: [15, 15, [
    ['Bernice Precinct', 'Cherry P Bernice', '421130020'],
    ['Lopez Precinct', 'Colley P Lopez', '421130040'],
  ]],
  wayne: [35, 35, [['MOUNT PLEASANT TOWNSHIP', 'Mt. Pleasant   School District 2', '421270230']]],
  jefferson: [37, 37, [
    ['McCalmont Township', 'Mc Calmont', '420650225'],
    ['Oliver Township', 'Oliver X 1', '420650240'],
  ]],
  bedford: [40, 40, [
    ['Bedford Borough East', 'Bedford W East', '420090030'],
    ['Bedford Borough West', 'Bedford W West', '420090040'],
    ['Broad Top Township', 'Broad Top X 1', '420090065'],
  ]],
  lawrence: [75, 75, [
    ['NEW BEAVER BORO', 'New Beaver P 1', '420730255'],
    ['S.N.P.J. BORO', 'Snpj', '420730900'],
    ['NEW CASTLE 6TH WARD 1ST DIST.', 'New Castle W 6', '420730596'],
  ]],
  columbia: [42, 42, [['BRIARCREEK BOROUGH', 'Briar Creek', '420370250']]],
  erie: [149, 149, [['MCKEAN BOR', 'Mc Kean', '420491080']]],
  northumberland: [74, 74, [['Locust Gap Township', 'Mt. Carmel D Locust Gap', '420970360']]],
  venango: [44, 44, [
    ['Oilcreek Twp', 'Oil Creek', '421210530'],
    ['President Twp', 'President   School District 2', '421210580'],
    ['Victory Twp', 'Victory (Usc 16)', '421210740'],
  ]],
  clinton: [33, 34, [
    ['Pine Creek Township I', 'Pine Creek X 1', '420350280'],
    ['Pine Creek Township II', 'Pine Creek X 2', '420350290'],
  ]],
  mifflin: [26, 26, [['BROWN TOWNSHIP-BIG VALLEY/REEDSVILLE', 'Brown Township Reedsville/BV', '42087-Brown Township Reedsville/BV']]],
};

const slug = process.argv[2];
if (!rules[slug] || process.argv.length !== 3) throw Error('Expected a listed county slug');
const root = new URL('../..', import.meta.url).pathname;
const countyPath = join(root, 'committee', `${slug}.json`);
const original = readFileSync(countyPath, 'utf8');
const county = JSON.parse(original);
const map = JSON.parse(readFileSync(join(root, 'data', `${slug}.json`), 'utf8'));
const [countyCount, mapCount, aliases] = rules[slug];
if (county.county.toLowerCase() !== slug || map.county.toLowerCase() !== slug ||
    county.precincts.length !== countyCount || map.precincts.length !== mapCount)
  throw Error(`${slug}: inventories changed; review aliases`);
const requiredPollingSource = {
  lawrence: 'https://www.lawrencecountypa.gov/getmedia/f37ec8d4-fe7c-4145-a6df-64b489157db8/POLLING-SITES-2026-UPDATED.pdf',
  northumberland: 'https://northumberlandcountypa.gov/htdocs/wp-content/uploads/documents/elections/polling_places20260225.pdf',
}[slug];
if (requiredPollingSource && !county.sources.some(source => source.url === requiredPollingSource))
  throw Error(`${slug}: official polling source missing; review aliases`);
let added = 0;
for (const [countyName, mapName, mapId] of aliases) {
  const target = county.precincts.filter(p => p.name === countyName);
  const shape = map.precincts.filter(p => p.name === mapName && p.id === mapId);
  const readingWard = slug === 'berks' && /^Reading ([578])-1$/.test(countyName) &&
    mapName === `Reading W ${countyName.match(/^Reading ([578])-1$/)[1]}` &&
    county.precincts.filter(p => p.name.startsWith(`Reading ${countyName.match(/^Reading ([578])-1$/)[1]}-`)).length === 1;
  if (target.length !== 1 || shape.length !== 1 || target[0].unit_type === 'at_large' ||
      (slug === 'berks' && map.precincts.filter(p => p.municipality === shape[0].municipality).length !== 1 && !readingWard) ||
      (target[0].map_id && target[0].map_id !== mapId) ||
      county.precincts.some(p => p !== target[0] && p.map_id === mapId))
    throw Error(`${slug}: ambiguous or changed alias ${countyName} -> ${mapName}`);
  if (!target[0].map_id) { target[0].map_id = mapId; added++; }
}
county.precincts = county.precincts.map(({name, map_id, ...rest}) =>
  ({name, ...(map_id ? {map_id} : {}), ...rest}));
const indent = (original.match(/\n( +)"/) || [, '  '])[1].length;
writeFileSync(countyPath, JSON.stringify(county, null, indent) + '\n');
console.log(`${slug}: ${added} stable aliases linked`);
