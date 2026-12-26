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
    const assertPipeline=msg=>{if(msg.pipeline_id!=='p-example')throw Error('Incorrect pipeline')};
    panel.hass={language:'de',callWS:async msg=>{
      if(msg.type==='nova_assistant/get')return {options:{rules:[],exposure:'assist',router_model:'4b',diagnostic_days:7,diagnostic_text:false},entities:[{id:'sensor.test',label:'Leistung',aliases:['Stromverbrauch'],exposed:true}],stats:[]};
      if(msg.type==='nova_assistant/save'){window.saved.push(msg.rules);return {};}
      if(msg.type==='nova_assistant/profiles')return structuredClone(library);
      if(msg.type==='nova_assistant/profile_save'){window.profileCalls.push(msg);const revision=msg.expected_revision+1,id='custom:'+msg.slug+':'+revision;library.profiles.push({id,slug:msg.slug,revision,name:msg.name,instructions:msg.instructions,builtin:false,sha256:'test'});return {...structuredClone(library),saved:id};}
      if(msg.type==='nova_assistant/profile_activate'){window.profileCalls.push(msg);library.active=msg.profile;return structuredClone(library);}
      if(msg.type==='nova_assistant/device_command_preview'){window.devicePreview=msg;
        if(msg.text==='Wie lange läuft Beispieltimer?')return {simulation:true,status:'read_only',label:'Beispieltimer',operation:'timer_remaining',reading:{de:'Läuft, noch 4 Min. 0 Sek.',en:'Running, 4 min 0 sec remaining.'}};
        if(msg.text==='Ist Beispielsteckdose eingeschaltet?')return {simulation:true,status:'read_only',label:'Beispielsteckdose',operation:'switch_status',reading:{de:'Ausgeschaltet.',en:'Off.'}};
        if(msg.text==='Wie laut ist Beispielradio?')return {simulation:true,status:'read_only',label:'Beispielradio',operation:'media_volume_status',reading:{de:'Eingestellte Lautstärke 35 Prozent.',en:'Volume setting 35 percent.'}};
        if(msg.text==='Stelle Beispielthermostat auf 20 Grad')return {simulation:true,status:'simulation_only',label:'Beispielthermostat',operation:'climate_setpoint_preview',reading:{de:'20 °C ist zulässig.',en:'20 °C is valid.'}};
        return {simulation:true,status:'confirmation_required',label:'Beispieltimer',operation:'timer_start',value:5};}
      if(msg.type==='nova_assistant/semantic_light_preview'){window.lightPreview=msg;return {simulation:true,source:'semantic',label:'Example Light',operation:'brightness',value:40,seconds:.2};}
      if(msg.type==='nova_assistant/light_benchmark'){window.lightBench=msg;window.lightBenchCases=(window.lightBenchCases||[]).concat(msg.case);const neg=msg.case.startsWith('negative_');return {case:msg.case,simulation:true,status:neg?'correct_rejection':'correct',variant:'power',seconds:0.8,within_target:!neg,expected:neg?'reject':'on',observed:neg?null:'on',metrics:{eval_count:8}};}
      if(msg.type==='nova_assistant/language_benchmark'){const neg=msg.case.startsWith('negative_');return {case:msg.case,status:neg?'correct_rejection':'correct',seconds:.3,model:msg.case.startsWith('read_'),within_target:!neg};}
      if(msg.type==='assist_pipeline/pipeline/list')return {pipelines:[{id:'p-example',name:'Example Nova',conversation_engine:'conversation.nova_assistant',stt_language:'de',stt_engine:'stt.example'},{id:'other',conversation_engine:'conversation.home_assistant'}]};
      if(msg.type==='assist_pipeline/pipeline_debug/list'){assertPipeline(msg);return {pipeline_runs:[{pipeline_run_id:'example-run',timestamp:'2026-01-01T10:00:00Z'},{pipeline_run_id:'example-empty',timestamp:'2026-01-01T10:01:00Z'},...(window.abRuns||[])]};}
      if(msg.type==='assist_pipeline/pipeline_debug/get'){assertPipeline(msg);const timestamp='2026-01-01T10:00:';return {events:[{type:'stt-start',timestamp:timestamp+'00Z'},{type:msg.pipeline_run_id!=='example-empty'?'stt-end':'error',timestamp:timestamp+'02Z',data:msg.pipeline_run_id!=='example-empty'?{stt_output:{text:'DO NOT RENDER TRANSCRIPT'}}:{code:'stt-no-text-recognized'}}]};}
      if(msg.type==='nova_assistant/semantic_light_mode'){window.lightMode=msg;return {mode:msg.mode,restart_required:false};}
      if(msg.type==='nova_assistant/models')return {models:['4b','2b']};
      if(msg.type==='nova_assistant/test'){window.testCalls.push(msg);return {plan:[['sensor_test',null]],seconds:0.1,simulation:true};}
      if(msg.type==='nova_assistant/approval_draft_get')return {revision:null,catalog:null};
      if(msg.type==='nova_assistant/approval_preview')return {status:'preview_only',sha256:'a'.repeat(64),registry_sha256:'b'.repeat(64),read:1,control:0,missing_registry:[],disabled:[],unavailable:[],groups_to_verify:[],migration_gaps:[]};
      if(msg.type==='nova_assistant/approval_draft_save'){window.approvalSave=msg;return {revision:'1'.repeat(32),catalog:msg.catalog};}
      if(msg.type==='nova_assistant/dynamic_preview'){window.dynamicPreview=msg;return {status:'resolved',simulation:true,entity_id:'sensor.example',measurement:'temperature'};}
      if(msg.type==='nova_assistant/approval_active_get')return {status:'legacy',sha256:null,allow_control:false};
      if(msg.type==='nova_assistant/approval_activate'){window.activeCall=msg;return {status:'active_read_only',sha256:'c'.repeat(64)};}
      if(msg.type==='nova_assistant/approval_suspend'){window.suspendCall=msg;return {status:'suspended',sha256:'d'.repeat(64)};}
      if(msg.type==='nova_assistant/read_area_rebind'){
        (window.roomCalls??=[]).push(msg);
        return msg.confirm?{status:'rebound',active_sha256:'e'.repeat(64)}
                          :{status:'reviewed',review_sha256:'f'.repeat(64)};
      }
      if(msg.type==='nova_assistant/approval_suggestions')return {total:1,rows:[{entity_id:'sensor.new_example',label:'Example new',area:'room',area_name:'Example room',platform:'template',permission:'none'}]};
      if(msg.type==='nova_assistant/approval_draft_clear'){window.approvalClear=msg;return {revision:'2'.repeat(32),catalog:null};}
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
  await page.getByText('Abnahmekatalog für Einzelgeräte',{exact:true}).click();
  await page.getByText('Saugroboter und Einkauf',{exact:true}).click();
  await page.getByRole('button',{name:'Starte Beispielsauger',exact:true}).click();
  assert.equal(await page.getByLabel('Gerätebefehl',{exact:true}).inputValue(),'Starte Beispielsauger');
  assert.equal(await page.evaluate(()=>window.devicePreview),undefined);

  await page.getByText('Gerätebefehl simulieren',{exact:true}).waitFor();
  await page.getByLabel('Gerätebefehl',{exact:true}).fill('Starte Beispieltimer für fünf Minuten');
  await page.getByRole('button',{name:'Befehl prüfen',exact:true}).click();
  await page.getByText('Bestätigung erforderlich. Simuliert · Beispieltimer · timer_start · 5',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.devicePreview.text),'Starte Beispieltimer für fünf Minuten');
  await page.getByLabel('Gerätebefehl',{exact:true}).fill('Wie lange läuft Beispieltimer?');
  await page.getByRole('button',{name:'Befehl prüfen',exact:true}).click();
  await page.getByText('Beispieltimer · Läuft, noch 4 Min. 0 Sek.',{exact:true}).waitFor();
  await page.getByLabel('Gerätebefehl',{exact:true}).fill('Stelle Beispielthermostat auf 20 Grad');
  await page.getByRole('button',{name:'Befehl prüfen',exact:true}).click();
  await page.getByText('Simulation · Beispielthermostat · 20 °C ist zulässig.',{exact:true}).waitFor();
  for(const [text,result] of [['Ist Beispielsteckdose eingeschaltet?','Beispielsteckdose · Ausgeschaltet.'],
                              ['Wie laut ist Beispielradio?','Beispielradio · Eingestellte Lautstärke 35 Prozent.']]){
    await page.getByLabel('Gerätebefehl',{exact:true}).fill(text);
    await page.getByRole('button',{name:'Befehl prüfen',exact:true}).click();
    await page.getByText(result,{exact:true}).waitFor();
  }
  await page.getByLabel('Erkannter Satz oder Texteingabe',{exact:true}).fill('Make Example Light 40 percent');
  await page.getByRole('button',{name:'Lichtbefehl simulieren',exact:true}).click();
  await page.getByText('Example Light · brightness · 40',{exact:false}).waitFor();
  assert.equal(await page.evaluate(()=>window.lightPreview.text),'Make Example Light 40 percent');
  await page.getByRole('button',{name:'KI-Laufzeittest starten',exact:true}).click();
  await page.getByText('3-Sekunden-Ziel erreicht',{exact:false}).waitFor();
  assert.equal(await page.evaluate(()=>window.lightBench.case),'on');
  assert.equal(await page.evaluate(()=>window.lightBench.variant),'auto');
  await page.getByRole('button',{name:'Alle Licht-Testfälle prüfen',exact:true}).click();
  await page.getByText('36/36 · Abgeschlossen',{exact:false}).waitFor();
  await page.getByText('Negative Fälle sicher abgelehnt: 8/8',{exact:false}).waitFor();
  assert.equal(await page.evaluate(()=>new Set(window.lightBenchCases).size),36);
  await page.getByRole('button',{name:'Allgemeine Sprachtests starten',exact:true}).click();
  await page.getByText('14/14 · 14 korrekt · Abgeschlossen',{exact:false}).waitFor();
  await page.getByRole('button',{name:'Audiokette prüfen',exact:true}).click();
  await page.getByText('Sprachläufe: 2 · Text erkannt: 1 · Kein Text: 1 · STT-Zeitüberschreitung: 0',{exact:true}).waitFor();
  await page.getByText('STT · n=1 · p50 2.00 s · p95 2.00 s',{exact:true}).waitFor();
  assert.equal(await page.getByText('DO NOT RENDER TRANSCRIPT',{exact:false}).count(),0);
  await page.getByRole('button',{name:'Messreihe starten',exact:true}).click();
  await page.getByText('Jetzt sechs Leseabfragen sprechen, danach Messreihe abschließen.',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Messreihe abschließen',exact:true}).click();
  await page.getByText('Genau sechs neue Assist-Läufe erforderlich; gefunden: 0',{exact:true}).waitFor();
  await page.evaluate(()=>window.abRuns=Array.from({length:6},(_,i)=>({pipeline_run_id:'example-a-'+i,timestamp:new Date(Date.UTC(2026,0,1,11,0,i)).toISOString()})));
  await page.getByLabel('Korrekt verstandene Sätze (0–6, optional)',{exact:true}).fill('6');
  await page.getByRole('button',{name:'Messreihe abschließen',exact:true}).click();
  await page.getByText('A · A · 6/6 Sprachläufe · 6 Text erkannt · 6/6 inhaltlich korrekt',{exact:false}).waitFor();
  await page.getByLabel('Messreihe',{exact:true}).selectOption('B');
  await page.getByRole('button',{name:'Messreihe starten',exact:true}).click();
  await page.getByText('Jetzt sechs Leseabfragen sprechen, danach Messreihe abschließen.',{exact:true}).waitFor();
  await page.evaluate(()=>window.abRuns.push(...Array.from({length:6},(_,i)=>({pipeline_run_id:'example-b-'+i,timestamp:new Date(Date.UTC(2026,0,1,12,0,i)).toISOString()}))));
  await page.getByLabel('Korrekt verstandene Sätze (0–6, optional)',{exact:true}).fill('6');
  await page.getByRole('button',{name:'Messreihe abschließen',exact:true}).click();
  await page.getByText('Differenz STT-p50 B−A (nur erkannter Text): 0.00 s',{exact:false}).waitFor();
  assert.equal(await page.getByText('DO NOT RENDER TRANSCRIPT',{exact:false}).count(),0);
  await page.getByRole('button',{name:'Messreihen verwerfen',exact:true}).click();
  await page.getByText('Noch keine Messreihe.',{exact:true}).waitFor();
  await page.getByLabel('KI-Lichtmodus',{exact:true}).selectOption('active');
  page.once('dialog',d=>d.accept());
  await page.getByRole('button',{name:'Sprachmodus speichern',exact:true}).click();
  await page.getByText('Gespeichert – kein HA-Neustart.',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.lightMode.expected_mode),'shadow');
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
  await page.getByRole('tab',{name:'Freigaben',exact:true}).click();
  await page.getByRole('button',{name:'Gespeicherten Entwurf laden'}).click();
  await page.getByText('Noch kein gespeicherter Entwurf',{exact:true}).waitFor();
  const draft={schema:'nova.phase3.approval_draft.v1',status:'draft_not_active',default_permission:'none',entity_permissions:{'sensor.example':{area:'room',permission:'read'}}};
  const editor=page.getByLabel('Freigabekatalog (JSON-Entwurf)',{exact:true});
  await editor.fill(JSON.stringify(draft));
  const saveDraft=page.getByRole('button',{name:'Entwurf lokal speichern',exact:true});
  assert.equal(await saveDraft.isEnabled(),false);
  await page.getByRole('button',{name:'Katalog prüfen',exact:true}).click();
  await page.getByText('Geprüft – noch nicht gespeichert oder aktiviert',{exact:true}).waitFor();
  assert.equal(await saveDraft.isEnabled(),true);
  await editor.fill(JSON.stringify({...draft,extra:'changed'}));
  assert.equal(await saveDraft.isEnabled(),false);
  await editor.fill(JSON.stringify(draft));
  await page.getByRole('button',{name:'Katalog prüfen',exact:true}).click();
  await page.getByText('Geprüft – noch nicht gespeichert oder aktiviert',{exact:true}).waitFor();
  page.once('dialog',d=>d.accept());
  await saveDraft.click();
  await page.getByText('Entwurf lokal gespeichert – keine neuen aktiven Rechte',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.approvalSave.expected_revision),null);
  assert.equal(await page.evaluate(()=>window.approvalSave.catalog.status),'draft_not_active');
  await page.getByText('Dynamische Abfrage simulieren',{exact:true}).click();
  await page.getByLabel('Dynamische Testfrage',{exact:true}).fill('Wie warm ist es im Beispielraum?');
  await page.getByRole('button',{name:'Zielauflösung prüfen',exact:true}).click();
  await page.getByText('Eindeutiges freigegebenes Ziel: sensor.example',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.dynamicPreview.text),'Wie warm ist es im Beispielraum?');
  await page.getByText('Aktiven Lesekatalog verwalten',{exact:true}).click();
  await page.getByRole('button',{name:'Gespeicherten Entwurf zur Aktivierung prüfen',exact:true}).click();
  await page.getByText('Geprüft – noch nicht aktiviert',{exact:true}).waitFor();
  page.once('dialog',d=>d.accept());
  await page.getByRole('button',{name:'Lesekatalog aktivieren',exact:true}).click();
  await page.getByText('Lesekatalog aktiv – keine Steuerrechte aktiviert',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.activeCall.confirm),'ACTIVATE_READ_ONLY');
  page.once('dialog',d=>d.accept());
  await page.getByRole('button',{name:'Alle Katalogrechte sofort sperren',exact:true}).click();
  await page.getByText('Alle Katalogrechte gesperrt',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.suspendCall.expected_active),'c'.repeat(64));
  await page.getByText('Raum einer bestehenden Lesefreigabe nachtragen',{exact:true}).click();
  const roomEntity=page.getByLabel('Genau eine Lese-Entitäts-ID',{exact:true});
  const applyRoom=page.getByRole('button',{name:'Geprüfte Lesebindung übernehmen',exact:true});
  const reviewRoom=page.getByRole('button',{name:'Raumbindung prüfen',exact:true});
  await roomEntity.fill('sensor.example');
  assert.equal(await applyRoom.isEnabled(),false);
  await reviewRoom.click();
  await page.getByText('Identität und vorhandene Freigaben geprüft',{exact:true}).waitFor();
  await roomEntity.fill('sensor.other_example');
  assert.equal(await applyRoom.isEnabled(),false);
  await roomEntity.fill('sensor.example');
  await reviewRoom.click();
  await applyRoom.waitFor();
  page.once('dialog',d=>d.accept());
  await applyRoom.click();
  await page.getByText('Lesebindung übernommen',{exact:true}).waitFor();
  assert.deepEqual(await page.evaluate(()=>window.roomCalls.at(-1)),{
    type:'nova_assistant/read_area_rebind',entity_id:'sensor.example',
    expected_review:'f'.repeat(64),confirm:'REBIND_EXISTING_READ_AREA'
  });
  await page.getByText('Neue Entitäten aus der Registry',{exact:true}).click();
  await page.getByLabel('Registry-Suche',{exact:true}).fill('Example');
  await page.getByRole('button',{name:'Vorschläge suchen',exact:true}).click();
  await page.getByRole('button',{name:'Lesefreigabe in Entwurf aufnehmen',exact:true}).click();
  assert.equal(JSON.parse(await editor.inputValue()).entity_permissions['sensor.new_example'].permission,'read');
  assert.equal(await saveDraft.isEnabled(),false);
  page.once('dialog',d=>d.accept());
  await page.getByRole('button',{name:'Gespeicherten Entwurf löschen',exact:true}).click();
  await page.getByText('Entwurf gelöscht',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.approvalClear.expected_revision),'1'.repeat(32));
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'approval mobile overflow');
  assert.deepEqual(failures,[]);
  console.log('PASS: mobile browser render, edit/save, invalid JSON guard and scored model comparison');
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
