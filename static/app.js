const $ = id => document.getElementById(id)
let en = localStorage.lang === 'en', step = 0, token = '', initialized = false, busy = false
const t = s => s.split('|')[+en]
const put = (id, s) => $(id).textContent = s
const fields = document.querySelectorAll('fieldset')
const tabs = document.querySelectorAll('nav button')
let snapshot, scan, notice='', receivedAt=0, polling=false, revision=0, statusError=''
const pad = n => String(n).padStart(2,'0')
function duration(value){
  const n=Math.floor(Number(value))
  if(value==null || value==='' || !Number.isFinite(n) || n<0)return '—'
  return [Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(pad).join(':')
}
const timeFields=['hours','minutes','seconds']
const timeout=()=>+$('hours').value*3600 + +$('minutes').value*60 + +$('seconds').value
function rule(c){
  const timer=t('po |after ')+duration(c.seconds)
  const charge=t('przy poziomie baterii ≤ |at battery level ≤ ')+c.level+'%'
  const label={time:timer,charge,any:timer+t(' lub | or ')+charge,both:timer+t(' i | and ')+charge}
  return c.mode==='off'? '': t('Wyłączenie |Shutdown ')+label[c.mode]
}
const errors={
  login:'Nieprawidłowe hasło administratora.|Incorrect administrator password.',
  limit:'Zbyt wiele prób logowania. Odczekaj 00:01:00.|Too many login attempts. Wait 00:01:00.',
  denied:'Brak dostępu z tego adresu lub źródła.|Access denied for this address or origin.',
  busy:'Trwa inna operacja. Spróbuj ponownie.|Another operation is in progress. Try again.',
  address:'Podaj prawidłowy adres IPv4 aktywnego interfejsu hosta.|Enter an IPv4 address assigned to an active host interface.',
  mains:'Operacja wymaga potwierdzenia zasilania sieciowego.|This operation requires confirmed mains power.',
  stale:'Dane UPS są nieaktualne. Sprawdź sterownik.|UPS data is stale. Check the driver.',
  disconnected:'Sterownik UPS nie jest połączony z nut-server.|The UPS driver is disconnected from nut-server.',
  refused:'Serwer NUT odmówił połączenia. Sprawdź usługę nut-server.|NUT connection refused. Check the nut-server service.',
  unknown_ups:'Serwer NUT nie rozpoznaje identyfikatora UPS.|NUT does not recognize the UPS identifier.',
  offline:'Brak odczytu z UPS. Sprawdź połączenie, sterownik i usługę nut-server.|No UPS reading. Check the connection, driver and nut-server service.',
  scanner:'Skanowanie USB przez nut-scanner nie powiodło się.|USB scan with nut-scanner failed.',
  driver:'Nie udało się uruchomić sterownika NUT. Sprawdź diagnostykę.|NUT driver startup failed. Check diagnostics.',
  server:'Nie udało się ponownie uruchomić nut-server.|Failed to restart nut-server.',
  service:'Polecenie systemctl nie powiodło się.|The systemctl command failed.',
  journal:'Nie udało się odczytać dziennika systemd.|Unable to read the systemd journal.',
  command:'Polecenie systemowe zakończyło się błędem.|A system command failed.',
  timeout:'Przekroczono limit czasu operacji. Sprawdź stan usług.|Operation timed out. Check service status.',
  permission:'Brak uprawnień do operacji systemowej.|Insufficient permissions for this system operation.',
  missing:'Nie znaleziono wymaganego pliku lub programu.|A required file or program was not found.',
  io:'Błąd odczytu lub zapisu w systemie.|System input or output error.',
  helper:'Nie udało się uzyskać odpowiedzi programu zarządzania usługami. Sprawdź sudo.|No valid response from the service manager. Check sudo.',
  invalid:'Nieprawidłowa konfiguracja lub niedozwolona operacja.|Invalid configuration or operation.',
  network:'Nie można połączyć się z panelem. Sprawdź sieć i HTTPS.|Cannot reach the panel. Check the network and HTTPS.',
  response:'Nieprawidłowa odpowiedź panelu.|Invalid panel response.',
  large:'Przesłane dane przekraczają dozwolony rozmiar.|Request exceeds the size limit.'
}
function message(pair=''){
  notice=pair
  $('error').hidden=!pair
  put('error',pair?t(pair):'')
}
async function api(action,data={}){
  let r
  try {
    r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Session':token},body:JSON.stringify(data)})
  } catch {message(errors.network);return null}
  if(r.status===401 && token){await forget();return null}
  const result=await r.json().catch(()=>null)
  if(r.ok && result)return result
  const code=({401:'login',429:'limit',403:'denied',413:'large'})[r.status] || result?.error
  const cause=Object.hasOwn(errors,code)?errors[code]:errors.response
  const rollback=result?.rollback==='done'?'Przywrócono poprzednią konfigurację.|Previous configuration restored.':
    result?.rollback==='failed'?'Nie udało się zakończyć przywracania konfiguracji. Sprawdź usługi.|Configuration recovery did not complete. Check services.':''
  message(rollback?cause.split('|').map((v,i)=>v+' '+rollback.split('|')[i]).join('|'):cause)
  return null
}
function localizeAccount(row){
  const [user,pwd,remove]=row.children
  user.placeholder=t('Użytkownik|User')
  pwd.placeholder=t('Hasło|Password')
  remove.setAttribute('aria-label',t('Usuń użytkownika|Remove user'))
}
function showScan(){
  if(!scan)return
  if(!scan.devices.length){put('found',t('Nie wykryto UPS przez USB. Sprawdź przewód i dostęp do urządzenia.|No USB UPS detected. Check the cable and device access.'));return}
  const v=scan.devices.length===1 && snapshot?.config.driver===scan.devices[0].driver?snapshot.values:{}
  put('found',scan.devices.map(d=>{
    const manufacturer=d.manufacturer||v['device.mfr']||v['ups.mfr']
    const model=d.model||v['device.model']||v['ups.model']
    return [manufacturer && t('Producent: |Manufacturer: ')+manufacturer,model && t('Model: |Model: ')+model,
      t('Sterownik: |Driver: ')+d.driver+(!scan.drivers.includes(d.driver)?t(' (nieobsługiwany)| (unsupported)'):'')].filter(Boolean).join(' · ')
  }).join('\n'))
}
function translate() {
  document.documentElement.lang = localStorage.lang = en ? 'en' : 'pl'
  document.querySelectorAll('[data-t]').forEach(e => e.textContent = t(e.dataset.t))
  put('lang',en?'PL':'EN')
  document.documentElement.classList.toggle('light',localStorage.theme==='light')
  showStep()
  $('theme').setAttribute('aria-label',t($('theme').dataset.label))
  Array.from($('accounts').children).forEach(localizeAccount)
  message(notice)
  showScan()
  renderStatus()
}
function showStep(){
  fields.forEach((f,i)=>f.hidden=i!==step)
  $('back').hidden=step===0
  put('next',t(step===2?'Zastosuj|Apply':'Dalej →|Next →'))
  const config={mode:$('mode').value,seconds:timeout(),level:$('level').value}
  const qnap=$('qnapCompat').checked?'\nQNAP · admin · secondary':snapshot?.config.qnap_compat?t('\nKonto QNAP admin zostanie usunięte.|\nThe QNAP admin account will be removed.'):''
  put('summary',[$('ups').value,$('driver').value,$('listen').value+':3493'].join(' · ')+'\n'+(rule(config)||t('Ochrona wyłączona|Protection disabled'))+qnap)
}
function page(id){
  document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==id)
  tabs.forEach(b=>b.classList.toggle('active',b.dataset.page===id))
}
tabs.forEach(b=>b.onclick=()=>page(b.dataset.page))
$('lang').onclick=()=>{en=!en;translate()}
$('theme').onclick=()=>{localStorage.theme=localStorage.theme==='light'?'dark':'light';translate()}
function account(name=''){
  const row=document.createElement('div')
  row.className='row'
  row.innerHTML='<input required pattern="[A-Za-z][A-Za-z0-9_\\-]{0,30}" autocomplete="off"><input type="password" autocomplete="new-password"><button type="button">×</button>'
  const [user,pwd,remove]=row.children
  user.value=name
  user.readOnly=!!name
  pwd.required=!name
  localizeAccount(row)
  remove.onclick=()=>row.remove()
  $('accounts').append(row)
}
$('add').onclick=()=>account()
function syncQnap(){
  const enabled=$('qnapCompat').checked
  $('qnapFields').hidden=!enabled
  $('ups').readOnly=enabled
  if(enabled)$('ups').value='qnapups'
  else $('qnapPassword').value=''
  showStep()
}
$('qnapCompat').onchange=syncQnap
function load(c){
  for(const key of ['driver','listen','level','mode']) $(key).value=c[key]
  duration(c.seconds).split(':').forEach((part,i)=>$(timeFields[i]).value=part)
  $('ups').value=c.name
  $('accounts').replaceChildren()
  $('qnapCompat').checked=c.qnap_compat===true
  $('qnapPassword').value=''
  syncQnap()
  c.users.filter(name=>!c.qnap_compat||name!=='admin').forEach(account)
  initialized=true
  step=0
  showStep()
}
const events={
  ROLLBACK:'Przywrócono poprzednie pliki konfiguracji|Previous configuration files restored',
  SAVE:'Zapisano konfigurację|Configuration saved',
  BACKUP:'Utworzono kopię konfiguracji|Configuration backed up',
  RESTORE:'Przywrócono konfigurację z kopii|Configuration restored from backup',
  RESTART:'Uruchomiono ponownie usługi NUT|NUT services restarted',
  SIMULATE:'Zmieniono stan symulatora UPS|UPS simulator state changed',
  'INVALID OUTAGE STATE':'Nieprawidłowy zapis stanu awarii zasilania|Invalid saved outage state',
  'SIM POWER OFF':'Symulacja wyłączenia hosta|Simulated host shutdown',
  'POWER OFF':'Rozpoczęto wyłączanie hosta|Host shutdown initiated',
  'BLOCKED: /etc/killpower':'Wyłączenie zablokowane przez /etc/killpower|Shutdown blocked by /etc/killpower',
  'SHUTDOWN POLICY':'Spełniono warunek wyłączenia|Shutdown condition met',
  'SHUTDOWN CRITICAL':'Krytyczny stan baterii|Critical battery condition',
  'SHUTDOWN COMM LOST':'Utracono łączność podczas awarii zasilania|Communication lost during outage',
  'FSD CLIENTS LOGGED OUT':'FSD · klienci wylogowani|FSD · clients logged out',
  'FSD CLIENT WAIT EXPIRED':'FSD · upłynął limit oczekiwania na klientów|FSD · client wait timed out',
  'FSD EMERGENCY NO WAIT':'FSD · tryb awaryjny bez oczekiwania|FSD · emergency shutdown without waiting',
  'FSD NOT CONFIRMED':'Nie potwierdzono FSD|FSD not confirmed'
}
function power(status=''){
  const flags=status.split(/\s+/)
  if(flags.includes('OFF'))return t('Wyjście UPS wyłączone|UPS output off')
  if(flags.includes('BYPASS'))return t('Tryb obejścia|Bypass mode')
  if(flags.includes('CAL'))return t('Kalibracja|Calibration')
  if(flags.includes('OB')===flags.includes('OL'))return t('Nieznany stan UPS|Unknown UPS state')
  const state=flags.includes('OB')?t('Praca na baterii|On battery'):t('Zasilanie sieciowe|On mains')
  return state+(flags.includes('LB')?t(' · niski poziom baterii| · low battery'):'')
}
function historyLine(line){
  const match=line.match(/^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.+)$/)
  if(!match)return ''
  const [,date,key]=match
  let label=''
  if(Object.hasOwn(events,key))label=t(events[key])
  else if(key.startsWith('UPS '))label=power(key.slice(4))
  else if(/^APPLY [A-Za-z][\w-]*$/.test(key))label=t('Zastosowano konfigurację UPS |Applied UPS configuration for ')+key.slice(6)
  return label?date+'  '+label:''
}
function protection(){
  const s=snapshot
  if(!s)return
  const {guard:g,config:c,services}=s
  const unavailable=t('Ochrona niedostępna|Protection unavailable')
  const active=t('Ochrona aktywna|Protection active')
  const disabled=t('Ochrona wyłączona|Protection disabled')
  const delta=Math.min(5,Math.floor((Date.now()-receivedAt)/1000))
  const elapsed=(g?.elapsed||0)+delta
  const lost=g?.lost!=null
  const onBattery=g?.source==='battery'
  const times=[]
  if(g && (onBattery||lost))times.push(t('Od zaniku zasilania: |Time on battery: ')+duration(elapsed))
  let state
  if(!s.configured)state=unavailable+t(' · uruchom kreator konfiguracji| · run setup wizard')
  else if(s.recovery_pending)state=unavailable+t(' · oczekiwanie na odzyskanie konfiguracji| · configuration recovery pending')
  else if(c.mode==='off')state=disabled
  else if(!g || (services['pnc-guard'] && services['pnc-guard']!=='active'))state=unavailable+t(' · brak sygnału pnc-guard| · no pnc-guard heartbeat')
  else if(g.fired)state=t('Zlecono wyłączenie hosta|Host shutdown requested')
  else if(services['pve-guests'] && services['pve-guests']!=='active')state=unavailable+t(' · usługa pve-guests nie jest aktywna| · pve-guests is not active')
  else if(lost){
    state=active+t(' · utrata łączności z UPS| · UPS communication lost')
    times.push(t('Do wyłączenia awaryjnego: |Emergency shutdown in: ')+duration(Math.max(0,60-g.lost-delta)))
  }else if(g.source==='unknown'||s.read_error||!s.values['ups.status']){
    state=unavailable+t(' · brak wiarygodnego odczytu| · no reliable reading')
  }else{
    state=active
    if(onBattery && ['time','any','both'].includes(c.mode)){
      const remaining=Math.max(0,c.seconds-elapsed)
      const label=c.mode==='time'?'Do wyłączenia: |Shutdown in: ':'Do progu czasu: |Time threshold in: '
      times.push(t(label)+duration(remaining))
    }
  }
  put('guard',state)
  put('rule',s.configured?rule(c):'')
  put('timing',times.join('\n'))
}
function diagnostics(s){
  const states={active:'aktywna|active',inactive:'nieaktywna|inactive',failed:'awaria|failed',activating:'uruchamianie|starting',deactivating:'zatrzymywanie|stopping',reloading:'przeładowywanie|reloading'}
  const lines=Object.entries(s.services).map(([name,state])=>name+': '+t(states[state]||'stan nieznany|unknown state'))
  if(s.guard){
    const sources={battery:'bateria|battery',mains:'sieć|mains',unknown:'nieznane|unknown'}
    lines.push(t('Źródło zasilania: |Power source: ')+t(sources[s.guard.source]||sources.unknown))
    lines.push(t('Zlecono wyłączenie: |Shutdown requested: ')+t(s.guard.fired?'tak|yes':'nie|no'))
    lines.push(t('Czas od zaniku zasilania: |Outage duration: ')+duration(s.guard.elapsed))
    if(s.guard.lost!=null)lines.push(t('Brak łączności: |Communication lost for: ')+duration(s.guard.lost))
  }
  for(const [key,value] of Object.entries(s.values)){
    const seconds=/^(battery\.runtime(\.(low|restart))?|ups\.(delay|timer)\.|ups\.test\.interval|driver\.parameter\.(pollinterval|pollfreq|offdelay|ondelay))/.test(key)
    lines.push(key+': '+(seconds && Number(value)>=0?duration(value):value))
  }
  put('details',lines.join('\n')||t('Brak danych|No data'))
  const logs=[...s.events,...(s.journal||[])]
  if(s.journal_error)logs.push(t(errors[s.journal_error]||errors.journal))
  put('logs',logs.join('\n')||t('Brak wpisów|No log entries'))
}
function renderStatus(){
  const s=snapshot
  if(!s){
    if(token)put('guard',t('Ochrona niedostępna|Protection unavailable'))
    return
  }
  const v=s.values, status=v['ups.status'], charge=Number(v['battery.charge'])
  const usb=s.config.usb||{}
  const make=v['device.mfr']||v['ups.mfr']||usb.manufacturer||''
  const model=v['device.model']||v['ups.model']||usb.model||''
  put('device',model.toLowerCase().startsWith(make.toLowerCase())?model:[make,model].filter(Boolean).join(' '))
  put('name',s.config.name+' / '+s.config.driver)
  put('updated',new Date(receivedAt).toLocaleTimeString(en?'en-GB':'pl-PL',{hour12:false}))
  put('status',status?power(status):s.read_error?t(errors[s.read_error]||errors.offline):t('Brak odczytu|No reading'))
  protection()
  put('charge',isFinite(charge)?charge+'%':'—')
  $('fill').style.width=(isFinite(charge)?Math.min(100,Math.max(0,charge)):0)+'%'
  $('fill').classList.toggle('ob',s.guard?.source==='battery')
  for(const [key,unit] of [['input.voltage',' V'],['ups.load','%']])put(key,v[key]!=null?v[key]+unit:'—')
  put('battery.runtime',duration(v['battery.runtime']))
  put('recent',s.events.map(historyLine).filter(Boolean).slice(-4).reverse().join('\n')||t('Brak zdarzeń|No events'))
  diagnostics(s)
  $('restore').disabled=!s.backup
  $('backup').disabled=$('restart').disabled=!s.configured
}
async function refresh(){
  if(!token||busy||polling)return
  polling=true
  const requestRevision=revision
  const s=await api('status')
  if(busy||requestRevision!==revision)return
  polling=false
  snapshot=s
  if(!s){
    statusError=notice
    for(const id of ['status','rule','timing','input.voltage','battery.runtime','ups.load','charge','updated'])put(id,'—')
    put('guard',t('Ochrona niedostępna|Protection unavailable'))
    $('fill').style.width='0%'
    return
  }
  if(statusError && statusError===notice)message()
  statusError=''
  if(!initialized)load(s.config)
  receivedAt=Date.now()
  renderStatus()
}
async function change(action,data){
  if(busy)return
  const questions={
    save:'Zastosować konfigurację? Zmiana reguły może uruchomić wyłączanie hosta.|Apply configuration? Changing the rule may trigger host shutdown.',
    restore:'Przywrócić konfigurację z kopii? Może to uruchomić wyłączanie hosta.|Restore the backup? This may trigger host shutdown.',
    backup:'Utworzyć kopię i zastąpić poprzednią, jeśli istnieje?|Create a backup and replace any previous copy?',
    restart:'Uruchomić ponownie usługi NUT? Odczyty będą chwilowo niedostępne.|Restart NUT services? Readings will be temporarily unavailable.'
  }
  if(questions[action]&&!confirm(t(questions[action])))return
  revision++
  polling=false
  busy=true
  message('Trwa operacja…|Working…')
  const ok=await api(action,data)
  busy=false
  if(ok){
    message('')
    if(['save','restore'].includes(action)){scan=null;put('found','');initialized=false;page('home')}
    await refresh()
  }
}
// Keep the bearer outside localStorage. The wrapping key is non-exportable.
async function sessionStore(mode, value){
  const db=await new Promise((resolve,reject)=>{
    const req=indexedDB.open('pnc',1)
    req.onupgradeneeded=()=>req.result.createObjectStore('sessions')
    req.onsuccess=()=>resolve(req.result)
    req.onerror=()=>reject(req.error)
  })
  try{
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction('sessions',mode==='get'?'readonly':'readwrite')
      const store=tx.objectStore('sessions')
      const req=mode==='put'?store.put(value,'admin'):store[mode]('admin')
      tx.oncomplete=()=>resolve(req.result)
      tx.onabort=()=>reject(tx.error)
    })
  }finally{db.close()}
}
async function remember(value){
  const key=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt'])
  const iv=crypto.getRandomValues(new Uint8Array(12))
  const data=await crypto.subtle.encrypt({name:'AES-GCM',iv},key,new TextEncoder().encode(value))
  await sessionStore('put',{key,iv,data})
}
async function resume(){
  try{
    const saved=await sessionStore('get')
    if(saved){
      const {key,iv,data}=saved
      const bytes=await crypto.subtle.decrypt({name:'AES-GCM',iv},key,data)
      if(!token)await openPanel(new TextDecoder().decode(bytes))
    }
  }catch{message(storageError)}
}
const storageError='Nie można zachować sesji. Sprawdź uprawnienia witryny do przechowywania danych.|Cannot persist session. Check site storage permissions.'
async function forget(){
  token=''
  try{await sessionStore('delete')}catch{}
  location.reload()
}
$('login').onsubmit=async e=>{
  e.preventDefault()
  if(!$('pass').value)return message('Wpisz hasło administratora.|Enter the administrator password.')
  const r=await api('login',$('pass').value)
  $('pass').value=''
  if(!r)return
  message('')
  try{await remember(r.token)}catch{message(storageError)}
  await openPanel(r.token)
}
async function openPanel(value){
  token=value
  $('login').hidden=true
  document.querySelector('main').hidden=$('logout').hidden=false
  page('home')
  await refresh()
  setInterval(refresh,5000)
  setInterval(protection,1000)
}
$('logout').onclick=async()=>{if(await api('logout'))await forget()}
$('qnap').onclick=()=>$('ups').value='qnapups'
$('scan').onclick=async()=>{
  message()
  scan=null
  put('found','…')
  scan=await api('scan')
  if(!scan){put('found','');return}
  if(scan.drivers.length===1)$('driver').value=scan.drivers[0]
  showScan()
}
$('wizard').oninput=showStep
$('back').onclick=()=>{step--;showStep()}
$('wizard').onsubmit=e=>{
  e.preventDefault()
  message()
  if(step===0 && (!$('ups').validity.valid || $('ups').value.toLowerCase()==='global'))
    return message('Identyfikator UPS musi zaczynać się literą i mieć 1–31 znaków A–Z, a–z, 0–9, _ lub -. Nazwa global jest zastrzeżona.|Start the UPS ID with a letter and use 1–31 characters A–Z, a–z, 0–9, _ or -. The name global is reserved.')
  if(step===1 && !/^(?:\d{1,3}\.){3}\d{1,3}$/.test($('listen').value))return message(errors.address)
  const users=Object.create(null)
  const seen=new Set()
  for(const row of $('accounts').children){
    const [user,pwd]=row.children
    const key=user.value.toLowerCase()
    if(!user.validity.valid || ['global','pnc_notify'].includes(key))return message('Nieprawidłowa lub zastrzeżona nazwa użytkownika.|Invalid or reserved username.')
    if(seen.has(key))return message('Powtórzona nazwa użytkownika.|Duplicate username.')
    if(!pwd.validity.valid || (pwd.value && !/^[a-zA-Z0-9_.-]{1,501}$/.test(pwd.value)))return message('Hasło użytkownika NUT nie spełnia podanych wymagań.|The NUT password does not meet the listed requirements.')
    seen.add(key)
    users[user.value]=pwd.value
  }
  const qnap_compat=$('qnapCompat').checked
  if(step>0 && qnap_compat){
    if(seen.has('admin'))return message('Nazwa admin jest już zajęta. Usuń konflikt przed włączeniem zgodności z QNAP.|The admin username is already taken. Resolve the conflict before enabling QNAP compatibility.')
    const password=$('qnapPassword').value
    if((password||!snapshot?.config.qnap_compat) && !/^[A-Za-z0-9_.-]{1,501}$/.test(password))
      return message('Podaj hasło QNAP złożone z 1–501 dozwolonych znaków.|Enter a QNAP password of 1–501 allowed characters.')
    users.admin=password
  }
  if(step<2){step++;showStep();return}
  if(timeFields.some(key=>!$(key).validity.valid)||timeout()<5||timeout()>86400)return message('Ustaw czas od 00:00:05 do 24:00:00. Minuty i sekundy muszą mieścić się w zakresie 0–59.|Set a duration from 00:00:05 to 24:00:00. Minutes and seconds must be between 0 and 59.')
  if(!$('level').validity.valid)return message('Ustaw próg baterii od 1% do 100%.|Set the battery threshold from 1% to 100%.')
  const usb=scan?.devices.length===1 && scan.devices[0].driver===$('driver').value?scan.devices[0]:undefined
  change('save',{usb,qnap_compat,name:$('ups').value,driver:$('driver').value,listen:$('listen').value,users,mode:$('mode').value,seconds:timeout(),level:+$('level').value})
}
for(const action of ['backup','restore','restart'])$(action).onclick=()=>change(action)
for(const id of ['ob','ol'])if($(id))$(id).onclick=()=>!$('soc').value||!$('soc').validity.valid?message('Ustaw poziom baterii od 0% do 100%.|Set the battery level from 0% to 100%.'):change('simulate',{status:id.toUpperCase(),charge:$('soc').value})
translate()
resume()
