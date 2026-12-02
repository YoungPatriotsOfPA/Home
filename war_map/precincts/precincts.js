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
  Berks: 'https://www.berkspa.gov/departments/gis/map-gallery/election-services-maps',
  Montgomery: 'https://www.montgomerycountypa.gov/departments/voter-services/montgomery-county-districts-legislators-maps',
  Philadelphia: 'https://votes.phila.gov/resources-data/election-resources/political-maps/',
  Clearfield: 'https://clearfieldcountypa.gov/197/Election-Voter-Registration',
  Fayette: 'https://www.fayettecountypa.org/230/Election-Bureau',
  Monroe: 'https://monroecountypa.gov/departments/assessment/resources/gis',
  Washington: 'https://www.washingtoncopa.gov/elections'
};

const boundaryNotes = {
  Allegheny: 'County GIS matches the November polling-place codes. The registration list counts the two congressional portions of Swissvale District 2 separately. The map shows their combined precinct.',
  Berks: 'Exeter 10 and Perry are shown as whole precincts. The hatched Adamstown area in the GIS has no Berks polling-place precinct code.',
  Delaware: 'Boundaries use the county’s January GIS polygons and its official consolidation list. The hatched area has no precinct label in the GIS source.',
  Montgomery: 'The county GIS includes separately drawn ballot districts within some precincts. The map shows each whole voting precinct.',
  Philadelphia: 'City GIS and the November polling-place list agree on 1,703 divisions. The state registration file also lists Ward 26, Division 24, for which those sources show no current boundary.'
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

function rings(geometry) {
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates;
  return polygons.flatMap(polygon => polygon.map(ring => ring.map(project)));
}

function pathData(paths) {
  return paths.map(ring => 'M' + ring.map(([x, y]) => x.toFixed(5) + ',' + y.toFixed(5)).join('L') + 'Z').join('');
}

async function read(url) {
  const response = await fetch(url);
  if (!response.ok) throw Error(url + ' returned ' + response.status);
  return response.json();
}

async function start() {
  const [directory, geo, coverage] = await Promise.all([
    read('november-2026.json?v=20261201'), read('../counties.geojson'),
    read('coverage.json?v=20261201-gettysburg-municipal-boundaries')
  ]);
  const countySelect = byId('county');
  const search = byId('search');
  const map = byId('polling-map');
  const locationCaption = byId('location');
  const locationPrompt = locationCaption.textContent;
  const showPolling = byId('show-polling');
  const layers = new Map();
  const counties = directory.counties;
  const names = Object.keys(counties);
  const boundaries = new Map(geo.features.map(f => [f.properties.county, f.geometry]));
  const params = new URLSearchParams(window.location.search);
  countySelect.replaceChildren(...names.map(name => new Option(name, name)));
  countySelect.value = names.includes(params.get('county')) ? params.get('county') : names[0];
  showPolling.checked = countySelect.value === 'Delaware' || coverage.counties[countySelect.value].status === 'reference';
  search.value = params.get('q') || '';
  byId('conewago-boundaries').open = normalized(search.value).includes('conewago');
  const records = Object.values(counties).reduce((sum, c) => sum + c.districts.length, 0);
  byId('state-count').textContent = format.format(records) + ' state precinct records across ' + names.length + ' counties.';

  const coverageLabels = {verified: 'Verified', partial: 'Partially verified', reference: 'Reference only'};
  const coverageRows = Object.entries(coverage.counties);
  const reportingTotal = coverageRows.reduce((sum, [, info]) => sum + info.reportingCount, 0);
  const verifiedCount = info => info.status === 'reference' ? (info.localCount ?? 0) : info.mapCount;
  const verifiedTotal = coverageRows.reduce((sum, [, info]) => sum + verifiedCount(info), 0);
  const municipalTotal = coverageRows.reduce((sum, [, info]) => sum + (info.municipalCount ?? 0), 0);
  byId('boundary-summary').textContent = format.format(verifiedTotal) + ' boundaries verified from local records across '
    + coverageRows.filter(([, info]) => verifiedCount(info)).length + ' counties. '
    + format.format(municipalTotal) + ' more match whole-municipality boundaries. Pennsylvania reported '
    + format.format(reportingTotal) + ' precincts statewide. '
    + format.format(reportingTotal - verifiedTotal - municipalTotal) + ' still lack fully verified outlines.';
  byId('reporting-source').href = coverage.reportingSource;
  byId('coverage-rows').replaceChildren(...coverageRows.map(([county, info]) => {
    const link = element('a', county);
    link.href = '?county=' + encodeURIComponent(county);
    const heading = element('th', null, [link]);
    heading.scope = 'row';
    let label = info.municipalCount ? 'Reference · ' + info.municipalCount + ' municipal matches' : coverageLabels[info.status];
    if (info.localCount) label += ' · ' + info.localCount + ' verified from local maps';
    if (county === 'Adams' && info.status === 'reference') label += ' plus official Straban and Conewago maps';
    if (info.status === 'reference' && info.mapCount !== info.reportingCount) label += ' · count differs';
    const missing = info.reportingCount - verifiedCount(info) - (info.municipalCount ?? 0);
    return element('tr', null, [heading, element('td', format.format(info.reportingCount)),
      element('td', format.format(info.mapCount)), element('td', format.format(missing)), element('td', label)]);
  }));

  function render() {
    const county = countySelect.value;
    const {status, file: layerUrl, reportingCount, municipalCount = 0, localCount = 0} = coverage.counties[county];
    const isReference = status === 'reference';
    byId('straban-boundaries').hidden = county !== 'Adams';
    const state = layers.get(county);
    if (!state) {
      const pending = {};
      layers.set(county, pending);
      read(layerUrl + '?v=20261201-gettysburg-municipal-boundaries')
        .then(data => {
          pending.paths = new Map([...data.features, ...(data.partialAreas ?? [])].map(({properties, geometry}) =>
            [properties.id, pathData(rings(geometry))]));
          pending.data = data;
        })
        .catch(error => {
          pending.error = true;
          console.error(error);
        })
        .then(() => {
          if (countySelect.value === county) render();
        });
    }
    const layer = state?.data;
    const displayPolling = !layer || showPolling.checked;
    const query = normalized(search.value);
    const terms = query.split(' ').filter(Boolean);
    const matches = value => {
      const text = normalized(value);
      return terms.every(term => text.includes(term));
    };
    const precinctFeatures = layer?.features ?? [];
    const codeQuery = query.replaceAll(' ', '');
    const wardDivisionCode = county === 'Philadelphia' && /^\d{2}[- ]?\d{2}$/.test(search.value.trim());
    const matchesCode = ({id, stateRegistrationCodes = []}) =>
      [id, ...stateRegistrationCodes].some(code => code.toLowerCase() === codeQuery);
    const exactCode = wardDivisionCode || precinctFeatures.some(({properties}) => matchesCode(properties));
    const matchedBoundaries = new Set(precinctFeatures.filter(({properties}) => exactCode
      ? matchesCode(properties) : matches(properties.name + ' ' + properties.id))
      .map(({properties}) => properties.id));
    byId('map-heading').textContent = isReference ? 'Reference precinct boundaries' : 'Precinct boundaries';
    map.classList.toggle('reference-map', isReference);
    const countLabel = isReference ? ' shapes on map' : ' verified shapes';
    const electionTotal = format.format(reportingCount) + ' precincts in the November election.';
    const foundText = terms.length ? format.format(matchedBoundaries.size) + ' of ' : '';
    const covered = format.format(precinctFeatures.length);
    const partialAreas = layer?.partialAreas ?? [];
    const partialText = partialAreas.length ? format.format(partialAreas.length) + ' precincts with partial outlines. ' : '';
    const localText = localCount ? format.format(localCount) + ' verified from local maps. ' : '';
    const municipalText = municipalCount ? format.format(municipalCount) + ' municipal matches. ' : '';
    byId('boundary-count').textContent = layer
      ? foundText + covered + countLabel + '. ' + localText + municipalText + partialText + electionTotal
      : state?.error ? 'Boundary layer unavailable. Reload to try again.' : 'Loading ' + county + ' boundaries…';
    byId('boundary-note').textContent = layer ? (layer.note ?? boundaryNotes[county]
      ?? (isReference ? 'Dashed shapes use older state GIS. Solid blue outlines use July 2026 PennDOT municipal boundaries and November precinct records.'
        : 'County GIS boundaries were cross-checked against the November election records.')) : '';
    byId('boundary-links').hidden = !layer;
    byId('municipal-source').hidden = !layer || !municipalCount;
    byId('township-boundary-source').hidden = !layer?.localSource;
    byId('local-boundary-links').replaceChildren(...(layer?.localLinks ?? []).flatMap(({name, url}) => {
      const link = element('a', name);
      link.href = url;
      return [document.createTextNode(' · '), link];
    }));
    const washingtonSources = county === 'Washington' ? layer?.sources : [];
    const docket = washingtonSources?.[2];
    const donoraMap = washingtonSources?.[3];
    byId('donora-map-source').hidden = !donoraMap;
    byId('precinct-court-source').hidden = !docket;
    for (const [id, url] of [
      ['boundary-gis', layer?.sources[0]], ['boundary-verification', layer?.sources[1]],
      ['municipal-gis', municipalCount && layer?.sources[2]],
      ['municipal-registration', municipalCount && layer?.sources[3]], ['township-boundary-gis', layer?.localSource],
      ['precinct-court-docket', docket], ['donora-borough-map', donoraMap],
      ['boundary-download', layer && layerUrl]
    ]) {
      const link = byId(id);
      if (url) link.href = url;
      else link.removeAttribute('href');
    }

    const {districts, pollingSites} = counties[county];
    const districtsFound = districts.filter(([code, label]) => {
      if (!wardDivisionCode) return matches(label + ' ' + code);
      const wardDivision = label.match(/\bW (\d+) P (\d+)\b/);
      return wardDivision && wardDivision.slice(1).map(part => part.padStart(2, '0')).join('') === codeQuery;
    });
    const sitesFound = pollingSites.filter(([, , name, address, precincts]) => exactCode
      ? precincts.some(([code]) => code.toLowerCase() === codeQuery)
      : matches([name, address, ...precincts.flat()].join(' ')));

    byId('district-count').textContent = format.format(districtsFound.length) + ' of ' + format.format(districts.length) + ' records in ' + county + ' County.';
    byId('districts').replaceChildren(...districtsFound.map(([code, label]) => {
      const heading = element('th', label);
      heading.scope = 'row';
      return element('tr', null, [heading, element('td', code)]);
    }));
    byId('polling-count').hidden = !displayPolling;
    byId('site-details').hidden = !displayPolling;
    byId('polling-count').textContent = format.format(sitesFound.length) + ' listed locations shown.';
    byId('committee-link').href = '../committee/?county=' + encodeURIComponent(county) + '#county-heading';
    byId('committee-link').textContent = county + ' committee evidence';
    const boundaryLink = byId('local-boundaries');
    const boundaryUrl = localBoundaries[county];
    boundaryLink.hidden = !boundaryUrl;
    if (boundaryUrl) boundaryLink.href = boundaryUrl;
    locationCaption.textContent = layer
      ? (isReference ? 'Select an outline to see its name and reference ID.' : 'Select a precinct outline to see its name and code.')
        + (displayPolling ? ' Red markers show November polling sites.' : '')
      : locationPrompt;

    const shape = boundaries.get(county);
    const paths = rings(shape);
    const sites = displayPolling ? sitesFound.map(site => ({site, point: project(site)})) : [];
    const extent = [...paths.flat(), ...sites.map(({point}) => point)];
    const xs = extent.map(point => point[0]);
    const ys = extent.map(point => point[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    const width = Math.max(...xs) - x, height = Math.max(...ys) - y;
    const margin = Math.max(width, height) * .04;
    map.setAttribute('viewBox', [x - margin, y - margin, width + 2 * margin, height + 2 * margin].join(' '));
    map.setAttribute('aria-label', county + ' County ' + (layer ? 'precinct boundaries' : 'outline')
      + (displayPolling ? ' with polling locations' : ''));

    const outline = svg('path', {
      class: 'county-outline',
      d: pathData(paths)
    });
    const markers = [];
    const siteItems = [];
    let selectedMarker, selectedButton;
    const clearSelection = () => {
      selectedMarker?.classList.remove('selected');
      selectedButton?.setAttribute('aria-pressed', 'false');
      selectedMarker = undefined;
      selectedButton = undefined;
    };
    const isVerifiedFeature = ({properties}) => Boolean(properties.municipalMatch || properties.localMatch);
    const orderedFeatures = precinctFeatures.toSorted((a, b) => isVerifiedFeature(a) - isVerifiedFeature(b));
    const precinctShapes = [...orderedFeatures, ...partialAreas].map(({properties}, index) => {
      const partial = index >= precinctFeatures.length;
      const {id, name, previous, municipalMatch, localMatch} = properties;
      const qualifier = partial ? ' (confirmed portion)' : municipalMatch ? ' (municipal match)' : properties.localSource || localMatch ? ' (' + (properties.localSource ?? 'township map') + ')' : isReference ? ' (reference)' : '';
      const codes = properties.stateRegistrationCodes?.join(' / ') ?? id;
      const label = name + ' · ' + codes + qualifier;
      const path = svg('path', {
        class: 'precinct-outline' + (partial ? ' partial-area' : municipalMatch ? ' municipal-match' : localMatch ? ' local-match' : '')
          + ((partial ? matches(name) : matchedBoundaries.has(id)) ? '' : ' dimmed'),
        'data-precinct': id,
        d: state.paths.get(id)
      });
      const title = svg('title', {});
      title.textContent = label;
      path.append(title);
      path.addEventListener('click', () => {
        clearSelection();
        selectedMarker = path;
        path.classList.add('selected');
        locationCaption.replaceChildren(element('strong', label));
        if (previous && (previous.length !== 1 || previous[0] !== id)) {
          locationCaption.append(document.createElement('br'),
            document.createTextNode('Former county codes: ' + previous.join(', ')));
        }
      });
      return path;
    });
    if (layer?.unlabeledSourceArea) {
      const defs = svg('defs', {});
      const pattern = svg('pattern', {
        id: 'unlabeled-area', width: .9, height: .9, patternUnits: 'userSpaceOnUse',
        patternTransform: 'rotate(45)'
      });
      pattern.append(svg('path', {d: 'M0 0V.9', stroke: '#8a97a4', 'stroke-width': '.17'}));
      defs.append(pattern);
      precinctShapes.push(defs, svg('path', {
        class: 'unlabeled-boundary', d: pathData(rings(layer.unlabeledSourceArea))
      }));
    }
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
        clearSelection();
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
    map.replaceChildren(outline, ...precinctShapes, ...markers);
    byId('site-list').replaceChildren(...siteItems);
  }
  countySelect.addEventListener('change', () => {
    showPolling.checked = countySelect.value === 'Delaware' || coverage.counties[countySelect.value].status === 'reference';
    render();
  });
  search.addEventListener('input', render);
  showPolling.addEventListener('change', render);
  render();
}

start().catch(error => {
  byId('state-count').textContent = 'The directory could not load. Reload to try again or use the public sources below.';
  console.error(error);
});
