const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {JSDOM,VirtualConsole}=require('jsdom');
const errors=[],vc=new VirtualConsole();vc.on('jsdomError',e=>errors.push(e.message));vc.on('error',(...a)=>errors.push(a.join(' ')));
const html='<!doctype html><html><body><div id="root"></div></body></html>';
const dom=new JSDOM(html,{url:'https://needle.test',runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:vc,beforeParse(w){w.scrollTo=()=>{};w.fetch=async()=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/catalog.json'),'utf8'))});}}),w=dom.window;
const script=fs.readdirSync(path.join(__dirname,'../dist/assets')).find(f=>f.endsWith('.js'));w.eval(fs.readFileSync(path.join(__dirname,'../dist/assets',script),'utf8'));
const catalogSize=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/catalog.json'),'utf8')).albums.length;
const wait=()=>new Promise(r=>setTimeout(r,35));
const buttons=()=>[...w.document.querySelectorAll('button')];
async function click(text){const b=buttons().find(x=>x.textContent.trim()===text);assert(b,'button missing: '+text);assert(!b.disabled,'disabled: '+text);b.click();await wait();}
async function includes(text){const b=buttons().find(x=>x.textContent.includes(text));assert(b,'button missing: '+text);b.click();await wait();}
const data=()=>{const d=JSON.parse(w.localStorage.getItem('needle-user-db-v3'));return {ratings:Object.fromEntries(d.ratings.map(r=>[r.albumId,r.score])),logs:d.reviews,seeds:d.preferences.seedAlbumIds,saved:d.bookmarks.map(b=>b.entityType+':'+b.entityId),later:(d.listenLater||[]).map(x=>x.entityType+':'+x.entityId),hidden:d.recommendationFeedback.map(f=>f.albumId),playlists:d.playlists.map(p=>({...p,trackIds:d.playlistItems.filter(i=>i.playlistId===p.id).map(i=>i.trackId)})),...d.context};};
function input(el,value){assert(el,'input missing');const proto=el.tagName==='TEXTAREA'?w.HTMLTextAreaElement.prototype:w.HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(proto,'value').set.call(el,value);el.dispatchEvent(new w.Event('input',{bubbles:true}));}
// 별점 컴포넌트는 키보드로 조작: Home=0.5점, →=+0.5점
async function rate(score){const el=w.document.querySelector('.modal [role=slider]');assert(el,'star rating missing');const key=k=>el.dispatchEvent(new w.KeyboardEvent('keydown',{key:k,bubbles:true}));key('Home');await wait();for(let v=0.5;v<score;v+=0.5){key('ArrowRight');await wait();}assert.equal(el.getAttribute('aria-valuenow'),String(score));}
async function close(){w.document.querySelector('button[aria-label="닫기"]').click();await wait();}
(async()=>{
 await wait();assert(w.document.querySelector('#root').textContent.includes('오늘은 어떤 소리에'));
 await click('취향 찾기');const before=w.document.querySelectorAll('.seed-card').length;w.document.querySelector('.seed-card').click();await wait();const added=Math.min(3,catalogSize-before);assert.equal(w.document.querySelectorAll('.seed-card').length,before+added,'picking an album adds up to 3 similar albums');assert.equal(w.document.querySelectorAll('.seed-card.related').length,added);w.document.querySelector('.seed-card').click();await wait();w.document.querySelector('.seed-card').click();await wait();assert.equal(w.document.querySelectorAll('.seed-card').length,before+added,'re-picking does not add more');await includes('개로 시작');await includes('평가하고 다음');assert.equal(Object.keys(data().ratings).length,1);assert.equal(data().logs.length,0,'rating alone must not add timeline');await includes('여기까지 하고 추천 보기');assert.equal(data().seeds.length,1);
 await click('검색04');input(w.document.querySelector('input[aria-label="앨범 곡 아티스트 검색"]'),'Blue');await wait();assert.equal(w.document.querySelectorAll('.album-card').length,1);
 await click('Blue Hour');await includes('내 별점');await click('별점 저장');assert.equal(data().logs.length,0);
 await click('Blue Hour');await click('+ 감상 리뷰 추가');input(w.document.querySelector('#review'),'첫 번째 감상');input(w.document.querySelector('#listened-at'),'2026-10-20T21:00');await wait();await click('리뷰 추가 저장');assert.equal(data().logs.length,1);
 await click('Blue Hour');await click('+ 감상 리뷰 추가');input(w.document.querySelector('#review'),'다시 들어 남긴 새로운 감상');input(w.document.querySelector('#listened-at'),'2026-10-21T21:00');await wait();await click('리뷰 추가 저장');assert.equal(data().logs.length,2);assert.equal(data().logs[1].text,'첫 번째 감상');
 await click('Blue Hour');await includes('내 별점');await rate(2);await click('별점 저장');assert.equal(data().ratings.a1,2);assert.equal(data().logs.length,2,'star edits must preserve review timeline');
 await click('Blue Hour');await click('관심 앨범에 담기');assert(data().saved.includes('album:a1'));await click('나중에 들어볼래요');assert(data().later.includes('album:a1'));assert(!data().later.some(k=>k.startsWith('album:')&&data().saved.includes(k)&&k!=='album:a1'));assert(w.document.querySelector('.modal .later-btn').getAttribute('aria-pressed')==='true');await close();
 await click('탐색02');await includes('이 방향으로 찾기');{const labels=[...w.document.querySelectorAll('.slider-field label')].map(l=>l.childNodes[0].textContent.trim());assert.deepEqual(labels,['색다른','신나는','숨겨진']);assert(w.document.querySelector('#popular'),'popularity slider');assert(!w.document.querySelector('#mood'),'mood slider removed');}assert(w.document.querySelectorAll('.album-card').length);await click('내 취향이 아님');assert.equal(data().hidden.length,1);
 await click('기록03');assert(w.document.querySelector('#root').textContent.includes('첫 번째 감상'));assert(w.document.querySelector('#root').textContent.includes('다시 들어 남긴 새로운 감상'));
 await click('플레이리스트');await click('외부 목록 가져오기');await click('Spotify');input(w.document.querySelector('#import-text'),'title,artist,album,url\n창문 너머,서늘,Blue Hour,\n외부 음악,외부 아티스트,외부 앨범,https://example.com/song');await wait();await click('목록 분석 및 미리보기');assert(w.document.querySelector('#root').textContent.includes('일치 1곡'));await click('이 목록을 내 플레이리스트로 가져오기');assert.equal(data().playlists[0].importedTracks.length,2);assert.equal(data().playlists[0].trackIds.length,1);assert(w.document.querySelector('#root').textContent.includes('외부 음악'));assert(w.document.querySelector('#root').textContent.includes('이 플레이리스트의 다음 곡'));
 await click('목록으로');
 await click('외부 목록 가져오기');await click('Apple Music');input(w.document.querySelector('#import-text'),'title,artist,album\nOutside,Someone,Else');await wait();await click('목록 분석 및 미리보기');await click('이 목록을 내 플레이리스트로 가져오기');assert.equal(data().playlists[1].trackIds.length,0);assert(!w.document.querySelector('#root').textContent.includes('이 플레이리스트의 다음 곡'));assert(w.document.querySelector('#root').textContent.includes('일치 곡이 없어'));
 await click('설정');await click('모두 복원');assert.equal(data().hidden.length,0);await click('변경하기');await click('맑은 날');await click('산책길');await click('선택 완료');assert.equal(data().weather,'맑은 날');assert.equal(data().place,'산책길');
 await click('초기화');await click('취소');assert.equal(data().logs.length,2);await click('초기화');await click('삭제하기');assert.equal(data().logs.length,0);await click('샘플 채우기');assert.equal(data().logs.length,2);assert.equal(Object.keys(data().ratings).length,3);
 await click('검색04');await click('Blue Hour');await includes('내 별점');await click('별점 삭제');await click('삭제하기');assert(!data().ratings.a1);assert.equal(data().logs.length,2,'rating deletion preserves all reviews');
 // 수록곡 행: 하트 = 관심 목록, 플레이리스트 버튼 = 담기 창(기존 목록 선택 또는 새로 만들기), 닫으면 앨범 상세로 복귀
 await click('Blue Hour');const label=t=>w.document.querySelector(`.modal button[aria-label="${t}"]`);
 label('창문 너머 관심 목록에 담기').click();await wait();assert(data().saved.includes('track:a1-t0'));assert(label('창문 너머 관심 목록에서 빼기'));
 // 플레이리스트 담기: 모달을 바꾸지 않고 버튼 옆 작은 창(popover)이 뜬다
 const pop=()=>w.document.querySelector('.playlist-popover');
 label('창문 너머 플레이리스트에 담기').click();await wait();assert(pop(),'popover opens');assert.equal(w.document.querySelector('.modal h2').textContent,'Blue Hour','album detail stays open');
 assert(pop().closest('.modal'),'popover lives inside the modal for focus order');
 label('창문 너머 플레이리스트에 담기').click();await wait();assert(!pop(),'same button toggles it closed');
 label('창문 너머 플레이리스트에 담기').click();await wait();
 [...pop().querySelectorAll('button')].find(b=>b.textContent.includes('새 플레이리스트'))?.click();await wait();
 input(pop().querySelector('#popover-new'),'새 목록');await wait();[...pop().querySelectorAll('button')].find(b=>b.textContent==='만들기').click();await wait();
 assert(!pop(),'closes after creating');assert.deepEqual(data().playlists.find(p=>p.name==='새 목록').trackIds,['a1-t0']);assert.equal(w.document.querySelector('.modal h2').textContent,'Blue Hour');
 label('푸른 시간 플레이리스트에 담기').click();await wait();[...pop().querySelectorAll('.popover-row')].find(b=>b.textContent.includes('새 목록')).click();await wait();
 assert.deepEqual(data().playlists.find(p=>p.name==='새 목록').trackIds,['a1-t0','a1-t1']);
 label('창문 너머 플레이리스트에 담기').click();await wait();assert([...pop().querySelectorAll('.popover-row')].find(b=>b.textContent.includes('새 목록')).disabled,'already added');
 pop().dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));await wait();assert(!pop(),'Esc closes popover');assert(w.document.querySelector('.modal'),'Esc on popover keeps the modal');
 label('창문 너머 플레이리스트에 담기').click();await wait();w.document.querySelector('.modal h2').dispatchEvent(new w.Event('pointerdown',{bubbles:true}));await wait();assert(!pop(),'outside click closes');
 await close();
 // 감상 달력: 리뷰한 날에 앨범 아트, 오늘은 동그라미
 await click('기록03');await click('평가·감상 기록');const cal=w.document.querySelector('.review-calendar');assert(cal,'calendar missing');
 const today=cal.querySelector('.calendar-day.today');assert(today&&today.textContent===String(new Date().getDate()),'today circled');
 assert(today.closest('.calendar-cell').querySelector('img'),'today has album art from sample review');
 const thisMonth=data().logs.filter(l=>{const d=new Date(l.date),n=new Date();return d.getMonth()===n.getMonth()&&d.getFullYear()===n.getFullYear();});
 assert.equal(cal.querySelectorAll('.calendar-cell.has-review').length,new Set(thisMonth.map(l=>new Date(l.date).getDate())).size);
 // 감상 리뷰 패널: 기본은 무작위 몇 개, 날짜를 누르면 그날 리뷰, 검색하면 곡·앨범으로 찾기
 {const items=()=>[...w.document.querySelectorAll('.diary-item')],logs=data().logs,a1Logs=logs.filter(l=>l.albumId==='a1').length;
  assert(w.document.querySelector('.review-diary .review-calendar')&&w.document.querySelector('.review-diary .diary-panel'),'calendar and reviews side by side');
  assert.equal(items().length,Math.min(4,logs.length),'default shows a few random reviews');
  const cell=cal.querySelector('.calendar-cell.has-review');const day=Number(cell.querySelector('.calendar-day').textContent);cell.click();await wait();
  const n=new Date(),onDay=logs.filter(l=>{const d=new Date(l.date);return d.getFullYear()===n.getFullYear()&&d.getMonth()===n.getMonth()&&d.getDate()===day;});
  assert.equal(items().length,onDay.length,'clicking a date lists that day');assert(w.document.querySelector('.calendar-cell.selected'));assert(w.document.querySelector('.modal')===null,'date click does not open album');
  await click('날짜 선택 해제');input(w.document.querySelector('.diary-search'),'푸른 시간');await wait();
  assert.equal(items().length,a1Logs,'search by track title finds album reviews');assert(items().every(i=>i.textContent.includes('Blue Hour')));
  input(w.document.querySelector('.diary-search'),'없는검색어zz');await wait();assert.equal(items().length,0);assert(w.document.querySelector('.diary-empty'));
  input(w.document.querySelector('.diary-search'),'');await wait();}
 // 나중에 들을 음악: 곡도 담을 수 있고, 기록 탭에 따로 보이며, 앨범에 별점을 남기면 빠진다
 await click('검색04');await click('Blue Hour');w.document.querySelector('.modal button[aria-label="푸른 시간 나중에 들어볼래요"]').click();await wait();
 assert(data().later.includes('track:a1-t1'));await click('나중에 들어볼래요');assert(data().later.includes('album:a1'));await close();
 await click('기록03');[...w.document.querySelectorAll('[role=tab]')].find(b=>b.textContent.startsWith('나중에 들을 음악')).click();await wait();
 assert(w.document.querySelector('#root').textContent.includes('푸른 시간'),'later tab lists the track');
 const laterCount=data().later.length;await click('★ 들어봤어요 · 별점 남기기');await rate(4);await click('별점 저장');
 assert.equal(data().later.length,laterCount,'rating keeps the album in listen-later');assert(data().later.includes('album:a1'));{const heard=w.document.querySelector('.heard-section');assert(heard,'heard section appears');assert(heard.textContent.includes('Blue Hour'),'rated album moves to heard list');assert(heard.textContent.includes('★ 4.0'));const panels=[...w.document.querySelectorAll('#root .saved-heading')].map(h=>h.textContent);assert(panels.indexOf('곡')<panels.findIndex(t=>t.startsWith('이 음악들은 들어 봤어요')),'heard list sits below tracks');}[...w.document.querySelectorAll('.heard-section button')].find(b=>b.textContent==='목록에서 빼기').click();await wait();assert(!data().later.includes('album:a1'));assert(!w.document.querySelector('.heard-section'));
 // 검색: 앨범·곡·아티스트 모두 찾기, 곡 특성 옵션은 평소 접혀 있음
 {await click('검색04');const q=w.document.querySelector('input[aria-label="앨범 곡 아티스트 검색"]');const text=()=>w.document.querySelector('#root').textContent;
  const sec=title=>[...w.document.querySelectorAll('.section-title h2, .section-title')].some(h=>h.textContent.startsWith(title));
  input(q,'');await wait();assert(!w.document.querySelector('#feature-filter'),'feature options are folded by default');assert(!text().includes('비교 방식'),'comparison mode removed');
  assert(text().includes('많은 사람이 들은 음악부터'),'default order note');assert.equal(w.document.querySelectorAll('.album-card').length,Math.min(50,catalogSize),'default album list shows up to 50');
  input(q,'Blue Hour');await wait();assert(sec('앨범')&&w.document.querySelectorAll('.album-card').length===1,'album by title');assert(!/앨범 · \d|곡 · \d|아티스트 · \d/.test(text()),'no result counts in section titles');
  input(q,'푸른 시간');await wait();assert(sec('곡'),'track by title');assert([...w.document.querySelectorAll('.list-panel')].some(l=>l.textContent.includes('푸른 시간')));
  input(q,'서늘');await wait();assert(sec('아티스트'),'artist by name');assert(sec('앨범'),'artist name also finds the album');
  input(q,'없는검색어xyz');await wait();assert(text().includes('검색 결과가 없어요'));
  input(q,'');await wait();await includes('곡 특성으로 찾기');assert(w.document.querySelector('#feature-filter'),'option opens');
  const labels=[...w.document.querySelectorAll('.feature-field .range-labels')];assert(labels.length>=2,'each feature explains both ends');
  const energy=w.document.querySelector('#feature-energy');assert(energy.disabled,'feature is off until checked');
  energy.closest('.feature-field').querySelector('input[type=checkbox]').click();await wait();
  const en=w.document.querySelector('#feature-energy');assert(!en.disabled);input(en,'95');await wait();
  assert(text().includes('켠 곡 특성에 가까운 순서'),'feature order note');assert(text().includes('1개 적용 중'));
  const first=w.document.querySelector('.album-card .cover-button').getAttribute('aria-label');assert(first.startsWith('Heatwave'),'highest-energy album first: '+first);
  await includes('곡 특성으로 찾기');assert(!w.document.querySelector('#feature-filter'),'option folds again');assert(text().includes('켠 곡 특성에 가까운 순서'),'filter stays applied while folded');
  await includes('곡 특성으로 찾기');await click('모두 끄기');assert(text().includes('많은 사람이 들은 음악부터'));}
 // 장소·날씨: 탐색에서 켜고 끄기, 요약 줄에 표시
 {await click('탐색02');const chip=label=>buttons().find(b=>b.classList.contains('chip')&&b.textContent.trim()===label);
  assert(chip('작업 공간')&&chip('맑은 날'),'place and weather chips in explore');assert.equal(chip('작업 공간').getAttribute('aria-pressed'),'false');
  chip('작업 공간').click();await wait();assert.equal(chip('작업 공간').getAttribute('aria-pressed'),'true');
  await includes('이 방향으로 찾기');assert([...w.document.querySelectorAll('.section-note')].some(p=>p.textContent.includes('작업 공간')),'summary shows place');
  chip('작업 공간').click();await wait();assert.equal(chip('작업 공간').getAttribute('aria-pressed'),'false','toggle off');
  const row=w.document.querySelector('.moment-row');assert(row&&row.textContent.startsWith('지금 이 순간'),'one 지금 이 순간 row');assert.equal(w.document.querySelectorAll('.filter-panel .tags-row').length,1,'place and weather in one row');
  assert(!chip('느긋하게')&&!chip('울적한 날'),'old moment tags removed');
  chip('작업 공간').click();await wait();chip('카페').click();await wait();assert.equal(chip('카페').getAttribute('aria-pressed'),'true');assert.equal(chip('작업 공간').getAttribute('aria-pressed'),'false','one place at a time');
  chip('비 오는 날').click();await wait();chip('맑은 날').click();await wait();assert.equal(chip('비 오는 날').getAttribute('aria-pressed'),'false','one weather at a time');assert.equal(chip('카페').getAttribute('aria-pressed'),'true','weather does not turn off place');
  assert(!w.document.querySelector('.context-notes'),'no explanation box under the keywords');
  chip('카페').click();chip('맑은 날').click();await wait();}
 // 곡을 누르면 그 곡의 앨범, 아티스트를 누르면 아티스트 페이지
 {await click('검색04');const q=w.document.querySelector('input[aria-label="앨범 곡 아티스트 검색"]');input(q,'푸른 시간');await wait();
  w.document.querySelector('button[aria-label="푸른 시간 — Blue Hour 앨범 열기"]').click();await wait();
  assert(w.document.querySelector('.modal h2').textContent==='Blue Hour','track opens its album');
  w.document.querySelector('.modal .artist-link').click();await wait();
  const modal=()=>w.document.querySelector('.modal');assert(modal().textContent.includes('ARTIST')&&modal().querySelector('h2').textContent==='서늘','album artist link opens artist page');
  assert(modal().textContent.includes('대표 앨범')&&modal().textContent.includes('대표 곡'));assert(modal().querySelectorAll('.artist-album').length>=1&&modal().querySelectorAll('.list-row').length>=1);
  modal().querySelector('.artist-album').click();await wait();assert.equal(modal().querySelector('h2').textContent,'Blue Hour','artist page album opens album');await close();
  input(q,'서늘');await wait();w.document.querySelector('button[aria-label="서늘 아티스트 페이지 열기"]').click();await wait();assert.equal(modal().querySelector('h2').textContent,'서늘','artist row opens artist page');
  modal().querySelector('.list-row .row-link').click();await wait();assert.equal(modal().querySelector('h2').textContent,'Blue Hour','artist page track opens album');await close();
  await click('탐색02');const tr=w.document.querySelector('.list-row .row-link[aria-label$="앨범 열기"]');assert(tr,'explore one-track rows are links');tr.click();await wait();assert(modal().querySelector('.detail-top'),'explore track opens album');await close();}
 {const t=w.document.body.textContent;assert(t.includes('VERSION 1.0'),'version label');assert(!/PROTOTYPE|프로토타입/.test(t),'no prototype wording');}
 assert.equal(errors.length,0,errors.join('\n'));console.log('PASS production: onboarding; independent star edits; append-only dated reviews; history preservation; search; saves; recommendations; dismiss/restore; external CSV import; unmatched preservation; context keywords; reset confirmation; rating deletion; track heart; playlist popover; review calendar; review diary date/search; listen-later list; heard list; slider names; search album/track/artist; folded feature search; version 1.0 label; place/weather toggles; track→album and artist pages.');dom.window.close();
})().catch(e=>{console.error(e);dom.window.close();process.exitCode=1;});
