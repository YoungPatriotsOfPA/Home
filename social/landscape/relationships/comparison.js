(async () => {
  const rows = document.getElementById('organization-rows');
  const search = document.getElementById('group-search');
  const priority = document.getElementById('group-focus');
  const order = document.getElementById('group-order');
  const milestoneOnly = document.getElementById('group-milestone');
  const count = document.getElementById('group-count');

  async function readJSON(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error('Comparison data unavailable');
    return response.json();
  }

  function element(tag, text) {
    const node = document.createElement(tag);
    const roles = { tr: 'row', td: 'cell', th: 'rowheader' };
    if (roles[tag]) node.setAttribute('role', roles[tag]);
    if (text) node.textContent = text;
    return node;
  }

  function link(url, label) {
    const node = element('a', label);
    node.href = url;
    return node;
  }

  function profileKey(url) {
    return url ? new URL(url).pathname.replace(/\/$/, '').toLowerCase() : '';
  }

  function evidenceCell(value, label) {
    const cell = element('td');
    cell.dataset.label = label;
    if (value) cell.append(link(value[1], value[0]));
    else cell.textContent = 'Unverified';
    return cell;
  }

  function resultMessage(message) {
    const row = element('tr');
    const cell = element('td', message);
    cell.colSpan = 5;
    row.append(cell);
    rows.replaceChildren(row);
  }

  try {
    const [groups, accounts, evidence] = await Promise.all([
      readJSON('../groups.json?v=20261201-expanded4'),
      readJSON('../../accounts.json?v=20261201-landscape94'),
      readJSON('evidence.json?v=20261201-reach'),
    ]);
    const accountByProfile = new Map(accounts.map(account => [profileKey(account.profile_url), account]));
    groups.sort((a, b) => a.name.localeCompare(b.name));
    const getAccount = group => accountByProfile.get(profileKey(group.x));
    const followerCount = group => getAccount(group)?.followers ?? -1;

    function render() {
      const query = search.value.trim().toLowerCase();
      const matches = groups.filter(group => {
        if (priority.value && !group.focus[priority.value]) return false;
        const milestone = evidence[group.name]?.progress?.[0] ?? '';
        if (milestoneOnly.checked && !milestone) return false;
        return [group.name, group.kind, group.scope, group.summary, milestone]
          .some(value => value.toLowerCase().includes(query));
      });
      if (order.value === 'followers') {
        matches.sort((a, b) => followerCount(b) - followerCount(a));
      }
      count.textContent = matches.length + ' of ' + groups.length + ' groups shown';
      if (!matches.length) {
        resultMessage('No groups match these filters.');
        return;
      }
      const result = document.createDocumentFragment();
      for (const group of matches) {
        const record = evidence[group.name];
        const account = getAccount(group);
        const row = element('tr');
        const name = element('th');
        name.scope = 'row';
        name.append(link(group.site, group.name));
        const audience = element('td');
        audience.dataset.label = 'X followers';
        audience.append(group.x
          ? link(group.x, account?.followers_display || 'Unverified')
          : document.createTextNode('Unverified'));
        if (account?.followers_display) {
          audience.append(element('small', 'Checked ' + account.checked_at));
        }
        if (group.x_note) audience.append(element('small', group.x_note));
        const mission = element('td', group.summary);
        mission.dataset.label = 'Mission and priorities';
        const source = element('small');
        source.append(link(group.source, 'Mission source'));
        mission.append(source);
        if (priority.value) {
          const focusSource = element('small');
          const description = group.mode === 'coverage' ? 'Topic coverage' : 'Stated priority';
          focusSource.append(link(group.focus[priority.value], description));
          mission.append(focusSource);
        }
        row.append(name, evidenceCell(record?.founded, 'Founded'), audience, mission, evidenceCell(record?.progress, 'Documented progress'));
        result.append(row);
      }
      rows.replaceChildren(result);
    }

    search.addEventListener('input', render);
    priority.addEventListener('change', render);
    order.addEventListener('change', render);
    milestoneOnly.addEventListener('change', render);
    render();
  } catch {
    resultMessage('Organization comparison unavailable. Use the priorities grid or X dashboard below.');
  }
})();
