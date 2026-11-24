const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {JSDOM,VirtualConsole}=require('jsdom');
const errors=[],vc=new VirtualConsole();vc.on('jsdomError',e=>errors.push(e.message));vc.on('error',(...a)=>errors.push(a.join(' ')));
const html='<!doctype html><html><body><div id="root"></div></body></html>';
const dom=new JSDOM(html,{url:'https://needle.test',runScripts:'outside-only',pretendToBeVisual:true,virtualConsole:vc,beforeParse(w){w.scrollTo=()=>{};w.fetch=async()=>({ok:true,json:async()=>JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/catalog.json'),'utf8'))});}}),w=dom.window;
const script=fs.readdirSync(path.join(__dirname,'../dist/assets')).find(f=>f.endsWith('.js'));w.eval(fs.readFileSync(path.join(__dirname,'../dist/assets',script),'utf8'));
const wait=()=>new Promise(r=>setTimeout(r,35));
const buttons=()=>[...w.document.querySelectorAll('button')];
async function click(text){const b=buttons().find(x=>x.textContent.trim()===text);assert(b,'button missing: '+text);assert(!b.disabled,'disabled: '+text);b.click();await wait();}
async function includes(text){const b=buttons().find(x=>x.textContent.includes(text));assert(b,'button missing: '+text);b.click();await wait();}
const data=()=>{const d=JSON.parse(w.localStorage.getItem('needle-user-db-v3'));return {ratings:Object.fromEntries(d.ratings.map(r=>[r.albumId,r.score])),logs:d.reviews,seeds:d.preferences.seedAlbumIds,saved:d.bookmarks.map(b=>b.entityType+':'+b.entityId),hidden:d.recommendationFeedback.map(f=>f.albumId),playlists:d.playlists.map(p=>({...p,trackIds:d.playlistItems.filter(i=>i.playlistId===p.id).map(i=>i.trackId)})),...d.context};};
function input(el,value){assert(el,'input missing');const proto=el.tagName==='TEXTAREA'?w.HTMLTextAreaElement.prototype:w.HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(proto,'value').set.call(el,value);el.dispatchEvent(new w.Event('input',{bubbles:true}));}
async function close(){w.document.querySelector('button[aria-label="닫기"]').click();await wait();}
(async()=>{
 await wait();assert(w.document.querySelector('#root').textContent.includes('오늘은 어떤 소리에'));
 await click('취향 찾기');w.document.querySelector('.seed-card').click();await wait();await includes('개로 시작');await includes('평가하고 다음');assert.equal(Object.keys(data().ratings).length,1);assert.equal(data().logs.length,0,'rating alone must not add timeline');await includes('여기까지 하고 추천 보기');assert.equal(data().seeds.length,1);
 await click('검색04');input(w.document.querySelector('input[aria-label="앨범 곡 아티스트 검색"]'),'Blue');await wait();assert.equal(w.document.querySelectorAll('.album-card').length,1);
 await click('Blue Hour');await includes('내 별점');await click('별점 저장');assert.equal(data().logs.length,0);
 await click('Blue Hour');await click('+ 감상 리뷰 추가');input(w.document.querySelector('#review'),'첫 번째 감상');input(w.document.querySelector('#listened-at'),'2026-10-20T21:00');await wait();await click('리뷰 추가 저장');assert.equal(data().logs.length,1);
 await click('Blue Hour');await click('+ 감상 리뷰 추가');input(w.document.querySelector('#review'),'다시 들어 남긴 새로운 감상');input(w.document.querySelector('#listened-at'),'2026-10-21T21:00');await wait();await click('리뷰 추가 저장');assert.equal(data().logs.length,2);assert.equal(data().logs[1].text,'첫 번째 감상');
 await click('Blue Hour');await includes('내 별점');input(w.document.querySelector('#rating-slider'),'2');await wait();await click('별점 저장');assert.equal(data().ratings.a1,2);assert.equal(data().logs.length,2,'star edits must preserve review timeline');
 await click('Blue Hour');await click('들어보고 싶어요');assert(data().saved.includes('album:a1'));await close();
 await click('탐색02');await includes('이 방향으로 찾기');assert(w.document.querySelectorAll('.album-card').length);await click('내 취향이 아님');assert.equal(data().hidden.length,1);
 await click('기록03');assert(w.document.querySelector('#root').textContent.includes('첫 번째 감상'));assert(w.document.querySelector('#root').textContent.includes('다시 들어 남긴 새로운 감상'));
 await click('플레이리스트');await click('외부 목록 가져오기');await click('Spotify');input(w.document.querySelector('#import-text'),'title,artist,album,url\n창문 너머,서늘,Blue Hour,\n외부 음악,외부 아티스트,외부 앨범,https://example.com/song');await wait();await click('목록 분석 및 미리보기');assert(w.document.querySelector('#root').textContent.includes('일치 1곡'));await click('이 목록을 내 플레이리스트로 가져오기');assert.equal(data().playlists[0].importedTracks.length,2);assert.equal(data().playlists[0].trackIds.length,1);assert(w.document.querySelector('#root').textContent.includes('외부 음악'));assert(w.document.querySelector('#root').textContent.includes('이 플레이리스트의 다음 곡'));
 await click('목록으로');
 await click('외부 목록 가져오기');await click('Apple Music');input(w.document.querySelector('#import-text'),'title,artist,album\nOutside,Someone,Else');await wait();await click('목록 분석 및 미리보기');await click('이 목록을 내 플레이리스트로 가져오기');assert.equal(data().playlists[1].trackIds.length,0);assert(!w.document.querySelector('#root').textContent.includes('이 플레이리스트의 다음 곡'));assert(w.document.querySelector('#root').textContent.includes('일치 곡이 없어'));
 await click('설정');await click('모두 복원');assert.equal(data().hidden.length,0);await click('변경하기');await click('맑은 날');await click('산책길');await click('선택 완료');assert.equal(data().weather,'맑은 날');assert.equal(data().place,'산책길');
 await click('초기화');await click('취소');assert.equal(data().logs.length,2);await click('초기화');await click('삭제하기');assert.equal(data().logs.length,0);await click('샘플 채우기');assert.equal(data().logs.length,2);assert.equal(Object.keys(data().ratings).length,3);
 await click('검색04');await click('Blue Hour');await includes('내 별점');await click('별점 삭제');await click('삭제하기');assert(!data().ratings.a1);assert.equal(data().logs.length,2,'rating deletion preserves all reviews');
 assert.equal(errors.length,0,errors.join('\n'));console.log('PASS production: onboarding; independent star edits; append-only dated reviews; history preservation; search; saves; recommendations; dismiss/restore; external CSV import; unmatched preservation; context keywords; reset confirmation; rating deletion.');dom.window.close();
})().catch(e=>{console.error(e);dom.window.close();process.exitCode=1;});
