import { readFileSync } from 'node:fs';

const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const roster = read('../pa-legislators.json');
const rollcalls = read('../pa-rollcalls.json');
const social = read('../pa-member-social.json');
const xActivity = read('../pa-x-activity.json');
const expected = { house: 203, senate: 50 };
const members = new Map();
for (const county of roster.counties) {
  for (const chamber of ['house', 'senate']) {
    for (const person of county[chamber]) {
      const key = chamber + '-' + person.district;
      const prior = members.get(key);
      if (prior && (prior.name !== person.name || prior.profile_url !== person.profile_url)) throw new Error('Conflicting roster entry: ' + key);
      members.set(key, { ...person, chamber });
    }
  }
}
for (const chamber of ['house', 'senate']) {
  const count = [...members.values()].filter(person => person.chamber === chamber).length;
  if (count !== expected[chamber]) throw new Error(chamber + ': expected ' + expected[chamber] + ' districts; found ' + count);
}
if (social.members.length !== members.size) throw new Error('Social profile sweep does not cover every member');
const socialKeys = new Set();
for (const person of social.members) {
  const key = person.chamber + '-' + person.district;
  if (socialKeys.has(key) || !members.has(key)) throw new Error('Duplicate or unknown social profile: ' + key);
  socialKeys.add(key);
  if (person.profile_url !== members.get(key).profile_url) throw new Error('Social source mismatch: ' + key);
  if (person.error) throw new Error('Unverified social profile: ' + key);
  for (const link of person.social) {
    const host = new URL(link.url).hostname;
    const domains = { facebook: 'facebook.com', instagram: 'instagram.com', twitter: 'twitter.com', x: 'x.com', youtube: 'youtube.com', tiktok: 'tiktok.com', threads: 'threads.net' };
    if (!domains[link.platform] || !(host === domains[link.platform] || host.endsWith('.' + domains[link.platform]))) throw new Error('Unexpected social link: ' + key + ' ' + link.url);
  }
}
const linkedX = social.members.flatMap(person => person.social.filter(link => ['x', 'twitter'].includes(link.platform)).map(link => person.profile_url + '|' + link.url));
if (xActivity.accounts.length !== linkedX.length) throw new Error('X activity sweep does not cover every officially linked account');
const xKeys = new Set();
for (const account of xActivity.accounts) {
  const key = account.profile_url + '|' + account.listed_url;
  if (xKeys.has(key) || !linkedX.includes(key)) throw new Error('Duplicate or unknown X account: ' + key);
  xKeys.add(key);
  if (!account.visited_url?.startsWith('https://x.com/')) throw new Error('Missing X source URL: ' + key);
  if (!account.avatar_url && !account.avatar_error) throw new Error('Missing X avatar check: ' + key);
  if (account.avatar_url) {
    const avatar = new URL(account.avatar_url);
    const xImage = account.avatar_origin === 'x' && avatar.hostname === 'pbs.twimg.com' && avatar.pathname.startsWith('/profile_images/') && account.avatar_source_url === account.visited_url;
    const bioId = account.profile_url.match(/\/members\/bio\/(\d+)/)?.[1];
    const officialImage = account.avatar_origin === 'pa' && avatar.hostname === 'www.palegis.us' && avatar.pathname === '/resources/images/members/300/' + bioId + '.jpg' && account.avatar_source_url === account.profile_url;
    if ((!xImage && !officialImage) || account.avatar_checked_at !== xActivity.checked_at) throw new Error('Invalid avatar source: ' + key);
  }
  if (!account.complete_window) continue;
  if (!Number.isInteger(account.posts_30d) || account.posts_30d < 0 || account.post_urls.length !== account.posts_30d) throw new Error('X activity count mismatch: ' + key);
  const posts = new Set();
  for (const post of account.post_urls) {
    if (posts.has(post.url) || !post.url.startsWith('https://x.com/') || post.date.slice(0, 10) < xActivity.window_start || post.date.slice(0, 10) > xActivity.window_end) throw new Error('Invalid recent X post: ' + key);
    posts.add(post.url);
  }
}
if (rollcalls.rollcalls.length !== 26) throw new Error('Expected 26 sampled roll calls');
const rollcallUrls = new Set();
for (const rollcall of rollcalls.rollcalls) {
  if (rollcallUrls.has(rollcall.source_url)) throw new Error('Duplicate roll call: ' + rollcall.source_url);
  rollcallUrls.add(rollcall.source_url);
  if (!rollcall.source_url.startsWith('https://www.palegis.us/' + rollcall.chamber + '/roll-calls/summary?')) throw new Error('Unexpected roll-call source');
  const districts = new Set();
  const counts = { Yea: 0, Nay: 0, 'No Vote': 0, Leave: 0 };
  for (const vote of rollcall.votes) {
    const key = rollcall.chamber + '-' + vote.district;
    if (districts.has(vote.district) || !members.has(key)) throw new Error('Duplicate or unknown voting district: ' + key);
    districts.add(vote.district);
    if (!(vote.choice in counts)) throw new Error('Unknown vote choice');
    if (!vote.profile_url?.startsWith('https://www.palegis.us/' + rollcall.chamber + '/members/bio/')) throw new Error('Missing historical voter profile: ' + key);
    counts[vote.choice]++;
  }
  if (districts.size > expected[rollcall.chamber] || districts.size < expected[rollcall.chamber] - 5 || JSON.stringify(counts) !== JSON.stringify(rollcall.counts)) throw new Error('Vote totals do not reconcile: ' + rollcall.source_url);
}
console.log('Validated ' + members.size + ' members, ' + social.members.length + ' official profiles, ' + xActivity.accounts.length + ' linked X accounts, and ' + rollcalls.rollcalls.length + ' sourced floor roll calls.');
