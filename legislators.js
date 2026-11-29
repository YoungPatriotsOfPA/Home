const $ = id => document.getElementById(id);
const state = { people: [], bills: [], rollcalls: [], social: new Map(), xActivity: null, visible: 24, xVisible: 30, picks: new Map(), saved: new Set(), compareVisible: { house: 8, senate: 8 } };
const personalKey = 'yrpa-legislators-2025-2026-v1';
const external = (label, url) => { const a = document.createElement('a'); a.textContent = label; a.href = url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; };
const node = (tag, value, className) => { const el = document.createElement(tag); el.textContent = value; if (className) el.className = className; return el; };
const memberKey = person => person.chamber + '-' + person.district;
const profileId = url => new URL(url).pathname.match(/\/members\/bio\/(\d+)/)?.[1];
const savedKey = person => person.chamber + '-' + profileId(person.profile_url);
const dateText = iso => { const [year, month, day] = iso.split('-').map(Number); return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' }).format(new Date(year, month - 1, day)); };
const memberVote = (person, rollcall) => rollcall.votes.find(vote => vote.district === person.district && profileId(vote.profile_url) === profileId(person.profile_url))?.choice;
const featured = [
  { chamber: 'house', number: '1522', topic: 'Housing', title: 'Evictions during extreme weather', description: 'The House voted on final passage of HB 2023, a bill about prohibiting evictions during extreme weather.', meaning: 'A yea supported House passage of this bill version.', bill_url: 'https://www.palegis.us/legislation/bills/2025/hb2023' },
  { chamber: 'house', number: '1536', topic: 'Education', title: 'School phone policy', description: 'The House voted on final passage of SB 1014, a bell-to-bell mobile device policy for public schools.', meaning: 'A yea supported House passage of PN 1697. The bill later became Act 117 of 2026.', bill_url: 'https://www.palegis.us/legislation/bills/2025/sb1014' },
  { chamber: 'house', number: '633', topic: 'Privacy', title: 'Consumer data privacy', description: 'The House voted on final passage of HB 78, setting duties for data controllers and processors.', meaning: 'A yea supported House passage of PN 1476. The Senate later amended the text.', bill_url: 'https://www.palegis.us/legislation/bills/2025/hb78' },
  { chamber: 'house', number: '880', topic: 'Work and wages', title: 'Minimum wage changes', description: 'The House voted on final passage of HB 2189, changing minimum wage provisions and exemptions.', meaning: 'A yea supported House passage of PN 3059.', bill_url: 'https://www.palegis.us/legislation/bills/2025/hb2189' },
  { chamber: 'senate', number: '620', topic: 'Energy', title: 'A study of oil and gas', description: 'The Senate voted to adopt SR 374, directing a study of the role of conventional oil and gas in meeting energy demand.', meaning: 'A yea supported the study resolution; it was not a drilling permit.', bill_url: 'https://www.palegis.us/legislation/bills/2025/sr374' },
  { chamber: 'senate', number: '366', topic: 'Firearms', title: 'Local firearm regulation', description: 'The Senate voted on final passage of SB 822, concerning state limits on local regulation of firearms and ammunition.', meaning: 'A yea supported Senate passage of PN 0881.', bill_url: 'https://www.palegis.us/legislation/bills/2025/sb822' },
  { chamber: 'senate', number: '614', topic: 'Local business', title: 'Liquor Code changes', description: 'The Senate voted on final passage of HB 559, a broad package of Liquor Code changes.', meaning: 'A yea supported Senate passage of that bill version.', bill_url: 'https://www.palegis.us/legislation/bills/2025/hb559' }
];
const featuredRollcall = item => state.rollcalls.find(r => r.chamber === item.chamber && new URL(r.source_url).searchParams.get('rcNum') === item.number);
function loadPersonalState() {
  try {
    const stored = JSON.parse(localStorage.getItem(personalKey) || '{}');
    const featuredUrls = new Set(featured.map(item => featuredRollcall(item)?.source_url).filter(Boolean));
    state.picks = new Map(Object.entries(stored.picks || {}).filter(([url, choice]) => featuredUrls.has(url) && ['Yea', 'Nay'].includes(choice)));
    const memberIds = new Set(state.people.map(savedKey));
    state.saved = new Set((stored.saved || []).filter(key => memberIds.has(key)));
  } catch { state.picks = new Map(); state.saved = new Set(); }
}
function persistPersonalState() {
  try { localStorage.setItem(personalKey, JSON.stringify({ picks: Object.fromEntries(state.picks), saved: [...state.saved] })); } catch { /* The page still works when local storage is unavailable. */ }
}
function syncSaveButtons() {
  document.querySelectorAll('[data-save-key]').forEach(button => {
    const saved = state.saved.has(button.dataset.saveKey);
    button.setAttribute('aria-pressed', String(saved));
    button.textContent = saved ? 'Saved ✓' : 'Save lawmaker';
  });
}
function toggleSaved(person) {
  const key = savedKey(person);
  if (state.saved.has(key)) state.saved.delete(key); else state.saved.add(key);
  persistPersonalState(); renderSaved(); syncSaveButtons();
}
function saveButton(person) {
  const button = node('button', '', 'save-toggle'); button.type = 'button'; button.dataset.saveKey = savedKey(person);
  button.addEventListener('click', () => toggleSaved(person));
  button.setAttribute('aria-pressed', String(state.saved.has(savedKey(person))));
  button.textContent = state.saved.has(savedKey(person)) ? 'Saved ✓' : 'Save lawmaker';
  return button;
}
function focusMember(person) {
  $('vote-filter').value = ''; $('choice-filter').value = '';
  $('party-filter').value = ''; $('county-filter').value = '';
  $('chamber-filter').value = person.chamber;
  $('member-search').value = String(person.district);
  renderPeople(true);
  $('directory').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
function reviewButton(person) {
  const button = node('button', 'Review votes', 'review-member'); button.type = 'button';
  button.addEventListener('click', () => focusMember(person)); return button;
}
function chooseVote(rollcall, choice) {
  $('member-search').value = '';
  $('county-filter').value = '';
  $('party-filter').value = '';
  $('chamber-filter').value = '';
  $('vote-filter').value = rollcall.source_url;
  $('choice-filter').value = choice;
  renderPeople(true);
  $('directory').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
function renderFeatured() {
  const container = $('featured-votes'); container.replaceChildren();
  for (const item of featured) {
    const rollcall = featuredRollcall(item);
    if (!rollcall) continue;
    const card = node('article', '', 'issue'); card.dataset.vote = rollcall.source_url;
    card.append(node('div', item.topic + ' · ' + (item.chamber === 'house' ? 'House' : 'Senate') + ' · ' + dateText(rollcall.date), 'eyebrow'),
      node('h3', item.title), node('p', item.description), node('p', item.meaning, 'fine'));
    const pick = node('label', 'My pick on this action', 'compare-pick');
    const select = document.createElement('select'); select.setAttribute('aria-label', 'My pick on ' + item.title);
    for (const [value, label] of [['', 'Skip this action'], ['Yea', 'Yea on this action'], ['Nay', 'Nay on this action']]) {
      const option = node('option', label); option.value = value; select.append(option);
    }
    select.value = state.picks.get(rollcall.source_url) || '';
    card.classList.toggle('picked', Boolean(select.value));
    select.addEventListener('change', () => {
      if (select.value) state.picks.set(rollcall.source_url, select.value); else state.picks.delete(rollcall.source_url);
      card.classList.toggle('picked', Boolean(select.value));
      state.compareVisible = { house: 8, senate: 8 };
      persistPersonalState(); renderCompare();
    });
    pick.append(select); card.append(pick);
    const actions = node('div', '', 'issue-actions');
    for (const choice of ['Yea', 'Nay']) {
      const button = node('button', 'See ' + rollcall.counts[choice] + ' ' + choice.toLowerCase() + ' voters', choice === 'Nay' ? 'secondary' : '');
      button.type = 'button'; button.addEventListener('click', () => chooseVote(rollcall, choice)); actions.append(button);
    }
    card.append(actions, node('p', 'Source: ' + rollcall.label + ' · checked Nov 28, 2026', 'fine'), external('Read the bill and current status', item.bill_url));
    container.append(card);
  }
  if (!container.childElementCount) container.append(node('p', 'Vote examples are temporarily unavailable. Use the official chamber roll-call links below.'));
}
function voteItem(rollcall, choice) {
  const item = document.createElement('li');
  item.append(node('strong', choice + ' · '), external(rollcall.label, rollcall.source_url), node('span', ' · ' + dateText(rollcall.date)));
  return item;
}
function renderCompare() {
  const selections = featured.map(item => ({ item, rollcall: featuredRollcall(item) }))
    .filter(entry => entry.rollcall && state.picks.has(entry.rollcall.source_url))
    .map(entry => ({ ...entry, desired: state.picks.get(entry.rollcall.source_url) }));
  const houseCount = selections.filter(entry => entry.item.chamber === 'house').length;
  const senateCount = selections.length - houseCount;
  $('compare-status').textContent = selections.length
    ? selections.length + ' selected actions · ' + houseCount + ' House, ' + senateCount + ' Senate. Members are sorted by how many of your picks they matched.'
    : 'Choose Yea or Nay on an issue card above to start comparing recorded choices.';
  $('clear-picks').hidden = !selections.length;
  for (const chamber of ['house', 'senate']) {
    const container = $('compare-' + chamber); container.replaceChildren();
    const more = $('compare-more-' + chamber);
    const chosen = selections.filter(entry => entry.item.chamber === chamber);
    if (!chosen.length) {
      container.append(node('p', 'Choose a ' + (chamber === 'house' ? 'House' : 'Senate') + ' action above to see matches.'));
      more.hidden = true; continue;
    }
    const ranked = state.people.filter(person => person.chamber === chamber).map(person => {
      const choices = chosen.map(entry => ({ ...entry, actual: memberVote(person, entry.rollcall) }));
      return { person, choices, matches: choices.filter(entry => entry.actual === entry.desired).length,
        recorded: choices.filter(entry => ['Yea', 'Nay'].includes(entry.actual)).length };
    }).filter(entry => entry.matches > 0)
      .sort((a, b) => b.matches - a.matches || b.recorded - a.recorded || a.person.name.localeCompare(b.person.name));
    container.append(node('p', ranked.length + ' current lawmakers matched at least one selected ' + (chamber === 'house' ? 'House' : 'Senate') + ' action.', 'fine'));
    for (const result of ranked.slice(0, state.compareVisible[chamber])) {
      const card = node('article', '', 'compare-person');
      card.append(node('strong', result.person.name + ' · District ' + result.person.district),
        node('p', result.person.party + ' · Matched ' + result.matches + ' of ' + chosen.length + ' selected actions; ' + result.recorded + ' recorded Yea/Nay choices.', 'fine'));
      const list = node('ul', '');
      for (const entry of result.choices) {
        const row = node('li', '', entry.actual === entry.desired ? 'matches' : entry.actual ? 'does-not-match' : 'no-record');
        row.append((entry.actual || 'No current-member record') + ' · ', external(entry.item.title, entry.rollcall.source_url));
        list.append(row);
      }
      card.append(list, reviewButton(result.person), saveButton(result.person));
      container.append(card);
    }
    more.hidden = ranked.length <= state.compareVisible[chamber];
    more.textContent = 'Show more ' + (chamber === 'house' ? 'House' : 'Senate') + ' matches (' + (ranked.length - state.compareVisible[chamber]) + ' left)';
  }
}
function renderSaved() {
  const people = state.people.filter(person => state.saved.has(savedKey(person)));
  $('saved-badge').textContent = String(people.length);
  $('saved-count').textContent = people.length ? people.length + ' ' + (people.length === 1 ? 'lawmaker' : 'lawmakers') + ' saved in this browser.' : 'No saved lawmakers yet. Use “Save lawmaker” on a member or comparison card.';
  const container = $('saved-list'); container.replaceChildren();
  for (const person of people) {
    const card = node('article', '');
    card.append(node('div', (person.chamber === 'house' ? 'House' : 'Senate') + ' · District ' + person.district, 'eyebrow'),
      node('h3', person.name), node('p', person.party + ' · ' + person.counties.join(', ')),
      external('Contact official office', person.profile_url));
    for (const link of state.social.get(memberKey(person))?.social || []) {
      const platform = ['x', 'twitter'].includes(link.platform) ? 'X' : link.platform[0].toUpperCase() + link.platform.slice(1);
      card.append(node('span', ' · '), external('Follow on ' + platform, link.url));
    }
    const actions = node('div', '');
    const remove = node('button', 'Remove', 'review-member'); remove.type = 'button'; remove.addEventListener('click', () => toggleSaved(person));
    actions.append(reviewButton(person), remove); card.append(actions); container.append(card);
  }
}
function renderPeople(reset = false) {
  if (reset) state.visible = 24;
  const term = $('member-search').value.trim().toLocaleLowerCase();
  const chamber = $('chamber-filter').value, county = $('county-filter').value, party = $('party-filter').value;
  const selected = state.rollcalls.find(r => r.source_url === $('vote-filter').value);
  const choice = $('choice-filter').value;
  $('choice-filter').disabled = !selected;
  const filtered = state.people.filter(p =>
    (!chamber || p.chamber === chamber) &&
    (!county || p.counties.includes(county)) &&
    (!party || p.party === party) &&
    (!term || term.split(/\s+/).every(part => (p.name + ' ' + p.district + ' ' + p.chamber + ' ' + p.counties.join(' ')).toLocaleLowerCase().includes(part))) &&
    (!selected || (p.chamber === selected.chamber && memberVote(p, selected) && (!choice || memberVote(p, selected) === choice)))
  );
  const related = featured.find(item => featuredRollcall(item) === selected);
  $('directory-title').textContent = selected ? 'People behind this vote' : 'Browse Pennsylvania lawmakers';
  const context = $('result-context'); context.replaceChildren();
  if (selected) {
    context.append('Showing current lawmakers who were ' + (choice ? choice.toLowerCase() + ' voters' : 'recorded voters') + ' on ' + (related?.title || selected.label) + '. Older roll calls can include former members, so the result may be smaller than the official vote total. ');
    context.append(external('Read the official roll call', selected.source_url));
  } else context.textContent = 'Choose a vote above to compare members, or search for someone below.';
  $('clear-view').hidden = !selected;
  document.querySelectorAll('.issue').forEach(card => card.classList.toggle('active', card.dataset.vote === selected?.source_url));
  $('result-count').textContent = filtered.length + ' of ' + state.people.length + ' members match · showing ' + Math.min(filtered.length, state.visible);
  const container = $('members'); container.replaceChildren();
  for (const p of filtered.slice(0, state.visible)) {
    const card = node('article', '', 'person');
    card.append(node('div', (p.chamber === 'house' ? 'House' : 'Senate') + ' · District ' + p.district, 'tag'),
      node('h2', p.name),
      node('p', p.party + (p.roster_label?.includes('elect') ? ' · ' + p.roster_label : '')),
      node('p', p.counties.join(', ') + (p.counties.length === 1 ? ' County' : ' Counties'), 'counties'));
    if (selected) {
      const highlight = node('div', '', 'vote-highlight');
      highlight.append(node('strong', memberVote(p, selected) + ' on ' + (related?.title || selected.label)),
        external('See this recorded vote', selected.source_url));
      card.append(highlight);
    }
    const issueVotes = featured.filter(item => item.chamber === p.chamber).map(item => ({ item, rollcall: featuredRollcall(item) })).filter(entry => entry.rollcall && entry.rollcall !== selected);
    if (issueVotes.length) {
      const summary = node('div', '', 'issue-record');
      summary.append(node('strong', 'Other issue decisions in this sample'));
      const list = node('ul', '', 'issue-record-list');
      for (const { item, rollcall } of issueVotes) {
        const choice = memberVote(p, rollcall);
        const row = node('li', '', '');
        row.append(node('span', choice || 'No current-member record', 'vote-mark ' + (choice ? choice.toLowerCase().replace(' ', '-') : 'missing')),
          external(item.title, rollcall.source_url));
        list.append(row);
      }
      summary.append(list); card.append(summary);
    }
    const links = node('div', '', 'links');
    links.append(external('Contact office and see sponsored bills', p.profile_url), saveButton(p));
    card.append(links);
    const detail = node('div', '', 'detail');
    const socials = state.social.get(memberKey(p));
    if (socials && !socials.error) {
      const line = node('p', '', 'social-links');
      line.append(node('strong', 'Follow links listed on official profile'));
      if (socials.social.length) for (const link of socials.social) line.append(external(['x', 'twitter'].includes(link.platform) ? 'X' : link.platform[0].toUpperCase() + link.platform.slice(1), link.url));
      else line.append(node('span', 'No social account listed there.'));
      detail.append(line);
    } else detail.append(node('p', 'No verified follow link loaded. Check the official profile.'));
    const votes = state.rollcalls.filter(r => r.chamber === p.chamber && memberVote(p, r) && r !== selected && !featured.some(item => featuredRollcall(item) === r));
    if (votes.length) {
      const more = node('details', '', 'record-details');
      const list = node('ul', '', 'vote-list');
      for (const rollcall of votes) list.append(voteItem(rollcall, memberVote(p, rollcall)));
      more.append(node('summary', 'View ' + votes.length + ' additional sampled votes'), list);
      detail.append(more);
    }
    card.append(detail); container.append(card);
  }
  if (!filtered.length) container.append(node('p', 'No members match these filters. Try another name, district, county, or vote choice.'));
  $('show-more').hidden = filtered.length <= state.visible;
}
function renderBills() {
  const container = $('bills'); container.replaceChildren();
  for (const bill of state.bills) {
    const card = node('article', '', 'bill');
    card.append(node('div', bill.bill + ' · ' + bill.topic, 'eyebrow'), node('h3', bill.title),
      node('p', 'Last recorded action: ' + bill.last_action + ' (' + bill.last_action_date + ').'),
      node('p', bill.upcoming_vote_verified ? 'Upcoming vote verified in source snapshot.' : 'No upcoming floor vote verified in source snapshot.', 'muted'),
      external('Open current official bill record', bill.source_url));
    container.append(card);
  }
}
function renderXActivity(reset = false) {
  if (reset) state.xVisible = 30;
  const container = $('x-ranking'); container.replaceChildren();
  const snapshot = state.xActivity;
  if (!snapshot) {
    $('x-method').textContent = 'Recent X activity could not be verified from this snapshot.';
    $('x-count').textContent = 'Activity data unavailable.';
    $('x-show-more').hidden = true;
    $('x-coverage').textContent = 'Follow links on member cards still lead to the accounts listed on official profiles.';
    return;
  }
  const eligible = snapshot.accounts.filter(account => !account.excluded_reason);
  const verified = eligible.filter(account => account.complete_window && Number.isInteger(account.posts_30d));
  const accounts = eligible.map(account => {
    const member = state.people.find(person => person.chamber === account.chamber && person.district === account.district && profileId(person.profile_url) === profileId(account.profile_url));
    return { account, member };
  }).filter(entry => entry.member);
  const byPosts = (a, b) => (b.account.posts_30d ?? -1) - (a.account.posts_30d ?? -1)
    || (b.account.latest_post_at || '').localeCompare(a.account.latest_post_at || '') || a.member.name.localeCompare(b.member.name);
  const ranked = accounts.toSorted(byPosts);
  const rank = new Map(ranked.map((entry, index) => [entry.account.visited_url, entry.account.complete_window ? index + 1 : null]));
  const term = $('x-search').value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  const chamber = $('x-chamber').value;
  const filtered = ranked.filter(({ account, member }) => (!chamber || member.chamber === chamber)
    && term.every(part => (member.name + ' ' + account.handle + ' ' + member.district + ' ' + member.party + ' ' + member.counties.join(' ')).toLocaleLowerCase().includes(part)));
  const sort = $('x-sort').value;
  if (sort === 'name') filtered.sort((a, b) => a.member.name.localeCompare(b.member.name));
  if (sort === 'party') filtered.sort((a, b) => a.member.party.localeCompare(b.member.party) || byPosts(a, b));
  if (sort === 'latest') filtered.sort((a, b) => (b.account.latest_post_at || '').localeCompare(a.account.latest_post_at || '') || byPosts(a, b));
  $('x-method').textContent = 'Original posts on the profile timeline from ' + dateText(snapshot.window_start.slice(0, 10)) + ' through ' + dateText(snapshot.window_end.slice(0, 10)) + '. Checked ' + dateText(snapshot.checked_at) + '. Replies and reposts are excluded. Images come from X profiles, with official General Assembly portraits where X images were unavailable.';
  const shown = Math.min(filtered.length, state.xVisible);
  $('x-count').textContent = 'Showing ' + shown + ' of ' + filtered.length + (term.length || chamber ? ' matching accounts (' + accounts.length + ' total)' : ' individual accounts') + ' · ' + verified.length + ' have a verified count for this window.';
  for (const { account, member } of filtered.slice(0, shown)) {
    const row = node('tr', '', member.party === 'Republican' ? 'party-republican' : member.party === 'Democratic' ? 'party-democratic' : '');
    row.append(node('td', rank.get(account.visited_url) ? '#' + rank.get(account.visited_url) : '—'));
    const profile = node('div', '', 'x-profile');
    const avatarLink = external('', account.visited_url);
    const fallback = () => node('span', member.name.split(/\s+/).filter(Boolean).map(part => part[0]).slice(0, 2).join(''), 'x-avatar-fallback');
    if (account.avatar_url) {
      const img = document.createElement('img'); img.className = 'x-avatar'; img.src = account.avatar_url;
      img.alt = (account.avatar_origin === 'pa' ? 'Official General Assembly portrait of ' : 'X profile image for ') + member.name;
      img.title = account.avatar_origin === 'pa' ? 'Official General Assembly portrait' : 'X profile image';
      img.width = 42; img.height = 42; img.loading = 'lazy';
      img.addEventListener('error', () => img.replaceWith(fallback())); avatarLink.append(img);
    } else avatarLink.append(fallback());
    const identity = node('div', ''); identity.append(external(member.name, account.visited_url), node('span', '@' + account.handle, 'x-handle'));
    profile.append(avatarLink, identity); const profileCell = node('td', ''); profileCell.append(profile); row.append(profileCell);
    row.append(node('td', (member.chamber === 'house' ? 'House' : 'Senate') + ' ' + member.district), node('td', member.party));
    const postsCell = node('td', account.complete_window ? account.posts_30d.toLocaleString() : 'Unverified', 'x-posts'); row.append(postsCell);
    const latestCell = node('td', '');
    if (account.post_urls?.length) latestCell.append(external(dateText(account.latest_post_at.slice(0, 10)), account.post_urls[0].url));
    else latestCell.textContent = account.complete_window ? 'None in window' : 'Unavailable';
    row.append(latestCell);
    const actions = node('td', '', 'x-actions'); actions.append(external('Official profile', member.profile_url), reviewButton(member), saveButton(member));
    row.append(actions); container.append(row);
  }
  if (!container.childElementCount) { const row = node('tr', ''); const cell = node('td', 'No accounts match this search.'); cell.colSpan = 7; row.append(cell); container.append(row); }
  const more = $('x-show-more'); more.hidden = shown >= filtered.length;
  if (!more.hidden) more.textContent = 'Show ' + Math.min(30, filtered.length - shown) + ' more accounts';
  $('x-coverage').textContent = snapshot.accounts.length + ' of ' + state.people.length + ' official member profiles listed an X or Twitter account; ' + verified.length + ' of ' + eligible.length + ' individual accounts had a complete count. Shared committee accounts and accounts that could not be checked are unranked; a zero means no original posts were found in the window.';
}
async function init() {
  try {
    const responses = await Promise.all(['pa-legislators.json', 'docket-expanded.json', 'pa-rollcalls.json', 'pa-member-social.json', 'pa-x-activity.json'].map(path => fetch(path + '?v=20261128-v7')));
    if (!responses[0].ok || !responses[1].ok) throw new Error('Core data files unavailable');
    const roster = await responses[0].json(), docket = await responses[1].json();
    const unique = new Map();
    for (const c of roster.counties) for (const chamber of ['house', 'senate']) for (const person of c[chamber]) unique.set(chamber + '-' + person.district, { ...person, chamber });
    state.people = [...unique.values()].sort((a, b) => a.chamber.localeCompare(b.chamber) || a.district - b.district);
    state.bills = docket.tracked_bills || [];
    if (responses[2].ok) state.rollcalls = (await responses[2].json()).rollcalls || [];
    if (responses[3].ok) for (const person of (await responses[3].json()).members || []) state.social.set(memberKey(person), person);
    if (responses[4].ok) state.xActivity = await responses[4].json();
    loadPersonalState();
    for (const c of roster.counties) $('county-filter').append(node('option', c.county));
    for (const rollcall of state.rollcalls.filter(r => r.bill_url)) {
      const option = node('option', (rollcall.chamber === 'house' ? 'House' : 'Senate') + ' · ' + rollcall.label + ' · ' + dateText(rollcall.date));
      option.value = rollcall.source_url;
      $('vote-filter').append(option);
    }
    $('roster-date').textContent = 'Roster checked ' + roster.as_of + ' against the official House and Senate member pages. Session: 2025–2026. Election winners are not treated as seated until the official roster says so.';
    $('bill-date').textContent = 'Bill snapshot checked ' + docket.checked_at + ' · 2025–2026 session';
    renderFeatured(); renderCompare(); renderSaved(); renderPeople(true); renderBills(); renderXActivity();
  } catch (error) {
    $('result-count').textContent = 'The member data could not be loaded. Use the official directories linked below.';
    $('roster-date').textContent = 'Roster review date unavailable.';
  }
}
for (const id of ['member-search', 'chamber-filter', 'county-filter', 'party-filter', 'choice-filter']) $(id).addEventListener(id === 'member-search' ? 'input' : 'change', () => renderPeople(true));
$('vote-filter').addEventListener('change', () => { $('choice-filter').value = ''; renderPeople(true); });
$('clear-view').addEventListener('click', () => { $('vote-filter').value = ''; $('choice-filter').value = ''; renderPeople(true); });
$('show-more').addEventListener('click', () => { state.visible += 24; renderPeople(); });
$('clear-picks').addEventListener('click', () => {
  state.picks.clear(); state.compareVisible = { house: 8, senate: 8 };
  persistPersonalState(); renderFeatured(); renderCompare(); renderPeople();
});
for (const chamber of ['house', 'senate']) $('compare-more-' + chamber).addEventListener('click', () => {
  state.compareVisible[chamber] += 12; renderCompare();
});
$('x-search').addEventListener('input', () => renderXActivity(true));
for (const id of ['x-chamber', 'x-sort']) $(id).addEventListener('change', () => renderXActivity(true));
$('x-show-more').addEventListener('click', () => { state.xVisible += 30; renderXActivity(); });
init();
