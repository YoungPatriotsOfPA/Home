const get = id => document.getElementById(id);
const pageSize = 30;
const chamberNames = { lower: 'House', upper: 'Senate', legislature: 'Legislature' };
const data = { people: [], accounts: [], votes: [], bills: [], sources: [], xLimit: pageSize, memberLimit: pageSize };
const dateFormat = new Intl.DateTimeFormat('en-US', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'America/New_York',
});
const dateLabel = value => dateFormat.format(new Date(value.length === 10 ? value + 'T12:00:00-05:00' : value));

function node(tag, content, className) {
  const element = document.createElement(tag);
  if (content) element.append(content);
  if (className) element.className = className;
  return element;
}

function link(label, href) {
  const element = node('a', label);
  element.href = href;
  return element;
}

function xURL(handle) {
  return 'https://x.com/' + handle;
}

function initials(name) {
  return name.trim().split(/\s+/).slice(0, 2).map(word => word[0]).join('');
}

function avatar(name, url) {
  const fallback = node('span', initials(name), 'state-avatar');
  fallback.setAttribute('aria-hidden', 'true');
  if (!url) return fallback;
  const image = node('img');
  image.alt = '';
  image.loading = 'lazy';
  image.src = url;
  image.addEventListener('error', () => image.replaceWith(fallback), { once: true });
  return image;
}

function district(person) {
  return (chamberNames[person.chamber] || person.chamber) + ' · ' + person.district;
}

function row(person, values) {
  const party = person.party.toLowerCase().startsWith('democrat') ? 'democratic' : person.party.toLowerCase();
  const line = node('tr', null, ['democratic', 'republican'].includes(party) ? party : '');
  for (const value of values) line.append(node('td', typeof value === 'number' ? String(value) : value));
  return line;
}

function matching(items, prefix, personOf, extraText = () => '') {
  const query = get(prefix + '-search').value.trim().toLowerCase().replace(/^@/, '');
  const chamber = get(prefix + '-chamber').value;
  return items.filter(item => {
    const person = personOf(item);
    return (!chamber || person.chamber === chamber) &&
      (person.district.toLowerCase() === query || (person.name + ' ' + extraText(item)).toLowerCase().includes(query));
  });
}

function showCount(id, shown, total, noun) {
  get(id + '-count').textContent = total ? 'Showing ' + shown + ' of ' + total + ' ' + noun : 'No matching ' + noun + '.';
  const button = get(id + '-more');
  button.hidden = shown >= total;
  button.textContent = 'Show ' + Math.min(pageSize, total - shown) + ' more ' + noun;
}

function renderX() {
  const matches = matching(data.accounts, 'x', account => account.person, account => account.handle);
  const visible = matches.slice(0, data.xLimit);
  const tbody = get('x-rows');
  tbody.replaceChildren();
  for (const account of visible) {
    const { person, handle, snapshot, rank } = account;
    const who = node('div', null, 'state-person');
    const text = node('div', node('strong', person.name));
    text.append(node('small', link('@' + handle, xURL(handle))));
    if (account.origin?.startsWith('https://')) text.append(node('small', link('Account source', account.origin)));
    who.append(avatar(person.name, snapshot?.avatar_url || person.image), text);
    const latest = snapshot?.latest_post_at && snapshot?.latest_post_url
      ? link(dateLabel(snapshot.latest_post_at), snapshot.latest_post_url) : '—';
    tbody.append(row(person, [
      rank ? '#' + rank : '—', who, district(person), person.party || 'Unlisted',
      Number.isInteger(rank) ? snapshot.count : 'Unverified', latest,
    ]));
  }
  get('x-table-wrap').hidden = !visible.length;
  showCount('x', visible.length, matches.length, 'accounts');
}

function renderPeople() {
  const matches = matching(data.people, 'member', person => person);
  const visible = matches.slice(0, data.memberLimit);
  const tbody = get('member-rows');
  tbody.replaceChildren();
  for (const person of visible) {
    const who = node('div', node('strong', person.name));
    const records = data.votes.filter(vote => vote.choices?.[person.id]);
    if (records.length) {
      const details = node('details', node('summary', 'Review ' + records.length + (records.length === 1 ? ' recorded vote' : ' recorded votes')));
      const list = node('ul');
      for (const vote of records) list.append(node('li', link(vote.choices[person.id] + ' · ' + vote.title, vote.source_url || vote.url)));
      details.append(list);
      who.append(details);
    }
    const sources = node('div');
    if (person.profile) sources.append(link('Member page', person.profile));
    if (person.source) sources.append(' · ', link('Roster source', person.source));
    for (const account of person.x || []) {
      if (sources.childNodes.length) sources.append(' · ');
      sources.append(link('@' + account.handle, xURL(account.handle)));
    }
    tbody.append(row(person, [who, district(person), person.party || 'Unlisted', sources.childNodes.length ? sources : '—']));
  }
  showCount('member', visible.length, matches.length, 'lawmakers');
}

function renderBills(state) {
  const target = get('bill-records');
  if (!data.bills.length) {
    target.append(node('p', 'Bills are available through the state legislature. This state has no bill watchlist on the atlas yet.'),
      link('Open official legislative sources', state.legislature), ' · ',
      link('Browse bills on Open States', 'https://open.pluralpolicy.com/' + state.code.toLowerCase() + '/bills/'));
    return;
  }
  target.append(node('p', data.billNote || 'Selected measures checked ' + dateLabel(data.checked) + '. Follow the official calendar for upcoming hearings and votes.'));
  const cards = node('div', null, 'state-record-grid');
  for (const bill of data.bills) {
    const card = node('article', node('h3', bill.id + ' · ' + bill.title));
    card.append(node('p', bill.status + (bill.action_date ? ' · ' + dateLabel(bill.action_date) : '')), link('Read official bill record', bill.url));
    if (bill.source_url) card.append(' · ', link('Source for last action', bill.source_url));
    cards.append(card);
  }
  target.append(cards);
}

function renderVotes(state) {
  const target = get('vote-records');
  if (!data.votes.length) {
    target.append(node('p', 'Member-level roll calls have yet to be indexed for this state.'), link('Open official legislative sources', state.legislature));
    return;
  }
  target.append(node('p', 'Selected roll calls checked ' + dateLabel(data.checked) + '. Open the official record for the full vote details.'));
  if (data.voteNote) target.append(node('p', data.voteNote));
  const cards = node('div', null, 'state-record-grid');
  const people = new Map(data.people.map(person => [person.id, person]));
  for (const vote of data.votes) {
    const card = node('article', node('h3', vote.title));
    card.append(node('p', (chamberNames[vote.chamber] || vote.chamber) + ' · ' + dateLabel(vote.date)), link('Read official roll call', vote.source_url || vote.url));
    if (vote.bill_url || vote.source_url) card.append(' · ', link('Read bill', vote.bill_url || vote.url));
    const tallies = Object.entries(vote.official_counts || {})
      .filter(([, count]) => Number.isInteger(count) && count >= 0);
    if (tallies.length) {
      card.append(node('p', tallies.map(([choice, count]) => choice + ' ' + count).join(' · ')));
    }
    const list = node('ul', null, 'state-choice-list');
    for (const [id, choice] of Object.entries(vote.choices || {})) {
      const person = people.get(id);
      const former = data.historicalPeople[id];
      if (person || former) list.append(node('li', (person?.name || former.name) + ' · ' + choice));
    }
    if (list.children.length) {
      const details = node('details', node('summary', 'See ' + list.children.length + ' named votes'));
      details.append(list);
      card.append(details);
    }
    cards.append(card);
  }
  target.append(cards);
}

async function load(path, optional = false) {
  const response = await fetch(path);
  if (!response.ok) {
    if (optional && response.status === 404) return null;
    throw new Error(path + ' could not be loaded');
  }
  return response.json();
}

async function init() {
  const code = new URLSearchParams(location.search).get('state')?.toUpperCase();
  try {
    const states = await load('us-states.json');
    const state = states.find(item => item.code === code);
    if (!state) {
      get('state-summary').replaceChildren(link('Choose a state in the atlas', 'legislators-us.html'));
      return;
    }
    if (code === 'PA') {
      location.replace('legislators.html' + location.hash);
      return;
    }
    if (['CA', 'NJ', 'NV', 'NY', 'WI'].includes(code)) chamberNames.lower = 'Assembly';
    if (['MD', 'VA', 'WV'].includes(code)) chamberNames.lower = 'House of Delegates';
    get('atlas-link').href = 'legislators-us.html?state=' + code.toLowerCase();
    get('state-name').textContent = state.name + ' Legislator Explorer';
    document.title = get('state-name').textContent + ' | U.S. Legislature Atlas';
    const recordsPromise = load('state-directory/coverage.json', true)
      .then(index => index?.[code]?.records ? load('state-directory/' + index[code].records) : null)
      .catch(() => null);
    const [roster, snapshot, records] = await Promise.all([
      load('state-directory/' + code.toLowerCase() + '.json'),
      load('state-directory/x-activity.json', true).catch(() => null),
      recordsPromise,
    ]);
    data.people = roster.people.sort((a, b) => a.name.localeCompare(b.name));
    data.bills = records?.bills || [];
    data.votes = records?.votes || [];
    data.historicalPeople = records?.historical_people || {};
    data.checked = records?.checked_at;
    data.billNote = records?.bill_note;
    data.voteNote = records?.vote_note;
    data.sources = records?.sources || [];
    data.accounts = data.people.flatMap(person => (person.x || []).map(account => {
      const activity = snapshot?.accounts[account.handle.toLowerCase()];
      const matched = activity?.member_id === person.id;
      return { ...account, person, snapshot: matched ? activity : null };
    })).sort((a, b) => {
      const count = account => account.snapshot?.status === 'verified' ? account.snapshot.count : -1;
      return count(b) - count(a) ||
        (b.snapshot?.latest_post_at || '').localeCompare(a.snapshot?.latest_post_at || '') ||
        a.person.name.localeCompare(b.person.name);
    });
    let ranked = 0;
    for (const account of data.accounts) {
      if (account.snapshot?.status === 'verified') account.rank = ++ranked;
    }
    const observed = data.accounts.filter(account => account.snapshot?.latest_post_url).length;
    const membersWithAccounts = data.people.filter(person => person.x?.length).length;
    get('state-summary').textContent = membersWithAccounts + ' of ' + data.people.length +
      ' listed lawmakers have a sourced X handle' + (observed ? ' · ' + observed + ' accounts with a recent post observed' : '');
    get('x-controls').hidden = !data.accounts.length;
    get('activity-method').textContent = snapshot
      ? 'Original posts from ' + dateLabel(snapshot.window_start) + ' through ' + dateLabel(snapshot.window_end) + '. Checked ' + dateLabel(snapshot.reviewed_at_by_state?.[code.toLowerCase()] || snapshot.checked_at) + '. Replies and reposts are excluded. Only accounts with a verified count are ranked. Latest observed posts come from public previews and may omit newer posts.'
      : '30-day timelines have yet to be verified for this state. Listed accounts are unranked.';
    if (!data.accounts.length) {
      get('activity-method').textContent = 'The sources we checked listed no individual X handles for this state.';
      get('x-count').hidden = true;
    } else if (!ranked && snapshot) {
      get('activity-method').append(' No complete counts were verified for this state.');
    }
    const source = get('roster-source');
    source.append('Roster snapshot checked ' + dateLabel(roster.checked_at) + ' · ');
    if (roster.house_source && roster.senate_source) {
      source.append(link('Official House roster', roster.house_source), ' · ',
        link('Official Senate roster', roster.senate_source), '.');
    } else {
      source.append(link(code === 'NJ' ? 'New Jersey Legislature roster' : 'Open States legislator data', roster.source), '. ');
      if (code !== 'NJ') source.append('Open States supplies the base roster and listed account links. Use the official legislature for current seats and district boundaries.');
      if (roster.senate_source && roster.senate_checked_at) {
        source.append(' Senate seats checked ' + dateLabel(roster.senate_checked_at) + ' against the ',
          link('certified election results', roster.senate_source), '.');
      }
    }
    if (roster.roster_note) source.append(' ', roster.roster_note);
    for (const vacancy of roster.vacancies || []) {
      const chamber = chamberNames[vacancy.chamber] || vacancy.chamber;
      const checked = vacancy.checked_at || roster.checked_at;
      source.append(' ', link(chamber + ' District ' + vacancy.district, vacancy.source_url),
        ' was vacant when checked ' + dateLabel(checked) + '.');
    }
    if (code === 'OH') source.append(' The official Senate directory showed District 13 vacant when checked Nov 28, 2026.');
    const links = node('ul');
    links.append(node('li', link('Official state legislature', state.legislature)));
    for (const item of data.sources) links.append(node('li', link(item.label, item.url)));
    get('official-sources').append(links);

    for (const [prefix, render, limit] of [['member', renderPeople, 'memberLimit'], ['x', renderX, 'xLimit']]) {
      const select = get(prefix + '-chamber');
      select.add(new Option('All chambers', ''));
      for (const chamber of [...new Set(data.people.map(person => person.chamber))].sort()) {
        select.add(new Option(chamberNames[chamber] || chamber, chamber));
      }
      const reset = () => { data[limit] = pageSize; render(); };
      get(prefix + '-search').addEventListener('input', reset);
      select.addEventListener('change', reset);
      get(prefix + '-more').addEventListener('click', () => { data[limit] += pageSize; render(); });
      render();
    }
    renderBills(state);
    renderVotes(state);
  } catch (error) {
    console.error(error);
    get('state-summary').replaceChildren('The state data could not be loaded. ', link('Return to the atlas', 'legislators-us.html'));
    get('activity-method').textContent = 'X activity could not be loaded.';
  }
}

init();
