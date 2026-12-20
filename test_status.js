// Run with node test_status.js. Execute the panel's actual formatters without a DOM.
const assert = require('node:assert/strict')
const vm = require('node:vm')
const source = require('node:fs').readFileSync('static/app.js','utf8')
const plEN = ['Praca na baterii','On battery']
const codes = 'OL OB LB HB RB CHRG DISCHRG BYPASS CAL OFF OVER TRIM BOOST FSD ALARM WAIT'.split(' ')
for(const en of [false,true]){
  const context = {en}
  vm.runInNewContext(source.slice(source.indexOf('const statusLabels'),source.indexOf('const put'))+
    source.slice(source.indexOf('const events='),source.indexOf('function protection')),context)
  const {power,historyLine}=context
  const flags='OB LB DISCHRG FSD'
  assert.equal(power('OB'),'OB ('+plEN[+en]+')')
  for(const code of codes){
    assert.match(power(code),new RegExp('^'+code+' \\(.+\\)$'))
    assert.doesNotMatch(power(code),/undefined|Unknown|Nieznany/)
  }
  assert.equal(power(' OB   LB DISCHRG FSD '),flags.split(' ').map(c=>power(c)).join(' · '))
  for(const prefix of ['','GROUP nas ']){
    assert(historyLine('2026-01-01 01:02:03 '+prefix+'UPS '+flags).endsWith(power(flags)))
  }
  assert(power('OL VENDOR').includes('VENDOR ('))
  assert(historyLine('2026-01-01 01:02:03 FSD NOT CONFIRMED').includes(power('FSD')))
}
console.log('PASS PL/EN NUT flags, combinations and events')
