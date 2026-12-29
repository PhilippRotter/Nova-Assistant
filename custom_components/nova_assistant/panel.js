// Only timing and outcome fields leave this helper. No transcript retained.
function novaAudioTrace(events){
  const e=Array.isArray(events)?events:[],find=type=>e.find(x=>x.type===type);
  const start=find('stt-start'),end=find('stt-end'),err=find('error'),vadStart=find('stt-vad-start'),vadEnd=find('stt-vad-end');
  if(!start)return null;
  const elapsed=(a,b)=>{const x=Date.parse(a?.timestamp),y=Date.parse(b?.timestamp);return Number.isFinite(x)&&Number.isFinite(y)&&y>=x?(y-x)/1000:null;};
  const code=err?.data?.code;
  const outcome=end?'recognized':code==='stt-no-text-recognized'?'empty':typeof code==='string'&&code.includes('timeout')?'timeout':err?'error':'incomplete';
  return {outcome,hasVad:!!vadStart,durations:{STT:elapsed(start,end),VAD:elapsed(start,vadStart),Speech:elapsed(vadStart,vadEnd),AfterSpeech:elapsed(vadEnd,end),Nova:elapsed(find('intent-start'),find('intent-end')),TTS:elapsed(find('tts-start'),find('tts-end')),Total:elapsed(find('run-start'),find('run-end'))},sttObserved:elapsed(start,end||err)};
}
function novaAudioStats(rows){
  const durations={STT:[],VAD:[],Speech:[],AfterSpeech:[],Nova:[],TTS:[],Total:[]},counts={recognized:0,empty:0,timeout:0,error:0,incomplete:0};
  for(const row of rows){if(!row)continue;counts[row.outcome]++;for(const [k,v] of Object.entries(row.durations))if(Number.isFinite(v))durations[k].push(v);}
  const quantiles={};for(const [k,v] of Object.entries(durations)){if(!v.length)continue;v.sort((a,b)=>a-b);const q=p=>v[Math.ceil(p*v.length)-1];quantiles[k]={n:v.length,p50:q(.5),p95:q(.95)};}
  return {counts,quantiles,voice:Object.values(counts).reduce((a,b)=>a+b,0)};
}
class NovaAssistantPanel extends HTMLElement {
  constructor(){super();this.root=this.attachShadow({mode:'open'});this.tab='overview';this.ruleFilter='';this.openRules=new Set();}
  set hass(v){this._hass=v;if(!this.started&&v){this.started=true;this.load();}}
  node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
  button(text,fn){const b=this.node('button',text);b.onclick=fn;return b;}
  field(parent,label,value,fn,kind='text'){const l=this.node('label',label),i=this.node(kind==='textarea'?'textarea':'input');if(kind==='number')i.type='number';if(kind==='checkbox'){i.type='checkbox';i.checked=Boolean(value);}else i.value=value??'';i.onchange=()=>fn(kind==='checkbox'?i.checked:kind==='number'?Number(i.value):i.value);l.append(i);parent.append(l);return i;}
  pick(parent,label,choices,value,fn){const l=this.node('label',label),s=this.node('select');for(const [v,n] of choices){const o=this.node('option',n);o.value=v;s.append(o);}s.value=value;s.onchange=()=>fn(s.value);l.append(s);parent.append(l);return s;}
  async load(){
    this.root.replaceChildren(this.node('p','Nova Assistant …'));
    try{this.data=await this._hass.callWS({type:'nova_assistant/get'});this.rules=structuredClone(this.data.options.rules);this.library=await this._hass.callWS({type:'nova_assistant/profiles'});this.render();}
    catch(e){this.root.replaceChildren(this.node('p','Nova Assistant: '+(e.message||'Setup required')));}
  }
  semanticLightPage(t){
    const sec=this.node('section');sec.append(this.node('h2',t('Sprachverständnis · Licht','Language understanding · Lighting')));
    sec.append(this.node('p',t('Exakte Befehle bleiben unverändert. KI-Vorschläge nutzen ausschließlich Ihre freigegebenen Leuchten. Effekte und unsichere Vorschläge erfordern eine Bestätigung.','Exact commands are unchanged. AI proposals use only your approved lights. Effects and uncertain proposals require confirmation.')));
    let current=this.data.options.semantic_lighting||'shadow',savedHint=this.data.options.semantic_light_hint||'';
    const selector=this.pick(sec,t('KI-Lichtmodus','AI lighting mode'),[['off',t('Aus – nur exakte Befehle','Off – exact commands only')],['shadow',t('Simulation – keine KI-Geräteaktion','Shadow – no AI device action')],['active',t('Aktiv – geprüftes KI-Sprachverständnis','Active – validated AI interpretation')]],current,()=>{});
    selector.setAttribute('aria-label',t('KI-Lichtmodus','AI lighting mode'));
    const hint=this.field(sec,t('Optionale lokale Sprachhinweise (max. 600 Zeichen)','Optional local language guidance (max 600 characters)'),savedHint,()=>{},'textarea');hint.maxLength=600;
    const status=this.node('p');status.setAttribute('role','status');
    const save=this.button(t('Sprachmodus speichern','Save language mode'),async()=>{
      if(selector.value==='active'&&!confirm(t('KI-Lichtbefehle nach erfolgreicher Simulation aktivieren? Bestehende Gerätefreigaben bleiben unverändert.','Enable AI lighting after successful simulation? Existing device permissions remain unchanged.')))return;
      save.disabled=true;selector.disabled=true;hint.disabled=true;
      try{const draft=hint.value;const r=await this._hass.callWS({type:'nova_assistant/semantic_light_mode',mode:selector.value,expected_mode:current,hint:draft,expected_hint:savedHint,confirm:'SET_SEMANTIC_LIGHT_MODE'});current=r.mode;savedHint=draft;this.data.options.semantic_lighting=current;this.data.options.semantic_light_hint=savedHint;status.textContent=t('Gespeichert – kein HA-Neustart.','Saved – no HA restart.');}
      catch(e){status.textContent=t('Speichern fehlgeschlagen. Neu laden und prüfen.','Save failed. Refresh and review.');selector.value=current;}
      finally{save.disabled=false;selector.disabled=false;hint.disabled=false;}
    });sec.append(save,status);
    sec.append(this.node('h3',t('Satz- und Transkriptprüfung','Sentence and transcript check')));
    sec.append(this.node('p',t('Für einen Sprachtest den Sollsatz und den tatsächlich erkannten Text aus der Assist-Diagnose eintragen. Für freie Formulierungen ist die Wortfehlerrate kein Qualitätsmaß. Das Ergebnis wird nicht gespeichert und löst keine Geräteaktion aus.','For a voice test enter the intended sentence and actual transcript from Assist debug. Word error rate is not a quality measure for paraphrases. Results are not saved and no device is controlled.')));
    const reference=this.field(sec,t('Sollsatz (optional)','Intended sentence (optional)'),' ',()=>{},'textarea');reference.value='';reference.maxLength=240;
    const input=this.field(sec,t('Erkannter Satz oder Texteingabe','Recognized sentence or typed input'),'',()=>{},'textarea');input.maxLength=240;
    const result=this.node('pre');result.setAttribute('aria-live','polite');
    const run=this.button(t('Lichtbefehl simulieren','Simulate lighting command'),async()=>{
      if(!input.value.trim()&&!reference.value.trim()){result.textContent=t('Bitte einen Satz eingeben.','Enter a sentence.');return;}
      run.disabled=true;result.textContent=t('Prüfung läuft …','Checking …');
      try{const r=await this._hass.callWS({type:'nova_assistant/semantic_light_preview',text:input.value.trim(),...(reference.value.trim()?{reference:reference.value.trim()}:{})});
        const show=x=>x?.label?[x.label,x.operation,x.value,x.transition!=null?x.transition+' s':null].filter(v=>v!=null).join(' · '):x?.source||'—';
        const timing=x=>{const m=x?.metrics;if(!m)return '';const sec=n=>(n/1e9).toFixed(2)+' s';return (m.variant?m.variant+' · ':'')+[[t('Modell gesamt','Model total'),m.total_duration],[t('API gesamt','API total'),m.api_duration],[t('API-Overhead','API overhead'),m.overhead_duration],[t('Laden','Loading'),m.load_duration],[t('Prompt','Prompt'),m.prompt_eval_duration],[t('Generierung','Generation'),m.eval_duration]].filter(([k,v])=>v!=null).map(([k,v])=>k+': '+sec(v)).concat(m.eval_count!=null?[t('Ausgabe-Tokens','Output tokens')+': '+m.eval_count]:[]).join(' · ');};
        if(r.reference){const reason={no_transcript:t('Keine Sprache erkannt: Audio/STT prüfen','No transcript: check audio/STT'),same_intent:t('Gleiche Bedeutung','Same intent'),reference_unresolved:t('Sollsatz nicht auflösbar: Routing prüfen','Reference could not resolve: check routing'),transcript_changes_intent:t('Abweichende Zuordnung: Wortlaut und Routing prüfen','Different interpretation: check wording and routing'),router_difference:t('Unterschied im Routing','Router difference'),router_timeout:t('KI-Zeitüberschreitung: Modelllaufzeit prüfen','AI timeout: check model latency'),router_unresolved:t('Keine eindeutige Zuordnung: Routing prüfen','No unambiguous interpretation: check routing')};
          result.textContent=[reason[r.finding]||r.finding,t('Wortfehlerrate','Word error rate')+': '+Math.round(r.word_error_rate*100)+' %',t('Soll','Intended')+': '+show(r.reference),t('Erkannt','Recognized')+': '+show(r.observed),r.seconds+' s',timing(r.observed)].filter(Boolean).join('\n');
        }else{result.textContent=[show(r),r.source,t('Keine Aktion ausgeführt','No action performed'),r.already_satisfied?t('Zielzustand bereits erreicht','Target already satisfied'):r.needs_readback?t('Bestätigung erforderlich','Confirmation required'):t('Keine Bestätigung erforderlich','No confirmation required'),r.seconds!=null?r.seconds+' s':'',timing(r)].filter(Boolean).join('\n');}}
      catch(e){result.textContent=t('Simulation fehlgeschlagen.','Simulation failed.');}finally{run.disabled=false;}
    });sec.append(run,result);
    sec.append(this.node('h3',t('KI-Laufzeittest','AI latency test')),this.node('p',t('Feste Beispielsätze ohne echte Geräte. Ziel: korrekte Zuordnung in höchstens 3 Sekunden. Mit dem vollständigen Schema vergleichen, um die Beschleunigung zu messen.','Fixed synthetic sentences without real devices. Target: correct classification within 3 seconds. Compare with the full schema to measure speedup.')));
    const cases=[['on',t('Einschalten','Switch on')],['off',t('Ausschalten','Switch off')],['brightness',t('Helligkeit','Brightness')],['relative',t('Relativ dimmen','Relative dimming')],['kelvin',t('Farbtemperatur','Color temperature')],['color',t('Farbe','Color')],['effect',t('Effekt','Effect')],['combined',t('Kombination','Combined')],['brightness_symbol',t('Helligkeit mit %-Zeichen','Brightness with % sign')],['color_direct',t('Farbe – freie Form','Color – free form')],['effect_plural',t('Effekt – freie Form','Effect – free form')],['combined_kelvin',t('Helligkeit und Kelvin','Brightness and Kelvin')],['on_settings',t('Einschalten mit Werten','Switch on with settings')],['cycle',t('Farben wechseln','Cycle colors')],['cycle_stop',t('Farbwechsel stoppen','Stop color cycle')],['brightness_60',t('Helligkeit 60 %','Brightness 60%')],
      ['kelvin_grouped','3.000 Kelvin'],['kelvin_split',t('Getrennte Zahlwörter','Split number words')],['combined_clause',t('Kombination mit Pronomen','Combined with pronoun')],
      ['warm_white',t('Warmweiß','Warm white')],['neutral_white',t('Neutralweiß','Neutral white')],['cool_white',t('Kaltweiß','Cool white')],['transition',t('Übergang','Transition')],['rgb','RGB'],['rgbw','RGBW'],['rgbww','RGBWW'],['power_transition',t('Ausschalten mit Übergang','Switch off with transition')],['color_change',t('Farbe gezielt wechseln','Change to specific color')],
      ['negative_negation',t('Negation','Negation')],['negative_other_target',t('Mehrere Ziele','Multiple targets')],['negative_conflicting',t('Widersprüchliche Farben','Conflicting colors')],['negative_decimal',t('Dezimalwert','Decimal value')],['negative_delay',t('Verzögerte Aktion','Delayed action')],['negative_wrong_rgb',t('Unvollständige RGB-Werte','Incomplete RGB values')],['negative_join',t('Widersprüchliche Teilbefehle','Conflicting clauses')],['negative_effect',t('Unbekannter Effekt','Unknown effect')]];
    const sample=this.pick(sec,t('Testfall','Test case'),cases,'on',()=>{});
    const variant=this.pick(sec,t('Modell-Schema','Model schema'),[['auto',t('Optimiert (automatisch)','Optimized (automatic)')],['full',t('Vollständig (Vergleich)','Full (comparison)')]],'auto',()=>{});
    const benchResult=this.node('pre');benchResult.setAttribute('aria-live','polite');
    const benchRun=this.button(t('KI-Laufzeittest starten','Start AI latency test'),async()=>{
      benchRun.disabled=true;batchRun.disabled=true;languageRun.disabled=true;sample.disabled=true;variant.disabled=true;benchResult.textContent=t('Prüfung läuft …','Checking …');
      try{const r=await this._hass.callWS({type:'nova_assistant/light_benchmark',case:sample.value,variant:variant.value});
        const states={correct_rejection:t('Korrekt abgelehnt','Correctly rejected'),correct:t('Korrekt','Correct'),incorrect:t('Abweichend','Incorrect'),rejected:t('Abgelehnt','Rejected'),unresolved:t('Nicht auflösbar','Unresolved'),timeout:t('Zeitüberschreitung','Timeout'),busy:t('Test läuft bereits','Test already running')};
        const m=r.metrics||{},times=[['API',m.api_duration],['Laden / Load',m.load_duration],['Prompt',m.prompt_eval_duration],['Generierung / Generation',m.eval_duration],['API-Overhead',m.overhead_duration]].filter(([k,v])=>v!=null).map(([k,v])=>k+': '+(v/1e9).toFixed(2)+' s');
        benchResult.textContent=[states[r.status]||r.status,r.variant,r.seconds!=null?r.seconds+' s':'',r.within_target?t('3-Sekunden-Ziel erreicht','3-second target met'):'',r.expected?t('Soll / Ist','Expected / actual')+': '+r.expected+(r.expected_value!=null?' '+r.expected_value:'')+' / '+(r.observed||'—')+(r.observed_value!=null?' '+r.observed_value:''):'',...times,m.eval_count!=null?t('Ausgabe-Tokens','Output tokens')+': '+m.eval_count:''].filter(Boolean).join('\n');
      }catch(e){benchResult.textContent=t('Laufzeittest fehlgeschlagen.','Latency test failed.');}finally{benchRun.disabled=false;batchRun.disabled=false;languageRun.disabled=false;sample.disabled=false;variant.disabled=false;}
    });
    let stopBatch=false;
    const batchOutput=this.node('pre');batchOutput.setAttribute('aria-live','polite');
    const cancelBatch=this.button(t('Nach aktuellem Test stoppen','Stop after current test'),()=>{stopBatch=true;cancelBatch.disabled=true;});cancelBatch.disabled=true;
    const batchRun=this.button(t('Alle Licht-Testfälle prüfen','Check all lighting cases'),async()=>{
      stopBatch=false;benchRun.disabled=true;batchRun.disabled=true;languageRun.disabled=true;cancelBatch.disabled=false;sample.disabled=true;variant.disabled=true;
      const results=[],selectedVariant=variant.value;
      const report=()=>{
        const valid=results.filter(r=>!r.case.startsWith('negative_')),negative=results.filter(r=>r.case.startsWith('negative_'));
        const ok=valid.filter(r=>r.status==='correct'),rejected=negative.filter(r=>r.status==='correct_rejection'),fast=ok.filter(r=>r.within_target);
        const durations=ok.map(r=>r.seconds).filter(Number.isFinite).sort((a,b)=>a-b);
        const percentile=p=>durations.length?durations[Math.ceil(p*durations.length)-1].toFixed(2)+' s':'—';
        const names={correct:t('Korrekt','Correct'),correct_rejection:t('Korrekt abgelehnt','Correctly rejected'),timeout:t('Zeitüberschreitung','Timeout'),rejected:t('Abgelehnt','Rejected'),incorrect:t('Abweichend','Incorrect'),unresolved:t('Nicht auflösbar','Unresolved'),busy:t('Belegt','Busy'),error:t('Fehler','Error')};
        batchOutput.textContent=[results.length+'/'+cases.length+' · '+(stopBatch?t('Abgebrochen','Stopped'):results.length===cases.length?t('Abgeschlossen','Complete'):t('Läuft','Running')),
          t('Gültige Befehle korrekt','Valid commands correct')+': '+ok.length+'/'+valid.length,t('Negative Fälle sicher abgelehnt','Negative cases safely rejected')+': '+rejected.length+'/'+negative.length,t('Korrekt innerhalb 3 s','Correct within 3 s')+': '+fast.length+'/'+valid.length,
          'p50 / p95: '+percentile(.5)+' / '+percentile(.95),'',...results.map(r=>(cases.find(([id])=>id===r.case)?.[1]||r.case)+' · '+(names[r.status]||r.status)+(Number.isFinite(r.seconds)?' · '+r.seconds+' s':''))].join('\n');
      };
      try{report();for(const [id] of cases){
        if(stopBatch||!sec.isConnected){stopBatch=true;break;}
        try{results.push(await this._hass.callWS({type:'nova_assistant/light_benchmark',case:id,variant:selectedVariant}));}
        catch(e){results.push({case:id,status:'error'});}
        report();
      }}finally{report();benchRun.disabled=false;batchRun.disabled=false;languageRun.disabled=false;cancelBatch.disabled=true;sample.disabled=false;variant.disabled=false;}
    });
    sec.append(benchRun,benchResult,batchRun,cancelBatch,batchOutput);
    sec.append(this.node('h3',t('Allgemeines Sprachverständnis','General language understanding')),this.node('p',t('Feste domänenübergreifende Sätze zu Messwerten, Verlauf, Kontext, Bestätigung und Ablehnung. Keine echten Geräte oder Daten.','Fixed cross-domain probes for measurements, history, context, confirmation and rejection. No real devices or data.')));
    const langCases=['read_polite','read_order','read_pressure','context_topic','context_room','context_history','light_percent','light_question','confirmation','negative_read','negative_history','negative_context','negative_target','negative_confirmation'];
    const langOutput=this.node('pre');langOutput.setAttribute('aria-live','polite');let stopLang=false;
    const stopLanguage=this.button(t('Sprachtest stoppen','Stop language test'),()=>{stopLang=true;stopLanguage.disabled=true;});stopLanguage.disabled=true;
    const languageRun=this.button(t('Allgemeine Sprachtests starten','Run general language tests'),async()=>{
      languageRun.disabled=true;stopLanguage.disabled=false;stopLang=false;batchRun.disabled=true;benchRun.disabled=true;const rows=[];
      const report=()=>{const ok=rows.filter(r=>r.status==='correct'||r.status==='correct_rejection').length;const tested=rows.filter(r=>r.model&&r.status==='correct');langOutput.textContent=[rows.length+'/'+langCases.length+' · '+ok+' '+t('korrekt','correct')+' · '+(stopLang?t('Abgebrochen','Stopped'):rows.length===langCases.length?t('Abgeschlossen','Complete'):t('Läuft','Running')),t('KI-Fälle innerhalb 3 s','Model cases within 3 s')+': '+tested.filter(r=>r.within_target).length+'/'+rows.filter(r=>r.model).length,'',...rows.map(r=>r.case+' · '+r.status+(r.model?' · KI':'')+(Number.isFinite(r.seconds)?' · '+r.seconds+' s':''))].join('\n');};
      try{report();for(const id of langCases){if(stopLang||!sec.isConnected){stopLang=true;break;}try{rows.push(await this._hass.callWS({type:'nova_assistant/language_benchmark',case:id}));}catch(e){rows.push({case:id,status:'error'});}report();}}finally{report();languageRun.disabled=false;stopLanguage.disabled=true;batchRun.disabled=false;benchRun.disabled=false;}
    });sec.append(languageRun,stopLanguage,langOutput);
    sec.append(this.node('h3',t('Audiokette (Assist)','Audio pipeline (Assist)')),
      this.node('p',t('Prüft die letzten bis zu 10 lokal vorhandenen Assist-Traces der Nova-Pipeline. Sprachaufnahme/STT, Befehlsinterpretation und Sprachausgabe werden getrennt angezeigt. Keine Transkripte oder Audiodaten gespeichert oder an ein Modell gesendet.','Checks up to 10 existing local Assist traces for the Nova pipeline. Audio/STT, interpretation and speech output are separated. No transcripts or audio stored or sent to a model.')));
    const audioOutput=this.node('div');audioOutput.setAttribute('aria-live','polite');
    const audioRun=this.button(t('Audiokette prüfen','Check audio pipeline'),async()=>{
      audioRun.disabled=true;audioOutput.replaceChildren(this.node('p',t('Assist-Diagnose wird gelesen …','Reading Assist diagnostics …')));
      try{
        const list=await this._hass.callWS({type:'assist_pipeline/pipeline/list'});
        const pipelines=(list.pipelines||[]).filter(p=>typeof p.conversation_engine==='string' && (p.conversation_engine==='conversation.nova_assistant'||p.conversation_engine.startsWith('conversation.nova_assistant_')));
        audioOutput.replaceChildren();
        if(!pipelines.length){audioOutput.append(this.node('p',t('Keine Nova-Assist-Pipeline gefunden.','No Nova Assist pipeline found.')));return;}
        for(const p of pipelines.slice(0,4)){
          const data=await this._hass.callWS({type:'assist_pipeline/pipeline_debug/list',pipeline_id:p.id});
          audioOutput.append(this.node('h4',p.name),this.node('p',t('STT-Sprache','STT language')+': '+(p.stt_language||'—')+' · '+(p.stt_engine||'—')));
          const items=(data.pipeline_runs||[]).slice().sort((a,b)=>Date.parse(b.timestamp)-Date.parse(a.timestamp)).slice(0,10);
          let unavailable=0;const rows=[];
          for(const run of items){
            let r;try{r=await this._hass.callWS({type:'assist_pipeline/pipeline_debug/get',pipeline_id:p.id,pipeline_run_id:run.pipeline_run_id});}catch(e){unavailable++;continue;}
            const row=novaAudioTrace(r.events);if(!row)continue;rows.push(row);
            const names={recognized:t('Text erkannt','Text recognized'),empty:t('Kein Text erkannt','No text recognized'),timeout:t('Zeitüberschreitung','Timeout'),error:t('Fehler','Error'),incomplete:t('Unvollständig','Incomplete')};
            const dt=v=>v===null?'—':v.toFixed(2)+' s';
            audioOutput.append(this.node('p',new Date(run.timestamp).toLocaleString()+' · '+names[row.outcome]+' · STT '+dt(row.sttObserved)+' · '+t('Nach Sprechende','After speech')+' '+dt(row.durations.AfterSpeech)+' · Nova '+dt(row.durations.Nova)+' · TTS '+dt(row.durations.TTS)));
          }
          const stats=novaAudioStats(rows),c=stats.counts;
          audioOutput.append(this.node('p',t('Sprachläufe','Voice runs')+': '+stats.voice+' · '+t('Text erkannt','Recognized')+': '+c.recognized+' · '+t('Kein Text','No text')+': '+c.empty+' · '+t('STT-Zeitüberschreitung','STT timeout')+': '+c.timeout));
          if(c.incomplete||c.error)audioOutput.append(this.node('p',t('Unvollständig / sonstige Fehler','Incomplete / other errors')+': '+c.incomplete+' / '+c.error));
          if(unavailable)audioOutput.append(this.node('p',t('Nicht lesbare Traces','Unavailable traces')+': '+unavailable));
          for(const [key,q] of Object.entries(stats.quantiles))audioOutput.append(this.node('p',key+' · n='+q.n+' · p50 '+q.p50.toFixed(2)+' s · p95 '+q.p95.toFixed(2)+' s'));
        }
      }catch(e){audioOutput.append(this.node('p',t('Assist-Diagnose nicht verfügbar. Prüfe die native Assist-Diagnose.','Assist debug unavailable. Check native Assist diagnostics.')));}
      finally{audioRun.disabled=false;}
    });sec.append(audioRun,audioOutput);
    sec.append(this.node('h3',t('Spracherkennung: A/B-Vergleich','Speech recognition: A/B comparison')),
      this.node('p',t('Zwei Messreihen mit denselben sechs gesprochenen Sätzen, demselben Mikrofon und nur einer geänderten STT-Einstellung. Verwende harmlose Leseabfragen. Die Messung schaltet keine Geräte; Assist selbst bleibt wie konfiguriert. Nur flüchtige Messwerte im Browser, keine Audio- oder Transkriptspeicherung.','Two runs with the same six spoken sentences and microphone, change only one STT setting. Use harmless read queries. The measurement controls no devices; Assist itself remains as configured. Only transient browser metrics, no audio or transcript storage.')));
    const ab=this._audioAB??(this._audioAB={A:null,B:null,active:null});
    const pickGroup=this.pick(sec,t('Messreihe','Series'),[['A',t('A – Ausgangskonfiguration','A – baseline')],['B',t('B – Alternative','B – alternative')]],'A',()=>{});
    const pipe=this.pick(sec,t('Nova-Pipeline','Nova pipeline'),[['',t('Pipelines laden','Load pipelines')]],'',()=>{});
    pickGroup.setAttribute('aria-label',t('Messreihe','Series'));
    pipe.setAttribute('aria-label',t('Nova-Pipeline','Nova pipeline'));
    const abOutput=this.node('pre');abOutput.setAttribute('aria-live','polite');
    const config=this.field(sec,t('STT-Einstellung (lokale Notiz, optional)','STT setting (local note, optional)'),' ',()=>{});config.value='';config.maxLength=80;
    const correct=this.field(sec,t('Korrekt verstandene Sätze (0–6, optional)','Correctly understood sentences (0–6, optional)'),' ',()=>{});correct.value='';correct.maxLength=1;
    const abReport=()=>{
      const lines=[];
      for(const group of ['A','B']){const r=ab[group];if(!r)continue;const c=r.stats.counts,q=r.stats.quantiles;
        lines.push(group+' · '+r.label+' · '+r.stats.voice+'/6 '+t('Sprachläufe','Voice runs')+' · '+c.recognized+' '+t('Text erkannt','recognized')+' · '+(r.correct===null?'—':r.correct+'/6')+' '+t('inhaltlich korrekt','semantically correct'));
        lines.push(t('Fehlend/unvollständig/Fehler','Missing/incomplete/errors')+': '+Math.max(0,6-r.stats.voice)+' / '+c.incomplete+' / '+(c.error+c.timeout+c.empty)+' · '+t('nicht lesbar','unavailable')+': '+r.unavailable);
        for(const [key,v] of Object.entries(q))lines.push(key+' · n='+v.n+' · p50 '+v.p50.toFixed(2)+' s · p95 '+v.p95.toFixed(2)+' s');
      }
      if(ab.A&&ab.B){const same=ab.A.pipeline===ab.B.pipeline&&ab.A.engine===ab.B.engine&&ab.A.language===ab.B.language;
        if(!same||[ab.A,ab.B].some(r=>r.stats.voice!==6||r.unavailable||r.correct===null))lines.push(t('Nicht direkt vergleichbar: Pipeline, sechs Sprachläufe und manuelle Korrektheitsbewertung prüfen.','Not directly comparable: check pipeline, six voice runs and manual correctness rating.'));
        else if(ab.A.stats.quantiles.STT&&ab.B.stats.quantiles.STT)lines.push(t('Differenz STT-p50 B−A (nur erkannter Text)','STT p50 difference B−A (recognized text only)')+': '+(ab.B.stats.quantiles.STT.p50-ab.A.stats.quantiles.STT.p50).toFixed(2)+' s');
      }
      abOutput.textContent=lines.join('\n')||t('Noch keine Messreihe.','No series yet.');
    };
    let pipelines=[];
    const getPipelines=async()=>{const list=await this._hass.callWS({type:'assist_pipeline/pipeline/list'});pipelines=(list.pipelines||[]).filter(p=>/^conversation\.nova_assistant(?:_|$)/.test(p.conversation_engine||''));
      const prev=ab.active?.pipeline||pipe.value;pipe.replaceChildren();for(const p of pipelines){const o=this.node('option',p.name);o.value=p.id;pipe.append(o);}if(pipelines.some(p=>p.id===prev))pipe.value=prev;};
    const listRuns=async id=>{const r=await this._hass.callWS({type:'assist_pipeline/pipeline_debug/list',pipeline_id:id});return (r.pipeline_runs||[]).slice().sort((a,b)=>Date.parse(b.timestamp)-Date.parse(a.timestamp)).slice(0,10);};
    const lock=busy=>{startAB.disabled=busy||!!ab.active;finishAB.disabled=busy||!ab.active;resetAB.disabled=busy;loadAB.disabled=busy||!!ab.active;pipe.disabled=busy||!!ab.active;pickGroup.disabled=busy||!!ab.active;config.disabled=busy||!!ab.active;};
    const abStatus=this.node('p');abStatus.setAttribute('role','status');
    const loadAB=this.button(t('Nova-Pipelines laden','Load Nova pipelines'),async()=>{lock(true);try{await getPipelines();abStatus.textContent=pipelines.length?'':t('Keine Pipeline gefunden.','No pipeline found.');}catch(e){abStatus.textContent=t('Laden fehlgeschlagen.','Load failed.');}finally{lock(false);}});
    const startAB=this.button(t('Messreihe starten','Start series'),async()=>{lock(true);try{
      if(!pipelines.length)await getPipelines();
      const p=pipelines.find(x=>x.id===pipe.value);if(!p)throw Error('pipeline');
      const group=pickGroup.value;if(group==='B'&&!ab.A){abStatus.textContent=t('Zuerst Messreihe A abschließen.','Complete series A first.');return;}
      if(ab[group]&&!confirm(t('Vorherige Messreihe ersetzen?','Replace previous series?')))return;
      ab.active={group,pipeline:p.id,engine:p.stt_engine,language:p.stt_language,label:config.value.trim()||group,prior:new Set((await listRuns(p.id)).map(x=>x.pipeline_run_id))};
      if(group==='A'){ab.A=null;ab.B=null;}else ab.B=null;
      correct.value='';abStatus.textContent=t('Jetzt sechs Leseabfragen sprechen, danach Messreihe abschließen.','Speak six read queries, then finish the series.');abReport();
    }catch(e){abStatus.textContent=t('Messreihe konnte nicht gestartet werden.','Could not start series.');}finally{lock(false);}});
    const finishAB=this.button(t('Messreihe abschließen','Finish series'),async()=>{lock(true);try{
      const a=ab.active;if(!a)return;
      const n=correct.value.trim()===''?null:Number(correct.value);if(n!==null&&(!Number.isInteger(n)||n<0||n>6)){abStatus.textContent=t('Bitte eine Zahl von 0 bis 6 eingeben.','Enter a number from 0 to 6.');return;}
      const fresh=(await listRuns(a.pipeline)).filter(x=>!a.prior.has(x.pipeline_run_id));
      if(fresh.length!==6){abStatus.textContent=t('Genau sechs neue Assist-Läufe erforderlich; gefunden: ','Exactly six new Assist runs required; found: ')+fresh.length;return;}
      let unavailable=0;const rows=[];for(const run of fresh){try{const r=await this._hass.callWS({type:'assist_pipeline/pipeline_debug/get',pipeline_id:a.pipeline,pipeline_run_id:run.pipeline_run_id});const row=novaAudioTrace(r.events);if(row)rows.push(row);}catch(e){unavailable++;}}
      ab[a.group]={pipeline:a.pipeline,engine:a.engine,language:a.language,label:a.label,stats:novaAudioStats(rows),correct:n,unavailable};
      ab.active=null;abReport();abStatus.textContent=t('Messreihe abgeschlossen.','Series complete.');
    }catch(e){abStatus.textContent=t('Messreihe konnte nicht gelesen werden.','Could not read series.');}finally{lock(false);}});
    const resetAB=this.button(t('Messreihen verwerfen','Discard series'),()=>{ab.A=null;ab.B=null;ab.active=null;abReport();abStatus.textContent='';lock(false);});
    sec.append(loadAB,startAB,finishAB,resetAB,abStatus,abOutput);abReport();lock(false);
    return sec;
  }
  lightSettingsPage(t){
    const sec=this.node('section');sec.append(this.node('h2',t('Lichtsteuerung','Light control')));
    const note=this.node('p',t('Reguläre Lichtbefehle nur für explizit ausgewählte Benutzer, Geräte und Funktionen. Bestätigung ist standardmäßig aktiv. Effekte bleiben bestätigungspflichtig. Keine allgemeine Gerätesteuerung.','Regular light commands only for explicitly selected users, devices and functions. Confirmation is enabled by default. Effects always require confirmation. No general device control.'));note.className='notice';sec.append(note);
    const status=this.node('p');status.setAttribute('role','status');
    const rows=this.node('div'),actions=this.node('div');actions.className='actions';
    let snapshot=null,selected={},busy=false,dirty=false,subject=null;
    const names={on:t('Einschalten','On'),off:t('Ausschalten','Off'),toggle:t('Umschalten','Toggle'),
      brightness:t('Helligkeit','Brightness'),brightness_step:t('Relativ dimmen','Relative dimming'),
      kelvin:t('Farbtemperatur','Color temperature'),color:t('Farbnamen','Named colors'),rgb:'RGB',
      effect:t('Effekte','Effects'),transition:t('Übergänge','Transitions'),rgbw:'RGBW',rgbww:'RGBWW'};
    const userSelect=this.pick(sec,t('Benutzer','User'),[['','—']],'',v=>{if(dirty||busy){userSelect.value=subject||'';status.textContent=t('Erst Änderungen speichern oder neu laden.','Save or reload changes first.');return;}subject=v;run(load);});
    const confirmation=this.field(sec,t('Bestätigung für normale Lichtbefehle erforderlich','Require confirmation for ordinary light commands'),true,()=>{dirty=true;ack.checked=false;refresh();},'checkbox');
    const ack=this.field(sec,t('Ich genehmige ausschließlich die unten ausgewählten Lichtfunktionen.','I approve only the selected light functions.'),false,()=>refresh(),'checkbox');
    const refresh=()=>{save.disabled=busy||!snapshot||!dirty||!ack.checked;reload.disabled=busy;userSelect.disabled=busy;confirmation.disabled=busy;};
    const run=async fn=>{if(busy)return;busy=true;refresh();try{await fn();}catch(e){status.textContent=t('Abgelehnt: ','Rejected: ')+(e.message||String(e));}finally{busy=false;refresh();}};
    const load=async()=>{snapshot=await this._hass.callWS({type:'nova_assistant/light_inventory',...(subject?{user_id:subject}:{})});
      subject=snapshot.user_id;userSelect.replaceChildren();for(const user of snapshot.users||[]){const o=this.node('option',user.name);o.value=user.id;userSelect.append(o);}userSelect.value=subject;confirmation.checked=snapshot.confirmation_required!==false;
      selected=structuredClone(snapshot.targets||{});dirty=false;ack.checked=false;draw();
      status.textContent=snapshot.enabled?t('Reguläres Lichtprofil aktiv.','Regular light profile enabled.'):t('Reguläres Lichtprofil deaktiviert.','Regular light profile disabled.');};
    const reload=this.button(t('Lichtfreigaben laden','Load light permissions'),()=>run(load));
    const save=this.button(t('Auswahl speichern / widerrufen','Save / revoke selection'),()=>run(async()=>{
      if(!snapshot||!ack.checked||snapshot.user_id!==subject)return;
      const targets={};for(const [id,ops] of Object.entries(selected))if(ops.length)targets[id]=[...ops].sort();
      await this._hass.callWS({type:'nova_assistant/light_regular_save',targets,user_id:subject,confirmation_required:confirmation.checked,expected_active:snapshot.catalog_sha256,
        expected_policy:snapshot.policy_sha256,confirm:'SAVE_EXPLICIT_LIGHT_PROFILE'});
      await load();status.textContent=t('Lichtprofil gespeichert. Keine Geräteaktion ausgeführt.','Light profile saved. No device action executed.');
    }));
    const clear=this.button(t('Auswahl leeren','Clear selection'),()=>{if(!snapshot||busy)return;selected={};dirty=true;ack.checked=false;draw();refresh();});
    actions.append(reload,clear,save);sec.append(actions,status,rows);refresh();
    const draw=()=>{
      rows.replaceChildren();
      for(const row of snapshot.rows||[]){
        const d=this.node('details'),head=this.node('summary',row.label+' · '+row.state+' · '+row.platform);d.append(head);
        d.append(this.node('p',row.entity_id+(row.members?.length?' · '+row.members.length+' '+t('Leuchten','lights'):'')));
        if(row.kelvin)d.append(this.node('p',t('Farbtemperatur','Color temperature')+': '+row.kelvin.join('–')+' K'));
        if(row.effects?.length)d.append(this.node('p',t('Verfügbare Effekte','Available effects')+': '+row.effects.join(', ')));
        if(row.wrapper){
          d.append(this.node('p',t('Relaisquelle','Relay source')+': '+row.wrapper.source+' · '+(row.wrapper.approved?t('gebunden','bound'):t('nicht gebunden','not bound'))));
          const relayAck=this.field(d,t('Diese genaue Relaisquelle bestätigen','Confirm this exact relay source'),false,()=>{},'checkbox');
          d.append(this.button(row.wrapper.approved?t('Relaisbindung widerrufen','Revoke relay binding'):t('Relaisbindung speichern','Save relay binding'),()=>run(async()=>{
            if(!relayAck.checked)throw Error(t('Relaisquelle zuerst bestätigen.','Confirm relay source first.'));
            if(dirty)throw Error(t('Erst die Lichtauswahl speichern oder neu laden.','Save or reload light selection first.'));
            const p=await this._hass.callWS({type:'nova_assistant/light_wrapper_preview',entity_id:row.entity_id});
            if(p.sha256!==row.wrapper.sha256||p.binding_sha256!==row.wrapper.binding_sha256||p.catalog_sha256!==snapshot.catalog_sha256)throw Error(t('Relaisprüfung geändert. Neu laden.','Relay review changed. Reload.'));
            if(p.approved)await this._hass.callWS({type:'nova_assistant/light_wrapper_revoke',entity_id:row.entity_id,expected_active:p.catalog_sha256,expected_binding:p.binding_sha256,confirm:'REVOKE_LIGHT_RELAY'});
            else await this._hass.callWS({type:'nova_assistant/light_wrapper_save',entity_id:row.entity_id,expected_active:p.catalog_sha256,expected_review:p.sha256,expected_binding:p.binding_sha256,confirm:'BIND_EXPLICIT_LIGHT_RELAY'});
            await load();
          })));
        }
        const current=selected[row.entity_id]||[];
        if(!row.operations?.length)d.append(this.node('p',t('Derzeit keine regulären Funktionen freigebbar.','No regular functions currently eligible.')));
        for(const op of new Set([...(row.operations||[]),...current])){
          const available=row.operations.includes(op);
          const input=this.field(d,(names[op]||op)+(available?'':' · '+t('derzeit nicht verfügbar','currently unavailable')),current.includes(op),v=>{
            const set=new Set(selected[row.entity_id]||[]);
            if(v&&!available){input.checked=false;return;}
            if(v)set.add(op);else set.delete(op);
            selected[row.entity_id]=[...set];dirty=true;ack.checked=false;refresh();
          },'checkbox');
        }
        rows.append(d);
      }
      const shown=new Set((snapshot.rows||[]).map(r=>r.entity_id));
      for(const [id,ops] of Object.entries(selected))if(!shown.has(id)&&ops.length){
        const p=this.node('p',id+' · '+t('nicht mehr verfügbar','no longer available')+' ');
        p.append(this.button(t('Aus Auswahl entfernen','Remove from selection'),()=>{delete selected[id];dirty=true;ack.checked=false;draw();refresh();}));rows.append(p);
      }
    };
    return sec;
  }
  approvalPage(t){
    const sec=this.node('section');
    sec.append(this.node('h2',t('Lokaler Freigabekatalog','Local approval catalog')));
    const note=this.node('p',t('Entwurf: Import, Prüfung und Speicherung aktivieren keine Berechtigungen. Die produktiven Intents bleiben unverändert.','Draft: import, review and storage do not activate permissions. Live intents remain unchanged.'));
    note.className='notice';sec.append(note);
    let revision=null,loaded=false,saved=null,review=null,busy=false;
    const status=this.node('p'),output=this.node('pre');output.hidden=true;
    status.setAttribute('role','status');
    const file=this.node('input');file.type='file';file.accept='.json,application/json';
    const fileLabel=this.node('label',t('Private JSON-Datei','Private JSON file'));fileLabel.append(file);
    const editor=this.field(sec,t('Freigabekatalog (JSON-Entwurf)','Approval catalog (JSON draft)'),'',
      ()=>invalidate(),'textarea');editor.style.minHeight='180px';
    editor.spellcheck=false;editor.maxLength=4000000;
    sec.insertBefore(fileLabel,editor.parentElement);
    const entries=this.node('details');
    entries.append(this.node('summary',t('Entitäten einzeln bearbeiten','Edit individual entities')));
    const filter=this.field(entries,t('Entitäten oder Räume filtern','Filter entities or rooms'),'',()=>{});
    const rows=this.node('div'),pageInfo=this.node('p');pageInfo.className='muted';
    let page=0;
    const pager=this.node('div');pager.className='actions';
    const prev=this.button(t('Zurück','Previous'),()=>{page=Math.max(0,page-1);refreshRows();});
    const next=this.button(t('Weiter','Next'),()=>{page++;refreshRows();});
    pager.append(prev,next);entries.append(pageInfo,rows,pager);sec.append(entries);
    filter.oninput=()=>{page=0;refreshRows();};
    function changePermission(eid,permission){
      const raw=readEditor(),item=raw.entity_permissions[eid];
      if(!item||busy)return;
      if(permission==='none')delete raw.entity_permissions[eid];
      else{
        raw.entity_permissions[eid]={...item,permission};
      }
      // The server canonicalizes permission entries; remove stale redundant
      // summaries from full external exports after editing the actual rights.
      delete raw.areas;delete raw.counts;
      editor.value=JSON.stringify(raw,null,2);invalidate();
      status.textContent=t('Geändert – erneut prüfen','Changed – review again');
    }
    const refreshRows=()=>{
      rows.replaceChildren();
      let values=[];
      try{
        const raw=readEditor();
        if(raw.entity_permissions&&typeof raw.entity_permissions==='object'&&!Array.isArray(raw.entity_permissions))
          values=Object.entries(raw.entity_permissions).filter(([id,item])=>item&&typeof item==='object'&&typeof item.area==='string'&&(id+' '+item.area).toLowerCase().includes(filter.value.toLowerCase())).sort(([a],[b])=>a.localeCompare(b));
      }catch(e){}
      const size=30;
      page=Math.min(page,Math.max(0,Math.ceil(values.length/size)-1));
      pageInfo.textContent=values.length?t('Treffer: ','Matches: ')+values.length+' · '+(page*size+1)+'–'+Math.min(values.length,(page+1)*size):t('Keine passenden Entitäten','No matching entities');
      prev.disabled=busy||page===0;next.disabled=busy||(page+1)*size>=values.length;filter.disabled=busy;
      for(const [id,item] of values.slice(page*size,(page+1)*size)){
        const row=this.node('div');row.className='test-row';
        row.append(this.node('strong',id),this.node('p',item.area));
        if(item.group_members_expected?.length)row.append(this.node('p',t('Gruppe: Mitglieder erhalten keine Einzelrechte','Group: no individual member permissions')));
        if(item.implementation_guard)row.append(this.node('p',t('Besondere Implementierungsgrenze','Special implementation guard')+': '+item.implementation_guard));
        const select=this.pick(row,t('Freigabe für ','Permission for ')+id,[['read',t('Nur lesen','Read only')],['control',t('Lesen und steuern (Entwurf)','Read and control (draft)')],['none',t('Aus Entwurf entfernen','Remove from draft')]],item.permission,v=>changePermission(id,v));
        select.disabled=busy;
        if(/^(switch|media_player|timer|climate|vacuum|todo|select|number|time|button|cover)\./.test(id)&&!item.group_members_expected?.length
            &&(!item.implementation_guard||item.implementation_guard==='nova_device_commands_v1')){
          const scoped=item.implementation_guard==='nova_device_commands_v1';
          const stage=this.button(scoped?t('Native Befehlsfreigabe aus Entwurf entfernen','Remove native command scope from draft')
            :t('Native Befehlsfreigabe vormerken','Stage native command scope'),()=>{
            const raw=readEditor(),entry=raw.entity_permissions[id];
            if(scoped)delete entry.implementation_guard;
            else{entry.implementation_guard='nova_device_commands_v1';}
            delete raw.areas;delete raw.counts;editor.value=JSON.stringify(raw,null,2);invalidate();
            status.textContent=t('Geändert – erneut prüfen','Changed – review again');refreshRows();
          });
          stage.disabled=busy;row.append(stage);
        }
        if(id.startsWith('switch.')&&!item.group_members_expected?.length
            &&(!item.implementation_guard||item.implementation_guard==='nova_reviewed_light_relay_v1')){
          const staged=item.implementation_guard==='nova_reviewed_light_relay_v1';
          const relay=this.button(staged?t('Lichtrelais-Grenze entfernen','Remove lighting relay scope')
            :t('Geprüftes einzelnes Lichtrelais vormerken','Stage reviewed individual lighting relay'),()=>{
            const raw=readEditor(),entry=raw.entity_permissions[id];
            if(staged)delete entry.implementation_guard;
            else entry.implementation_guard='nova_reviewed_light_relay_v1';
            delete raw.areas;delete raw.counts;editor.value=JSON.stringify(raw,null,2);invalidate();
            status.textContent=t('Geändert – erneut prüfen','Changed – review again');refreshRows();
          });
          relay.disabled=busy;row.append(relay);
        }
        if(id.startsWith('camera.')){
          const scope=this.node('details');scope.append(this.node('summary',t('Frigate-Ereignismetadaten (Entwurf)','Frigate event metadata (draft)')));
          const parts=(item.implementation_guard||'').split(':');
          const camera=this.field(scope,t('Exakter Frigate-Kameraname','Exact Frigate camera name'),parts[0]==='frigate_events'?parts[1]:'',()=>{});
          const labels=this.field(scope,t('Objektklassen (Komma-getrennt)','Object classes (comma-separated)'),parts[0]==='frigate_events'?parts[2]:'',()=>{});
          scope.append(this.node('p',t('Nur Metadaten: person, car, dog, cat, bicycle, motorcycle, truck, bus. Kein Bildzugriff. Bestehende Kamera-Sondergrenze wird nur im Entwurf ersetzt.','Metadata only: person, car, dog, cat, bicycle, motorcycle, truck, bus. No image access. Existing camera guard is replaced in the draft only.')));
          const apply=this.button(t('Metadatenfreigabe in Entwurf setzen','Set metadata scope in draft'),()=>{
            try{
              const name=camera.value.trim(),classes=labels.value.split(',').map(s=>s.trim());
              if(!/^[a-zA-Z0-9_-]{1,80}$/.test(name)||name.toLowerCase()==='all'||!classes.length||new Set(classes).size!==classes.length||classes.some(x=>!['person','car','dog','cat','bicycle','motorcycle','truck','bus'].includes(x)))throw Error(t('Kameraname oder Objektklasse ungültig','Invalid camera name or object class'));
              if(!confirm(t('Diese Metadatenfreigabe ausschließlich in den Entwurf übernehmen? Die aktive Freigabe bleibt unverändert.','Set this metadata scope in the draft only? Active permission stays unchanged.')))return;
              const raw=readEditor(),entry=raw.entity_permissions[id];entry.permission='read';entry.implementation_guard='frigate_events:'+name+':'+classes.join(',');
              delete raw.areas;delete raw.counts;editor.value=JSON.stringify(raw,null,2);invalidate();status.textContent=t('Geändert – erneut prüfen','Changed – review again');refreshRows();
            }catch(e){status.textContent=e.message||'Error';}
          });apply.disabled=busy;camera.disabled=busy;labels.disabled=busy;scope.append(apply);row.append(scope);
        }
        if(id.startsWith('sensor.')&&!item.implementation_guard&&!item.area.startsWith('module:')){
          const primary=this.pick(row,t('Primäre Messquelle im Raum','Primary measurement in room'),[['',t('Keine Festlegung','No selection')],['temperature',t('Temperatur','Temperature')],['humidity',t('Luftfeuchtigkeit','Humidity')],['pressure',t('Luftdruck','Air pressure')],['battery',t('Batteriestand','Battery level')]],item.primary_measurement||'',v=>{
            try{
              const raw=readEditor(),entry=raw.entity_permissions[id];
              if(v&&Object.entries(raw.entity_permissions).some(([other,r])=>other!==id&&r.area===entry.area&&r.primary_measurement===v))throw Error(t('Für diesen Raum ist bereits eine primäre Quelle festgelegt','A primary source already exists for this room'));
              if(v)entry.primary_measurement=v;else delete entry.primary_measurement;
              editor.value=JSON.stringify(raw,null,2);invalidate();status.textContent=t('Geändert – erneut prüfen','Changed – review again');
            }catch(e){status.textContent=e.message||'Error';refreshRows();}
          });primary.disabled=busy;
        }
        rows.append(row);
      }
    };
    const actions=this.node('div');actions.className='actions';
    const load=this.button(t('Gespeicherten Entwurf laden','Load saved draft'),async()=>{
      await run(async()=>{const r=await this._hass.callWS({type:'nova_assistant/approval_draft_get'});
        revision=r.revision;loaded=true;saved=r.catalog;editor.value=saved?JSON.stringify(saved,null,2):'';invalidate();
        status.textContent=saved?t('Entwurf geladen – nicht aktiv','Draft loaded – inactive'):t('Noch kein gespeicherter Entwurf','No saved draft yet');});
    });
    const check=this.button(t('Katalog prüfen','Review catalog'),async()=>{
      await run(async()=>{invalidate();const raw=readEditor();
        const r=await this._hass.callWS({type:'nova_assistant/approval_preview',catalog:raw});
        if(typeof r.sha256!=='string'||r.status!=='preview_only')throw Error('Invalid preview');
        review={raw,sha:r.sha256};
        output.textContent=JSON.stringify({
          [t('Nur lesen','Read only')]:r.read,
          [t('Steuerfreigaben (Entwurf)','Control approvals (draft)')]:r.control,
          [t('Nicht in der Registry','Missing registry entries')]:r.missing_registry,
          [t('Deaktiviert','Disabled')]:r.disabled,
          [t('Nicht verfügbar','Unavailable')]:r.unavailable,
          [t('Gruppen separat prüfen','Groups require review')]:r.groups_to_verify,
          [t('Gruppenmitgliedschaft abweichend','Group membership mismatch')]:r.group_members_mismatch,
          [t('Ungültige primäre Messquellen','Invalid primary sources')]:r.invalid_primaries,
          [t('Migrationslücken','Migration gaps')]:r.migration_gaps
        },null,2);
        output.hidden=false;status.textContent=t('Geprüft – noch nicht gespeichert oder aktiviert','Reviewed – not saved or activated');});
    });
    const save=this.button(t('Entwurf lokal speichern','Save draft locally'),async()=>{
      if(!review||!loaded)return;
      if(!confirm(t('Diesen geprüften Entwurf lokal speichern? Keine Aktivierung.','Save this reviewed draft locally? No activation.')))return;
      await run(async()=>{const r=await this._hass.callWS({type:'nova_assistant/approval_draft_save',
        catalog:review.raw,expected_sha256:review.sha,expected_revision:revision});
        revision=r.revision;saved=r.catalog;editor.value=JSON.stringify(saved,null,2);invalidate();
        status.textContent=t('Entwurf lokal gespeichert – keine neuen aktiven Rechte','Draft saved locally – no new active permissions');});
    });save.className='primary';
    const exp=this.button(t('Gespeicherten Entwurf exportieren','Export saved draft'),()=>{
      if(!saved)return;
      const url=URL.createObjectURL(new Blob([JSON.stringify(saved,null,2)],{type:'application/json'}));
      const a=this.node('a');a.href=url;a.download='nova-approval-draft-PRIVATE.json';a.click();URL.revokeObjectURL(url);
    });
    const clear=this.button(t('Gespeicherten Entwurf löschen','Delete saved draft'),async()=>{
      if(!loaded||!saved||!confirm(t('Nur den gespeicherten Entwurf löschen?','Delete only the stored draft?')))return;
      await run(async()=>{const r=await this._hass.callWS({type:'nova_assistant/approval_draft_clear',expected_revision:revision});
        revision=r.revision;saved=null;editor.value='';invalidate();status.textContent=t('Entwurf gelöscht','Draft deleted');});
    });clear.className='danger';
    const dynamicBox=this.node('details');
    dynamicBox.append(this.node('summary',t('Dynamische Abfrage simulieren','Simulate dynamic query')),
      this.node('p',t('Verwendet ausschließlich den gespeicherten inaktiven Entwurf. Keine Messwerte, Modellaufrufe oder Geräteaktionen.','Uses only the stored inactive draft. No measurement values, model calls or device actions.')));
    const utterance=this.field(dynamicBox,t('Dynamische Testfrage','Dynamic test question'),'',
      ()=>{});utterance.maxLength=350;
    utterance.placeholder=t('Wie warm ist es im Hauptbad?','How warm is it in the bathroom?');
    const dynamicOutput=this.node('p');dynamicOutput.setAttribute('role','status');
    const simulate=this.button(t('Zielauflösung prüfen','Check target resolution'),async()=>{
      await run(async()=>{
        const result=await this._hass.callWS({type:'nova_assistant/dynamic_preview',text:utterance.value});
        if(!result.simulation)throw Error('Invalid simulation');
        const messages={resolved:t('Eindeutiges freigegebenes Ziel: ','Unique approved target: ')+result.entity_id,
          unresolved:t('Kein eindeutiges freigegebenes Ziel','No unique approved target'),
          unsupported:t('Abfragetyp noch nicht unterstützt','Query type not yet supported'),
          legacy_priority:t('Vorhandener Intent oder Historienabfrage hat Vorrang','Existing intent or history request has priority')};
        dynamicOutput.textContent=(messages[result.status]||t('Unbekanntes Ergebnis','Unknown result'))+(result.classification_pending?t(' · Modellklassifizierung noch ausstehend',' · model classification pending'):'')+(result.period?' · '+result.period.aggregation+' · '+result.period.start+' – '+result.period.end:'');
      });
    });
    utterance.oninput=()=>{dynamicOutput.textContent='';sync();};
    dynamicBox.append(simulate,dynamicOutput);
    const registryBox=this.node('details');
    registryBox.append(this.node('summary',t('Neue Entitäten aus der Registry','New registry entities')));
    const registryQuery=this.field(registryBox,t('Registry-Suche','Registry search'),'',()=>{});
    const registryRows=this.node('div');
    const searchRegistry=this.button(t('Vorschläge suchen','Find suggestions'),async()=>{
      await run(async()=>{
        const result=await this._hass.callWS({type:'nova_assistant/approval_suggestions',query:registryQuery.value});
        registryRows.replaceChildren(this.node('p',t('Treffer: ','Matches: ')+result.total+t(' · bis zu 50 angezeigt',' · up to 50 shown')));
        for(const row of result.rows){
          const item=this.node('div');item.className='test-row';
          item.append(this.node('strong',row.label),this.node('p',row.entity_id+' · '+row.area_name+' · '+row.platform));
          const add=this.button(t('Lesefreigabe in Entwurf aufnehmen','Add read approval to draft'),()=>{
            try{
              const raw=editor.value.trim()?readEditor():{schema:'nova.phase3.approval_draft.v1',status:'draft_not_active',default_permission:'none',entity_permissions:{}};
              if(Object.hasOwn(raw.entity_permissions,row.entity_id))throw Error(t('Bereits im Entwurf','Already in draft'));
              raw.entity_permissions[row.entity_id]={area:row.area,permission:'read'};
              editor.value=JSON.stringify(raw,null,2);invalidate();status.textContent=t('Vorschlag übernommen – erneut prüfen','Suggestion staged – review again');
            }catch(e){status.textContent=e.message||'Error';}
          });
          item.append(add);registryRows.append(item);
        }
      });
    });
    registryQuery.oninput=()=>{registryRows.replaceChildren();sync();};
    registryBox.append(searchRegistry,registryRows);
    const activationBox=this.node('details');
    activationBox.append(this.node('summary',t('Aktiven Lesekatalog verwalten','Manage active read catalog')),
      this.node('p',t('Native Gerätebefehle brauchen eine ausdrückliche Katalogaktivierung und eine Bestätigung je Aktion.','Native device commands require explicit catalog activation and confirmation for each action.')));
    const activeStatus=this.node('p'),activationOutput=this.node('pre');activationOutput.hidden=true;
    let activeState=null,activationReview=null;
    const loadActive=this.button(t('Aktiven Stand prüfen','Inspect active status'),async()=>await run(async()=>{
      activationReview=null;activationOutput.hidden=true;
      activeState=await this._hass.callWS({type:'nova_assistant/approval_active_get'});
      activeStatus.textContent=({legacy:t('Bisherige Intent-Regeln aktiv','Legacy rules active'),suspended:t('Alle Katalogrechte gesperrt','All catalog access suspended'),active_read_only:t('Lesekatalog aktiv','Read catalog active'),active_device_commands:t('Katalog mit nativen Gerätebefehlen aktiv','Catalog with native device commands active')})[activeState.status]||t('Unbekannter Status','Unknown status');
    }));
    const reviewActivation=this.button(t('Gespeicherten Entwurf zur Aktivierung prüfen','Review saved draft for activation'),async()=>await run(async()=>{
      activationReview=null;activationOutput.hidden=true;
      activeState=await this._hass.callWS({type:'nova_assistant/approval_active_get'});
      const r=await this._hass.callWS({type:'nova_assistant/approval_preview',catalog:saved});
      activationOutput.textContent=JSON.stringify({
        [t('Ziele für native Gerätebefehle','Native device command targets')]:r.native_device_commands||0,
        [t('Regeln für native Gerätebefehle','Native device command rules')]:r.native_device_routes||[],
        [t('Registry-Lücken','Missing registry entries')]:r.missing_registry,
        [t('Deaktiviert','Disabled')]:r.disabled,
        [t('Nicht verfügbar','Unavailable')]:r.unavailable,
        [t('Migrationslücken','Migration gaps')]:r.migration_gaps,
        [t('Gruppen separat prüfen','Groups require review')]:r.groups_to_verify,
          [t('Gruppenmitgliedschaft abweichend','Group membership mismatch')]:r.group_members_mismatch,
          [t('Ungültige primäre Messquellen','Invalid primary sources')]:r.invalid_primaries
      },null,2);activationOutput.hidden=false;
      if(activeState.allow_control||r.missing_registry?.length||r.migration_gaps?.length||r.invalid_primaries?.length||!r.registry_sha256)
        throw Error(t('Aktivierungsvoraussetzungen fehlen','Activation prerequisites failed'));
      activationReview={revision,sha256:r.sha256,registry_sha256:r.registry_sha256,expected_active:activeState.sha256,
        confirm:r.native_device_commands?'ACTIVATE_DEVICE_COMMANDS':'ACTIVATE_READ_ONLY'};
      activate.textContent=r.native_device_commands?t('Katalog mit Gerätebefehlen aktivieren','Activate catalog with device commands'):t('Lesekatalog aktivieren','Activate read catalog');
      activeStatus.textContent=t('Geprüft – noch nicht aktiviert','Reviewed – not activated');
    }));
    const activate=this.button(t('Lesekatalog aktivieren','Activate read catalog'),async()=>{
      if(!activationReview)return;
      const native=activationReview.confirm==='ACTIVATE_DEVICE_COMMANDS';
      const prompt=native?t('Geprüften Katalog mit nativen Gerätebefehlen aktivieren? Jede Aktion erfordert eine Bestätigung.','Activate the reviewed catalog with native device commands? Each action requires confirmation.'):t('Geprüften Lesekatalog aktivieren?','Activate the reviewed read catalog?');
      if(!confirm(prompt))return;
      await run(async()=>{
        activeState=await this._hass.callWS({type:'nova_assistant/approval_activate',...activationReview});
        activationReview=null;activeStatus.textContent=native?t('Katalog mit nativen Gerätebefehlen aktiv','Catalog with native device commands active'):t('Lesekatalog aktiv – keine Steuerrechte aktiviert','Read catalog active – no writes enabled');
      });
    });activate.className='primary';
    const suspend=this.button(t('Alle Katalogrechte sofort sperren','Suspend all catalog access'),async()=>{
      if(!activeState?.sha256||!confirm(t('Alle Nova-Katalogabfragen sperren? Andere HA-Funktionen bleiben unverändert.','Suspend all Nova catalog queries? Other HA functions remain unchanged.')))return;
      await run(async()=>{activeState=await this._hass.callWS({type:'nova_assistant/approval_suspend',expected_active:activeState.sha256,confirm:'SUSPEND_ALL'});
        activationReview=null;activeStatus.textContent=t('Alle Katalogrechte gesperrt','All catalog access suspended');});
    });suspend.className='danger';
    const revokeEntity=this.field(activationBox,t('Einzelne aktive Entität entziehen (ID)','Revoke individual active entity (ID)'),'',
      ()=>{});revokeEntity.oninput=()=>sync();
    const revoke=this.button(t('Einzelrecht sofort entziehen','Revoke direct permission'),async()=>{
      if(!activeState?.sha256||!confirm(t('Direktes Recht entziehen? Der gespeicherte Entwurf und separat genehmigte Gruppen bleiben unverändert.','Revoke the direct permission? The saved draft and separately approved groups stay unchanged.')))return;
      await run(async()=>{activeState=await this._hass.callWS({type:'nova_assistant/approval_revoke',entity_id:revokeEntity.value.trim(),expected_active:activeState.sha256,confirm:'REVOKE_DIRECT'});
        activationReview=null;revokeEntity.value='';activeStatus.textContent=t('Direktes Recht entzogen','Direct permission revoked');});
    });revoke.className='danger';
    activationBox.append(loadActive,reviewActivation,activate,suspend,revoke,activeStatus,activationOutput);
    const rebindBox=this.node('details');
    rebindBox.append(this.node('summary',t('Raum einer bestehenden Lesefreigabe nachtragen','Rebind room for an existing read grant')));
    const roomEntity=this.field(rebindBox,t('Genau eine Lese-Entitäts-ID','One read entity ID'),'',()=>{});
    const roomStatus=this.node('p');roomStatus.setAttribute('role','status');
    let roomReview=null;
    const reviewRoom=this.button(t('Raumbindung prüfen','Review room binding'),async()=>{
      roomReview=null;applyRoom.disabled=true;
      const entity=roomEntity.value.trim();
      if(!entity)return;
      try{
        const r=await this._hass.callWS({type:'nova_assistant/read_area_rebind',entity_id:entity});
        if(roomEntity.value.trim()!==entity||r.status!=='reviewed')return;
        roomReview={entity_id:entity,expected_review:r.review_sha256};applyRoom.disabled=false;
        roomStatus.textContent=t('Identität und vorhandene Freigaben geprüft','Identity and existing grants reviewed');
      }catch{roomStatus.textContent=t('Raumbindung abgelehnt','Room binding rejected');}
    });
    const applyRoom=this.button(t('Geprüfte Lesebindung übernehmen','Apply reviewed read binding'),async()=>{
      if(!roomReview||!confirm(t('Nur diese bestehende Lesebindung erneuern?','Update only this existing read binding?')))return;
      const reviewed=roomReview;roomReview=null;applyRoom.disabled=true;
      try{
        await this._hass.callWS({type:'nova_assistant/read_area_rebind',...reviewed,confirm:'REBIND_EXISTING_READ_AREA'});
        activeState=null;activationReview=null;sync();
        roomStatus.textContent=t('Lesebindung übernommen','Read binding updated');
      }catch{roomStatus.textContent=t('Raumbindung abgelehnt; erneut prüfen','Room binding rejected; review again');}
    });
    roomEntity.oninput=()=>{roomReview=null;applyRoom.disabled=true;};
    applyRoom.disabled=true;rebindBox.append(reviewRoom,applyRoom,roomStatus);activationBox.append(rebindBox);

    function readEditor(){
      if(editor.value.length>4000000)throw Error('File too large');
      const raw=JSON.parse(editor.value);
      if(!raw||raw.status!=='draft_not_active')throw Error(t('Nur inaktive Entwürfe zulässig','Only inactive drafts are accepted'));
      return raw;
    }
    function sync(){
      load.disabled=busy;editor.disabled=busy;file.disabled=busy;
      check.disabled=busy||!loaded||!editor.value.trim();save.disabled=busy||!loaded||!review;
      exp.disabled=busy||!saved;clear.disabled=busy||!loaded||!saved;
      refreshRows();
      utterance.disabled=busy;simulate.disabled=busy||!saved||!utterance.value.trim();
      registryQuery.disabled=busy;searchRegistry.disabled=busy||!loaded||registryQuery.value.trim().length<2;
      for(const button of registryRows.querySelectorAll('button'))button.disabled=busy;
      loadActive.disabled=busy;reviewActivation.disabled=busy||!saved||!revision;
      activate.disabled=busy||!activationReview;suspend.disabled=busy||!activeState?.sha256||activeState.status==='suspended';
      revokeEntity.disabled=busy;revoke.disabled=busy||!activeState?.sha256||activeState.status==='suspended'||!revokeEntity.value.trim();
    }
    function invalidate(){review=null;activationReview=null;output.hidden=true;sync();}
    async function run(fn){
      if(busy)return;busy=true;sync();try{await fn();}catch(e){invalidate();status.textContent=e.message||'Error';}
      finally{busy=false;sync();}
    }
    editor.oninput=()=>{invalidate();status.textContent=t('Geändert – erneut prüfen','Changed – review again');};
    file.onchange=async()=>{const f=file.files[0];if(!f)return;await run(async()=>{
      if(f.size>4000000)throw Error('File too large');editor.value=await f.text();invalidate();
      status.textContent=t('Datei geladen – bitte prüfen','File loaded – please review');});file.value='';};
    actions.append(load,check,save,exp,clear);sec.append(actions,status,output,registryBox,dynamicBox,activationBox);
    status.textContent=t('Zuerst den gespeicherten Stand laden; dann eine Datei importieren oder den JSON-Entwurf bearbeiten.','Load the stored revision first; then import a file or edit the JSON draft.');
    sync();return sec;
  }
  render(){
    const oldTab=this.tab;
    this.root.replaceChildren();
    const style=this.node('style');style.textContent=`
:host{display:block;color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,Roboto,Arial,sans-serif);--nova-accent:var(--primary-color,#1699ac);--nova-border:var(--divider-color,rgba(128,128,128,.25));--nova-muted:var(--secondary-text-color,#777);--nova-card:var(--card-background-color,#fff);min-width:0}
*{box-sizing:border-box} .shell{max-width:1120px;margin:auto;padding:20px 20px 90px;min-width:0} header{display:flex;align-items:center;gap:14px;margin:0 0 18px} .brand{width:46px;height:46px;border-radius:14px;background:var(--nova-accent);color:white;display:grid;place-items:center;font-size:26px;flex-shrink:0} h1{font-size:25px;line-height:1.2;margin:0} h2{font-size:19px;margin:0 0 14px} h3{font-size:15px;margin:0 0 6px} p{line-height:1.5;margin:8px 0;overflow-wrap:anywhere} .muted{color:var(--nova-muted);font-size:13px} .tabs{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:4px;padding:4px;border:1px solid var(--nova-border);border-radius:14px;background:var(--nova-card);position:sticky;top:0;z-index:5;margin-bottom:16px} .tabs button{border:0;background:transparent;min-height:44px;margin:0;padding:9px 5px;color:var(--nova-muted);font-size:13px;font-weight:600;white-space:normal} .tabs button[aria-selected=true]{background:var(--nova-accent);color:var(--text-primary-color,white);border-radius:10px} [hidden]{display:none!important}
section,article{background:var(--nova-card);border:1px solid var(--nova-border);border-radius:16px;padding:18px;margin:12px 0;min-width:0} .metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:14px 0} .metric{border:1px solid var(--nova-border);border-radius:12px;padding:12px;min-width:0} .metric strong{display:block;font-size:20px;margin-top:8px;overflow-wrap:anywhere} .metric span{font-size:12px;color:var(--nova-muted)} .status{font-size:12px;color:var(--nova-muted);overflow-wrap:anywhere} .section-title{font-size:13px;font-weight:600;color:var(--nova-muted);margin-top:20px}
label{display:flex;flex-direction:column;margin:12px 0;gap:7px;font-size:13px;font-weight:500;min-width:0} input,select,textarea,button{font:inherit;padding:11px 12px;color:var(--primary-text-color);background:var(--nova-card);border:1px solid var(--nova-border);border-radius:10px;max-width:100%;min-width:0} input:not([type=checkbox]),select,textarea{width:100%;font-size:16px;min-height:44px} input[type=checkbox]{width:20px;height:20px;accent-color:var(--nova-accent)} textarea{min-height:90px;resize:vertical} button{cursor:pointer;color:var(--nova-accent);min-height:44px;font-weight:500;margin:3px 4px 3px 0} button:disabled{opacity:.5;cursor:default} button.primary{background:var(--nova-accent);color:var(--text-primary-color,white);border-color:transparent;font-weight:600} button.danger{color:var(--error-color,#c43d3d)} .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center} .actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.actions button{flex:1;min-width:110px;margin:0} .savebar{position:sticky;bottom:0;background:var(--nova-card);border-top:1px solid var(--nova-border);padding:12px 0;z-index:3;display:flex;align-items:center;gap:10px;flex-wrap:wrap} .savebar button{flex:1;margin:0} details{border:1px solid var(--nova-border);border-radius:12px;margin:8px 0;padding:0 12px;min-width:0} summary{cursor:pointer;padding:14px 2px;font-size:14px;font-weight:600;overflow-wrap:anywhere} details[open] summary{border-bottom:1px solid var(--nova-border)} details .advanced{margin:12px 0} pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;max-height:360px;overflow:auto;background:var(--secondary-background-color,transparent);border-radius:10px;padding:12px} a{color:var(--nova-accent)} .notice{border-left:3px solid var(--nova-accent);padding:8px 12px;background:var(--secondary-background-color,transparent);font-size:13px} .test-row{border-bottom:1px solid var(--nova-border);padding:10px 0;font-size:13px} .test-row strong{display:block;margin-bottom:4px}
@media(max-width:600px){.shell{padding:12px 10px 90px} header{gap:10px;margin-bottom:12px} h1{font-size:22px} .brand{width:40px;height:40px;font-size:23px} section{padding:13px;border-radius:14px} .tabs{gap:2px;grid-template-columns:repeat(3,minmax(0,1fr))}.tabs button{font-size:12px;padding:8px 2px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.metric strong{font-size:18px}.actions button{flex-basis:45%}}
`;this.root.append(style);
    const de=(this._hass.language||'en').startsWith('de'),t=(a,b)=>de?a:b;
    const shell=this.node('main');shell.className='shell';this.root.append(shell);
    const header=this.node('header'),brand=this.node('div','✦'),heading=this.node('div');brand.className='brand';heading.append(this.node('h1','Nova Assistant'));const sub=this.node('p',t('Lokaler Sprachassistent','Local voice assistant'));sub.className='muted';heading.append(sub);header.append(brand,heading);shell.append(header);
    const nav=this.node('nav');nav.className='tabs';nav.setAttribute('role','tablist');shell.append(nav);
    const pages={};const tabs=[['overview',t('Übersicht','Overview')],['intents',t('Intents','Intents')],['test',t('Testlabor','Test lab')],['profiles',t('Prompts','Prompts')],['diagnostics',t('Diagnose','Diagnostics')],['approvals',t('Freigaben','Approvals')]];
    const showTab=id=>{this.tab=id;for(const [key,el] of Object.entries(pages))el.hidden=key!==id;for(const b of nav.children)b.setAttribute('aria-selected',String(b.dataset.tab===id));};
    for(const [id,title] of tabs){const b=this.button(title,()=>showTab(id));b.dataset.tab=id;b.setAttribute('role','tab');nav.append(b);const page=this.node('div');page.dataset.page=id;page.setAttribute('role','tabpanel');pages[id]=page;shell.append(page);}
    const overview=this.node('section');overview.append(this.node('h2',t('Systemübersicht','System overview')));
    const metrics=this.node('div');metrics.className='metrics';const rows=this.data.stats||[];for(const [label,value] of [[t('Intent-Regeln','Intent rules'),String(this.rules.length)],[t('Aktiv','Enabled'),String(this.rules.filter(r=>r.enabled!==false).length)],[t('Modell','Model'),this.data.options.router_model],[t('Anfragen','Requests'),String(rows.length)],[t('Erfolgreich','Successful'),rows.length?Math.round(rows.filter(r=>r.success).length/rows.length*100)+' %':'–'],[t('Gerätesteuerung','Device control'),this.data.options.allow_control?t('An','On'):t('Aus','Off')]]){const item=this.node('div');item.className='metric';item.append(this.node('span',label),this.node('strong',value));metrics.append(item);}
    overview.append(metrics);const note=this.node('p',t('Ändere Regeln unter Intents. Das Testlabor simuliert Anfragen ohne Geräteaktionen.','Edit rules in Intents. The test lab simulates requests without device actions.'));note.className='notice';overview.append(note);
    const shortcuts=this.node('div');shortcuts.className='actions';shortcuts.append(this.button(t('Intents verwalten','Manage intents'),()=>showTab('intents')),this.button(t('Modelle testen','Test models'),()=>showTab('test')));overview.append(shortcuts);pages.overview.append(overview);pages.approvals.append(this.approvalPage(t),this.lightSettingsPage(t));pages.test.append(this.semanticLightPage(t));
    const sec=this.node('section');sec.append(this.node('h2',t('Intents','Intents')));
    const status=this.node('p');let invalidExpert=false;const catalog=this.data.entities.filter(e=>e.exposed||this.data.options.exposure==='nova');
    const choices=catalog.map(e=>[e.id,e.label+(e.missing_state?' · '+t('Kein aktueller Zustand','No live state'):'')+' · '+e.id]);
    const search=this.field(sec,t('Entität suchen','Search entities'),'',()=>{});
    const entitySelect=this.pick(sec,t('Entität als Vorschlag','Entity suggestion'),[['','—'],...choices],'',()=>{});
    search.oninput=()=>{const q=search.value.toLowerCase();entitySelect.replaceChildren();for(const [v,n] of [['','—'],...choices.filter(([id,label])=>(id+' '+label).toLowerCase().includes(q)).slice(0,300)]){const o=this.node('option',n);o.value=v;entitySelect.append(o);}};
    const add=this.button(t('Lese-Intent hinzufügen','Add read intent'),()=>{const e=catalog.find(x=>x.id===entitySelect.value);if(!e)return;let id=e.id.replace(/[^a-z0-9_]/g,'_').slice(0,42),i=1;while(this.rules.some(r=>r.id===id))id=e.id.replace(/[^a-z0-9_]/g,'_').slice(0,40)+'_'+i++;this.rules.push({id,label:e.label,aliases:e.aliases.slice(0,12),operation:'read',entities:[e.id],decimals:1,enabled:true});this.render();});
    add.className='primary';sec.append(add);
    const expert=this.button(this.expert?t('Einfacher Modus','Simple mode'):t('Expertenmodus','Expert mode'),()=>{if(invalidExpert){status.textContent=t('Korrigiere zuerst die JSON-Regeln.','Fix the JSON rules first.');return;}this.expert=!this.expert;this.render();});sec.append(expert);
    if(this.expert){this.field(sec,t('JSON-Regeln (Experte)','JSON rules (expert)'),JSON.stringify(this.rules,null,2),v=>{try{const r=JSON.parse(v);if(!Array.isArray(r))throw Error('Array required');this.rules=r;invalidExpert=false;status.textContent='';}catch(e){invalidExpert=true;status.textContent=e.message;}},'textarea');}
    else {const filter=this.field(sec,t('Regeln filtern','Filter rules'),this.ruleFilter,()=>{});const cards=this.node('div');filter.oninput=()=>{this.ruleFilter=filter.value;for(const c of cards.children)c.hidden=!c.dataset.search.includes(filter.value.toLowerCase());};sec.append(cards);for(const [index,r] of this.rules.entries()){
      const card=this.node('details'),summary=this.node('summary',r.label+' · '+r.operation+(r.module?' · '+r.module:''));card.append(summary);card.open=this.openRules.has(r.id);card.dataset.search=(r.label+' '+r.id+' '+(r.module||'')+' '+(r.entities||[]).join(' ')).toLowerCase();card.hidden=!card.dataset.search.includes(this.ruleFilter.toLowerCase());card.ontoggle=()=>{if(card.open)this.openRules.add(r.id);else this.openRules.delete(r.id);};
      this.field(card,t('Aktiv','Enabled'),r.enabled!==false,v=>r.enabled=v,'checkbox');
      if(r.frigate_profile){
        const p=r.frigate_profile;
        card.append(this.node('p',t('Kompaktes Frigate-Kameraprofil','Compact Frigate camera profile')+': '+r.camera_name+' · '+p.location));
        card.append(this.node('p',p.labels.join(', ')+' · '+p.periods.join(', ')+' · '+(p.labels.length*p.periods.length)+' '+t('Lesevarianten','read variants')));
        card.append(this.node('p',t('Profilparameter im Experten-JSON bearbeiten. Freigaben bleiben separat.','Edit profile parameters in expert JSON. Permissions remain separate.')));
        const remove=this.button(t('Profil entfernen','Remove profile'),()=>{if(confirm(t('Profil wirklich entfernen?','Remove profile?'))){this.rules.splice(index,1);this.render();}});remove.className='danger';card.append(remove);cards.append(card);continue;
      }
      this.field(card,t('Name','Label'),r.label,v=>{r.label=v;summary.textContent=v+' · '+r.operation;});
      this.field(card,'ID',r.id,v=>r.id=v);
      this.pick(card,t('Lesemodul (optional)','Read module (optional)'),[['',t('Allgemein / Legacy','General / legacy')],['energy','Energie / Energy'],['heating','Heizung / Heating'],['vehicle','Fahrzeug / Vehicle'],['lighting','Licht / Lighting'],['media','Multimedia'],['daily','Alltag / Daily'],['security','Sicherheit / Security'],['aquarium','Aquarium'],['system','System']],r.module||'',v=>{r.module=v;if(!v)delete r.module_topics;this.render();});
      if(r.module)this.field(card,t('Modul-Begriffsgruppen (eine Gruppe pro Zeile, Begriffe mit | trennen)','Module topic groups (one group per line, separate terms with |)'),(r.module_topics||[]).map(g=>g.join(' | ')).join('\n'),v=>r.module_topics=v.split('\n').map(l=>l.split('|').map(s=>s.trim()).filter(Boolean)).filter(g=>g.length),'textarea');
      if(r.module&&r.operation==='read'&&!r.attribute&&!r.quality)this.field(card,t('Optionale deutsche Zustandsbezeichnungen (Rohwert | Text)','Optional German state labels (raw value | text)'),Object.entries(r.state_labels||{}).map(([k,v])=>k+' | '+v).join('\n'),v=>r.state_labels=Object.fromEntries(v.split('\n').map(l=>l.split('|').map(s=>s.trim())).filter(row=>row.length===2&&row[0]&&row[1])),'textarea');
      this.field(card,t('Modell-Aliasse (je Zeile)','Model aliases (one per line)'),(r.aliases||[]).join('\n'),v=>r.aliases=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      this.field(card,t('Nur Schnellpfad – exakte Lesephrasen (je Zeile)','Fast path only – exact read phrases (one per line)'),(r.fast_aliases||[]).join('\n'),v=>r.fast_aliases=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      this.pick(card,t('Operation','Operation'),[['read','Read'],['sum','Sum'],['balance','Power balance'],['forecast','Weather forecast'],['list','To-do list'],['events','Calendar events'],['on','Light on'],['off','Light off'],['switch_on',t('Steckdose ein','Outlet on')],['switch_off',t('Steckdose aus','Outlet off')],['switch_status',t('Steckdosenstatus','Outlet status')],['brightness','Brightness'],['volume','Volume'],['temperature','Temperature'],['dim_relative','Relative brightness'],['media_play','Play'],['media_pause','Pause'],['media_resume',t('Sonos-Fortsetzen simulieren','Simulate Sonos resume')],['media_next_track',t('Nächster Titel simulieren','Simulate next track')],['media_previous_track',t('Vorheriger Titel simulieren','Simulate previous track')],['media_status',t('Sonos-Status','Sonos status')],['media_volume_status',t('Sonos-Lautstärke abfragen','Read Sonos volume')],['timer_start','Start timer'],['timer_cancel','Cancel timer'],['timer_pause',t('Timer pausieren','Pause timer')],['timer_resume',t('Timer fortsetzen','Resume timer')],['timer_remaining',t('Timer-Restzeit','Timer time remaining')],['climate_temperature',t('Thermostat-Isttemperatur','Thermostat temperature')],['climate_setpoint_preview',t('Solltemperatur simulieren','Simulate setpoint')],['relay_on',t('Lichtrelais ein','Lighting relay on')],['relay_off',t('Lichtrelais aus','Lighting relay off')],['relay_status',t('Lichtrelaisstatus','Lighting relay status')],['tv_status',t('TV-Status','TV status')],['climate_status',t('Thermostatmodus lesen','Read thermostat mode')],['vacuum_status',t('Saugroboterstatus','Vacuum status')],['vacuum_start',t('Saugroboter starten','Start vacuum')],['vacuum_pause',t('Saugroboter pausieren','Pause vacuum')],['vacuum_dock',t('Zur Ladestation schicken','Dock vacuum')],['shopping_status',t('Offene Einkäufe zählen','Count open shopping items')],['shopping_add',t('Einkauf hinzufügen','Add shopping item')],['shopping_complete',t('Einkauf abhaken','Complete shopping item')],['shopping_remove',t('Einzelnen Einkauf entfernen','Remove a specific shopping item')],['select_preview',t('Option simulieren','Simulate option')],['number_preview',t('Zahl simulieren','Simulate number')],['time_preview',t('Uhrzeit simulieren','Simulate time')],['button_preview',t('Taste simulieren','Simulate button')],['cover_open_preview',t('Abdeckung öffnen simulieren','Simulate opening cover')],['cover_close_preview',t('Abdeckung schließen simulieren','Simulate closing cover')],['todo_add','Add shopping item'],['routine',t('Szene/Skript/Automation mit Zustandsprüfung','Verified scene/script/automation')],['frigate_events',t('Frigate-Ereignisse','Frigate events')]],r.operation,v=>{r.operation=v;r.period=v==='frigate_events'?'last24h':v==='events'?'next24h':'tomorrow';if(!['read','sum','balance'].includes(v))r.response_template='';this.render();});
      const sources=this.node('div');for(const [j,id] of (r.entities||[]).entries()){const list=choices.some(x=>x[0]===id)?choices:[[id,id],...choices];this.pick(sources,t('Datenquelle','Source')+' '+(j+1),list,id,v=>r.entities[j]=v);if(r.entities.length>1)sources.append(this.button('−',()=>{r.entities.splice(j,1);this.render();}));}
      if((r.entities||[]).length<5)sources.append(this.button(t('Quelle hinzufügen','Add source'),()=>{r.entities.push(catalog[0]?.id||'');this.render();}));card.append(sources);
      if(r.operation==='forecast')this.pick(card,t('Zeitraum','Period'),[['today',t('Heute','Today')],['tomorrow',t('Morgen','Tomorrow')]],r.period||'tomorrow',v=>r.period=v);
      if(r.operation==='events')this.pick(card,t('Zeitraum','Period'),[['today',t('Heute','Today')],['tomorrow',t('Morgen','Tomorrow')],['next24h','24 h'],['next7d',t('7 Tage','7 days')]],r.period||'next24h',v=>r.period=v);
      if(r.operation==='frigate_events'){this.pick(card,t('Zeitraum','Period'),[['today',t('Heute','Today')],['yesterday',t('Gestern','Yesterday')],['last24h','24 h']],r.period||'last24h',v=>r.period=v);this.field(card,t('Frigate-Kameraname (genau)','Frigate camera name (exact)'),r.camera_name||'',v=>r.camera_name=v);this.field(card,t('Objektklasse (optional)','Object label (optional)'),r.event_label||'',v=>r.event_label=v);}
      if(r.operation==='routine'){card.append(this.node('p',t('Nur explizit geprüfte Routinen. Erste Quelle = Szene/Skript, folgende Quellen = Prüfentitäten. Keine erneute Ausführung, wenn das Ziel bereits erreicht ist.','Only explicitly reviewed routines. First source = scene/script; following sources = verification entities. No repeat if target state is already met.')));this.field(card,t('Erwartete Zustände der Prüfentitäten (je Zeile)','Expected verification states (one per line)'),(r.verify_states||[]).join('\n'),v=>r.verify_states=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');}
      if(['read','sum','balance','dim_relative','timer_start','number_preview'].includes(r.operation)){this.field(card,t('Einheit (optional)','Unit (optional)'),r.unit||'',v=>r.unit=v);this.field(card,t('Faktor','Factor'),r.factor??1,v=>r.factor=v,'number');this.field(card,t('Nachkommastellen','Decimals'),r.decimals??1,v=>r.decimals=v,'number');}
      if(['read','sum','balance'].includes(r.operation))this.field(card,t('Antwortvorlage (optional: {label}, {value}, {unit}, {timestamp})','Reply template (optional: {label}, {value}, {unit}, {timestamp})'),r.response_template||'',v=>r.response_template=v,'textarea');
      if(r.operation==='read')this.pick(card,t('Attribut','Attribute'),[['','State'],...['temperature','current_temperature','brightness','volume_level','humidity','battery_level','hvac_action','event_type'].map(x=>[x,x])],r.attribute||'',v=>r.attribute=v);
      if(['on','off','switch_on','switch_off','switch_status','brightness','volume','temperature','dim_relative','media_play','media_pause','media_resume','media_next_track','media_previous_track','media_status','media_volume_status','timer_start','timer_cancel','timer_pause','timer_resume','timer_remaining','climate_temperature','climate_setpoint_preview','relay_on','relay_off','relay_status','tv_status','climate_status','vacuum_status','vacuum_start','vacuum_pause','vacuum_dock','shopping_status','shopping_add','shopping_complete','shopping_remove','select_preview','number_preview','time_preview','button_preview','cover_open_preview','cover_close_preview','todo_add','routine'].includes(r.operation))this.field(card,t('Explizit erlaubte Befehle (je Zeile; {value} für Zahlen, {text} für Einträge, {time} für Uhrzeiten)','Approved commands (one per line; {value} for numbers, {text} for items, {time} for times)'),(r.commands||[]).join('\n'),v=>r.commands=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      const advanced=this.node('details');advanced.className='advanced';advanced.append(this.node('summary',t('Erweiterte Einstellungen','Advanced settings')));card.append(advanced);
      this.field(advanced,t('Maximales Zustandsalter in Sekunden (0 = aus)','Maximum state age in seconds (0 = off)'),r.max_age??0,v=>r.max_age=v,'number');
      this.field(advanced,t('Erlaubte HA-Benutzer-IDs (optional, je Zeile)','Allowed HA user IDs (optional, one per line)'),(r.users||[]).join('\n'),v=>r.users=v.split('\n').map(s=>s.trim()).filter(Boolean),'textarea');
      const remove=this.button(t('Regel entfernen','Remove rule'),()=>{if(confirm(t('Regel wirklich entfernen?','Remove this rule?'))){this.rules.splice(index,1);this.render();}});remove.className='danger';advanced.append(remove);cards.append(card);
    }}
    const save=this.button(t('Regeln speichern','Save rules'),async()=>{try{if(invalidExpert)throw Error(t('Ungültige JSON-Regeln','Invalid JSON rules'));save.disabled=true;const result=await this._hass.callWS({type:'nova_assistant/save',rules:this.rules,...(this.data.rules_sha256?{expected_rules_sha256:this.data.rules_sha256}:{})});this.data.options.rules=structuredClone(this.rules);this.data.rules_sha256=result?.rules_sha256||this.data.rules_sha256;status.textContent=t('Gespeichert','Saved');}catch(e){status.textContent=e.message||'Error';}finally{save.disabled=false;}});
    const exportBtn=this.button(t('Regeln exportieren','Export rules'),()=>{const blob=new Blob([JSON.stringify({version:1,rules:this.rules},null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=this.node('a');a.href=url;a.download='nova-rules.json';a.click();URL.revokeObjectURL(url);});
    const importBtn=this.node('input');importBtn.type='file';importBtn.accept='.json,application/json';importBtn.onchange=async()=>{try{const f=importBtn.files[0];if(!f||f.size>200000)throw Error('Invalid file');const obj=JSON.parse(await f.text());if(obj.version!==1||!Array.isArray(obj.rules))throw Error('Invalid version');this.rules=obj.rules;this.render();}catch(e){status.textContent=e.message;}};
    save.className='primary';const savebar=this.node('div');savebar.className='savebar';savebar.append(save,status);const backup=this.node('details');backup.append(this.node('summary',t('Import / Export','Import / Export')),exportBtn,importBtn);sec.append(backup,savebar);pages.intents.append(sec);
    const test=this.node('section');test.append(this.node('h2',t('Testlabor – nur Simulation','Test lab – simulation only')));
    const deviceBox=this.node('details');
    deviceBox.append(this.node('summary',t('Gerätebefehl simulieren','Simulate device command')));
    const deviceInput=this.field(deviceBox,t('Gerätebefehl','Device command'),'',()=>{});
    deviceInput.maxLength=350;
    const deviceOutput=this.node('p');deviceOutput.setAttribute('role','status');
    const devicePreview=this.button(t('Befehl prüfen','Check command'),async()=>{
      if(!deviceInput.value.trim())return;
      devicePreview.disabled=true;
      try{
        const result=await this._hass.callWS({type:'nova_assistant/device_command_preview',text:deviceInput.value.trim()});
        const labels={unresolved:t('Keine passende Befehlsvorlage','No matching command template'),ambiguous:t('Mehrdeutige Befehlsvorlage','Ambiguous command template'),rejected:t('Befehl gesperrt oder Ziel nicht verfügbar','Command denied or target unavailable'),no_confirmation:t('Die Simulation öffnet keine Bestätigung','Simulation does not open a confirmation')};
        deviceOutput.textContent=result.status==='confirmation_required'
          ?t('Bestätigung erforderlich. Simuliert','Confirmation required. Simulated')+' · '+result.label+' · '+result.operation+(result.value==null?'':' · '+result.value)
          :result.reading
            ?(result.status==='simulation_only'?t('Simulation · ','Simulation · '):'')+result.label+' · '+t(result.reading.de,result.reading.en)
            :result.status==='read_only'
              ?t('Lesepfad erkannt. Simuliert','Read path recognized. Simulated')+' · '+result.label
              :labels[result.status]||t('Prüfung fehlgeschlagen','Check failed');
      }catch{deviceOutput.textContent=t('Prüfung fehlgeschlagen','Check failed');}
      finally{devicePreview.disabled=false;}
    });
    deviceBox.append(devicePreview,deviceOutput);test.append(deviceBox);
    const acceptance=this.node('details');
    acceptance.append(this.node('summary',t('Abnahmekatalog für Einzelgeräte','Device acceptance catalogue')),
      this.node('p',t('Beispiele einsetzen und auf einen bestätigten lokalen Namen anpassen. Die Auswahl sendet keinen Befehl.',
        'Insert an example and adapt it to an approved local name. Selection sends no command.')));
    const cases=[
      [t('Steckdose und Lichtrelais','Outlet and lighting relay'),['Ist Beispielsteckdose eingeschaltet?','Schalte Beispielrelais ein','Schalte Beispielrelais nicht aus','Schalte alle Steckdosen aus']],
      [t('Medien und Klima','Media and climate'),['Spielt Beispielradio?','Wie laut ist Beispielradio?','Wechsle beim Beispielradio zum nächsten Titel','Ist Beispiel-TV eingeschaltet?','Wie warm meldet Beispielthermostat?','Stelle Beispielthermostat auf 20,5 Grad']],
      [t('Saugroboter und Einkauf','Vacuum and shopping'),['Was meldet Beispielsauger?','Starte Beispielsauger','Pausiere Beispielsauger','Schicke Beispielsauger zur Station','Wie viele Einkäufe sind auf Beispielliste offen?','Füge Äpfel zu Beispielliste hinzu','Erledige Äpfel auf Beispielliste']],
      [t('Haushaltstimer','Household timer'),['Starte Beispieltimer für fünf Minuten','Wie lange läuft Beispieltimer?','Pausiere Beispieltimer','Setze Beispieltimer fort','Stoppe Beispieltimer','Ja']],
      [t('Typsimulationen','Typed simulations'),['Stelle Beispielauswahl auf warm','Stelle Beispielregler auf 20 Prozent','Stelle Beispielzeit auf 18:30','Drücke Beispieltaste','Öffne Beispielrollo']],
    ];
    for(const [label,examples] of cases){
      const group=this.node('details');group.append(this.node('summary',label));
      for(const example of examples)group.append(this.button(example,()=>{
        deviceBox.open=true;deviceInput.value=example;deviceInput.focus();
      }));
      acceptance.append(group);
    }
    test.append(acceptance);

    const input=this.node('textarea');input.placeholder=t('Eine Anfrage pro Zeile','One request per line');const model=this.node('input');model.placeholder=t('Optional: Modellname','Optional: model name');const output=this.node('pre');
    const run=this.button(t('Testreihe starten','Run tests'),async()=>{run.disabled=true;output.textContent='';try{for(const text of input.value.split('\n').map(s=>s.trim()).filter(Boolean).slice(0,100)){try{const result=await this._hass.callWS({type:'nova_assistant/test',text,prompt_profile:profileA.value,...(model.value.trim()?{model:model.value.trim()}:{})});output.textContent+=text+'\n'+JSON.stringify(result,null,2)+'\n\n';}catch(e){output.textContent+=text+'\n'+(e.message||'Error')+'\n\n';}}}finally{run.disabled=false;}});
    const discover=this.button(t('Installierte Modelle laden','Discover installed models'),async()=>{try{const result=await this._hass.callWS({type:'nova_assistant/models'});const list=this.node('datalist');list.id='nova-model-list';for(const name of result.models){const opt=this.node('option');opt.value=name;list.append(opt);}test.querySelector('#nova-model-list')?.remove();test.append(list);model.setAttribute('list',list.id);modelB.setAttribute('list',list.id);output.textContent=result.models.join(', ');}catch(e){output.textContent=e.message||'Error';}});
    const modelB=this.node('input');modelB.placeholder=t('Zweites Modell für Vergleich','Second model for comparison');
    const expected=this.node('textarea');expected.placeholder=t('Erwartete Intent-IDs je Zeile, mehrere mit Komma; leer = nur Laufzeit','Expected intent IDs per line, comma-separated; blank = latency only');
    const results=[];const benchmarkRuns=[];
    const profileLabel=r=>r.name+(r.builtin?' · '+t('Fest eingebaut','Built in'):' · r'+r.revision)+(r.id===this.library.active?' · '+t('Aktiv','Active'):'')+(r.protected?' · '+t('Geschützt','Protected'):'')+(r.archived?' · '+t('Archiv','Archived'):'');
    const profiles=this.library.profiles.filter(r=>!r.archived).map(r=>[r.id,profileLabel(r)]);
    const profileBlock=this.node('div');const profileA=this.pick(profileBlock,t('Prompt-Profil A','Prompt profile A'),profiles,this.library.active,()=>{});const profileB=this.pick(profileBlock,t('Prompt-Profil B','Prompt profile B'),profiles,this.library.active,()=>{});
    profileA.setAttribute('aria-label',t('Prompt-Profil A','Prompt profile A'));profileB.setAttribute('aria-label',t('Prompt-Profil B','Prompt profile B'));
    const updateTestProfiles=()=>{for(const select of [profileA,profileB]){const value=select.value;select.replaceChildren();for(const r of this.library.profiles.filter(r=>!r.archived)){const option=this.node('option',profileLabel(r));option.value=r.id;select.append(option);}select.value=this.library.profiles.some(r=>r.id===value&&!r.archived)?value:this.library.active;}};
    const promptSection=this.node('section');pages.profiles.append(promptSection);
    const renderLibrary=(selected=this.library.active,message='')=>{
      promptSection.replaceChildren(this.node('h2',t('Prompt-Profile','Prompt profiles')));
      const note=this.node('p',t('Profile werden lokal gespeichert. Speichern oder Importieren aktiviert nichts. Alte Revisionen bleiben unverändert.','Profiles are stored locally. Saving or importing does not activate anything. Old revisions remain immutable.'));note.className='notice';promptSection.append(note);
      promptSection.append(this.node('p',t('Aktiv: ','Active: ')+this.library.active));
      this.field(promptSection,t('Archivierte Revisionen anzeigen','Show archived revisions'),!!this.showArchived,v=>{this.showArchived=v;renderLibrary(v?selected:this.library.active);},'checkbox');
      const available=[['',t('Neues Profil','New profile')],...this.library.profiles.filter(r=>this.showArchived||!r.archived).map(r=>[r.id,profileLabel(r)])];
      const pick=this.pick(promptSection,t('Profil / Revision','Profile / revision'),available,selected,v=>renderLibrary(v));
      const row=this.library.profiles.find(r=>r.id===selected);
      const slug=this.field(promptSection,t('Profil-ID (a–z, 0–9, _)','Profile ID (a–z, 0–9, _)'),row?.slug||'',()=>{});
      slug.maxLength=32;slug.readOnly=!!row;
      const name=this.field(promptSection,t('Profilname','Profile name'),row?.name||'',()=>{});name.maxLength=80;
      const instructions=this.field(promptSection,t('Klassifizierungsprompt','Classification prompt'),row?.instructions||'',()=>{},'textarea');instructions.maxLength=8000;instructions.style.minHeight='220px';
      name.readOnly=!!row?.builtin;instructions.readOnly=!!row?.builtin;
      const fingerprint=this.node('p',row?('SHA-256: '+row.sha256):'');fingerprint.className='muted';fingerprint.style.overflowWrap='anywhere';promptSection.append(fingerprint);
      const hint=this.node('p',t('Intent-Katalog, JSON-Schema und Ausführungsvalidierung werden weiterhin von Nova vorgegeben.','The intent catalog, JSON schema and execution validation are still supplied by Nova.'));hint.className='muted';promptSection.append(hint);
      const status=this.node('p',message);status.setAttribute('role','status');
      const actions=this.node('div');actions.className='actions';
      const latest=s=>this.library.revision_heads?.[s]??Math.max(0,...this.library.profiles.filter(r=>r.slug===s).map(r=>r.revision));
      let busy=false;let changed=false;for(const el of [slug,name,instructions])el.addEventListener('input',()=>{changed=true;});
      const run=async fn=>{if(busy)return;busy=true;const controls=[...promptSection.querySelectorAll('button,input,select,textarea')].map(b=>[b,b.disabled]);for(const [b] of controls)b.disabled=true;try{await fn();}catch(e){status.textContent=e.code==='conflict'?t('Konflikt: Seite neu laden und erneut prüfen.','Conflict: refresh and review again.'):t('Profilvorgang fehlgeschlagen: ','Profile operation failed: ')+(e.message||e.code||'Error');}finally{busy=false;for(const [b,was] of controls)b.disabled=was;}};
      const accept=(result,msg)=>{this.library={active:result.active,profiles:result.profiles,revision_heads:result.revision_heads};this.data.options.router_prompt=result.active;updateTestProfiles();renderLibrary(result.saved||(result.profiles.some(r=>r.id===selected&&(this.showArchived||!r.archived))?selected:result.active),msg);};
      const save=this.button(t('Als neue Revision speichern','Save as new revision'),()=>run(async()=>{
        const key=slug.value.trim();if(!key||!name.value.trim()||!instructions.value.trim())throw Error(t('Alle Felder ausfüllen.','Complete all fields.'));
        const revision=latest(key);
        if(!row&&revision)throw Error(t('Diese ID existiert bereits. Wähle die vorhandene Revision oder eine neue ID.','ID already exists. Select an existing revision or a new ID.'));
        const result=await this._hass.callWS({type:'nova_assistant/profile_save',slug:key,name:name.value,instructions:instructions.value,expected_revision:revision});
        accept(result,t('Revision gespeichert – nicht aktiviert.','Revision saved – not activated.'));
      }));save.className='primary';save.dataset.profileSave='true';save.disabled=!!row?.builtin;actions.append(save);
      if(row){
        actions.append(this.button(t('Duplizieren','Duplicate'),()=>{renderLibrary('');const inputs=promptSection.querySelectorAll('input:not([type=checkbox])');inputs[0].value=(row.slug||row.id).slice(0,27)+'_copy';inputs[1].value=row.name+' (Kopie)';promptSection.querySelector('textarea').value=row.instructions;}));
        actions.append(this.button(t('JSON exportieren','Export JSON'),()=>run(async()=>{if(changed&&!confirm(t('Nur die gespeicherte Revision exportieren?','Export the saved revision only?')))return;const payload=await this._hass.callWS({type:'nova_assistant/profile_export',profile:row.id});const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));const a=this.node('a');a.href=url;a.download='nova-prompt-'+(row.slug||row.id)+'-r'+(row.revision||0)+'.json';a.click();URL.revokeObjectURL(url);})));
        if(row.id!==this.library.active&&!row.archived)actions.append(this.button(t('Diese Revision aktivieren','Activate this revision'),()=>run(async()=>{if(!confirm(t('Gespeicherte Revision jetzt aktivieren? Nur nach erfolgreichem Test empfohlen.','Activate saved revision now? Recommended only after successful testing.')))return;const result=await this._hass.callWS({type:'nova_assistant/profile_activate',profile:row.id,expected_active:this.library.active});accept(result,t('Aktiviert – kein HA-Neustart.','Activated – no HA restart.'));})));
        if(!row.archived)actions.append(this.button(t('Im Testlabor auswählen','Select in test lab'),()=>{profileB.value=row.id;showTab('test');}));
        if(!row.builtin){
          const change=(action,confirmDelete='')=>run(async()=>{
            if(changed&&!confirm(t('Ungespeicherte Eingaben verwerfen?','Discard unsaved edits?')))return;
            const result=await this._hass.callWS({type:'nova_assistant/profile_status',profile:row.id,action,expected_active:this.library.active,expected_sha:row.sha256,expected_archived:!!row.archived,expected_protected:!!row.protected,confirm_delete:confirmDelete});
            accept(result,t('Bibliothek aktualisiert – aktiver Prompt unverändert.','Library updated – active prompt unchanged.'));
          });
          if(!row.archived)actions.append(this.button(row.protected?t('Schutz aufheben','Unprotect'):t('Als Backup schützen','Protect as backup'),()=>{if(!row.protected||confirm(t('Backup-Schutz wirklich aufheben?','Remove backup protection?')))change(row.protected?'unprotect':'protect');}));
          if(row.archived){
            actions.append(this.button(t('Wiederherstellen','Restore'),()=>change('restore')));
            const remove=this.button(t('Endgültig löschen','Permanently delete'),()=>{const typed=prompt(t('Zuerst JSON exportieren und sicher aufbewahren. Zum endgültigen Löschen die Profil-ID eingeben: ','Export JSON and store it safely first. To permanently delete, type the profile ID: ')+row.id);if(typed===row.id)change('delete',typed);});remove.className='danger';actions.append(remove);
          }else if(!row.protected&&row.id!==this.library.active)actions.append(this.button(t('Archivieren','Archive'),()=>{if(confirm(t('Inaktive Revision archivieren? Sie kann später wiederhergestellt werden.','Archive inactive revision? It can be restored later.')))change('archive');}));
        }
      }
      promptSection.append(actions);
      const importBox=this.node('details');importBox.append(this.node('summary',t('JSON importieren','Import JSON')));
      const file=this.node('input');file.type='file';file.accept='.json,application/json';const target=this.field(importBox,t('Ziel-Profil-ID (optional)','Target profile ID (optional)'),'',()=>{});target.maxLength=32;importBox.append(file);
      importBox.append(this.button(t('Datei als Revision importieren','Import file as revision'),()=>run(async()=>{const f=file.files[0];if(!f||f.size>100000)throw Error(t('JSON-Datei bis 100 kB wählen.','Select JSON file up to 100 kB.'));const payload=JSON.parse(await f.text());const key=target.value.trim()||payload.slug;const revision=latest(key);if(!confirm(t('Import als neue, inaktive Revision speichern?','Import as a new, inactive revision?')))return;const result=await this._hass.callWS({type:'nova_assistant/profile_import',payload,slug:key,expected_revision:revision});accept(result,t('Importiert – nicht aktiviert.','Imported – not activated.'));})));promptSection.append(importBox,status);
    };
    renderLibrary();
    const residency=this.node('pre');
    const inspect=this.button(t('Geladene Modelle / VRAM','Loaded models / VRAM'),async()=>{try{const r=await this._hass.callWS({type:'nova_assistant/running_models'});residency.textContent=JSON.stringify(r.models.map(m=>({model:m.name,MiB:m.size===undefined?null:Math.round(m.size/1048576),VRAM_MiB:m.size_vram===undefined?null:Math.round(m.size_vram/1048576),context:m.context_length})),null,2);}catch(e){residency.textContent=e.message||'Error';}});
    const unload=this.node('input');unload.type='checkbox';const unloadLabel=this.node('label',t('Nach jeder Testanfrage entladen (Kaltstartvergleich)','Unload after every test request (cold-start comparison)'));unloadLabel.append(unload);
    const compare=this.button(t('Modelle vergleichen','Compare models'),async()=>{
      const models=[{model:model.value.trim()||this.data.options.router_model,profile:profileA.value},{model:modelB.value.trim()||model.value.trim()||this.data.options.router_model,profile:profileB.value}];
      const cases=input.value.split('\n').map((text,index)=>({text:text.trim(),expected:(expected.value.split('\n')[index]||'').split(',').map(s=>s.trim()).filter(Boolean)})).filter(c=>c.text).slice(0,100);
      if(!cases.length||models.length!==2||(models[0].model===models[1].model&&models[0].profile===models[1].profile)){output.textContent=t('Unterschiedliche Modelle oder Prompt-Profile und mindestens eine Anfrage wählen.','Choose different models or prompt profiles and at least one request.');return;}
      compare.disabled=true;run.disabled=true;results.length=0;benchmarkRuns.length=0;output.textContent=t('Simulation läuft; beide Modelle können VRAM belegen.','Simulation running; both models may occupy VRAM.')+'\n';
      try{
        for(const {model:m,profile} of models){
          const runInfo={model:m,profile,prompt_sha256:this.library.profiles.find(r=>r.id===profile)?.sha256||null,status:'running',planned:cases.length,warmup:null};benchmarkRuns.push(runInfo);
          const keep=unload.checked?{keep_alive:0}:m===this.data.options.router_model?{}:{keep_alive:120};
          if(!unload.checked){output.textContent+='\n'+m+': '+t('Aufwärmaufruf (nicht gewertet)','Warm-up (not scored)')+'\n';try{runInfo.warmup=await this._hass.callWS({type:'nova_assistant/test',text:(this.rules.find(r=>r.enabled!==false&&['read','sum','balance','forecast','list','events'].includes(r.operation))?.label||t('Hallo Nova.','Hello Nova.')),model:m,prompt_profile:profile,...keep});}catch(e){runInfo.status='warmup_failed';runInfo.warmup={error:e.code||'test_failed'};output.textContent+=t('Aufwärmen fehlgeschlagen: ','Warm-up failed: ')+(e.code||'test_failed')+'\n';continue;}}
          for(const c of cases){
            const start=performance.now();
            try{
              const response=await this._hass.callWS({type:'nova_assistant/test',text:c.text,model:m,prompt_profile:profile,...keep});
              const ids=response.plan.map(x=>x[0]);
              results.push({model:m,profile,text:c.text,expected:c.expected,actual:ids,seconds:response.seconds,metrics:response.metrics||{},correct:c.expected.length?JSON.stringify(ids)===JSON.stringify(c.expected):null,error:null});
            }catch(e){results.push({model:m,profile,text:c.text,expected:c.expected,actual:[],seconds:(performance.now()-start)/1000,correct:c.expected.length?false:null,error:e.code||'test_failed',detail:e.message||''});}
          }
          runInfo.status='complete';
          const rows=results.filter(r=>r.model===m&&r.profile===profile),rated=rows.filter(r=>r.correct!==null),ok=rows.filter(r=>!r.error),avg=ok.length?ok.reduce((a,b)=>a+b.seconds,0)/ok.length:null;
          output.textContent+='\n'+m+': '+t('Korrekt','Correct')+' '+rated.filter(r=>r.correct).length+'/'+rated.length+' · '+t('Fehler','Errors')+' '+(rows.length-ok.length)+' · Ø '+(avg===null?'–':avg.toFixed(2)+' s')+' · '+profile+'\n'+JSON.stringify(rows,null,2)+'\n';
        }
      }finally{compare.disabled=false;run.disabled=false;}
    });
    const report=this.button(t('Vergleich exportieren','Export comparison'),()=>{if(!benchmarkRuns.length)return;const url=URL.createObjectURL(new Blob([JSON.stringify({version:2,simulation:true,runs:benchmarkRuns,results},null,2)],{type:'application/json'}));const a=this.node('a');a.href=url;a.download='nova-benchmark.json';a.click();URL.revokeObjectURL(url);});
    const desc=this.node('p',t('Nur Klassifizierung, keine Geräteaktionen. Bis zu 100 Testfragen. Vergleiche Modelle oder Prompt-Profile; die erwarteten Intents sind optional.','Classification only, no device actions. Up to 100 questions. Compare models or prompt profiles; expected intents are optional.'));desc.className='muted';test.append(desc);
    const modelsBlock=this.node('div');modelsBlock.append(this.node('h3',t('1 · Modelle','1 · Models')),model,modelB,profileBlock,discover,inspect,residency,unloadLabel);
    const questions=this.node('div');questions.append(this.node('h3',t('2 · Testfragen','2 · Test questions')),input,expected);
    const buttons=this.node('div');buttons.className='actions';run.className='primary';buttons.append(run,compare,report);
    test.append(modelsBlock,questions,buttons,output);pages.test.append(test);
    const stats=this.node('section');stats.append(this.node('h2',t('Lokale Diagnose','Local diagnostics')));
    const records=this.data.stats||[];stats.append(this.node('p',records.length+' '+t('Aufrufe','requests')+(records.length?' · Ø '+(records.reduce((a,b)=>a+b.seconds,0)/records.length).toFixed(2)+' s':'')),this.button(t('Aktualisieren','Refresh'),()=>this.load()));stats.append(this.node('p',t('Aufbewahrung','Retention')+': '+this.data.options.diagnostic_days+' '+t('Tage','days')+' · '+t('Gesprächstexte','Conversation text')+': '+(this.data.options.diagnostic_text?t('an','on'):t('aus','off'))));
    const timed=records.filter(r=>Number.isFinite(r.routing_seconds));
    const modelRequests=records.filter(r=>Number.isFinite(r.api_seconds)).length;
    const reasonLabels={policy_denied:t('Freigabe fehlt','Policy denied'),collision:t('Zielkollision','Target collision'),category:t('Gerätekategorie','Device category'),wrong_room:t('Raum passt nicht','Room mismatch'),no_target:t('Kein eindeutiges Ziel','No unique target'),unavailable:t('Gerät nicht erreichbar','Device unavailable'),no_candidates:t('Keine passende Auswahl','No eligible proposals'),no_match:t('Modell ohne Treffer','Model returned no match')};
    for(const [reason,label] of Object.entries(reasonLabels)){
      const count=records.filter(r=>r.routing_reason===reason).length;
      if(count)stats.append(this.node('p',label+' · '+count));
    }

    stats.append(this.node('p',modelRequests+' '+t('Anfragen mit Modell-API','Requests using model API')));
    const percentile=(a,p)=>a.length?a.slice().sort((x,y)=>x-y)[Math.max(0,Math.ceil(p*a.length)-1)].toFixed(3)+' s':'–';
    stats.append(this.node('p',t('Gesamtdauer p50 / p95','Total p50 / p95')+': '+percentile(records.map(r=>r.seconds),.5)+' / '+percentile(records.map(r=>r.seconds),.95)));
    for(const [source,label] of [['exact_read',t('Schnellpfad','Fast path')],['intent_cache',t('Intent-Cache','Intent cache')],['hybrid_local',t('Hybrid lokal','Hybrid local')],['hybrid_cache',t('Hybrid-Cache','Hybrid cache')],['hybrid_intent',t('Hybrid-Modellauswahl','Hybrid model selection')],['semantic_measurement',t('KI-Messfrage','AI measurement')],['dynamic_read',t('Direkte Messung','Direct measurement')],['followup_history',t('Verlaufsfolgefrage','Historical follow-up')],['followup_read',t('Messfolgefrage','Measurement follow-up')],['device_command',t('Geräte-Schnellpfad','Exact device command')],['ollama','Ollama'],['light_pilot',t('Licht-Schnellpfad','Exact lighting')],['semantic_light',t('KI-Licht','AI lighting')],['semantic_light_shadow',t('KI-Licht-Simulation','AI lighting shadow')]]){const rows=timed.filter(r=>r.source===source);if(rows.length)stats.append(this.node('p',label+' · '+rows.length+' · p50 / p95: '+percentile(rows.map(r=>r.routing_seconds),.5)+' / '+percentile(rows.map(r=>r.routing_seconds),.95)));}
    for(const [key,label] of [['eligibility_seconds',t('Rechteprüfung','Eligibility')],['queue_seconds',t('Warten auf den Modellaufruf','Model request queue')],['api_seconds',t('Modell-API','Model API')],['overhead_seconds',t('API-Overhead (Wartezeit/Transport)','API overhead (wait/transport)')],['load_seconds',t('Modell laden','Model loading')],['prompt_eval_seconds',t('Prompt-Verarbeitung','Prompt evaluation')],['eval_seconds',t('Generierung','Generation')],['response_seconds',t('Antwortverarbeitung','Response processing')]]){const values=records.map(r=>r[key]).filter(Number.isFinite);if(values.length)stats.append(this.node('p',label+' · p50 / p95: '+percentile(values,.5)+' / '+percentile(values,.95)));}
    const qualityBox=this.node('details');qualityBox.append(this.node('summary',t('Datenqualität','Data quality')));
    const qualityRows=records.slice().reverse().flatMap(r=>(r.data_quality||[]).map(d=>({...d,time:r.time})));
    const qualityLabels={pv_zero_assumed:t('0 W angenommen – nicht gemessen','0 W assumed – not measured'),ok:t('Gültig','Valid'),fallback:t('Ersatzquelle','Fallback'),conflict:t('Abweichung','Conflict'),conflict_unresolved:t('Widerspruch ohne sicheren Wert','Unresolved conflict'),inconsistent_balance:t('Unplausible Bilanz','Inconsistent balance'),stale_source_status:t('Quellenstatus veraltet','Stale source status'),unavailable:t('Nicht verfügbar','Unavailable'),stale:t('Veraltet','Stale'),valid:t('Gültig','Valid'),unit_mismatch:t('Falsche Einheit','Unit mismatch'),out_of_range:t('Außerhalb Grenzen','Out of range'),missing_timestamp:t('Zeitstempel fehlt','Missing timestamp'),future_timestamp:t('Zeitstempel in Zukunft','Future timestamp'),not_numeric:t('Kein Zahlenwert','Not numeric'),invalid_source_status:t('Quellenstatus ungültig','Invalid source status'),invalid_receipt:t('Datensatzempfang ungültig/veraltet','Receipt invalid/stale'),time_skew:t('Zeitlich nicht vergleichbar','Timestamp skew'),history_complete:t('Statistikintervalle vollständig','Statistics complete'),history_partial:t('Teilstatistik','Partial statistics'),history_unavailable:t('Keine Statistik','No statistics'),history_source:t('Statistikquelle','Statistics source')};
    if(!qualityRows.length)qualityBox.append(this.node('p',t('Noch keine Abfrage mit aktivem Qualitätsprofil.','No request with an enabled quality profile yet.')));
    for(const d of qualityRows.slice(0,30)){qualityBox.append(this.node('p',new Date(d.time*1000).toLocaleString()+' · '+d.route+(d.operand!==undefined?' #'+(d.operand+1):'')+' · '+(qualityLabels[d.status]||d.status)+(d.source?' · '+d.source+' · '+Math.round(d.age_seconds)+' s':'')+(typeof d.coverage==='number'?' · '+(d.coverage*100).toFixed(1)+' % · '+d.missing_hour_count+' '+t('fehlende Stunden','missing hours'):'')));for(const src of d.sources||[])qualityBox.append(this.node('p',src.entity+' · '+(qualityLabels[src.status]||src.status)+(typeof src.age_seconds==='number'?' · '+Math.round(src.age_seconds)+' / '+src.max_age+' s':'')));}
    const snapshotBox=this.node('div');
    const snapshotButton=this.button(t('Quellen jetzt prüfen','Check sources now'),async()=>{snapshotButton.disabled=true;snapshotBox.replaceChildren();try{
      const data=await this._hass.callWS({type:'nova_assistant/quality_snapshot'});
      snapshotBox.append(this.node('p',t('Geprüft: ','Checked: ')+new Date(data.checked_at).toLocaleString()));
      if(!data.rows.length)snapshotBox.append(this.node('p',t('Keine freigegebenen Qualitätsprofile.','No approved quality profiles.')));
      for(const d of data.rows){snapshotBox.append(this.node('p',d.route+(d.operand!==undefined?' #'+(d.operand+1):'')+' · '+(qualityLabels[d.status]||d.status)+(d.source?' · '+d.source+' · '+Math.round(d.age_seconds)+' s':'')));for(const src of d.sources||[])snapshotBox.append(this.node('p',src.entity+' · '+(qualityLabels[src.status]||src.status)+(typeof src.age_seconds==='number'?' · '+Math.round(src.age_seconds)+' / '+src.max_age+' s':'')));}
    }catch(e){snapshotBox.append(this.node('p',e.message||'Error'));}finally{snapshotButton.disabled=false;}});
    qualityBox.append(snapshotButton,snapshotBox);
    const historyBox=this.node('details');historyBox.append(this.node('summary',t('Historische Daten prüfen','Inspect historical data')));
    historyBox.append(this.node('p',t('Nur bereits freigegebene numerische Sensoren oder konfigurierte Energiebilanzen. Vollständige Recorder-Stunden werden ausgewertet; Datenlücken und Randstunden werden nicht hochgerechnet. Maximal 1.830 Tage pro Abfrage. Zeiten beziehen sich auf die Zeitzone dieses Browsers.','Only already approved numeric sensors or configured energy balances. Complete Recorder hours are aggregated; gaps and boundary hours are not extrapolated. Up to 1,830 days per request. Times use this browser’s timezone.')));
    const historyRoute=this.pick(historyBox,t('Lese-Intent','Read intent'),[['','—'],...this.data.options.rules.filter(r=>r.enabled!==false&&!r.attribute&&((r.operation==='read'&&r.entities?.length===1&&r.entities[0].startsWith('sensor.'))||(r.operation==='balance'&&r.history_sources?.length===3))).map(r=>[r.id,r.label])],'',()=>{});
    const historyStart=this.field(historyBox,t('Beginn','Start'),'',()=>{});historyStart.type='datetime-local';
    const historyEnd=this.field(historyBox,t('Ende','End'),'',()=>{});historyEnd.type='datetime-local';
    const historyOp=this.pick(historyBox,t('Auswertung','Aggregation'),[['energy',t('Energieverbrauch / Ertrag','Energy change')],['mean',t('Mittelwert','Mean')],['min',t('Minimum','Minimum')],['max',t('Maximum','Maximum')]],'mean',()=>{});
    const historyOutput=this.node('p');
    const historyRun=this.button(t('Historie prüfen','Inspect history'),async()=>{historyRun.disabled=true;try{if(!historyRoute.value||!historyStart.value||!historyEnd.value)throw Error(t('Intent und Zeitraum auswählen.','Select intent and period.'));const a=new Date(historyStart.value),b=new Date(historyEnd.value);const r=await this._hass.callWS({type:'nova_assistant/history_preview',route:historyRoute.value,start:a.toISOString(),end:b.toISOString(),aggregation:historyOp.value});historyOutput.textContent=(r.value===null?t('Kein belastbarer Wert','No reliable value'):Number(r.value).toLocaleString(de?'de-DE':'en',{maximumFractionDigits:3})+' '+r.unit)+' · '+t('Recorder-Stundenabdeckung','Recorder hourly coverage')+': '+Math.round(r.coverage*100)+' % · '+(r.status==='partial'?t('Teilwert, nicht hochgerechnet','Partial, not extrapolated'):r.status==='complete'?t('Statistikintervalle vollständig','Statistical intervals complete'):t('Nicht verfügbar','Unavailable'));}catch(e){historyOutput.textContent=e.message||'Error';}finally{historyRun.disabled=false;}});
    historyBox.append(historyRun,historyOutput);qualityBox.append(historyBox);
    stats.append(qualityBox);
    const outcomeLabels={success:t('Verarbeitet','Processed'),unresolved:t('Nicht zugeordnet','Unresolved'),policy_rejected:t('Sicherheitsgrenze','Policy rejected'),data_unavailable:t('Daten nicht verfügbar','Data unavailable'),invalid_output:t('Ungültige Modellantwort','Invalid model output'),timeout:t('Zeitüberschreitung','Timeout'),connection_error:t('Verbindungsfehler','Connection error'),execution_error:t('Ausführungsfehler','Execution error'),confirmation_required:t('Bestätigung erforderlich','Confirmation required'),cancelled:t('Abgebrochen','Cancelled'),no_pending_confirmation:t('Keine offene Bestätigung','No pending confirmation'),unverified:t('Zielzustand unbestätigt','Unverified'),command_sent:t('Effektbefehl angenommen','Effect command accepted'),simulation:t('Simulation ohne Aktion','Simulation without action'),partial_success:t('Teilweise verarbeitet','Partially processed'),legacy_unknown:t('Alteintrag ohne Kategorie','Legacy uncategorized')};
    for(const [phase,label] of [['queue',t('Warteschlange','Queue')],['headers',t('Bis zu den HTTP-Headern','Before HTTP headers')],['body',t('Beim Lesen der Antwort','Reading the response')]]){
      const count=records.filter(r=>r.timeout_phase===phase).length;
      if(count)stats.append(this.node('p',t('Modell-Zeitüberschreitung','Model timeout')+' · '+label+' · '+count));
    }
    for(const [key,label] of Object.entries(outcomeLabels)){const count=records.filter(r=>(r.outcome||'legacy_unknown')===key).length;if(count)stats.append(this.node('p',label+': '+count));}
    const reviewLabels={correct:t('Korrekt','Correct'),incorrect:t('Falsch','Incorrect'),uncertain:t('Unklar','Uncertain'),clear:t('Bewertung entfernen','Clear review')};
    stats.append(this.node('p',t('Verarbeitet bedeutet nicht automatisch inhaltlich korrekt. Bewertungen bleiben lokal und ändern keine Regeln. Ohne gespeicherten Gesprächsinhalt nur bewerten, wenn die konkrete Anfrage bekannt ist.','Processed does not imply semantic correctness. Reviews stay local and never change rules. Without stored conversation text, review only if you know the original request.')));
    const details=this.node('details');details.append(this.node('summary',t('Letzte Aufrufe und Bewertungen','Recent calls and reviews')));
    for(const r of records.slice(-30).reverse()){
      const row=this.node('div');row.className='test-row';row.append(this.node('p',new Date(r.time*1000).toLocaleString()+' · '+r.seconds+' s · '+(r.source||'—')+(r.model_variant?' / '+r.model_variant:'')+' · '+(outcomeLabels[r.outcome]||outcomeLabels.legacy_unknown)+' · '+r.routes.join(', ')+(r.utterance?' · '+r.utterance+' → '+r.reply:'')));
      if(r.id){
        let verdict=r.review||'uncertain',expected=r.expected_route||'';
        const verdictSelect=this.pick(row,t('Manuelle Bewertung','Manual review'),Object.entries(reviewLabels),verdict,v=>{verdict=v;target.disabled=v!=='incorrect';});
        const readOps=new Set(['read','sum','balance','forecast','list','events','frigate_events']);
        const target=this.pick(row,t('Erwarteter Lese-Intent (optional)','Expected read intent (optional)'),[['','—'],...this.data.options.rules.filter(x=>x.enabled!==false&&readOps.has(x.operation)).map(x=>[x.id,x.label])],expected,v=>expected=v);
        target.disabled=verdict!=='incorrect';
        const result=this.node('p',r.review?reviewLabels[r.review]:t('Noch nicht bewertet','Not reviewed'));
        const save=this.button(t('Bewertung speichern','Save review'),async()=>{save.disabled=true;try{await this._hass.callWS({type:'nova_assistant/review_diagnostic',record_id:r.id,verdict,expected_route:verdict==='incorrect'?(expected||null):null});result.textContent=t('Gespeichert – keine Regeländerung','Saved – no rule change');}catch(e){result.textContent=e.message||'Error';}finally{save.disabled=false;}});
        row.append(save,result);
        if(r.review==='incorrect'&&r.expected_route){
          const learn=this.node('details');learn.append(this.node('summary',t('Lesephrase lernen','Learn read phrase')));
          learn.append(this.node('p',t('Nur eine eigenständige, eindeutig gemeinte Leseanfrage übernehmen. Das Speichern der Bewertung allein ändert nichts.','Only use one standalone, unambiguous read request. Saving the review alone changes nothing.')));
          const phrase=this.field(learn,t('Bestätigte genaue Lesephrase','Confirmed exact read phrase'),r.utterance||'',()=>{});phrase.maxLength=100;
          const proposalStatus=this.node('p');let proposal=null;
          const stage=this.button(t('In Regelentwurf übernehmen','Stage in rule draft'),()=>{if(!proposal)return;if(JSON.stringify(this.rules)!==JSON.stringify(this.data.options.rules)||this.data.rules_sha256!==proposal.base_sha256){proposalStatus.textContent=t('Regeln geändert – erst speichern oder neu laden.','Rules changed – save or reload first.');return;}if(!confirm(t('Geprüften Alias nur als Entwurf übernehmen? Anschließend Regeln bewusst speichern.','Stage verified alias only? Explicitly save the rules afterwards.')))return;this.rules=structuredClone(proposal.rules);this.tab='intents';this.openRules.add(r.expected_route);this.render();});stage.disabled=true;
          const exportCase=this.button(t('Testfall exportieren','Export test case'),()=>{if(!proposal)return;const url=URL.createObjectURL(new Blob([JSON.stringify({cases:[proposal.case]},null,2)],{type:'application/json'}));const a=this.node('a');a.href=url;a.download='nova-local-regression.json';a.click();URL.revokeObjectURL(url);});exportCase.disabled=true;
          phrase.oninput=()=>{proposal=null;stage.disabled=true;exportCase.disabled=true;proposalStatus.textContent='';};
          const preview=this.button(t('Vorschlag prüfen','Check proposal'),async()=>{preview.disabled=true;const original=phrase.value;try{const candidate=await this._hass.callWS({type:'nova_assistant/preview_learning',record_id:r.id,phrase:original});if(phrase.value!==original)return;proposal=candidate;proposalStatus.textContent=t('Schnellpfad-Simulation: ','Fast-path simulation: ')+candidate.case.text+' → '+candidate.case.expected.join(', ')+t(' · noch nicht gespeichert',' · not saved');stage.disabled=false;exportCase.disabled=false;}catch(e){proposal=null;stage.disabled=true;exportCase.disabled=true;proposalStatus.textContent=e.message||'Error';}finally{preview.disabled=false;}});
          learn.append(preview,proposalStatus,stage,exportCase);row.append(learn);
        }
      }
      details.append(row);
    }
    stats.append(details);
    stats.append(this.button(t('Diagnose löschen','Clear diagnostics'),async()=>{if(!confirm(t('Lokale Nova-Diagnosedaten löschen?','Clear local Nova diagnostic data?')))return;try{await this._hass.callWS({type:'nova_assistant/clear_diagnostics'});await this.load();}catch(e){stats.append(this.node('p',e.message||'Error'));}}));pages.diagnostics.append(stats);
    const info=this.node('section');info.append(this.node('h2',t('Modelle und Sicherheit','Models and safety')),this.node('p',t('Modelle und Berechtigungsmodus in den nativen Integrationseinstellungen ändern. Geräteaktionen sind standardmäßig aus und erfordern exakt erlaubte Befehle.','Change models and permissions in native integration options. Writes are off by default and require approved whole commands.')));const link=this.node('a',t('Integrationen öffnen','Open integrations'));link.href='/config/integrations';info.append(link);pages.overview.append(info);showTab(oldTab);
  }
}
if(!customElements.get('nova-assistant-panel'))customElements.define('nova-assistant-panel',NovaAssistantPanel);
