(async function(){
  const $=id=>document.getElementById(id);
  const stateNames=['Alabama','Alaska','Arizona','Arkansas','California','Colorado','Connecticut','Delaware','District of Columbia','Florida','Georgia','Hawaii','Idaho','Illinois','Indiana','Iowa','Kansas','Kentucky','Louisiana','Maine','Maryland','Massachusetts','Michigan','Minnesota','Mississippi','Missouri','Montana','Nebraska','Nevada','New Hampshire','New Jersey','New Mexico','New York','North Carolina','North Dakota','Ohio','Oklahoma','Oregon','Pennsylvania','Rhode Island','South Carolina','South Dakota','Tennessee','Texas','Utah','Vermont','Virginia','Washington','West Virginia','Wisconsin','Wyoming'];
  for(const name of stateNames){const o=document.createElement('option');o.value=o.textContent=name;$('state').append(o)}
  const initialState = new URLSearchParams(location.search).get('state');
  if (stateNames.includes(initialState)) $('state').value = initialState;
  let accounts=[];
  try{const response=await fetch('accounts.json?v=20261201-pa-49');if(!response.ok)throw new Error('Data unavailable');accounts=await response.json()}catch{$('rows').innerHTML='<tr><td colspan="5" class="empty">Account data is unavailable. Please try again later.</td></tr>';return}
  $('coverage-gaps').textContent=stateNames.filter(state=>!accounts.some(a=>a.state===state)).join(', ')||'None';
  const categories=['GOP','Young Republicans','College Republicans','Teen Age Republicans','Precinct Projects','National organizations','Independent movement & research','America First policy & legal','Separate parties','Local GOP committees','Legislative caucuses','Campaign committees','Young Patriots'];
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
  const svgNS='http://www.w3.org/2000/svg';
  const mapAnchors=new Map();
  const stateCodes=new Map([['District of Columbia','DC']]);
  const afpiChapterStates=new Set(['Arizona','California','Florida','Georgia','Minnesota','New Jersey','New Mexico','North Carolina','Ohio','Pennsylvania']);
  let mapView='accounts';
  function matchingAccounts(name){const cat=$('category').value,term=$('search').value.trim().toLowerCase();return accounts.filter(a=>a.state===name&&(!cat||a.category===cat)&&(!term||[a.state,a.category,a.name,a.handle].some(v=>clean(v).toLowerCase().includes(term))))}
  function stateMetrics(name){const listed=matchingAccounts(name);return {count:listed.length,recent:listed.filter(verifiedRecent).length}}
  function selectMapState(name){$('state').value=name;render()}
  function updateMap(){
    const selected=$('state').value;
    for(const [name,anchor] of mapAnchors){
      const {count,recent}=stateMetrics(name);
      anchor.dataset.tier=mapView==='accounts'?(count===0?'none':count===1?'one':'many'):(count===0?'none':recent?'active':'unverified');
      anchor.setAttribute('aria-current',String(selected===name));
      const label=name+': '+count+' source-linked '+(count===1?'account':'accounts')+', '+recent+' verified recent '+(recent===1?'post':'posts');
      anchor.setAttribute('aria-label',label);anchor.querySelector('title').textContent=label;
    }
    const dc=stateMetrics('District of Columbia');
    $('dc-map').textContent='DC · '+dc.count+' '+(dc.count===1?'account':'accounts');
    $('dc-map').dataset.tier=mapView==='accounts'?(dc.count===0?'none':dc.count===1?'one':'many'):(dc.count===0?'none':dc.recent?'active':'unverified');
    $('dc-map').setAttribute('aria-pressed',String(selected==='District of Columbia'));
    $('map-reset').disabled=!selected;
    const panel=$('map-profiles');panel.hidden=!selected;panel.replaceChildren();
    if(selected){
      const listed=matchingAccounts(selected).sort((a,b)=>(b.followers??-1)-(a.followers??-1)||a.name.localeCompare(b.name));
      const recent=listed.filter(verifiedRecent).length;
      $('map-selection').textContent=selected+': '+listed.length+' source-linked '+(listed.length===1?'account':'accounts')+' · '+recent+' verified recent '+(recent===1?'post':'posts')+'. The table is filtered to this place.';
      panel.append(node('h3','',selected+' accounts'));
      if(!listed.length)panel.append(node('p','','No source-linked account matches the current filters.'));
      else{const list=node('ul');for(const a of listed){const item=node('li');item.append(link(a.profile_url,a.name+' · @'+a.handle),node('small','',(a.followers_display?'Followers: '+a.followers_display+' · checked '+a.checked_at:'Follower count unverified')+' · '+(verifiedRecent(a)?'Recent post verified':'Recent activity unverified')));list.append(item)}panel.append(list)}
      const code=stateCodes.get(selected);if(code){const guide=node('p','map-guide');guide.append(link('https://amfirstinfo.com/#'+code,'Open independent '+selected+' GOP guide ↗'),document.createTextNode(' · Directory information; verify current rules and dates with the state party or election office.'));panel.append(guide)}
      if(afpiChapterStates.has(selected)){const chapter=node('p','map-guide');chapter.append(link('https://americafirstpolicy.com/state-chapter/','AFPI lists a '+selected+' policy chapter ↗'),document.createTextNode(' · Published chapter list checked 2026-12-01; current activity not independently verified.'));panel.append(chapter)}
    }else $('map-selection').textContent='Select a state to see its account coverage.';
  }
  async function initMap(){
    try{
      const response=await fetch('../us-states.json');if(!response.ok)throw new Error('Map data unavailable');
      const states=await response.json(),map=$('coverage-map-svg');
      for(const state of states){
        const anchor=document.createElementNS(svgNS,'a');anchor.setAttribute('href','#account-table');anchor.dataset.state=state.code;
        const title=document.createElementNS(svgNS,'title');anchor.append(title);
        const path=document.createElementNS(svgNS,'path');path.setAttribute('d',state.path);anchor.append(path);
        if(state.label){const label=document.createElementNS(svgNS,'text');label.setAttribute('x',state.label[0]);label.setAttribute('y',state.label[1]);label.setAttribute('aria-hidden','true');label.textContent=state.code;anchor.append(label)}
        anchor.addEventListener('click',event=>{event.preventDefault();selectMapState(state.name)});
        mapAnchors.set(state.name,anchor);stateCodes.set(state.name,state.code);map.append(anchor);
      }
      $('map-status').hidden=true;updateMap();
    }catch{$('map-status').textContent='Map unavailable. Use the State filter below.'}
  }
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
    updateMap();
    $('account-count').textContent=filtered.length;$('state-count').textContent=new Set(filtered.filter(a=>a.state!=='National').map(a=>a.state)).size+' / 51';$('active-count').textContent=filtered.filter(verifiedRecent).length;$('large-count').textContent=filtered.filter(a=>metricCurrent(a)&&a.followers>=threshold).length;
    const body=$('rows');body.replaceChildren();
    if(!filtered.length){const tr=node('tr'),td=node('td','empty',state?'No verified account in this view yet. Choose another state or category.':'No accounts match these filters.');td.colSpan=5;tr.append(td);body.append(tr);return}
    for(const a of filtered){
      const tr=node('tr');
      const account=node('td','account');account.append(link(a.profile_url,a.name),link(a.profile_url,'@'+a.handle));
      if(a.joined_display)account.append(node('small','','Joined X '+a.joined_display));
      const kind=node('td','',a.state);kind.append(node('span','sub',a.category));
      const reach=node('td');reach.append(node('div','',a.followers_display||'Unverified'));const current=metricCurrent(a),reachGood=current&&a.followers>=threshold;const reachClass=current?reachGood?'good':'low':'unknown';reach.append(node('span','pill '+reachClass,current?reachGood?'● Large account':'● Below threshold':a.followers_display?'● Snapshot stale':'● Unverified'));if(a.followers_display)reach.append(node('small','sub','Checked '+a.checked_at));
      const activity=node('td');if(verifiedRecent(a)){activity.append(node('span','pill good','● Active'));activity.append(link(a.latest_post_url,'View post · '+a.latest_post_at.slice(0,10)))}else{activity.append(node('span','pill unknown','● Unverified'));if(a.latest_post_url){activity.append(link(a.latest_post_url,'Latest observed · '+a.latest_post_at.slice(0,10)))}}
      const source=node('td','source');source.append(link(a.identity_source,'Identity source ↗'),node('span','sub','Checked '+a.identity_checked_at));if(a.identity_note)source.append(node('span','sub',a.identity_note));
      tr.append(account,kind,reach,activity,source);body.append(tr)
    }
  }
  for(const button of document.querySelectorAll('th button[data-sort]'))button.addEventListener('click',()=>{const key=button.dataset.sort;const [current,dir]=$('sort').value.split(':');$('sort').value=key+':'+(current===key?(dir==='asc'?'desc':'asc'):(key==='followers'||key==='activity'?'desc':'asc'));render()});
  for(const id of ['search','state','category','threshold','sort'])$(id).addEventListener(id==='search'?'input':'change',render);
  for(const button of document.querySelectorAll('[data-map-view]'))button.addEventListener('click',()=>{mapView=button.dataset.mapView;for(const other of document.querySelectorAll('[data-map-view]'))other.setAttribute('aria-pressed',String(other===button));$('map-legend-accounts').hidden=mapView!=='accounts';$('map-legend-activity').hidden=mapView!=='activity';updateMap()});
  $('dc-map').addEventListener('click',()=>selectMapState('District of Columbia'));
  $('map-reset').addEventListener('click',()=>selectMapState(''));
  render();initMap();
})();
