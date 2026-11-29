import {estimateDonorCredit, compareSchoolCosts, scholarshipIncomeScreen} from './calculator.mjs';

const money = (n) => new Intl.NumberFormat('en-US', {style:'currency',currency:'USD',maximumFractionDigits:0}).format(n);
const read = (form) => Object.fromEntries(new FormData(form).entries());
const q = (id) => document.getElementById(id);
const familyForm = q('family-form');
const donorForm = q('donor-form');
const incomeForm = q('income-form');

function updateFamily() {
  const values = read(familyForm);
  const box = q('family-results');
  const keys = ['schoolPropertyTax','publicOther','tuitionPerChild','privateOther','scholarship','pa529Withdrawal','homeMaterials','homeClasses','evaluator','earningsChange'];
  if (!keys.some(k => values[k] !== '')) {
    box.innerHTML = '<div class="result note">Add your current costs or school quotes to compare the three paths. Every figure starts blank because statewide averages would be a poor estimate of your own expenses.</div>';
    return;
  }
  const result = compareSchoolCosts(values);
  q('family-kicker').textContent=`${result.children===1?'One child':result.children+' children'} · annual household example`;
  const options=[['Public school',result.publicTotal],['Private school',result.privateTotal],['Home education',result.homeTotal]];
  const max=Math.max(...options.map(([,value])=>value),1);
  box.innerHTML=options.map(([label,value])=>`<div class="result"><span>${label}</span><strong>${money(value)}</strong><div class="cost-bar" aria-hidden="true"><i style="width:${Math.max(2,Math.round(value/max*100))}%"></i></div></div>`).join('')+`<div class="result note">Annual household cost, including your entered earnings change for home education. Property tax adds ${money(result.propertyTaxEach)} to each path. ${result.scholarshipApplied ? `Confirmed scholarships reduce private cost by ${money(result.scholarshipApplied)}. ` : ''}${result.pa529Used ? `Using ${money(result.pa529Used)} from a PA 529 lowers immediate private-school cash needed to ${money(result.privateCashAfter529)}, but uses your savings and does not reduce total cost. ` : ''}${result.extraTimeAnnual ? `Your time estimate is ${result.extraTimeAnnual.toLocaleString()} extra hours across 36 school weeks.` : ''}</div>`;
}
function updateDonor() {
  const values = read(donorForm);
  const result = estimateDonorCredit({...values,joint:donorForm.elements.joint.checked});
  q('donor-results').innerHTML = `<div class="result"><strong>${money(result.potentialCredit)}</strong><span>Potential §25F credit, after entered state credit</span></div><div class="result"><strong>${values.availableFederalTax === '' ? 'Enter tax' : money(result.usableThisYear)}</strong><span>Estimated credit usable in 2027</span></div><div class="result"><strong>${values.availableFederalTax === '' ? '—' : money(result.unusedPotential)}</strong><span>Potential unused amount; carryforward rules apply</span></div>`;
}
function updateIncome() {
  const result = scholarshipIncomeScreen(read(incomeForm));
  const box = q('income-result');
  if (result.withinPublishedLimit === null) {
    box.textContent = `Published income ceiling for the dependent count entered: ${money(result.limit)}. Enter household income for a preliminary comparison.`;
  } else {
    box.textContent = `Published income ceiling: ${money(result.limit)}. Your entered income is ${result.withinPublishedLimit ? 'at or below' : 'above'} that figure. This does not determine scholarship eligibility; each organization must review your application, and OSTC also has a school-boundary rule.`;
  }
}
familyForm.addEventListener('input', updateFamily); donorForm.addEventListener('input', updateDonor); incomeForm.addEventListener('input', updateIncome);
for(const link of document.querySelectorAll('a[href="#home"]'))link.addEventListener('click',()=>{q('home').open=true;});
updateFamily(); updateDonor(); updateIncome();

let schools = [], organizations = [], map, markers, expandedSchools=false, expandedOrgs=false;
const countySelect = q('county'), typeSelect = q('school-type'), schoolSearch = q('school-search'), orgProgram = q('org-program');
function escapeHtml(s) { return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function initMap() {
  if (!window.L) {q('map-status').textContent='The map could not load. The school list below still works.';return;}
  map = L.map('school-map',{scrollWheelZoom:false}).setView([40.85,-77.75],7);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:18,attribution:'© OpenStreetMap contributors'}).addTo(map);
  markers = L.layerGroup().addTo(map);
}
function createCard(className, title, lines, links) {
  const card=document.createElement('article');card.className=className;
  const h=document.createElement(className==='org-card'?'h4':'h3');h.textContent=title;card.append(h);
  for(const line of lines){const p=document.createElement('p');p.textContent=line;card.append(p);}
  for(const [label,href] of links){const a=document.createElement('a');a.href=href;a.target='_blank';a.rel='noopener noreferrer';a.textContent=label;card.append(a);}
  return card;
}
function updateSchools() {
  const county=countySelect.value, type=typeSelect.value, search=schoolSearch.value.trim().toLowerCase();
  const filtered=schools.filter(s=>(!county||s.county===county)&&(type==='all'||s.type===type)&&(!search||[s.name,s.city,s.zip,s.county].some(v=>v.toLowerCase().includes(search))));
  const shown=(county||search)?filtered.slice(0,400):[];
  const list=q('school-list');list.replaceChildren();q('more-schools').hidden=true;
  if(markers)markers.clearLayers();
  if(map)map.setView([40.85,-77.75],7);
  if(!county&&!search){q('map-status').textContent=`${schools.length.toLocaleString()} school locations statewide. Choose a county or enter a school name, city, or ZIP to show pins.`;return;}
  if(!filtered.length){q('map-status').textContent='No matching school locations in this data snapshot. Try another county or term.';return;}
  q('map-status').textContent=`${filtered.length.toLocaleString()} matching locations · ${shown.length.toLocaleString()} pins shown${filtered.length>shown.length?' (narrow the search for more)':''}. Verify current status in PA EdNA.`;
  const cardLimit=expandedSchools?30:6;
  for(const school of filtered.slice(0,cardLimit)){
    const osm=`https://www.openstreetmap.org/?mlat=${school.lat}&mlon=${school.lon}#map=17/${school.lat}/${school.lon}`;
    list.append(createCard('school-card',school.name,[`${school.type==='private'?'Private':'Public'} · ${school.county} County · ${school.year}`,`${school.street}, ${school.city}, PA ${school.zip}`],[['Open map and directions ↗',osm]]));
  }
  if(filtered.length>cardLimit){const button=q('more-schools');button.hidden=false;button.textContent=expandedSchools?'Show fewer schools':`Show more schools (${Math.min(filtered.length,30)})`;}
  if(expandedSchools&&filtered.length>30){const note=document.createElement('p');note.className='method';note.textContent=`Showing the first 30 alphabetically of ${filtered.length.toLocaleString()} results. Narrow the search to find a specific school.`;list.append(note);}
  if(map){const bounds=[];for(const school of shown){
    const color=school.type==='private'?'#a40b1c':'#173f5d';const marker=L.circleMarker([school.lat,school.lon],{radius:5,color:'#fff',weight:1.5,fillColor:color,fillOpacity:.88});
    const osm=`https://www.openstreetmap.org/?mlat=${school.lat}&mlon=${school.lon}#map=17/${school.lat}/${school.lon}`;
    marker.bindPopup(`<strong>${escapeHtml(school.name)}</strong>${escapeHtml(school.type==='private'?'Private school':'Public school')} · ${escapeHtml(school.year)}<br>${escapeHtml(school.street)}, ${escapeHtml(school.city)}<br><a href="${osm}" target="_blank" rel="noopener noreferrer">Open in OpenStreetMap ↗</a>`);
    marker.addTo(markers);bounds.push([school.lat,school.lon]);
  }if(bounds.length)map.fitBounds(bounds,{padding:[25,25],maxZoom:12});}
}
function updateOrgs() {
  const county=countySelect.value, program=orgProgram.value;
  const filtered=organizations.filter(o=>(!county||o.county===county||o.county==='All')&&(program==='all'||o.programs.includes(program)));
  q('org-status').textContent=`${filtered.length.toLocaleString()} listed organizations${county?' for '+county+' County or statewide':''}. Contact each to confirm service area and participating schools.`;
  const list=q('org-list');list.replaceChildren();q('more-orgs').hidden=true;
  const cardLimit=expandedOrgs?24:6;
  for(const org of filtered.slice(0,cardLimit)){
    const lines=[`${org.programs.join(' + ')} · ${org.county==='All'?'Statewide listing':org.county+' County'}`];if(org.address)lines.push(org.address);
    const links=org.website?[['Organization website ↗',org.website]]:[];
    list.append(createCard('org-card',org.name,lines,links));
  }
  if(filtered.length>cardLimit){const button=q('more-orgs');button.hidden=false;button.textContent=expandedOrgs?'Show fewer organizations':`Show more organizations (${Math.min(filtered.length,24)})`;}
  if(expandedOrgs&&filtered.length>24){const note=document.createElement('p');note.className='method';note.textContent=`Showing 24 of ${filtered.length.toLocaleString()} organizations. Choose a county or program to narrow the list.`;list.append(note);}
}
countySelect.addEventListener('change',()=>{expandedSchools=false;expandedOrgs=false;updateSchools();updateOrgs();});typeSelect.addEventListener('change',()=>{expandedSchools=false;updateSchools();});schoolSearch.addEventListener('input',()=>{expandedSchools=false;updateSchools();});orgProgram.addEventListener('change',()=>{expandedOrgs=false;updateOrgs();});
q('more-schools').addEventListener('click',()=>{expandedSchools=!expandedSchools;updateSchools();});q('more-orgs').addEventListener('click',()=>{expandedOrgs=!expandedOrgs;updateOrgs();});

try {
  const [schoolResponse,orgResponse]=await Promise.all([fetch('education/data/schools.json'),fetch('education/data/organizations.json')]);
  if(!schoolResponse.ok||!orgResponse.ok)throw new Error('Data files unavailable');
  const schoolData=await schoolResponse.json(),orgData=await orgResponse.json();schools=schoolData.schools;organizations=orgData.organizations;
  const counties=[...new Set(schools.map(s=>s.county))].sort();for(const county of counties){const option=document.createElement('option');option.value=county;option.textContent=county;countySelect.append(option);}
  initMap();updateSchools();updateOrgs();
} catch (error) {
  q('map-status').textContent='School locations are temporarily unavailable. Use the official NCES and PA EdNA links below.';
  q('org-status').textContent='Scholarship organization list is temporarily unavailable. Use the official DCED directories below.';
}
