class NovaAssistantPanel extends HTMLElement {
  set hass(v) { this._hass=v; if(!this.started && v){this.started=true;this.load();} }
  node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
  async load(){
    this.replaceChildren(this.node('p','Nova Assistant …'));
    try{this.data=await this._hass.callWS({type:'nova_assistant/get'});this.render();}
    catch(e){this.replaceChildren(this.node('p','Nova Assistant: '+(e.message||'Setup required')));}
  }
  render(){
    this.replaceChildren();const style=this.node('style');style.textContent=':host{display:block;color:var(--primary-text-color);padding:20px;max-width:980px;margin:auto} section{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:14px;padding:18px;margin:12px 0} label{display:block;margin:10px 0} input,select,textarea,button{font:inherit;padding:8px;margin:4px;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:6px;max-width:95%} textarea{width:96%;min-height:180px} button{cursor:pointer;color:var(--primary-color)} pre{white-space:pre-wrap;overflow-wrap:anywhere}';this.append(style);
    const de=(this._hass.language||'en').startsWith('de'), t=(a,b)=>de?a:b;
    this.append(this.node('h1','Nova Assistant'),this.node('p',t('Lokaler Intent-Router · Regelverwaltung und Testlabor','Local intent router · rules and test lab')));
    const rules=this.node('section');rules.append(this.node('h2',t('Intents','Intents')));
    const editor=this.node('textarea');editor.value=JSON.stringify(this.data.options.rules,null,2);rules.append(this.node('p',t('Regeln bearbeiten oder freigegebene Entitäten als Vorschläge hinzufügen. Speichern aktiviert die Regeln.','Edit rules or add exposed entities as suggestions. Save activates rules.')));
    const select=this.node('select');for(const e of this.data.entities.filter(e=>e.exposed||this.data.options.exposure==='nova')){const o=this.node('option',e.label+' · '+e.id);o.value=e.id;select.append(o);}
    const add=this.node('button',t('Lese-Intent hinzufügen','Add read intent'));add.onclick=()=>{try{const arr=JSON.parse(editor.value);const e=this.data.entities.find(x=>x.id===select.value);if(!e)return;let id=e.id.replace(/[^a-z0-9_]/g,'_').slice(0,42);let i=1;while(arr.some(r=>r.id===id))id=e.id.replace(/[^a-z0-9_]/g,'_').slice(0,40)+'_'+i++;arr.push({id,label:e.label,aliases:e.aliases.slice(0,12),operation:'read',entities:[e.id],decimals:1});editor.value=JSON.stringify(arr,null,2);}catch(e){status.textContent=e.message;}};
    const status=this.node('p');const save=this.node('button',t('Speichern','Save'));save.onclick=async()=>{try{save.disabled=true;await this._hass.callWS({type:'nova_assistant/save',rules:JSON.parse(editor.value)});status.textContent=t('Gespeichert','Saved');}catch(e){status.textContent=e.message||'Error';}finally{save.disabled=false;}};
    rules.append(select,add,editor,save,status);this.append(rules);
    const test=this.node('section');test.append(this.node('h2',t('Testlabor – nur Simulation','Test lab – simulation only')));
    const input=this.node('textarea');input.placeholder=t('Eine Anfrage pro Zeile','One request per line');input.style.minHeight='80px';const model=this.node('input');model.placeholder=t('Optional: installiertes Modell','Optional: installed model');
    const run=this.node('button',t('Testreihe starten','Run tests'));const output=this.node('pre');run.onclick=async()=>{run.disabled=true;output.textContent='';try{for(const text of input.value.split('\n').map(s=>s.trim()).filter(Boolean).slice(0,20)){try{const result=await this._hass.callWS({type:'nova_assistant/test',text,...(model.value.trim()?{model:model.value.trim()}:{})});output.textContent+=text+'\n'+JSON.stringify(result,null,2)+'\n\n';}catch(e){output.textContent+=text+'\n'+(e.message||'Error')+'\n\n';}}}finally{run.disabled=false;}};
    test.append(input,model,run,output);this.append(test);
    const info=this.node('section');info.append(this.node('h2',t('Modelle und Sicherheit','Models and safety')),this.node('p',t('Modelle, Zeitlimits und Berechtigungsmodus in den nativen Integrationseinstellungen ändern. Geräteaktionen sind standardmäßig aus.','Change models, timeouts and permissions in native integration options. Device actions are off by default.')));const link=this.node('a',t('Integrationen öffnen','Open integrations'));link.href='/config/integrations';info.append(link);this.append(info);
  }
}
if(!customElements.get('nova-assistant-panel'))customElements.define('nova-assistant-panel',NovaAssistantPanel);
