const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try {
  const page=await browser.newPage({viewport:{width:390,height:844}});
  const failures=[];page.on('pageerror',e=>failures.push(e.message));
  await page.setContent('<nova-assistant-panel></nova-assistant-panel>');
  await page.addScriptTag({path:path.resolve('custom_components/nova_assistant/panel.js')});
  await page.evaluate(()=>{
    const panel=document.querySelector('nova-assistant-panel');
    window.saved=[];
    panel.hass={language:'de',callWS:async msg=>{
      if(msg.type==='nova_assistant/get')return {options:{rules:[],exposure:'assist',router_model:'4b',diagnostic_days:7,diagnostic_text:false},entities:[{id:'sensor.test',label:'Leistung',aliases:['Stromverbrauch'],exposed:true}],stats:[]};
      if(msg.type==='nova_assistant/save'){window.saved.push(msg.rules);return {};}
      if(msg.type==='nova_assistant/models')return {models:['4b','2b']};
      if(msg.type==='nova_assistant/test')return {plan:[['sensor_test',null]],seconds:0.1,simulation:true};
      if(msg.type==='nova_assistant/clear_diagnostics')return {};
      throw Error('Unexpected request '+msg.type);
    }};
  });
  await page.getByText('Lokaler Intent-Router',{exact:false}).waitFor();
  await page.getByText('Entität suchen',{exact:true}).locator('input').fill('Leistung');
  await page.getByText('Entität als Vorschlag',{exact:true}).locator('select').selectOption('sensor.test');
  await page.getByRole('button',{name:'Lese-Intent hinzufügen'}).click();
  await page.getByRole('button',{name:'Regeln speichern'}).click();
  await page.getByText('Gespeichert',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.saved[0][0].entities[0]),'sensor.test');
  await page.getByRole('button',{name:'Expertenmodus'}).click();
  const expert=page.getByText('JSON-Regeln (Experte)',{exact:true}).locator('textarea');
  await expert.fill('not json');
  await page.getByRole('button',{name:'Regeln speichern'}).click();
  await page.getByText('Ungültige JSON-Regeln',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.saved.length),1);
  await expert.fill(JSON.stringify([{id:'sensor_test',label:'Leistung',operation:'read',entities:['sensor.test']}]));
  await page.getByRole('button',{name:'Einfacher Modus'}).click();
  await page.getByRole('button',{name:'Installierte Modelle laden'}).click();
  await page.getByPlaceholder('Eine Anfrage pro Zeile').fill('Wie viel Strom brauchen wir?');
  await page.getByPlaceholder('Optional: Modellname').fill('4b');
  await page.getByPlaceholder('Zweites Modell für Vergleich').fill('2b');
  await page.getByPlaceholder('Erwartete Intent-IDs je Zeile, mehrere mit Komma; leer = nur Laufzeit').fill('sensor_test');
  await page.getByRole('button',{name:'Modelle vergleichen'}).click();
  await page.getByText('2b: Korrekt 1/1',{exact:false}).waitFor();
  assert.deepEqual(failures,[]);
  console.log('PASS: mobile browser render, edit/save, invalid JSON guard and scored model comparison');
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
