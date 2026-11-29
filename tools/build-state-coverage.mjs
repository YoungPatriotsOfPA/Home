import { readFileSync, writeFileSync } from 'node:fs';

const root = new URL('../', import.meta.url);
const read = path => JSON.parse(readFileSync(new URL(path, root), 'utf8'));
const states = read('us-states.json');
const preview = read('state-directory/x-activity.json');
const paActivity = read('pa-x-activity.json');
const result = {};

for (const { code } of states) {
  const slug = code.toLowerCase();
  const { people } = read('state-directory/' + slug + '.json');
  const listed = people.flatMap(person => (person.x || []).map(account => ({
    id: person.id, handle: account.handle.toLowerCase(),
  })));
  const observed = listed.filter(({ id, handle }) => {
    const activity = preview.accounts[handle];
    return activity?.member_id === id && activity.latest_post_url;
  }).length;
  const verified = listed.filter(({ id, handle }) => {
    const activity = preview.accounts[handle];
    return activity?.member_id === id && activity.status === 'verified' && Number.isInteger(activity.count);
  }).length;
  const coverage = { lawmakers: people.length, xListed: listed.length, xObserved: observed, xVerified: verified };
  coverage.xMembers = people.filter(person => person.x?.length).length;
  if (code === 'PA') {
    coverage.xListed = paActivity.accounts.length;
    coverage.xMembers = new Set(paActivity.accounts.filter(account => !account.excluded_reason).map(account => account.profile_url)).size;
    coverage.xObserved = paActivity.accounts.filter(account => account.latest_post_at).length;
    coverage.xVerified = paActivity.accounts.filter(account => !account.excluded_reason && account.complete_window && Number.isInteger(account.posts_30d)).length;
    coverage.bills = read('docket-expanded.json').tracked_bills.length;
    coverage.votes = read('pa-rollcalls.json').rollcalls.length;
  } else {
    try {
      const records = read('state-directory/' + slug + '-records.json');
      coverage.bills = records.bills.length;
      coverage.votes = records.votes.length;
      coverage.records = slug + '-records.json';
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
  }
  result[code] = coverage;
}
writeFileSync(new URL('state-directory/coverage.json', root), JSON.stringify(result, null, 2) + '\n');
