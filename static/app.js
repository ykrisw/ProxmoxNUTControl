const $ = id => document.getElementById(id)
let en = localStorage.lang === 'en', step = 0, token = '', initialized = false, busy = false
const t = s => s.split('|')[+en]
const put = (id, s) => $(id).textContent = s
const fields = document.querySelectorAll('fieldset')
const tabs = document.querySelectorAll('nav button')
function translate() {
  document.documentElement.lang = localStorage.lang = en ? 'en' : 'pl'
  document.querySelectorAll('[data-t]').forEach(e => e.textContent = t(e.dataset.t))
  put('lang',en?'PL':'EN')
  document.documentElement.classList.toggle('light',localStorage.theme==='light')
  showStep()
  if(token) refresh()
}
function showStep(){
  fields.forEach((f,i)=>f.hidden=i!==step)
  $('back').hidden=step===0
  put('next',t(step===2?'Zastosuj|Apply':'Dalej →|Next →'))
  put('summary',[$('ups').value,$('driver').value,$('listen').value+':3493'].join(' · '))
}
function page(id){
  document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==id)
  tabs.forEach(b=>b.classList.toggle('active',b.dataset.page===id))
}
tabs.forEach(b=>b.onclick=()=>page(b.dataset.page))
$('lang').onclick=()=>{en=!en;translate()}
$('theme').onclick=()=>{localStorage.theme=localStorage.theme==='light'?'dark':'light';translate()}
function message(s){
  $('error').hidden=!s
  put('error',s)
}
async function api(action,data={}){
  try {
    const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Session':token},body:JSON.stringify(data)})
    if(r.status===401 && token) location.reload()
    if(r.status===429) throw Error(t('Odczekaj minutę|Wait one minute'))
    if(!r.ok) throw Error(t('Operacja nieudana. Sprawdź dane i usługi.|Operation failed. Check inputs and services.'))
    return await r.json()
  } catch(e){message(e.message);return null}
}
function account(name=''){
  const row=document.createElement('div')
  row.className='row'
  row.innerHTML='<input required pattern="[A-Za-z][A-Za-z0-9_\\-]{0,30}" autocomplete="off"><input type="password" minlength="12" maxlength="80" autocomplete="new-password"><button type="button">×</button>'
  const [user,pwd,remove]=row.children
  user.value=name
  user.readOnly=!!name
  pwd.required=!name
  user.placeholder=t('Użytkownik|User')
  pwd.placeholder=t('Hasło|Password')
  remove.onclick=()=>row.remove()
  $('accounts').append(row)
}
$('add').onclick=()=>account()
function load(c){
  for(const key of ['driver','listen','seconds','level','mode']) $(key).value=c[key]
  $('ups').value=c.name
  $('accounts').replaceChildren()
  c.users.forEach(account)
  initialized=true
  step=0
  showStep()
}
async function refresh(){
  if(!token||busy)return
  const s=await api('status')
  if(!s){
    for(const id of ['status','guard','input.voltage','battery.runtime','ups.load','charge','updated'])put(id,'—')
    $('fill').style.width='0%'
    return
  }
  if(!initialized)load(s.config)
  const v=s.values, status=v['ups.status']||'', charge=Number(v['battery.charge'])
  put('name',s.config.name+' / '+s.config.driver)
  put('updated',new Date().toLocaleTimeString())
  put('status',status.includes('OB')?t('Praca na baterii|On battery'):status.includes('OL')?t('Zasilanie sieciowe|On mains'):status||t('Brak odczytu|No data'))
  put('guard',s.recovery_pending?t('Wymagane odzyskanie konfiguracji|Pending recovery'):!s.configured?t('Uruchom kreator konfiguracji|Run setup wizard'):!s.guard?t('Brak sygnału ochrony|No guard heartbeat'):s.guard.fired?t('Zlecono wyłączenie|Shutdown requested'):s.guard.lost!=null&&s.config.mode!=='off'?t('Brak danych po OB · wyłączenie za |No data after OB · shutdown in ')+Math.max(0,60-s.guard.lost)+' s':s.guard.source==='unknown'?t('Nieznany stan UPS|Unknown UPS state'):t('Ochrona|Protection')+' · '+s.config.mode+' · '+s.guard.elapsed+' s')
  put('charge',isFinite(charge)?charge+'%':'—')
  $('fill').style.width=(isFinite(charge)?Math.min(100,Math.max(0,charge)):0)+'%'
  $('fill').classList.toggle('ob',status.includes('OB'))
  for(const [key,unit] of Object.entries({'input.voltage':' V','ups.load':'%','battery.runtime':' s'}))put(key,v[key]?v[key]+unit:'—')
  put('recent',s.events.slice(-4).reverse().join('\n')||'—')
  put('logs',s.events.join('\n')||'—')
  put('details',JSON.stringify({services:s.services,guard:s.guard,...v},null,2))
  $('restore').disabled=!s.backup
  $('backup').disabled=$('restart').disabled=!s.configured
}
async function change(action,data){
  if(busy)return
  if(action!=='simulate'&&!confirm(t('Potwierdź operację. Zmiana ustawień może uruchomić wyłączanie hosta, a nowa kopia zastąpi poprzednią.|Confirm operation. Changing settings can trigger shutdown. A new backup replaces the previous one.')))return
  busy=true
  message('…')
  const ok=await api(action,data)
  busy=false
  if(ok){
    message('')
    if(['save','restore'].includes(action)){initialized=false;page('home')}
    await refresh()
  }
}
$('login').onsubmit=async e=>{
  e.preventDefault()
  const r=await api('login',$('pass').value)
  $('pass').value=''
  if(!r)return
  token=r.token
  message('')
  $('login').hidden=true
  document.querySelector('main').hidden=$('logout').hidden=false
  page('home')
  await refresh()
  setInterval(refresh,5000)
}
$('logout').onclick=async()=>{await api('logout');location.reload()}
$('qnap').onclick=()=>$('ups').value='qnapups'
$('scan').onclick=async()=>{
  put('found','…')
  const r=await api('scan')
  if(r?.drivers.length===1)$('driver').value=r.drivers[0]
  put('found',r?.drivers.join(', ')||'—')
}
$('back').onclick=()=>{step--;showStep()}
$('wizard').onsubmit=e=>{
  e.preventDefault()
  if(step<2){step++;showStep();return}
  const users=Object.create(null)
  for(const row of $('accounts').children){
    const [user,pwd]=row.children
    if(user.value in users)return message(t('Powtórzona nazwa|Duplicate name'))
    users[user.value]=pwd.value
  }
  change('save',{name:$('ups').value,driver:$('driver').value,listen:$('listen').value,users,mode:$('mode').value,seconds:+$('seconds').value,level:+$('level').value})
}
for(const action of ['backup','restore','restart'])$(action).onclick=()=>change(action)
for(const id of ['ob','ol'])if($(id))$(id).onclick=()=>change('simulate',{status:id.toUpperCase(),charge:$('soc').value})
translate()
