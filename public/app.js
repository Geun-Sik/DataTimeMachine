'use strict';
const $=id=>document.getElementById(id),nf=new Intl.NumberFormat('ko-KR'),fmt=v=>nf.format(v),signed=v=>(v>0?'+':'')+fmt(v),deltaClass=v=>v<0?'negative':'positive';
let data,mode='population';
function elem(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node}
function reset(id){$(id).replaceChildren();return $(id)}
function metric(label,value,desc){let n=elem('div',undefined,'metric');n.append(elem('span',label),elem('strong',value),elem('small',desc));$('metrics').append(n)}
function row(cells){let tr=elem('tr');cells.forEach(([v,c])=>tr.append(elem('td',v,c)));$('tbody').append(tr)}
function head(xs){let tr=elem('tr');xs.forEach(x=>tr.append(elem('th',x)));reset('thead').append(tr);reset('tbody')}
function bar(label,value,max){let n=elem('div',undefined,'barrow'),track=elem('div',undefined,'bartrack'),fill=elem('div',undefined,'barfill'+(value<0?' down':''));fill.style.width=Math.max(2,100*Math.abs(value)/max)+'%';track.append(fill);n.append(elem('span',label),track,elem('span',signed(value),'barvalue '+deltaClass(value)));$('chart').append(n)}
function meta(a,b){let node=reset('metadata');[a,b].forEach((s,i)=>{let n=elem('div');n.append(elem('span',(i===0?'A':'B')+' · '+s.operation+' · '+fmt(s.rows)+' rows'),elem('b','Snapshot '+s.id),elem('span','Parent: '+(s.parent||'none')),elem('br'),elem('span','Committed '+new Date(s.committed_at).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST'),elem('br'),elem('span',s.files+' Parquet files / '+fmt(s.bytes)+' B'));node.append(n)})}
function switchMode(next){mode=next;['population','electricity'].forEach(x=>$(x).setAttribute('aria-pressed',String(x===mode)));let list=data[mode];['base','target'].forEach(id=>{reset(id);list.forEach((s,i)=>{let o=elem('option',s.period+' / '+fmt(s.rows)+' rows');o.value=String(i);$(id).append(o)})});$('base').value=String(Math.max(0,list.length-2));$('target').value=String(list.length-1);let s=reset('source');s.append('SOURCE · ');let a=elem('a',mode==='population'?'행정안전부 주민등록인구 ↗':'전력거래소 KPX ↗');a.href=data.sources[mode];s.append(a);render()}
function render(){let list=data[mode],a=list[Number($('base').value)],b=list[Number($('target').value)];if(!a||!b)return;reset('metrics');reset('chart');reset('timeline');$('historyCount').textContent=list.length+' VERSIONS';
list.slice().reverse().forEach(s=>{let n=elem('button',undefined,'snapshot'+(s.id===b.id?' active':''));n.setAttribute('aria-label',s.period+' 비교 스냅샷 선택');n.append(elem('strong',s.period),elem('span',fmt(s.rows)+' records · '+s.operation),elem('small',s.id));n.onclick=()=>{$('target').value=String(list.indexOf(s));render()};$('timeline').append(n)});
meta(a,b);let d=reset('delta');if(mode==='population'){
let diff=b.total-a.total;metric('비교 스냅샷 인구',fmt(b.total)+'명','공식 원본 합계');metric('인구 변화',signed(diff)+'명',((diff/a.total)*100).toFixed(3)+'%');metric('행정구역',fmt(b.rows)+'개','원본 분류 기준');metric('스냅샷',String(list.length)+'개','Iceberg commit versions');
d.append('공통 행정구역 기준 인구 변화',elem('strong',signed(diff)+'명',deltaClass(diff)));
const byA=new Map(a.comparable.map(r=>[r.region,r.population])),byB=new Map(b.comparable.map(r=>[r.region,r.population]));
let changes=[...byA.keys()].map(k=>({name:k,a:byA.get(k),b:byB.get(k),diff:byB.get(k)-byA.get(k)})).sort((x,y)=>Math.abs(y.diff)-Math.abs(x.diff));let max=Math.max(1,...changes.map(x=>Math.abs(x.diff)));
changes.slice(0,5).forEach(x=>bar(x.name,x.diff,max));head(['공통 권역','A (명)','B (명)','변화','변화율']);changes.forEach(x=>row([[x.name],[fmt(x.a)],[fmt(x.b)],[signed(x.diff),deltaClass(x.diff)],[(100*x.diff/x.a).toFixed(3)+'%',deltaClass(x.diff)]]));$('foot').textContent='2026-07 행정구역 개편: 개편 전 광주·전남 합산과 개편 후 전남광주통합특별시를 비교합니다. 원본 지역 수는 각 시점 분류 그대로 보존합니다.';
}else{
let diff=b.rows-a.rows;metric('비교 스냅샷 실측',fmt(b.rows),'5분 간격 누적 관측');metric('레코드 변화',signed(diff),'A 대비 B');metric('평균 수요',fmt(b.average_mw)+' MW','누적 구간 평균');metric('누락 간격',fmt(b.missing_intervals),'보간 처리하지 않음');
d.append('누적 스냅샷 레코드 변화',elem('strong',signed(diff)+'건',deltaClass(diff)));
let aa=new Map(a.periods.map(x=>[x.period,x])),bb=new Map(b.periods.map(x=>[x.period,x]));let keys=[...new Set([...aa.keys(),...bb.keys()])].sort();let changes=keys.map(k=>({period:k,a:aa.get(k),b:bb.get(k),diff:(bb.get(k)?.rows||0)-(aa.get(k)?.rows||0)}));let max=Math.max(1,...changes.map(x=>Math.abs(x.diff)));changes.filter(x=>x.diff).slice(-6).forEach(x=>bar(x.period,x.diff,max));if(!changes.some(x=>x.diff))$('chart').append(elem('div','추가·삭제된 관측 없음','muted'));
head(['기간','A 건수','B 건수','변화','B 평균 MW','B 최대 MW']);changes.forEach(x=>row([[x.period],[fmt(x.a?.rows||0)],[fmt(x.b?.rows||0)],[signed(x.diff),deltaClass(x.diff)],[x.b?fmt(x.b.average_mw):'—'],[x.b?fmt(x.b.peak_mw):'—']]));$('foot').textContent='공식 KPX 5분 실측을 자료 기준일 순으로 누적 재생했습니다. 12월 말까지가 아니라 실제 마지막 관측 '+b.end+' (KST)까지 포함합니다.';
}
$('simulation').textContent='미리보기는 브라우저의 표시 상태만 변경합니다.';
}
function ready(){let v=data.engine;$('versions').textContent='PyIceberg '+v.pyiceberg+' · DuckDB '+v.duckdb;
let rr=data.rollback,rb=reset('rollbackEvidence');[['롤백 전 최신 상태',fmt(rr.before_total)+'명'],['롤백 후 복원 상태',fmt(rr.restored_total)+'명'],['더 최신 버전 독립 조회',fmt(rr.newer_still_readable)+'명']].forEach(([k,v])=>{let n=elem('div');n.append(elem('span',k),elem('b',v));rb.append(n)});
let names={population_source_reconciliation:'공식 인구 합계 대조',historical_snapshot_hashes:'역사적 스냅샷 해시',energy_snapshot_counts:'전력 스냅샷 건수',historical_unique_timestamps:'시각 중복 없음',real_iceberg_rollback:'실제 Iceberg 롤백',upstream_unchanged:'원본 읽기 전용'};Object.entries(data.tests).forEach(([k,v])=>{let n=elem('div',undefined,'check');n.append(elem('b',v?'✓':'!'),elem('span',names[k]||k));$('checks').append(n)});
let receipts=reset('receipts');let known=new Set();data.population.forEach(x=>{if(known.has(x.source_sha256))return;known.add(x.source_sha256);let n=elem('div',undefined,'receipt');n.append(elem('span','MOIS 주민등록인구 원본 · '+x.period),elem('code','SHA-256 '+x.source_sha256));receipts.append(n)});data.energy_receipts.forEach(x=>{let n=elem('div',undefined,'receipt');n.append(elem('span',x.file+' · '+fmt(x.rows)+'행'),elem('code','SHA-256 '+x.sha256));receipts.append(n)});
['population','electricity'].forEach(x=>$(x).onclick=()=>switchMode(x));['base','target'].forEach(x=>$(x).onchange=render);$('simulate').onclick=()=>{let a=data[mode][Number($('base').value)];$('target').value=$('base').value;render();$('simulation').textContent='미리보기 복원: '+a.period+' · '+fmt(a.rows)+' records. 저장소와 실제 운영 데이터는 변경되지 않았습니다.'};switchMode('population')
}
fetch('data.json').then(r=>{if(!r.ok)throw Error('HTTP '+r.status);return r.json()}).then(d=>{data=d;ready()}).catch(e=>{$('metrics').textContent='검증 데이터 로딩 오류: '+e.message});
