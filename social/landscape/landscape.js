(async function(){
  const $=id=>document.getElementById(id);
  const focusKeys=[['precinct','Precinct / party seats'],['campus','Campus / youth'],['borders','Borders / immigration'],['jobs','Industry / jobs'],['restraint','Foreign-policy restraint'],['family','Family / education'],['governance','Governance / elections']];
  let groups=[];
  try{const response=await fetch('groups.json?v=20261201-expanded4');if(!response.ok)throw new Error('Research unavailable');groups=await response.json()}catch{$('matrix-rows').innerHTML='<tr><td colspan="9">Research data is unavailable. Try again later.</td></tr>';return}
  const kinds=[...new Set(groups.map(g=>g.kind))].sort();
  for(const kind of kinds){const option=document.createElement('option');option.value=option.textContent=kind;$('kind').append(option)}
  for(const [key,name] of focusKeys){const option=document.createElement('option');option.value=key;option.textContent=name;$('focus').append(option)}
  function el(tag,cls,value){const node=document.createElement(tag);if(cls)node.className=cls;if(value!==undefined)node.textContent=value;return node}
  function link(url,label){const a=el('a','',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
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
})();
