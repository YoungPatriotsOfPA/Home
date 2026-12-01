'use strict';

const countyGuides = new Map([
  ['allegheny', 'Allegheny'],
  ['montgomery', 'Montgomery'],
  ['berks', 'Berks'],
]);
const formatMunicipalDate = value => new Date(value + 'T12:00:00Z').toLocaleDateString('en-US', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
});
const element = id => document.getElementById(id);
const countyPicker = element('municipal-county');
const municipalityPicker = element('municipal-place');
const municipalNotice = element('municipal-evidence');
const lookupCache = new Map();
const initialParams = new URLSearchParams(location.search);
const firstCounty = initialParams.get('county')?.toLowerCase();

function appLink(label, href) {
  const link = document.createElement('a');
  link.textContent = label;
  link.href = href;
  return link;
}

async function municipalJSON(name) {
  const response = await fetch(name + '?v=20261201-allegheny-roster-review');
  if (!response.ok) throw new Error('Could not load ' + name);
  return response.json();
}

function updateMunicipalURL() {
  const url = new URL(location.href);
  url.searchParams.set('county', countyGuides.get(countyPicker.value));
  url.searchParams.set('municipality', municipalityPicker.value);
  url.searchParams.delete('division');
  history.replaceState(null, '', url);
}

function renderMunicipality(county, data, precincts, rosterSources) {
  const name = municipalityPicker.value;
  const municipality = data.municipalities[name];
  const unitRecords = municipality.precincts.map(key => precincts.get(key));
  const pairs = unitRecords.flatMap(unit => {
    // Berks has a regular Committeeman and Committeewoman plus optional bonus seats.
    const pair = county === 'berks'
      ? unit.seats.filter(seat => ['Committeeman', 'Committeewoman'].includes(seat.seat))
      : unit.seats;
    if (pair.length !== 2 || !pair.every(seat => seat.status === 'empty')) return [];
    const dates = pair.map(seat => rosterSources.get(seat.source_url));
    return [{unit, bonus: unit.seats.length - pair.length, recent: dates.every(date => date >= '2026-11-01')}];
  });
  const recentCount = pairs.filter(pair => pair.recent).length;
  const historicalCount = pairs.length - recentCount;
  const unknown = unitRecords.filter(unit => unit.seats.some(seat => seat.status === 'unknown')).length;
  const precinctCount = count => count + (count === 1 ? ' precinct' : ' precincts');
  const evidence = [
    recentCount ? precinctCount(recentCount) + ' with both regular seats open in recent rosters.' : 'Current vacancy pairs are unverified.',
    precinctCount(historicalCount) + ' with both regular seats empty in June election records.',
    precinctCount(unknown) + ' with at least one unverified seat.',
  ];
  municipalNotice.textContent = evidence.join(' ');
  const review = data.vacancy_review;
  const reviewed = review?.municipalities.includes(name);
  if (reviewed && !recentCount) {
    municipalNotice.append(' Public records checked ' + formatMunicipalDate(review.checked_at) +
      ' yielded no newer precinct roster for this municipality.');
  }
  element('municipal-divisions').replaceChildren(...pairs.map(({unit, bonus, recent}) => {
    const item = document.createElement('li');
    const label = unit.name + (bonus ? ' · ' + bonus + (bonus === 1 ? ' bonus seat' : ' bonus seats') + ' separate' : '');
    const prefix = '../?layer=chairs&county=' + encodeURIComponent(countyGuides.get(county));
    if (unit.map_id) item.append(appLink(label, prefix + '&precinct=' + encodeURIComponent(unit.map_id)));
    else item.append(label + ' · boundary unavailable');
    item.append(recent ? ' · Recent roster' : ' · June record');
    return item;
  }));

  const {contact} = municipality;
  const contacts = element('municipal-contact');
  const contactLinks = contact?.url || contact?.email;
  const label = contact?.name
    ? contact.name + (contact.group ? ' · ' + contact.group : ' · local Republican chair')
    : contactLinks ? (contact.group || 'Local committee contact') : 'No local chair contact verified for this municipality.';
  contacts.replaceChildren(label);
  if (contact?.email) contacts.append(' · ', appLink(contact.email, 'mailto:' + contact.email));
  if (contact?.url) contacts.append(' · ', appLink('Local committee page', contact.url));
  if (!contactLinks) {
    const request = data.county_chair ? 'Ask County Chair ' + data.county_chair.name + '’s office to route your request'
      : 'Ask the county party to route your request';
    contacts.append(' · ', appLink(request, data.county_contact));
    if (data.county_phone) contacts.append(' · ', appLink('Call the county office', 'tel:' + data.county_phone));
  }
  const sources = element('municipal-sources');
  sources.replaceChildren(appLink('Official chair directory', data.directory),
    ' · checked ' + formatMunicipalDate(data.checked_at),
    ' · ', appLink('County appointment steps', '#appointment-' + county),
    ' · ', appLink('County seat records', county + '.json'));
  if (contact?.source) sources.append(' · ', appLink('Local leadership source', contact.source));
  if (!contactLinks && data.county_chair) sources.append(' · ', appLink('County party leadership', data.county_chair.source));
  if (reviewed) sources.append(' · ', appLink('Official precinct returns (ZIP)', review.precinct_results),
    ' · ', appLink('Election board records', review.board_records));
  if (!contactLinks && data.county_phone_source) sources.append(' · ', appLink('County phone source', data.county_phone_source));
  if (data.region_source) sources.append(' · ', appLink('Berks region assignments', data.region_source));
}

async function selectMunicipalCounty(requestedPlace, division) {
  const county = countyPicker.value;
  municipalityPicker.disabled = true;
  municipalNotice.textContent = 'Loading municipal records…';
  try {
    if (!lookupCache.has(county)) {
      lookupCache.set(county, Promise.all([
        municipalJSON('../data/' + county + '-municipal-committee.json'),
        municipalJSON(county + '.json'),
      ]));
    }
    const [data, doc] = await lookupCache.get(county);
    if (countyPicker.value !== county) return;
    const precincts = new Map(doc.precincts.map(precinct => [precinct.name, precinct]));
    const rosterSources = new Map(doc.sources.filter(source => source.type === 'roster').map(source => [source.url, source.as_of]));
    const places = Object.keys(data.municipalities);
    municipalityPicker.replaceChildren(...places.map(name => new Option(name.replace(/\b(township|borough|city)$/, type =>
      type[0].toUpperCase() + type.slice(1)), name)));
    const divisionPlace = places.find(name => data.municipalities[name].precincts.includes(division));
    municipalityPicker.value = places.includes(requestedPlace) ? requestedPlace : divisionPlace || places[0];
    municipalityPicker.disabled = false;
    municipalityPicker.onchange = () => {
      updateMunicipalURL();
      renderMunicipality(county, data, precincts, rosterSources);
    };
    renderMunicipality(county, data, precincts, rosterSources);
  } catch (error) {
    lookupCache.delete(county);
    if (countyPicker.value === county) municipalNotice.textContent = 'Municipal records could not load. Use the county appointment steps below.';
    console.error(error);
  }
}

countyPicker.value = countyGuides.has(firstCounty) ? firstCounty : 'allegheny';
countyPicker.addEventListener('change', async () => {
  await selectMunicipalCounty();
  if (!municipalityPicker.disabled) updateMunicipalURL();
});
selectMunicipalCounty(initialParams.get('municipality'), initialParams.get('division'));
