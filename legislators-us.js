const svgNS = 'http://www.w3.org/2000/svg';
const map = document.querySelector('#state-map');
const select = document.querySelector('#state-select');
const search = document.querySelector('#state-search');
const title = document.querySelector('#state-title');
const coverage = document.querySelector('#state-coverage');
const resources = document.querySelector('#state-resources');
const announcement = document.querySelector('#state-announcement');

const explorers = {
  PA: {
    page: 'legislators.html',
    links: [
      ['Find a lawmaker by address', 'https://www.palegis.us/find-my-legislator'],
      ['Browse lawmakers and votes', 'legislators.html#directory'],
      ['See tracked bills', 'legislators.html#bill-title'],
      ['See the 30-day X snapshot', 'legislators.html#x-activity'],
    ],
  },
};

const sourceLinks = {
  MO: [
    ['Open the Missouri House', 'https://house.mo.gov/'],
  ],
  NJ: [
    ['Browse the legislative roster', 'https://www.njleg.state.nj.us/legislative-roster'],
    ['Find bill search and calendar tools', 'https://www.njleg.state.nj.us/'],
  ],
  NY: [
    ['Open the New York Assembly', 'https://nyassembly.gov/'],
  ],
  OH: [
    ['View the session schedule', 'https://www.legislature.ohio.gov/schedules/session-schedule'],
    ['Follow bills and committee meetings', 'https://www.legislature.ohio.gov/about-my-ohio-legislature'],
  ],
};

function element(tag, label) {
  const node = document.createElement(tag);
  node.textContent = label;
  return node;
}

function link(label, href) {
  const node = element('a', label);
  node.href = href;
  return node;
}

function addLinks(heading, links) {
  const list = document.createElement('ul');
  for (const [label, href] of links) {
    const row = document.createElement('li');
    row.append(link(label, href));
    list.append(row);
  }
  resources.append(element('h3', heading), list);
}

function svgElement(tag, attrs) {
  const node = document.createElementNS(svgNS, tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  return node;
}

function stateURL(code) {
  return '?state=' + code.toLowerCase();
}

async function init() {
  try {
    const [response, coverageIndex] = await Promise.all([
      fetch('us-states.json'),
      fetch('state-directory/coverage.json')
        .then(result => result.ok ? result.json() : {})
        .catch(() => ({})),
    ]);
    if (!response.ok) throw new Error('State data could not be loaded');
    const states = await response.json();
    const byCode = new Map(states.map(state => [state.code, state]));
    const indexed = Object.values(coverageIndex);
    const recordsCount = indexed.filter(item => item.bills && item.votes).length;
    const sourcedCount = indexed.filter(item => item.xMembers).length;
    const observedCount = indexed.filter(item => item.xObserved).length;
    const verifiedCount = indexed.filter(item => item.xVerified).length;
    if (indexed.length === states.length) {
      document.querySelector('#atlas-progress').textContent =
        recordsCount + ' of ' + states.length + ' states with bills and roll calls · ' +
        sourcedCount + ' with at least one sourced X handle · ' + observedCount + ' with recent X posts observed · ' + verifiedCount + ' with verified 30-day X totals';
    }
    const shapes = new Map();
    let current = '';

    function selectedFromURL() {
      const code = new URLSearchParams(location.search).get('state')?.toUpperCase();
      return byCode.get(code) || byCode.get('PA');
    }

    function updateOptions() {
      const term = search.value.trim().toLowerCase();
      select.replaceChildren(new Option('Choose a state', ''));
      const matches = states.filter(state =>
        state.name.toLowerCase().includes(term) || state.code.toLowerCase() === term);
      for (const state of matches) select.add(new Option(state.name, state.code));
      select.value = matches.some(state => state.code === current) ? current : '';
      if (!matches.length) select.replaceChildren(new Option('No matching states', ''));
      return matches;
    }

    function showState(state, navigate = false) {
      const explorer = explorers[state.code];
      const stateCoverage = coverageIndex[state.code];
      const hasRecords = Boolean(explorer || (stateCoverage?.bills && stateCoverage?.votes));
      const label = explorer ? 'Pennsylvania explorer' : hasRecords ? 'Roster and selected records' : 'Roster and X directory';
      const previousShape = shapes.get(current);
      previousShape?.removeAttribute('aria-current');
      shapes.get(state.code).setAttribute('aria-current', 'true');
      current = state.code;
      if (navigate) {
        search.value = '';
        if (location.search !== stateURL(current)) history.pushState(null, '', stateURL(current));
      }
      updateOptions();
      title.textContent = state.name;
      coverage.textContent = label;
      coverage.classList.toggle('full', hasRecords);
      resources.replaceChildren();
      const summary = explorer
        ? 'Explore state lawmakers, selected roll calls, tracked bills, and official follow links.'
        : 'Search state lawmakers, browse listed X accounts, and find available legislative records.';
      const primary = explorer
        ? link('Open Pennsylvania explorer', explorer.page)
        : link('Open ' + state.name + ' explorer', 'state-explorer.html' + stateURL(state.code));
      primary.className = 'us-primary';
      resources.append(element('p', summary));
      if (stateCoverage) {
        const items = [stateCoverage.lawmakers + ' lawmakers'];
        if (hasRecords) items.push(stateCoverage.bills + ' bills', stateCoverage.votes + ' roll calls');
        items.push(stateCoverage.xMembers + ' of ' + stateCoverage.lawmakers + ' with sourced X handles');
        if (stateCoverage.xVerified) items.push(stateCoverage.xVerified + ' verified 30-day X counts');
        else if (stateCoverage.xObserved) items.push(stateCoverage.xObserved + ' X accounts with a recent post observed');
        resources.append(element('p', items.join(' · ')));
      }
      resources.append(primary);
      if (explorer) addLinks('State legislature', explorer.links);
      if (!explorer) addLinks('State legislature', [
        [{ MO: 'Open Missouri Senate', NY: 'Open New York State Senate' }[state.code] || 'Open official legislature', state.legislature],
        ...(sourceLinks[current] || []),
      ]);
      addLinks('U.S. Congress', [
        ['Find your U.S. representative by ZIP code', 'https://www.house.gov/representatives/find-your-representative'],
        ['Browse U.S. senators by state', 'https://www.senate.gov/senators/'],
      ]);
      announcement.textContent = state.name + ' selected. ' + label + ' shown.';
      if (navigate && matchMedia('(max-width: 760px)').matches) {
        title.focus({ preventScroll: true });
        document.querySelector('#state-details').scrollIntoView({ block: 'start' });
      }
    }

    for (const state of states) {
      const anchor = svgElement('a', {
        href: stateURL(state.code),
        'aria-label': state.name,
      });
      anchor.dataset.state = state.code;
      const tooltip = svgElement('title', {});
      tooltip.textContent = state.name;
      anchor.append(tooltip, svgElement('path', {
        d: state.path,
        class: (explorers[state.code] || (coverageIndex[state.code]?.bills && coverageIndex[state.code]?.votes)) ? 'state-shape full' : 'state-shape',
      }));
      if (state.label) {
        const label = svgElement('text', { x: state.label[0], y: state.label[1], 'aria-hidden': 'true' });
        label.textContent = state.code;
        anchor.append(label);
      }
      anchor.addEventListener('click', event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        showState(state, true);
      });
      shapes.set(state.code, anchor);
      map.append(anchor);
    }

    select.disabled = false;
    search.disabled = false;
    search.addEventListener('input', updateOptions);
    search.addEventListener('keydown', event => {
      if (event.key !== 'Enter') return;
      const matches = updateOptions();
      if (matches.length === 1) showState(matches[0], true);
      else select.focus();
    });
    select.addEventListener('change', () => {
      if (byCode.has(select.value)) showState(byCode.get(select.value), true);
    });
    window.addEventListener('popstate', () => showState(selectedFromURL()));
    showState(selectedFromURL());
  } catch {
    select.replaceChildren(new Option('State list unavailable', ''));
    map.hidden = true;
    announcement.classList.remove('us-sr');
    announcement.textContent = 'The state map did not load. Try reloading the page or open the Pennsylvania explorer above.';
  }
}

init();
