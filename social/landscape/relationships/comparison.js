(async () => {
  const rows = document.getElementById('organization-rows');
  const search = document.getElementById('group-search');
  const count = document.getElementById('group-count');

  async function readJSON(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error('Comparison data unavailable');
    return response.json();
  }

  function element(tag, text) {
    const node = document.createElement(tag);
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

  function evidenceCell(value) {
    const cell = element('td');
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
      readJSON('evidence.json?v=20261201'),
    ]);
    const accountByProfile = new Map(accounts.map(account => [profileKey(account.profile_url), account]));
    groups.sort((a, b) => a.name.localeCompare(b.name));

    function render() {
      const query = search.value.trim().toLowerCase();
      const matches = groups.filter(group => {
        const milestone = evidence[group.name]?.progress?.[0] ?? '';
        return [group.name, group.kind, group.scope, group.summary, milestone]
          .some(value => value.toLowerCase().includes(query));
      });
      count.textContent = matches.length + ' of ' + groups.length + ' groups shown';
      if (!matches.length) {
        resultMessage('No groups match this search.');
        return;
      }
      const result = document.createDocumentFragment();
      for (const group of matches) {
        const record = evidence[group.name];
        const account = accountByProfile.get(profileKey(group.x));
        const row = element('tr');
        const name = element('th');
        name.scope = 'row';
        name.append(link(group.site, group.name));
        const audience = element('td');
        audience.append(group.x
          ? link(group.x, account?.followers_display || 'Unverified')
          : document.createTextNode('Unverified'));
        if (account?.followers_display) {
          audience.append(element('small', 'Checked ' + account.checked_at));
        }
        const mission = element('td', group.summary);
        const source = element('small');
        source.append(link(group.source, 'Mission source'));
        mission.append(source);
        row.append(name, evidenceCell(record?.founded), audience, mission, evidenceCell(record?.progress));
        result.append(row);
      }
      rows.replaceChildren(result);
    }

    search.addEventListener('input', render);
    render();
  } catch {
    resultMessage('Organization comparison unavailable. Use the priorities grid or X dashboard below.');
  }
})();
