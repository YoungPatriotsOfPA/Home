'use strict';

const byId = id => document.getElementById(id);
const svgNamespace = 'http://www.w3.org/2000/svg';
const format = new Intl.NumberFormat('en-US');
const project = ([longitude, latitude]) => [760 * (longitude + 80), 1000 * (42 - latitude)];
const normalized = text => String(text ?? '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
const localBoundaries = {
  Adams: 'https://adamscountypa.gov/departments/electionsandvoterregistration/whereismypollingplace',
  Allegheny: 'https://data.wprdc.org/dataset/allegheny-county-voting-district-boundaries',
  Chester: 'https://www.chesco.org/5182/Precinct-Maps',
  Delaware: 'https://delcopa.gov/sites/default/files/2026-02/2026-Precinct-Consolidation-Overview-and-Maps-2-19-2026.pdf',
  Lancaster: 'https://services1.arcgis.com/I6XnrlnguPDoEObn/ArcGIS/rest/services/VotingDistricts/FeatureServer',
  Philadelphia: 'https://votes.phila.gov/resources-data/election-resources/political-maps/'
};

function element(tag, text, children = []) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  node.append(...children);
  return node;
}

function svg(tag, attributes) {
  const node = document.createElementNS(svgNamespace, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

async function read(url) {
  const response = await fetch(url);
  if (!response.ok) throw Error(url + ' returned ' + response.status);
  return response.json();
}

async function start() {
  const [directory, geo] = await Promise.all([
    read('november-2026.json?v=20261201'), read('../counties.geojson')
  ]);
  const countySelect = byId('county');
  const search = byId('search');
  const map = byId('polling-map');
  const locationCaption = byId('location');
  const locationPrompt = locationCaption.textContent;
  const counties = directory.counties;
  const names = Object.keys(counties);
  const boundaries = new Map(geo.features.map(f => [f.properties.county, f.geometry]));
  const params = new URLSearchParams(window.location.search);
  countySelect.replaceChildren(...names.map(name => new Option(name, name)));
  countySelect.value = names.includes(params.get('county')) ? params.get('county') : names[0];
  search.value = params.get('q') || '';
  const records = Object.values(counties).reduce((sum, c) => sum + c.districts.length, 0);
  byId('state-count').textContent = format.format(records) + ' state precinct records across ' + names.length + ' counties.';

  function render() {
    const county = countySelect.value;
    const query = normalized(search.value);
    const terms = query.split(' ').filter(Boolean);
    const matches = value => {
      const text = normalized(value);
      return terms.every(term => text.includes(term));
    };
    const {districts, pollingSites} = counties[county];
    const districtsFound = districts.filter(([code, label]) => matches(label + ' ' + code));
    const sitesFound = pollingSites.filter(([, , name, address, precincts]) =>
      matches([name, address, ...precincts.flat()].join(' ')));

    byId('district-count').textContent = format.format(districtsFound.length) + ' of ' + format.format(districts.length) + ' records in ' + county + ' County.';
    byId('districts').replaceChildren(...districtsFound.map(([code, label]) => {
      const heading = element('th', label);
      heading.scope = 'row';
      return element('tr', null, [heading, element('td', code)]);
    }));
    byId('polling-count').textContent = format.format(sitesFound.length) + ' listed locations shown.';
    byId('committee-link').href = '../committee/?county=' + encodeURIComponent(county) + '#county-heading';
    byId('committee-link').textContent = county + ' committee evidence';
    const boundaryLink = byId('local-boundaries');
    const boundaryUrl = localBoundaries[county];
    boundaryLink.hidden = !boundaryUrl;
    if (boundaryUrl) boundaryLink.href = boundaryUrl;
    locationCaption.textContent = locationPrompt;

    const shape = boundaries.get(county);
    const polygons = shape.type === 'Polygon' ? [shape.coordinates] : shape.coordinates;
    const paths = polygons.flatMap(polygon => polygon.map(ring => ring.map(project)));
    const sites = sitesFound.map(site => ({site, point: project(site)}));
    const extent = [...paths.flat(), ...sites.map(({point}) => point)];
    const xs = extent.map(point => point[0]);
    const ys = extent.map(point => point[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    const width = Math.max(...xs) - x, height = Math.max(...ys) - y;
    const margin = Math.max(width, height) * .04;
    map.setAttribute('viewBox', [x - margin, y - margin, width + 2 * margin, height + 2 * margin].join(' '));
    map.setAttribute('aria-label', county + ' County outline with polling locations');

    const outline = svg('path', {
      class: 'county-outline',
      d: paths.map(ring => 'M' + ring.map(point => point.join(',')).join('L') + 'Z').join('')
    });
    const markers = [];
    const siteItems = [];
    let selectedMarker, selectedButton;
    for (const {site, point: [cx, cy]} of sites) {
      const [, , name, address, precincts] = site;
      const label = [name, address].filter(Boolean).join(' · ') || 'Unnamed polling site';
      const marker = svg('circle', {class: 'polling-marker', cx, cy, r: Math.max(width, height) / 135});
      const title = svg('title', {});
      title.textContent = label;
      marker.append(title);
      const button = element('button', label);
      button.type = 'button';
      button.setAttribute('aria-pressed', 'false');
      const select = () => {
        selectedMarker?.classList.remove('selected');
        selectedButton?.setAttribute('aria-pressed', 'false');
        selectedMarker = marker;
        selectedButton = button;
        marker.classList.add('selected');
        button.setAttribute('aria-pressed', 'true');
        const precinctLabels = [...new Set(precincts.map(([code, precinct]) =>
          [precinct, code].filter(Boolean).join(' · ')))].sort();
        locationCaption.replaceChildren(element('strong', label), document.createElement('br'),
          document.createTextNode(precinctLabels.join(' / ')));
      };
      marker.addEventListener('click', select);
      button.addEventListener('click', select);
      markers.push(marker);
      siteItems.push(element('li', null, [button]));
    }
    map.replaceChildren(outline, ...markers);
    byId('site-list').replaceChildren(...siteItems);
  }
  countySelect.addEventListener('change', render);
  search.addEventListener('input', render);
  render();
}

start().catch(error => {
  byId('state-count').textContent = 'The directory could not load. Reload to try again or use the public sources below.';
  console.error(error);
});
