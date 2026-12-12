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
    window.saved=[];window.testCalls=[];window.profileCalls=[];
    const library={active:'legacy',profiles:['legacy','qwen_de_v1','qwen_v2','qwen_v2_scope'].map(id=>({id,name:id,builtin:true,instructions:'Test prompt '+id,sha256:'test'}))};
    panel.hass={language:'de',callWS:async msg=>{
      if(msg.type==='nova_assistant/get')return {options:{rules:[],exposure:'assist',router_model:'4b',diagnostic_days:7,diagnostic_text:false},entities:[{id:'sensor.test',label:'Leistung',aliases:['Stromverbrauch'],exposed:true}],stats:[]};
      if(msg.type==='nova_assistant/save'){window.saved.push(msg.rules);return {};}
      if(msg.type==='nova_assistant/profiles')return structuredClone(library);
      if(msg.type==='nova_assistant/profile_save'){window.profileCalls.push(msg);const revision=msg.expected_revision+1,id='custom:'+msg.slug+':'+revision;library.profiles.push({id,slug:msg.slug,revision,name:msg.name,instructions:msg.instructions,builtin:false,sha256:'test'});return {...structuredClone(library),saved:id};}
      if(msg.type==='nova_assistant/profile_activate'){window.profileCalls.push(msg);library.active=msg.profile;return structuredClone(library);}
      if(msg.type==='nova_assistant/models')return {models:['4b','2b']};
      if(msg.type==='nova_assistant/test'){window.testCalls.push(msg);return {plan:[['sensor_test',null]],seconds:0.1,simulation:true};}
      if(msg.type==='nova_assistant/clear_diagnostics')return {};
      throw Error('Unexpected request '+msg.type);
    }};
  });
  await page.getByText('Systemübersicht',{exact:true}).waitFor();
  await page.getByRole('tab',{name:'Intents',exact:true}).click();
  await page.getByLabel('Entität suchen',{exact:true}).fill('Leistung');
  await page.locator('nova-assistant-panel').locator('select').first().selectOption('sensor.test');
  await page.getByRole('button',{name:'Lese-Intent hinzufügen'}).click();
  await page.getByRole('button',{name:'Regeln speichern'}).click();
  await page.getByText('Gespeichert',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.saved[0][0].entities[0]),'sensor.test');
  await page.getByRole('button',{name:'Expertenmodus'}).click();
  const expert=page.getByLabel('JSON-Regeln (Experte)',{exact:true});
  await expert.fill('not json');
  await page.getByRole('button',{name:'Regeln speichern'}).click();
  await page.getByText('Ungültige JSON-Regeln',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.saved.length),1);
  await expert.fill(JSON.stringify([{id:'sensor_test',label:'Leistung',operation:'read',entities:['sensor.test']}]));
  await page.getByRole('button',{name:'Einfacher Modus'}).click();
  await page.getByRole('tab',{name:'Testlabor',exact:true}).click();
  await page.getByRole('button',{name:'Installierte Modelle laden'}).click();
  await page.getByPlaceholder('Eine Anfrage pro Zeile').fill('Wie viel Strom brauchen wir?');
  await page.getByPlaceholder('Optional: Modellname').fill('4b');
  await page.getByPlaceholder('Zweites Modell für Vergleich').fill('2b');
  await page.getByPlaceholder('Erwartete Intent-IDs je Zeile, mehrere mit Komma; leer = nur Laufzeit').fill('sensor_test');
  await page.getByRole('button',{name:'Modelle vergleichen'}).click();
  await page.getByText('2b: Korrekt 1/1',{exact:false}).waitFor();
  assert.deepEqual(await page.evaluate(()=>window.testCalls.map(x=>[x.model,x.keep_alive??null])),[['4b',null],['4b',null],['2b',120],['2b',120]]);
  await page.getByPlaceholder('Zweites Modell für Vergleich').fill('');
  await page.getByLabel('Prompt-Profil B',{exact:true}).selectOption('qwen_v2');
  await page.getByRole('button',{name:'Modelle vergleichen'}).click();
  await page.waitForFunction(()=>window.testCalls.length===8);
  assert.deepEqual(await page.evaluate(()=>window.testCalls.slice(4).map(x=>[x.model,x.prompt_profile])),[['4b','legacy'],['4b','legacy'],['4b','qwen_v2'],['4b','qwen_v2']]);
  await page.getByLabel('Prompt-Profil B',{exact:true}).selectOption('qwen_v2_scope');
  await page.getByRole('button',{name:'Modelle vergleichen'}).click();
  await page.waitForFunction(()=>window.testCalls.length===12);
  assert.deepEqual(await page.evaluate(()=>window.testCalls.slice(8).map(x=>[x.model,x.prompt_profile])),[['4b','legacy'],['4b','legacy'],['4b','qwen_v2_scope'],['4b','qwen_v2_scope']]);
  await page.getByRole('tab',{name:'Prompts',exact:true}).click();
  await page.getByRole('button',{name:'Duplizieren',exact:true}).click();
  await page.getByLabel('Profil-ID (a–z, 0–9, _)',{exact:true}).fill('ci_trial');
  await page.getByLabel('Profilname',{exact:true}).fill('CI trial');
  await page.getByLabel('Klassifizierungsprompt',{exact:true}).fill('Example instructions');
  await page.getByRole('button',{name:'Als neue Revision speichern',exact:true}).click();
  await page.getByText('Revision gespeichert – nicht aktiviert.',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.profileCalls[0].expected_revision),0);
  await page.getByRole('button',{name:'Im Testlabor auswählen',exact:true}).click();
  assert.equal(await page.getByLabel('Prompt-Profil B',{exact:true}).inputValue(),'custom:ci_trial:1');
  await page.getByRole('tab',{name:'Prompts',exact:true}).click();
  page.once('dialog',d=>d.accept());
  await page.getByRole('button',{name:'Diese Revision aktivieren',exact:true}).click();
  await page.getByText('Aktiviert – kein HA-Neustart.',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.profileCalls[1].expected_active),'legacy');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'mobile horizontal overflow');
  await page.getByRole('tab',{name:'Diagnose',exact:true}).click();
  await page.getByText('Lokale Diagnose',{exact:true}).waitFor();
  assert.deepEqual(failures,[]);
  console.log('PASS: mobile browser render, edit/save, invalid JSON guard and scored model comparison');
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
