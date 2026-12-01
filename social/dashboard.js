(async function(){
  const $=id=>document.getElementById(id);
  const stateNames=['Alabama','Alaska','Arizona','Arkansas','California','Colorado','Connecticut','Delaware','District of Columbia','Florida','Georgia','Hawaii','Idaho','Illinois','Indiana','Iowa','Kansas','Kentucky','Louisiana','Maine','Maryland','Massachusetts','Michigan','Minnesota','Mississippi','Missouri','Montana','Nebraska','Nevada','New Hampshire','New Jersey','New Mexico','New York','North Carolina','North Dakota','Ohio','Oklahoma','Oregon','Pennsylvania','Rhode Island','South Carolina','South Dakota','Tennessee','Texas','Utah','Vermont','Virginia','Washington','West Virginia','Wisconsin','Wyoming'];
  for(const name of stateNames){const o=document.createElement('option');o.value=o.textContent=name;$('state').append(o)}
  let accounts=[];
  try{const response=await fetch('accounts.json?v=20261201-sort83');if(!response.ok)throw new Error('Data unavailable');accounts=await response.json()}catch{$('rows').innerHTML='<tr><td colspan="5" class="empty">Account data is unavailable. Please try again later.</td></tr>';return}
  $('coverage-gaps').textContent=stateNames.filter(state=>!accounts.some(a=>a.state===state)).join(', ')||'None';
  const categories=['GOP','Young Republicans','College Republicans','Precinct Projects','National organizations'];
  for(const category of categories){
    const count=accounts.filter(a=>a.category===category).length;
    const a=document.createElement('a');a.className='category-total';a.href='#account-table';
    const strong=document.createElement('strong');strong.textContent=count;
    a.append(strong,document.createTextNode(' '+category));
    a.addEventListener('click',()=>{$('category').value=category;render()});
    $('category-totals').append(a);
  }
  const clean=s=>String(s??'');
  function node(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=clean(text);return e}
  function link(href,text){const a=node('a','',text);a.href=href;a.target='_blank';a.rel='noopener noreferrer';return a}
  const day=86400000;
  function verifiedRecent(a){if(!a.latest_post_at||!a.latest_post_url||!a.checked_at)return false;const now=Date.now(),checked=Date.parse(a.checked_at+'T23:59:59Z'),posted=Date.parse(a.latest_post_at);return Number.isFinite(checked)&&Number.isFinite(posted)&&now-checked<=14*day&&posted<=now+day&&now-posted<=14*day}
  function metricCurrent(a){return a.followers!=null&&a.checked_at&&Date.now()-Date.parse(a.checked_at+'T23:59:59Z')<=30*day}
  function render(){
    const term=$('search').value.trim().toLowerCase(),state=$('state').value,cat=$('category').value,threshold=Number($('threshold').value);
    const [sortKey,direction]=$('sort').value.split(':');
    const sign=direction==='asc'?1:-1;
    const compare=(a,b)=>{
      if(sortKey==='followers'){
        if(a.followers==null||b.followers==null){if(a.followers==null&&b.followers==null)return 0;return a.followers==null?1:-1}
        return sign*(a.followers-b.followers);
      }
      if(sortKey==='activity'){
        const left=a.latest_post_at?Date.parse(a.latest_post_at):null,right=b.latest_post_at?Date.parse(b.latest_post_at):null;
        if(left==null||right==null){if(left==null&&right==null)return 0;return left==null?1:-1}
        return sign*(left-right);
      }
      return sign*clean(sortKey==='account'?a.name:a.state).localeCompare(clean(sortKey==='account'?b.name:b.state));
    };
    const filtered=accounts.filter(a=>(!state||a.state===state)&&(!cat||a.category===cat)&&(!term||[a.state,a.category,a.name,a.handle].some(v=>clean(v).toLowerCase().includes(term)))).sort((a,b)=>compare(a,b)||a.state.localeCompare(b.state)||a.category.localeCompare(b.category)||a.name.localeCompare(b.name));
    for(const th of document.querySelectorAll('th[data-sort]')){th.removeAttribute('aria-sort');if(th.dataset.sort===sortKey)th.setAttribute('aria-sort',direction==='asc'?'ascending':'descending')}
    $('account-count').textContent=filtered.length;$('state-count').textContent=new Set(filtered.filter(a=>a.state!=='National').map(a=>a.state)).size+' / 51';$('active-count').textContent=filtered.filter(verifiedRecent).length;$('large-count').textContent=filtered.filter(a=>metricCurrent(a)&&a.followers>=threshold).length;
    const body=$('rows');body.replaceChildren();
    if(!filtered.length){const tr=node('tr'),td=node('td','empty',state?'No verified account in this view yet. Choose another state or category.':'No accounts match these filters.');td.colSpan=5;tr.append(td);body.append(tr);return}
    for(const a of filtered){
      const tr=node('tr');
      const account=node('td','account');account.append(link(a.profile_url,a.name),link(a.profile_url,'@'+a.handle));
      const kind=node('td','',a.state);kind.append(node('span','sub',a.category));
      const reach=node('td');reach.append(node('div','',a.followers_display||'Unverified'));const current=metricCurrent(a),reachGood=current&&a.followers>=threshold;const reachClass=current?reachGood?'good':'low':'unknown';reach.append(node('span','pill '+reachClass,current?reachGood?'● Large account':'● Below threshold':a.followers_display?'● Snapshot stale':'● Unverified'));if(a.followers_display)reach.append(node('small','sub','Checked '+a.checked_at));
      const activity=node('td');if(verifiedRecent(a)){activity.append(node('span','pill good','● Active'));activity.append(link(a.latest_post_url,'View post · '+a.latest_post_at.slice(0,10)))}else{activity.append(node('span','pill unknown','● Unverified'));if(a.latest_post_url){activity.append(link(a.latest_post_url,'Latest observed · '+a.latest_post_at.slice(0,10)))}}
      const source=node('td','source');source.append(link(a.identity_source,'Organization site ↗'),node('span','sub','Checked '+a.identity_checked_at));if(a.identity_note)source.append(node('span','sub',a.identity_note));
      tr.append(account,kind,reach,activity,source);body.append(tr)
    }
  }
  for(const button of document.querySelectorAll('th button[data-sort]'))button.addEventListener('click',()=>{const key=button.dataset.sort;const [current,dir]=$('sort').value.split(':');$('sort').value=key+':'+(current===key?(dir==='asc'?'desc':'asc'):(key==='followers'||key==='activity'?'desc':'asc'));render()});
  for(const id of ['search','state','category','threshold','sort'])$(id).addEventListener(id==='search'?'input':'change',render);
  render();
})();
