(async function(){
  const $=id=>document.getElementById(id);
  const focusKeys=[['precinct','Precinct / party seats'],['campus','Campus / youth'],['borders','Borders / immigration'],['jobs','Industry / jobs'],['restraint','Foreign-policy restraint'],['family','Family / education'],['governance','Governance / elections']];
  let groups=[];
  try{const response=await fetch('groups.json?v=20261201-expanded4');if(!response.ok)throw new Error('Research unavailable');groups=await response.json()}catch{$('matrix-rows').innerHTML='<tr><td colspan="9">Research data is unavailable. Try again later.</td></tr>';$('compare-status').textContent='Comparison data is unavailable.';return}
  const kinds=[...new Set(groups.map(g=>g.kind))].sort();
  for(const kind of kinds){const option=document.createElement('option');option.value=option.textContent=kind;$('kind').append(option)}
  for(const [key,name] of focusKeys){const option=document.createElement('option');option.value=key;option.textContent=name;$('focus').append(option)}
  function el(tag,cls,value){const node=document.createElement(tag);if(cls)node.className=cls;if(value!==undefined)node.textContent=value;return node}
  function link(url,label){const a=el('a','',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
  const comparisons = [
    {
      names: ['Club for Growth', 'Republicans for National Renewal · We the Precinct'],
      title: 'Trade policy approaches',
      positions: [
        ['Club for Growth calls for removing trade barriers and protectionist policies.', 'https://www.clubforgrowth.org/issue/free-trade/'],
        ['Republicans for National Renewal calls for using U.S. bargaining power to negotiate deals that prioritize American workers.', 'https://rnrenewal.org/'],
      ],
    },
    {
      names: ['Turning Point USA', 'College Republican National Committee'],
      title: 'Different approaches to campus organizing',
      positions: [
        ['Turning Point USA builds student chapters around ideas including free markets and limited government.', 'https://tpusa.com/memberrenewal/'],
        ['The College Republican National Committee runs a student voter contact program for Republican campaigns.', 'https://www.crnc.org/voter-contact-initiative'],
      ],
    },
    {
      names: ['America First Info', 'Republicans for National Renewal · We the Precinct'],
      title: 'Two roles in local party participation',
      positions: [
        ['America First Info publishes directories and guides as an informational resource.', 'https://amfirstinfo.com/'],
        ['We the Precinct explicitly recruits people for precinct committee seats.', 'https://rnrenewal.org/we-the-precinct/'],
      ],
    },
  ];

  function initComparison() {
    const first = $('compare-first');
    const second = $('compare-second');
    const ordered = [...groups].sort((a, b) => a.name.localeCompare(b.name));
    const byName = new Map(ordered.map(group => [group.name, group]));
    for (const select of [first, second]) {
      for (const group of ordered) {
        const option = el('option', '', group.name);
        option.value = group.name;
        select.append(option);
      }
      select.disabled = false;
    }
    first.value = comparisons[0].names[0];
    second.value = comparisons[0].names[1];

    function renderComparison() {
      const selected = [byName.get(first.value), byName.get(second.value)];
      const notes = $('compare-notes');
      const topics = $('compare-topics');
      notes.replaceChildren();
      topics.replaceChildren();
      if (selected[0] === selected[1]) {
        $('compare-status').textContent = 'Choose two different groups to compare.';
        return;
      }
      let shared = 0;
      let oneSided = 0;
      let coverage = 0;
      for (const [key, label] of focusKeys) {
        const [a, b] = selected.map(group => group.focus[key] ? group.mode : '');
        let status = 'No documented focus for either';
        if (a === 'priority' && b === 'priority') {
          status = 'Both state a priority';
          shared++;
        } else if (a === 'coverage' || b === 'coverage') {
          status = 'Includes informational coverage';
          coverage++;
        } else if (a || b) {
          status = 'Documented for one group';
          oneSided++;
        }
        const card = el('article', 'compare-topic');
        card.append(el('h3', '', label), el('strong', '', status));
        const sources = el('ul');
        for (const group of selected) {
          const item = el('li', '', group.name + ' · ');
          const url = group.focus[key];
          if (url) item.append(link(url, group.mode === 'coverage' ? 'Topic covered' : 'Stated priority'));
          else item.append('Unverified in reviewed sources');
          sources.append(item);
        }
        card.append(sources);
        topics.append(card);
      }
      $('compare-status').textContent =
        shared + ' shared priority topics · ' + oneSided + ' documented for one side · ' + coverage + ' with informational coverage';
      const comparison = comparisons.find(entry => entry.names.includes(first.value) && entry.names.includes(second.value));
      if (comparison) {
        const card = el('article', 'compare-note');
        card.append(el('h3', '', comparison.title));
        for (const [position, source] of comparison.positions) {
          const p = el('p', '', position + ' ');
          p.append(link(source, 'Source'));
          card.append(p);
        }
        notes.append(card);
      }
    }
    first.addEventListener('change', renderComparison);
    second.addEventListener('change', renderComparison);
    renderComparison();
  }

  function render(){
    const term=$('search').value.trim().toLowerCase(),kind=$('kind').value,focus=$('focus').value;
    const shown=groups.filter(g=>(!kind||g.kind===kind)&&(!focus||g.focus[focus])&&(!term||[g.name,g.kind,g.scope,g.summary].some(v=>v.toLowerCase().includes(term)))).sort((a,b)=>a.name.localeCompare(b.name));
    $('result-count').textContent=shown.length+' of '+groups.length+' groups shown';
    const body=$('matrix-rows');body.replaceChildren();
    if(!shown.length){const tr=el('tr'),td=el('td','','No groups match these filters.');td.colSpan=9;tr.append(td);body.append(tr);return}
    for(const g of shown){
      const row=el('tr'),name=el('td');name.append(link(g.site,g.name));name.firstChild.className='group-name';name.append(el('span','meta',g.kind+' · '+g.scope),el('span','summary',g.summary));if(g.x){const x=link(g.x,'X profile ↗');x.className='meta';name.append(x)}if(g.x_note)name.append(el('span','meta',g.x_note));row.append(name);
      for(const [key,label] of focusKeys){const cell=el('td','focus');if(g.focus[key]){const marker=link(g.focus[key],'●');marker.className='mark'+(g.mode==='coverage'?' coverage':'');marker.setAttribute('aria-label',g.name+': '+(g.mode==='coverage'?'topic covered':'stated focus')+' — '+label+'; open source');marker.title=g.mode==='coverage'?'Topic covered; no position inferred':'Stated focus';cell.append(marker)}else{const dash=el('span','blank','—');dash.setAttribute('aria-label','Not established in reviewed source');cell.append(dash)}row.append(cell)}
      const source=el('td','source-cell');source.append(link(g.source,'Source ↗'),el('small','',g.checked_at));row.append(source);body.append(row)
    }
  }
  for(const id of ['search','kind','focus'])$(id).addEventListener(id==='search'?'input':'change',render);
  render();
  initComparison();
})();
