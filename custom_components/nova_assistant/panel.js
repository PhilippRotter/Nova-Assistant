class NovaAssistantPanel extends HTMLElement {
  constructor(){super();this.root=this.attachShadow({mode:'open'});}
  set hass(v){this._hass=v;if(!this.started&&v){this.started=true;this.load();}}
  node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
  button(text,fn){const b=this.node('button',text);b.onclick=fn;return b;}
  field(parent,label,value,fn,kind='text'){const l=this.node('label',label),i=this.node(kind==='textarea'?'textarea':'input');if(kind==='number')i.type='number';if(kind==='checkbox'){i.type='checkbox';i.checked=Boolean(value);}else i.value=value??'';i.onchange=()=>fn(kind==='checkbox'?i.checked:kind==='number'?Number(i.value):i.value);l.append(i);parent.append(l);return i;}
  pick(parent,label,choices,value,fn){const l=this.node('label',label),s=this.node('select');for(const [v,n] of choices){const o=this.node('option',n);o.value=v;s.append(o);}s.value=value;s.onchange=()=>fn(s.value);l.append(s);parent.append(l);return s;}
  async load(){
    this.root.replaceChildren(this.node('p','Nova Assistant …'));
    try{this.data=await this._hass.callWS({type:'nova_assistant/get'});this.rules=structuredClone(this.data.options.rules);this.render();}
    catch(e){this.root.replaceChildren(this.node('p','Nova Assistant: '+(e.message||'Setup required')));}
  }
  render(){
    this.root.replaceChildren();
    const style=this.node('style');style.textContent=':host{display:block;color:var(--primary-text-color);padding:16px;max-width:980px;margin:auto} section,article{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:14px;padding:14px;margin:12px 0} label{display:flex;flex-direction:column;margin:8px 0;gap:4px} input,select,textarea,button{font:inherit;padding:8px;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:6px;max-width:100%;box-sizing:border-box} textarea{width:100%;min-height:75px} button{cursor:pointer;color:var(--primary-color);margin:4px} pre{white-space:pre-wrap;overflow-wrap:anywhere} .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center} .muted{color:var(--secondary-text-color)} summary{cursor:pointer;padding:8px}';this.root.append(style);
    const de=(this._hass.language||'en').startsWith('de'),t=(a,b)=>de?a:b;
    this.root.append(this.node('h1','Nova Assistant'),this.node('p',t('Lokaler Intent-Router · Regelverwaltung · Testlabor','Local intent router · rules · test lab')));
    const sec=this.node('section');sec.append(this.node('h2',t('Intents','Intents')));
    const status=this.node('p');let invalidExpert=false;const catalog=this.data.entities.filter(e=>e.exposed||this.data.options.exposure==='nova');
    const choices=catalog.map(e=>[e.id,e.label+' · '+e.id]);
    const search=this.field(sec,t('Entität suchen','Search entities'),'',()=>{});
    const entitySelect=this.pick(sec,t('Entität als Vorschlag','Entity suggestion'),[['','—'],...choices],'',()=>{});
    search.oninput=()=>{const q=search.value.toLowerCase();entitySelect.replaceChildren();for(const [v,n] of [['','—'],...choices.filter(([id,label])=>(id+' '+label).toLowerCase().includes(q)).slice(0,300)]){const o=this.node('option',n);o.value=v;entitySelect.append(o);}};
    const add=this.button(t('Lese-Intent hinzufügen','Add read intent'),()=>{const e=catalog.find(x=>x.id===entitySelect.value);if(!e)return;let id=e.id.replace(/[^a-z0-9_]/g,'_').slice(0,42),i=1;while(this.rules.some(r=>r.id===id))id=e.id.replace(/[^a-z0-9_]/g,'_').slice(0,40)+'_'+i++;this.rules.push({id,label:e.label,aliases:e.aliases.slice(0,12),operation:'read',entities:[e.id],decimals:1,enabled:true});this.render();});
    sec.append(add);
    const expert=this.button(this.expert?t('Einfacher Modus','Simple mode'):t('Expertenmodus','Expert mode'),()=>{if(invalidExpert){status.textContent=t('Korrigiere zuerst die JSON-Regeln.','Fix the JSON rules first.');return;}this.expert=!this.expert;this.render();});sec.append(expert);
    if(this.expert){this.field(sec,t('JSON-Regeln (Experte)','JSON rules (expert)'),JSON.stringify(this.rules,null,2),v=>{try{const r=JSON.parse(v);if(!Array.isArray(r))throw Error('Array required');this.rules=r;invalidExpert=false;status.textContent='';}catch(e){invalidExpert=true;status.textContent=e.message;}},'textarea');}
    else for(const [index,r] of this.rules.entries()){
      const card=this.node('details'),summary=this.node('summary',r.label+' · '+r.operation);card.append(summary);card.open=this.rules.length<=2;
      this.field(card,t('Aktiv','Enabled'),r.enabled!==false,v=>r.enabled=v,'checkbox');
      this.field(card,t('Name','Label'),r.label,v=>{r.label=v;summary.textContent=v+' · '+r.operation;});
      this.field(card,'ID',r.id,v=>r.id=v);
      this.field(card,t('Aliasnamen (je Zeile)','Aliases (one per line)'),(r.aliases||[]).join('\n'),v=>r.aliases=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      this.pick(card,t('Operation','Operation'),[['read','Read'],['sum','Sum'],['balance','Power balance'],['forecast','Weather forecast'],['list','To-do list'],['events','Calendar events'],['on','Light on'],['off','Light off'],['brightness','Brightness'],['volume','Volume'],['temperature','Temperature'],['dim_relative','Relative brightness'],['media_play','Play'],['media_pause','Pause'],['timer_start','Start timer'],['timer_cancel','Cancel timer'],['todo_add','Add shopping item'],['routine',t('Szene/Skript/Automation mit Zustandsprüfung','Verified scene/script/automation')],['frigate_events',t('Frigate-Ereignisse','Frigate events')]],r.operation,v=>{r.operation=v;r.period=v==='frigate_events'?'last24h':v==='events'?'next24h':'tomorrow';if(!['read','sum','balance'].includes(v))r.response_template='';this.render();});
      const sources=this.node('div');for(const [j,id] of (r.entities||[]).entries()){const list=choices.some(x=>x[0]===id)?choices:[[id,id],...choices];this.pick(sources,t('Datenquelle','Source')+' '+(j+1),list,id,v=>r.entities[j]=v);if(r.entities.length>1)sources.append(this.button('−',()=>{r.entities.splice(j,1);this.render();}));}
      if((r.entities||[]).length<5)sources.append(this.button(t('Quelle hinzufügen','Add source'),()=>{r.entities.push(catalog[0]?.id||'');this.render();}));card.append(sources);
      if(r.operation==='forecast')this.pick(card,t('Zeitraum','Period'),[['today',t('Heute','Today')],['tomorrow',t('Morgen','Tomorrow')]],r.period||'tomorrow',v=>r.period=v);
      if(r.operation==='events')this.pick(card,t('Zeitraum','Period'),[['today',t('Heute','Today')],['tomorrow',t('Morgen','Tomorrow')],['next24h','24 h'],['next7d',t('7 Tage','7 days')]],r.period||'next24h',v=>r.period=v);
      if(r.operation==='frigate_events'){this.pick(card,t('Zeitraum','Period'),[['today',t('Heute','Today')],['yesterday',t('Gestern','Yesterday')],['last24h','24 h']],r.period||'last24h',v=>r.period=v);this.field(card,t('Frigate-Kameraname (genau)','Frigate camera name (exact)'),r.camera_name||'',v=>r.camera_name=v);this.field(card,t('Objektklasse (optional)','Object label (optional)'),r.event_label||'',v=>r.event_label=v);}
      if(r.operation==='routine'){card.append(this.node('p',t('Nur explizit geprüfte Routinen. Erste Quelle = Szene/Skript, folgende Quellen = Prüfentitäten. Keine erneute Ausführung, wenn das Ziel bereits erreicht ist.','Only explicitly reviewed routines. First source = scene/script; following sources = verification entities. No repeat if target state is already met.')));this.field(card,t('Erwartete Zustände der Prüfentitäten (je Zeile)','Expected verification states (one per line)'),(r.verify_states||[]).join('\n'),v=>r.verify_states=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');}
      if(['read','sum','balance','dim_relative','timer_start'].includes(r.operation)){this.field(card,t('Einheit (optional)','Unit (optional)'),r.unit||'',v=>r.unit=v);this.field(card,t('Faktor','Factor'),r.factor??1,v=>r.factor=v,'number');this.field(card,t('Nachkommastellen','Decimals'),r.decimals??1,v=>r.decimals=v,'number');}
      if(['read','sum','balance'].includes(r.operation))this.field(card,t('Antwortvorlage (optional: {label}, {value}, {unit}, {timestamp})','Reply template (optional: {label}, {value}, {unit}, {timestamp})'),r.response_template||'',v=>r.response_template=v,'textarea');
      if(r.operation==='read')this.pick(card,t('Attribut','Attribute'),[['','State'],...['temperature','current_temperature','brightness','volume_level','humidity','battery_level','hvac_action','event_type'].map(x=>[x,x])],r.attribute||'',v=>r.attribute=v);
      if(['on','off','brightness','volume','temperature','dim_relative','media_play','media_pause','timer_start','timer_cancel','todo_add','routine'].includes(r.operation))this.field(card,t('Explizit erlaubte Befehle (je Zeile; {value} für Zahlen, {text} für Einträge)','Approved commands (one per line; {value} for numbers, {text} for items)'),(r.commands||[]).join('\n'),v=>r.commands=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      this.field(card,t('Maximales Zustandsalter in Sekunden (0 = aus)','Maximum state age in seconds (0 = off)'),r.max_age??0,v=>r.max_age=v,'number');
      this.field(card,t('Erlaubte HA-Benutzer-IDs (optional, je Zeile)','Allowed HA user IDs (optional, one per line)'),(r.users||[]).join('\n'),v=>r.users=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      card.append(this.button(t('Regel entfernen','Remove rule'),()=>{this.rules.splice(index,1);this.render();}));sec.append(card);
    }
    const save=this.button(t('Regeln speichern','Save rules'),async()=>{try{if(invalidExpert)throw Error(t('Ungültige JSON-Regeln','Invalid JSON rules'));save.disabled=true;await this._hass.callWS({type:'nova_assistant/save',rules:this.rules});status.textContent=t('Gespeichert','Saved');}catch(e){status.textContent=e.message||'Error';}finally{save.disabled=false;}});
    const exportBtn=this.button(t('Regeln exportieren','Export rules'),()=>{const blob=new Blob([JSON.stringify({version:1,rules:this.rules},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=this.node('a');a.href=url;a.download='nova-rules.json';a.click();URL.revokeObjectURL(url);});
    const importBtn=this.node('input');importBtn.type='file';importBtn.accept='.json,application/json';importBtn.onchange=async()=>{try{const f=importBtn.files[0];if(!f||f.size>200000)throw Error('Invalid file');const obj=JSON.parse(await f.text());if(obj.version!==1||!Array.isArray(obj.rules))throw Error('Invalid version');this.rules=obj.rules;this.render();}catch(e){status.textContent=e.message;}};
    sec.append(save,exportBtn,importBtn,status);this.root.append(sec);
    const test=this.node('section');test.append(this.node('h2',t('Testlabor – nur Simulation','Test lab – simulation only')));
    const input=this.node('textarea');input.placeholder=t('Eine Anfrage pro Zeile','One request per line');const model=this.node('input');model.placeholder=t('Optional: Modellname','Optional: model name');const output=this.node('pre');
    const run=this.button(t('Testreihe starten','Run tests'),async()=>{run.disabled=true;output.textContent='';try{for(const text of input.value.split('\n').map(s=>s.trim()).filter(Boolean).slice(0,20)){try{const result=await this._hass.callWS({type:'nova_assistant/test',text,...(model.value.trim()?{model:model.value.trim()}:{})});output.textContent+=text+'\n'+JSON.stringify(result,null,2)+'\n\n';}catch(e){output.textContent+=text+'\n'+(e.message||'Error')+'\n\n';}}}finally{run.disabled=false;}});
    const discover=this.button(t('Installierte Modelle laden','Discover installed models'),async()=>{try{const result=await this._hass.callWS({type:'nova_assistant/models'});const list=this.node('datalist');list.id='nova-model-list';for(const name of result.models){const opt=this.node('option');opt.value=name;list.append(opt);}test.querySelector('#nova-model-list')?.remove();test.append(list);model.setAttribute('list',list.id);modelB.setAttribute('list',list.id);output.textContent=result.models.join(', ');}catch(e){output.textContent=e.message||'Error';}});
    const modelB=this.node('input');modelB.placeholder=t('Zweites Modell für Vergleich','Second model for comparison');
    const expected=this.node('textarea');expected.placeholder=t('Erwartete Intent-IDs je Zeile, mehrere mit Komma; leer = nur Laufzeit','Expected intent IDs per line, comma-separated; blank = latency only');
    const results=[];
    const residency=this.node('pre');
    const inspect=this.button(t('Geladene Modelle / VRAM','Loaded models / VRAM'),async()=>{try{const r=await this._hass.callWS({type:'nova_assistant/running_models'});residency.textContent=JSON.stringify(r.models.map(m=>({model:m.name,MiB:m.size===undefined?null:Math.round(m.size/1048576),VRAM_MiB:m.size_vram===undefined?null:Math.round(m.size_vram/1048576),context:m.context_length})),null,2);}catch(e){residency.textContent=e.message||'Error';}});
    const unload=this.node('input');unload.type='checkbox';const unloadLabel=this.node('label',t('Nach jeder Testanfrage entladen (Kaltstartvergleich)','Unload after every test request (cold-start comparison)'));unloadLabel.append(unload);
    const compare=this.button(t('Modelle vergleichen','Compare models'),async()=>{
      const models=[model.value.trim()||this.data.options.router_model,modelB.value.trim()].filter(Boolean);
      const cases=input.value.split('\n').map((text,index)=>({text:text.trim(),expected:(expected.value.split('\n')[index]||'').split(',').map(s=>s.trim()).filter(Boolean)})).filter(c=>c.text).slice(0,20);
      if(!cases.length||models.length!==2||models[0]===models[1]){output.textContent=t('Zwei unterschiedliche Modelle und mindestens eine Anfrage wählen.','Choose two distinct models and at least one request.');return;}
      compare.disabled=true;run.disabled=true;results.length=0;output.textContent=t('Simulation läuft; beide Modelle können VRAM belegen.','Simulation running; both models may occupy VRAM.')+'\n';
      try{
        for(const m of models){
          for(const c of cases){
            const start=performance.now();
            try{
              const response=await this._hass.callWS({type:'nova_assistant/test',text:c.text,model:m,...(unload.checked?{keep_alive:0}:{})});
              const ids=response.plan.map(x=>x[0]);
              results.push({model:m,text:c.text,expected:c.expected,actual:ids,seconds:response.seconds,metrics:response.metrics||{},correct:c.expected.length?JSON.stringify(ids)===JSON.stringify(c.expected):null,error:null});
            }catch(e){results.push({model:m,text:c.text,expected:c.expected,actual:[],seconds:(performance.now()-start)/1000,correct:c.expected.length?false:null,error:e.code||'test_failed'});}
          }
          const rows=results.filter(r=>r.model===m),rated=rows.filter(r=>r.correct!==null),ok=rows.filter(r=>!r.error),avg=ok.length?ok.reduce((a,b)=>a+b.seconds,0)/ok.length:null;
          output.textContent+='\n'+m+': '+t('Korrekt','Correct')+' '+rated.filter(r=>r.correct).length+'/'+rated.length+' · '+t('Fehler','Errors')+' '+(rows.length-ok.length)+' · Ø '+(avg===null?'–':avg.toFixed(2)+' s')+'\n'+JSON.stringify(rows,null,2)+'\n';
        }
      }finally{compare.disabled=false;run.disabled=false;}
    });
    const report=this.button(t('Vergleich exportieren','Export comparison'),()=>{if(!results.length)return;const url=URL.createObjectURL(new Blob([JSON.stringify({version:1,simulation:true,results},null,2)],{type:'application/json'}));const a=this.node('a');a.href=url;a.download='nova-benchmark.json';a.click();URL.revokeObjectURL(url);});
    test.append(input,model,modelB,expected,discover,inspect,residency,unloadLabel,run,compare,report,output);this.root.append(test);
    const stats=this.node('section');stats.append(this.node('h2',t('Lokale Diagnose','Local diagnostics')));
    const records=this.data.stats||[];stats.append(this.node('p',records.length+' '+t('Aufrufe','requests')+(records.length?' · Ø '+(records.reduce((a,b)=>a+b.seconds,0)/records.length).toFixed(2)+' s':'')),this.button(t('Aktualisieren','Refresh'),()=>this.load()));stats.append(this.node('p',t('Aufbewahrung','Retention')+': '+this.data.options.diagnostic_days+' '+t('Tage','days')+' · '+t('Gesprächstexte','Conversation text')+': '+(this.data.options.diagnostic_text?t('an','on'):t('aus','off'))));
    const details=this.node('details');details.append(this.node('summary',t('Letzte Aufrufe','Recent calls')));for(const r of records.slice(-30).reverse())details.append(this.node('p',new Date(r.time*1000).toLocaleString()+' · '+r.seconds+' s · '+(r.success?'✓':'×')+' · '+r.routes.join(', ')+(r.utterance?' · '+r.utterance+' → '+r.reply:'')));stats.append(details);
    stats.append(this.button(t('Diagnose löschen','Clear diagnostics'),async()=>{if(!confirm(t('Lokale Nova-Diagnosedaten löschen?','Clear local Nova diagnostic data?')))return;try{await this._hass.callWS({type:'nova_assistant/clear_diagnostics'});await this.load();}catch(e){stats.append(this.node('p',e.message||'Error'));}}));this.root.append(stats);
    const info=this.node('section');info.append(this.node('h2',t('Modelle und Sicherheit','Models and safety')),this.node('p',t('Modelle und Berechtigungsmodus in den nativen Integrationseinstellungen ändern. Geräteaktionen sind standardmäßig aus und erfordern exakt erlaubte Befehle.','Change models and permissions in native integration options. Writes are off by default and require approved whole commands.')));const link=this.node('a',t('Integrationen öffnen','Open integrations'));link.href='/config/integrations';info.append(link);this.root.append(info);
  }
}
if(!customElements.get('nova-assistant-panel'))customElements.define('nova-assistant-panel',NovaAssistantPanel);
