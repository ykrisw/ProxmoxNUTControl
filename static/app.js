const $ = id => document.getElementById(id)
let en = localStorage.lang === 'en', step = 0, token = '', initialized = false, busy = false
// NUT new-drivers.txt, Status data. Keep all flags, including vendor extensions.
const statusLabels={
  OL:'Zasilanie sieciowe|On mains', OB:'Praca na baterii|On battery',
  LB:'Niski poziom baterii|Low battery', HB:'Wysoki poziom baterii|High battery',
  RB:'Wymień baterię|Replace battery', OVER:'Przeciążenie|Overload',
  CHRG:'Ładowanie baterii|Battery charging', DISCHRG:'Rozładowywanie baterii|Battery discharging',
  CAL:'Kalibracja|Calibration', OFF:'Wyjście UPS wyłączone|UPS output off',
  BYPASS:'Tryb obejścia bez ochrony baterii|Bypass without battery protection',
  TRIM:'Obniżanie napięcia|Reducing input voltage', BOOST:'Podwyższanie napięcia|Boosting input voltage',
  FSD:'Sygnał wyłączenia|Shutdown signal', ALARM:'Aktywny alarm|Active alarm',
  STALE:'Nieaktualne dane|Stale data', NOCOMM:'Brak łączności|No communication',
  WAIT:'Oczekiwanie na dane sterownika|Waiting for driver data', UNKNOWN:'Nieznany stan UPS|Unknown UPS state',
  enabled:'Włączone|Enabled', disabled:'Wyłączone|Disabled', muted:'Wyciszone|Muted',
  on:'Włączone|On', off:'Wyłączone|Off', ok:'Stan prawidłowy|Normal', good:'W normie|Normal',
  protected:'Zabezpieczone|Protected', unprotected:'Bez ochrony|Unprotected',
  open:'Styk otwarty|Contact open', closed:'Styk zamknięty|Contact closed',
  active:'Aktywny|Active', inactive:'Nieaktywny|Inactive',
  'out-of-range':'Poza zakresem|Out of range', 'in-range':'W zakresie|In range',
  'warning-low':'Ostrzeżenie o niskiej wartości|Low warning',
  'warning-high':'Ostrzeżenie o wysokiej wartości|High warning',
  'critical-low':'Krytycznie niska wartość|Critically low',
  'critical-high':'Krytycznie wysoka wartość|Critically high',
  'init.starting':'Uruchamianie sterownika|Starting driver', 'init.quiet':'Oczekiwanie przy starcie|Waiting at startup',
  'init.device':'Inicjalizacja urządzenia|Initializing device', 'init.info':'Odczyt informacji o urządzeniu|Reading device information',
  'init.updateinfo':'Pierwszy odczyt|Initial reading', 'reconnect.trying':'Ponowne łączenie|Reconnecting',
  'reconnect.updateinfo':'Odczyt po połączeniu|Reading after reconnect', updateinfo:'Aktualizacja danych|Updating data',
  quiet:'Oczekiwanie na kolejny odczyt|Waiting for next reading', dumping:'Przekazywanie danych|Dumping data',
  'cleanup.upsdrv':'Zatrzymywanie sterownika|Stopping driver', 'cleanup.exit':'Kończenie pracy|Exiting',
  charging:'Ładowanie baterii|Battery charging', discharging:'Rozładowywanie baterii|Battery discharging',
  floating:'Ładowanie podtrzymujące|Float charge', resting:'Bateria w spoczynku|Battery at rest'
}
function power(status=''){
  return status.trim().split(/\s+/).filter(Boolean).map(code=>{
    const label=Object.hasOwn(statusLabels,code)?statusLabels[code]:'Nieznany status sterownika|Unknown driver status'
    return code+' ('+label.split('|')[+en]+')'
  }).join(' · ')
}
const t = s => s.split('|')[+en]?.replace(/\b(?:FSD|LB|OB|OL)\b/g,code=>power(code))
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
  tty:'Sprawdź port szeregowy, uprawnienia konta nut i przypisanie portu do jednego UPS-a.|Check the serial port, nut account permissions and that only one UPS uses the port.',
  v3:'Sprawdź użytkownika i oba hasła SNMPv3. Hasło musi zawierać 8–128 znaków z zestawu A–Z a–z 0–9 _.!@$%+=:,-|Check the SNMPv3 user and both passwords. Use 8–128 characters from A–Z a–z 0–9 _.!@$%+=:,-',
  identity:'Wykryj każdy UPS USB osobno. Identyczne modele muszą mieć różne numery seryjne i sterownik z filtrami USB.|Detect each USB UPS separately. Identical models require unique serial numbers and a driver supporting USB filters.',
  assigned:'Najpierw przypisz klientów do innego UPS.|Reassign clients to another UPS first.',
  password_length:'Wypełnij wszystkie pola. Każde hasło może mieć do 256 znaków.|Complete all fields. Each password can contain up to 256 characters.',
  password_match:'Nowe hasła różnią się. Powtórz nowe hasło.|New passwords do not match. Repeat the new password.',
  password_current:'Obecne hasło jest nieprawidłowe. Wpisz je ponownie.|Incorrect current password. Enter it again.',
  usb_permission:'Konto nut nie ma dostępu do urządzenia USB. Sprawdź reguły udev i użyj aktualizacji instalatora, aby je odświeżyć.|The nut account cannot access a USB device. Check udev rules and run the installer update to refresh them.',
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
let editingUPS=false, selectedUnit='', savedUSB
const fleet=c=>[c,...(c.extra||[])]
function fillUnits(id,c){
  const node=$(id),prior=node.value
  node.replaceChildren(...fleet(c).map(u=>new Option(u.name,u.name)))
  if(fleet(c).some(u=>u.name===prior))node.value=prior
  node.parentElement.hidden=!c.extra?.length
}
function sourceFields(){
  const kind=$('kind').value
  $('usbSource').hidden=kind!=='usb'
  $('serialSource').hidden=kind!=='serial'
  $('lanSource').hidden=['usb','serial'].includes(kind)
  $('v3Source').hidden=kind!=='v3'
  $('apcSource').hidden=kind!=='apcupsd-ups'
  $('snmpSource').hidden=kind!=='snmp-ups'
  $('nutSource').hidden=kind!=='dummy-ups'
}
$('kind').onchange=sourceFields
function selectUnit(u){
  selectedUnit=u.name
  savedUSB=u.usb
  scan=null
  put('found','')
  $('usbPick').replaceChildren()
  $('usbPick').hidden=true
  $('kind').value=u.tty?'serial':u.network?.secName?'v3':u.network?u.driver:'usb'
  $('tty').value=u.tty||''
  $('serialDriver').value=u.tty?u.driver:'apcsmart'
  $('apcPort').value=u.driver==='apcupsd-ups'?u.network.port:3551
  $('secName').value=u.network?.secName||''
  $('authProtocol').value=u.network?.authProtocol||'SHA256'
  $('sourceIP').value=u.network?.address||''
  $('remoteID').value=u.network?.remote||''
  $('remotePort').value=u.driver==='dummy-ups'?u.network.port:3493
  $('authPassword').value=$('privPassword').value=$('community').value=''
  $('ups').value=u.name
  $('driver').value=u.network||u.tty?'usbhid-ups':u.driver
  $('serial').value=u.usb?.serial||''
  $('level').value=u.level
  $('mode').value=u.mode
  duration(u.seconds).split(':').forEach((part,i)=>$(timeFields[i]).value=part)
  sourceFields()
  showStep()
}
$('cancelUPS').onclick=()=>{
  message()
  page('hardware')
}
$('newUPS').onclick=()=>{
  editingUPS=true
  selectUnit({name:'',driver:'usbhid-ups',mode:'off',seconds:300,level:30})
  $('ups').focus()
}
$('usbPick').onchange=()=>{
  const d=scan.devices[$('usbPick').value]
  if(!d)return
  $('driver').value=d.driver
  $('serial').value=d.serial||''
  savedUSB=d
}
function sourceData(){
  const kind=$('kind').value
  const data={name:$('ups').value,driver:kind==='usb'?$('driver').value:kind,mode:$('mode').value,seconds:timeout(),level:+$('level').value}
  if(kind==='usb'){
    if(savedUSB?.driver===data.driver)data.usb={...savedUSB}
    if($('serial').value.trim()){
      data.usb??={driver:data.driver}
      data.usb.serial=$('serial').value.trim()
    }else if(data.usb)delete data.usb.serial
  }else if(kind==='serial'){
    data.driver=$('serialDriver').value
    data.tty=$('tty').value.trim()
  }else{
    const address=$('sourceIP').value
    if(kind==='v3'){
      data.driver='snmp-ups'
      data.network={address,secName:$('secName').value,authProtocol:$('authProtocol').value,
        authPassword:$('authPassword').value,privPassword:$('privPassword').value}
    }else if(kind==='apcupsd-ups')data.network={address,port:+$('apcPort').value}
    else if(kind==='snmp-ups')data.network={address,community:$('community').value}
    else data.network={address,port:+$('remotePort').value,remote:$('remoteID').value}
  }
  return data
}
function renderFleet(s){
  const c=s.config
  const names=fleet(c).map(u=>u.name)
  for(const id of ['assigned','simUPS']){
    if($(id)&&JSON.stringify(Array.from($(id).options,o=>o.value))!==JSON.stringify(names))fillUnits(id,c)
  }
  const list=$('fleet')
  list.replaceChildren()
  $('warning').hidden=!(c.extra?.length||current==='hardware'&&selectedUnit!==c.name)
  for(const [i,u] of fleet(c).entries()){
    const item=i?s.groups?.find(g=>g.name===u.name):s
    const v=item?.values||{},g=item?.guard
    const row=document.createElement('article')
    row.className='card supply'
    const title=document.createElement('strong')
    title.textContent=u.name+(i?'':' · Proxmox')
    const details=document.createElement('p')
    const reading=(k,unit)=>v[k]!=null?v[k]+unit:'—'
    details.textContent=[
      [v['device.mfr']||v['ups.mfr']||u.usb?.manufacturer,v['device.model']||v['ups.model']||u.usb?.model,u.usb?.serial,u.tty||u.network?.address].filter(Boolean).join(' '),
      v['ups.status']?power(v['ups.status']):t('Brak odczytu|No reading'),
      t('Bateria |Battery ')+reading('battery.charge','%'),
      t('Obciążenie |Load ')+reading('ups.load','%'),
      reading('input.voltage',' V'),t('Pozostało |Runtime ')+duration(v['battery.runtime']),
      g?.source==='battery'||g?.lost!=null?t('Awaria |Outage ')+duration(g.elapsed):'',
      u.mode==='off'?t('Ochrona wyłączona|Protection disabled'):(i?power('FSD')+' · ':'')+rule(u),
      g?.fired?power('FSD'):'',u.mode!=='off'&&!g?t('Ochrona niedostępna|Protection unavailable'):''
    ].filter(Boolean).join(' · ')
    const controls=document.createElement('div')
    controls.className='row'
    const button=(pair,fn)=>{
      const b=document.createElement('button')
      b.textContent=t(pair);b.onclick=fn;controls.append(b)
    }
    button('Edytuj|Edit',()=>{editingUPS=true;selectUnit(u);$('ups').focus()})
    if(i){
      button('Przypisz Proxmox|Assign Proxmox',()=>change('unit',{old:u.name,host:true}))
      button('Usuń|Delete',()=>change('unit',{old:u.name}))
    }
    row.append(title,details,controls)
    list.append(row)
  }
}

function showStep(){
  const group=current==='hardware'&&selectedUnit!==snapshot?.config.name
  fields.forEach((f,i)=>f.hidden=i!==step&&!(group&&i===2))
  $('wizard').hidden=current==='hardware'&&!editingUPS
  $('cancelUPS').hidden=current!=='hardware'
  $('supplyPanel').hidden=current!=='hardware'
  if(group)$('warning').hidden=false
  put('sourceTitle',current==='hardware'?(selectedUnit||t('Nowy UPS|New UPS')):'UPS')
  put('policyTitle',t(group?'Ochrona grupy · tylko FSD|Group protection · FSD only':'Ochrona hosta|Host protection'))
  $('back').hidden=step===0||!!snapshot?.configured
  put('configTitle',snapshot?.configured?document.querySelector('nav .active')?.textContent:t('Pierwsza konfiguracja|Initial setup'))
  put('next',t(snapshot?.configured||step===2?'Zastosuj|Apply':'Dalej →|Next →'))
  const config={mode:$('mode').value,seconds:timeout(),level:$('level').value}
  put('summary',[$('ups').value,$('kind').value==='usb'?$('driver').value:$('kind').selectedOptions[0].textContent,$('listen').value+':3493'].join(' · ')+'\n'+(rule(config)||t('Ochrona wyłączona|Protection disabled')))
}
const sections=['hardware','settings','protection']
let current='home',editing=''
function page(id){
  editingUPS=false
  if(snapshot&&!snapshot.configured&&id!=='tools')id='setup'
  if(id!=='devices'){$('editor').hidden=true;$('clientPassword').value=''}
  $('passwordForm').hidden=id!=='settings'
  if(id!=='settings')$('passwordForm').reset()
  current=id
  const index=sections.indexOf(id)
  if(index>=0 && snapshot){
    scan=null
    put('found','')
    load(snapshot.config)
    step=index
  }
  if(index>=0||id==='setup')id='config'
  document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==id)
  tabs.forEach(b=>b.classList.toggle('active',b.dataset.page===current))
  showStep()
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
  remove.disabled=!!snapshot?.config.devices?.some(d=>d.user===name&&name)
  remove.onclick=()=>row.remove()
  $('accounts').append(row)
}
$('add').onclick=()=>account()
function load(c){
  for(const key of ['driver','listen','level','mode']) $(key).value=c[key]
  duration(c.seconds).split(':').forEach((part,i)=>$(timeFields[i]).value=part)
  selectUnit(c)
  $('accounts').replaceChildren()
  c.users.forEach(account)
  initialized=true
  step=0
  showStep()
}
const events={
  ROLLBACK:'Przywrócono poprzednie pliki konfiguracji|Previous configuration files restored',
  DEVICE:'Zmieniono listę urządzeń|Device list updated',
  SAVE:'Zapisano konfigurację|Configuration saved',
  BACKUP:'Utworzono kopię konfiguracji|Configuration backed up',
  RESTORE:'Przywrócono konfigurację z kopii|Configuration restored from backup',
  RESTART:'Uruchomiono ponownie usługi NUT|NUT services restarted',
  SIMULATE:'Zmieniono stan symulatora UPS|UPS simulator state changed',
  'INVALID OUTAGE STATE':'Nieprawidłowy zapis stanu awarii zasilania|Invalid saved outage state',
  'SIM POWER OFF':'Symulacja wyłączenia hosta|Simulated host shutdown',
  'POWER OFF':'Rozpoczęto wyłączanie hosta|Host shutdown initiated',
  'BLOCKED: /etc/killpower':'Wyłączenie zablokowane przez /etc/killpower|Shutdown blocked by /etc/killpower',
  'SHUTDOWN UPSTREAM FSD':'FSD ze zdalnego serwera|FSD from remote server',
  'SHUTDOWN POLICY':'Spełniono warunek wyłączenia|Shutdown condition met',
  'SHUTDOWN CRITICAL':'Krytyczny stan baterii|Critical battery condition',
  'SHUTDOWN COMM LOST':'Utracono łączność podczas awarii zasilania|Communication lost during outage',
  'FSD CLIENTS LOGGED OUT':'FSD · klienci wylogowani|FSD · clients logged out',
  'FSD CLIENT WAIT EXPIRED':'FSD · upłynął limit oczekiwania na klientów|FSD · client wait timed out',
  'FSD EMERGENCY NO WAIT':'FSD · tryb awaryjny bez oczekiwania|FSD · emergency shutdown without waiting',
  'FSD NOT CONFIRMED':'Nie potwierdzono FSD|FSD not confirmed'
}
function historyLine(line){
  const match=line.match(/^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.+)$/)
  if(!match)return ''
  const [,date,key]=match
  let label=''
  if(key.startsWith('GROUP ')){
    const [,name,...parts]=key.split(' ')
    const rest=parts.join(' ')
    return date+'  '+name+' · '+(rest.startsWith('UPS ')?power(rest.slice(4)):rest==='FSD'?power(rest):t(events[rest]||'Reguła grupy|Group rule'))
  }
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
  if(s.tls){
    const renewal={
      demo:'Symulator · kontrola przy uruchomieniu|Simulator · checked at startup',
      active:'Aktywne · codzienna kontrola, odnowienie 30 dni przed wygaśnięciem|Active · daily check, renewal 30 days before expiry',
      due:'Termin odnowienia · przy najbliższej kontroli|Renewal due at the next check',
      failed:'Błąd odnowienia · sprawdź pnc-tls.service|Renewal failed · check pnc-tls.service',
      inactive:'Wyłączone · sprawdź pnc-tls.timer|Inactive · check pnc-tls.timer',
      manual:'Certyfikat własny lub niezarządzany · odnawianie ręczne|Custom or unmanaged certificate · manual renewal',
      unknown:'Stan niedostępny|Status unavailable'
    }
    const expiry=s.tls.expires?new Date(s.tls.expires*1000):null
    const utc=d=>d.toISOString().slice(0,19).replace('T',' ')+' UTC'
    const date=expiry?utc(expiry):t(renewal.unknown)
    const seconds=expiry?Math.max(0,Math.floor(expiry/1000-Date.now()/1000)):0
    lines.unshift(t('Certyfikat HTTPS · ważny do |HTTPS certificate · expires ')+date+(expiry&&expiry<Date.now()?t(' (wygasł)| (expired)'):''),
      t('Pozostały czas ważności · |Validity remaining · ')+(expiry?Math.floor(seconds/86400)+' d '+duration(seconds%86400):t(renewal.unknown)),
      t('Automatyczne odnawianie · |Automatic renewal · ')+t(renewal[s.tls.renewal]||renewal.unknown),
      t('Ostatnie odnowienie · |Last renewal · ')+(s.tls.renewed?utc(new Date(s.tls.renewed*1000)):t('Brak danych|No record')))
    if(s.tls.failed_at)lines.splice(4,0,t('Błąd odnowienia · |Renewal failed · ')+utc(new Date(s.tls.failed_at*1000))+t(' · sprawdź pnc-tls.service| · check pnc-tls.service'))
  }
  lines.push(t('Identyfikatory NUT: |NUT identifiers: ')+(s.aliases||[s.config.name]).join(', '))
  if(s.guard){
    const sources={battery:'bateria|battery',mains:'sieć|mains',unknown:'nieznane|unknown'}
    lines.push(t('Źródło zasilania: |Power source: ')+t(sources[s.guard.source]||sources.unknown))
    lines.push(t('Zlecono wyłączenie: |Shutdown requested: ')+t(s.guard.fired?'tak|yes':'nie|no'))
    lines.push(t('Czas od zaniku zasilania: |Outage duration: ')+duration(s.guard.elapsed))
    if(s.guard.lost!=null)lines.push(t('Brak łączności: |Communication lost for: ')+duration(s.guard.lost))
  }
  for(const [key,value] of Object.entries(s.values)){
    const seconds=/^(battery\.runtime(\.(low|restart))?|ups\.(delay|timer)\.|ups\.test\.interval|driver\.parameter\.(pollinterval|pollfreq|offdelay|ondelay))/.test(key)
    lines.push(key+': '+(/(?:\.status|driver\.state)$/.test(key)?power(value):seconds && Number(value)>=0?duration(value):value))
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
  put('status',status?power(status):s.read_error?t(errors[s.read_error]||errors.offline):t('Brak odczytu|No reading'))
  protection()
  put('charge',isFinite(charge)?charge+'%':'—')
  $('fill').style.width=(isFinite(charge)?Math.min(100,Math.max(0,charge)):0)+'%'
  $('fill').classList.toggle('ob',s.guard?.source==='battery')
  for(const [key,unit] of [['input.voltage',' V'],['ups.load','%']])put(key,v[key]!=null?v[key]+unit:'—')
  put('battery.runtime',duration(v['battery.runtime']))
  renderFleet(s)
  renderDevices(s)
  put('timeline',s.events.map(historyLine).filter(Boolean).reverse().join('\n')||t('Brak zdarzeń|No events'))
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
    for(const id of ['status','rule','timing','input.voltage','battery.runtime','ups.load','charge'])put(id,'—')
    put('guard',t('Ochrona niedostępna|Protection unavailable'))
    $('fill').style.width='0%'
    return
  }
  if(statusError && statusError===notice)message()
  statusError=''
  if(!initialized){
    load(s.config)
    tabs.forEach(b=>b.hidden=!s.configured&&!['tools','home'].includes(b.dataset.page))
    page(s.configured?current:'setup')
  }
  receivedAt=Date.now()
  renderStatus()
}
async function change(action,data){
  if(busy)return
  const questions={
    unit:'Zmienić konfigurację UPS i ponownie uruchomić NUT? Sprawdź przypisanie Proxmoxa i reguły FSD.|Change UPS configuration and restart NUT? Check Proxmox assignment and FSD policies.',
    device:'Zastosować zmiany i ponownie uruchomić NUT?|Apply changes and restart NUT?',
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
    if(action==='unit')$('wizard').hidden=true
    if(['save','unit','device','restore'].includes(action)){
      scan=null;put('found','');initialized=false
      $('editor').hidden=true
      $('clientPassword').value=''
      $('authPassword').value=$('privPassword').value=$('community').value=''
      current=action==='unit'?'hardware':action==='device'?'devices':'home'
    }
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
$('passwordForm').onsubmit=async e=>{
  e.preventDefault()
  if(busy)return
  const form=e.currentTarget
  const data=Object.fromEntries(new FormData(form))
  if(Object.values(data).some(v=>!v||Array.from(v).length>256))return message(errors.password_length)
  if(data.new!==data.repeat)return message(errors.password_match)
  busy=true
  revision++
  polling=false
  message('Trwa zmiana hasła…|Changing password…')
  const response=await api('password',data)
  busy=false
  if(response?.changed){form.reset();await forget()}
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
function clock(){
  const now=new Date()
  const time=now.toTimeString().slice(0,8)
  if($('updated').textContent!==time)put('updated',time)
  setTimeout(clock,1000-now.getMilliseconds())
}
async function openPanel(value){
  clock()
  token=value
  $('login').hidden=true
  document.querySelector('main').hidden=$('logout').hidden=false
  page('home')
  await refresh()
  setInterval(refresh,5000)
  setInterval(()=>{
    protection()
    for(const node of document.querySelectorAll('summary .online,#overviewList .online')){
      if(Date.now()>=Number(node.dataset.until)){
        node.className='offline'
        node.textContent=t('Rozłączono|Disconnected')
      }
    }
  },1000)
}
$('logout').onclick=async()=>{if(await api('logout'))await forget()}

$('scan').onclick=async()=>{
  message()
  scan=null
  put('found','…')
  scan=await api('scan')
  if(!scan){put('found','');return}
  const picker=$('usbPick')
  picker.replaceChildren(new Option(t('Wybierz UPS USB|Choose USB UPS'),''))
  scan.devices.forEach((d,i)=>{
    if(scan.drivers.includes(d.driver))picker.add(new Option([d.manufacturer,d.model,d.vendorid,d.productid,d.serial,d.driver].filter(Boolean).join(' · '),i))
  })
  picker.hidden=picker.options.length<3
  if(picker.options.length===2){picker.selectedIndex=1;picker.onchange()}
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
  if(!snapshot?.configured && step<2){step++;showStep();return}
  if(timeFields.some(key=>!$(key).validity.valid)||timeout()<5||timeout()>86400)return message('Ustaw czas od 00:00:05 do 24:00:00. Minuty i sekundy muszą mieścić się w zakresie 0–59.|Set a duration from 00:00:05 to 24:00:00. Minutes and seconds must be between 0 and 59.')
  if(!$('level').validity.valid)return message('Ustaw próg baterii od 1% do 100%.|Set the battery threshold from 1% to 100%.')
  if($('kind').value==='usb'&&!$('usbPick').hidden&&!$('usbPick').value)return message(errors.identity)
  const unit=sourceData()
  if(current==='hardware')return change('unit',{old:selectedUnit,unit})
  change('save',{...unit,qnap_compat:false,listen:$('listen').value,users})
}
for(const action of ['backup','restore','restart'])$(action).onclick=()=>change(action)
for(const id of ['ob','ol'])if($(id))$(id).onclick=()=>!$('soc').value||!$('soc').validity.valid?message('Ustaw poziom baterii od 0% do 100%.|Set the battery level from 0% to 100%.'):change('simulate',{ups:$('simUPS').value,status:id.toUpperCase(),charge:$('soc').value})
const localIP=()=>snapshot.host||location.hostname
const systemLabel=os=>os==='Other'?t('Inny system|Other'):os
const qnap=os=>os.startsWith('QNAP ')
const alias=(os,name)=>qnap(os)?'qnapups':os==='Synology DSM'?'ups':name
function profile(){
  const os=$('os').value
  const fixed=qnap(os)||os==='Synology DSM'
  $('credentials').hidden=fixed
  $('username').required=os==='TrueNAS'
  const hint=qnap(os)?'Odczyt QNAP. Jeżeli firmware wymaga konta admin, ustaw je w Ustawieniach.|QNAP polling. If firmware requires admin, configure that account in Settings.':
    fixed?'Profil DSM · upsmon · tylko secondary. Ogranicz port 3493 na zaporze.|DSM profile · upsmon · secondary only. Restrict port 3493 at the firewall.':
    os==='TrueNAS'?'Wymagane konto secondary.|A secondary account is required.':
    'Dla samego odczytu pozostaw oba pola puste.|For read-only polling leave both fields empty.'
  put('profile',alias(os,$('assigned').value)+'@'+snapshot.config.listen+':3493 · '+t(hint)+(fixed?'':' '+t('Puste hasło zachowuje istniejące konto. Nowe hasło 1–501 znaków A–Z, a–z, 0–9, _, . lub -.|Blank password keeps an existing account. New password 1–501 characters A–Z, a–z, 0–9, _, . or -.')))
}
function editor(d={}){
  editing=d.ip||''
  $('clientName').value=d.name||''
  $('clientIP').value=editing
  $('assigned').value=d.ups||snapshot.config.name
  $('os').value=d.os||'Linux'
  $('username').value=d.user||''
  $('clientPassword').value=''
  $('deleteDevice').hidden=!editing
  $('editor').hidden=false
  profile()
  $('clientName').focus()
}

$('assigned').onchange=profile
$('os').onchange=profile
$('newDevice').onclick=()=>editor()
$('cancelDevice').onclick=()=>{$('editor').hidden=true;$('clientPassword').value=''}
$('editor').onsubmit=e=>{
  e.preventDefault()
  const ip=$('clientIP').value.trim()
  if(ip===localIP()||snapshot.config.devices?.some(d=>d.ip===ip&&ip!==editing))
    return message('Adres IP jest już używany.|This IP address is already in use.')
  const fixed=$('credentials').hidden
  change('device',{old:editing,ups:$('assigned').value,name:$('clientName').value.trim(),ip,os:$('os').value,user:fixed?'':$('username').value.trim(),password:fixed?'':$('clientPassword').value})
}
$('deleteDevice').onclick=()=>change('device',{old:editing})
function renderDevices(s){
  if(!$('editor').hidden)profile()
  $('networkHint').hidden=s.config.listen!=='127.0.0.1'
  const host={name:'Proxmox',ip:localIP(),os:'Proxmox VE',local:true}
  for(const id of ['overviewList','inventory']){
    const list=$(id)
    const open=new Set(Array.from(list.querySelectorAll('details[open]'),n=>n.dataset.ip))
    const fragment=document.createDocumentFragment()
    for(const d of [host,...(s.config.devices||[])]){
      const info=d.local?s.local:s.signals?.[d.ip]
      const connected=!!info?.connected
      const overview=id==='overviewList'
      const row=document.createElement(overview?'div':'details')
      row.dataset.ip=d.ip
      if(!overview)row.open=open.has(d.ip)
      const top=document.createElement(overview?'div':'summary')
      if(overview)top.className='deviceBar'
      for(const value of [d.name,systemLabel(d.os),d.ip,'UPS · '+(d.ups||s.config.name),connected?t('Połączono|Connected'):t('Rozłączono|Disconnected')]){
        const part=document.createElement('span')
        part.textContent=value
        top.append(part)
      }
      if(connected)top.lastChild.dataset.until=receivedAt+(30-info.age)*1000
      top.lastChild.className=connected?'online':'offline'
      if(overview){row.append(top);fragment.append(row);continue}
      const more=document.createElement('div')
      more.className='row'
      const text=document.createElement('p')
      text.textContent=[d.local?s.config.name:alias(d.os,d.ups||s.config.name),d.user,info?.method,info?t('Od ostatniej komunikacji |Last communication ')+duration(info.age):t('Brak potwierdzenia|No confirmation')].filter(Boolean).join(' · ')
      more.append(text)
      if(!d.local){
        const edit=document.createElement('button')
        edit.textContent=t('Edytuj|Edit')
        edit.onclick=()=>{page('devices');editor(d)}
        more.append(edit)
      }
      row.append(top,more)
      fragment.append(row)
    }
    list.replaceChildren(fragment)
  }
}

// Identical type metrics: align tops on the same flex line, leave wrapped rows alone.
const author=document.querySelector('.signature .author')
const versionLabel=$('version')
const alignHeader=()=>{
  const a=author.getBoundingClientRect(), v=versionLabel.parentElement.getBoundingClientRect()
  const offset=a.top-(v.top+(v.height-versionLabel.getBoundingClientRect().height)/2)
  versionLabel.style.transform=a.top>=v.top&&a.bottom<=v.bottom?'translateY('+100*offset/versionLabel.getBoundingClientRect().height+'%)':''
}
const headerObserver=new ResizeObserver(alignHeader)
for(const node of [document.querySelector('header'),author,versionLabel.parentElement,$('logout')])headerObserver.observe(node)
translate()
resume()
