const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
// Load the pure helpers, not the DOM-dependent panel class.
const source=fs.readFileSync('custom_components/nova_assistant/panel.js','utf8');
const sandbox={};vm.createContext(sandbox);vm.runInContext(source.split('class NovaAssistantPanel')[0],sandbox);
const ev=(type,sec,data)=>({type,timestamp:new Date(Date.UTC(2026,0,1,0,0,sec)).toISOString(),data});
const normal=sandbox.novaAudioTrace([ev('run-start',0),ev('stt-start',1),ev('stt-vad-start',2),ev('stt-vad-end',5),ev('stt-end',6,{stt_output:{text:'private transcript'}}),ev('intent-start',6),ev('intent-end',7),ev('run-end',8)]);
assert.equal(normal.durations.Speech,3);assert.equal(normal.durations.AfterSpeech,1);assert.equal(normal.durations.STT,5);assert.equal(normal.durations.Total,8);
assert.equal(JSON.stringify(normal).includes('private transcript'),false);
const incomplete=sandbox.novaAudioTrace([ev('stt-start',1),ev('run-end',2)]);
const empty=sandbox.novaAudioTrace([ev('stt-start',1),ev('error',2,{code:'stt-no-text-recognized'})]);
const timeout=sandbox.novaAudioTrace([ev('stt-start',1),ev('error',2,{code:'stt-timeout'})]);
const stats=sandbox.novaAudioStats([normal,incomplete,empty,timeout,null]);
assert.equal(stats.voice,4);assert.equal(stats.counts.recognized,1);assert.equal(stats.counts.incomplete,1);assert.equal(stats.counts.empty,1);assert.equal(stats.counts.timeout,1);assert.equal(stats.quantiles.STT.n,1);
assert.equal(sandbox.novaAudioTrace([ev('intent-start',1)]),null);
assert.equal(sandbox.novaAudioTrace([ev('stt-start',3),ev('stt-end',2)]).durations.STT,null);
console.log('PASS: Audio metrics, incomplete runs, privacy and stage separation');
