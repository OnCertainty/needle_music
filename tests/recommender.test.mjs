import assert from 'node:assert/strict';
import {buildIndex,rankAlbums,userSignals,discoveryParams,centered,albumSimilarity,COLD_START_RATINGS} from '../src/data/recommender.mjs';

const defs=['energy','mood','acoustic'].map(id=>({id,enabled:true,weight:1}));
const mk=(id,artist,genre,family,f,popularity,excitement)=>({id,artistIds:[artist],genre,genreFamily:family,region:null,instrumentation:null,
 features:{energy:f[0],mood:f[1],acoustic:f[2]},popularity,excitement,situations:{focus:f[2]},tags:[]});// 테스트용 집중 점수 = 어쿠스틱 값
const albums=[
 mk('r1','A','록','록',[.9,.5,.1],80,.9),mk('r2','B','록','록',[.85,.45,.15],40,.8),mk('r3','C','얼터너티브 록','록',[.8,.4,.2],20,.7),
 mk('r4','C','얼터너티브 록','록',[.82,.42,.18],70,.75),
 mk('p1','D','팝','팝',[.6,.8,.3],95,.6),mk('p2','E','신스팝','팝',[.65,.7,.2],60,.65),
 mk('f1','F','포크','포크',[.2,.5,.9],90,.1),mk('f2','G','포크','포크',[.25,.45,.85],10,.15),
 mk('j1','H','재즈','재즈',[.3,.6,.7],50,.2),mk('x1','I','칠아웃',null,[.3,.5,.6],null,.3),
];
const byId=Object.fromEntries(albums.map(a=>[a.id,a]));
const index=buildIndex(albums,defs);
const empty={ratings:{},hidden:[],saved:[],later:[]};
const rank=(data,filters={},source=[])=>rankAlbums({index,candidates:albums.filter(a=>!data.ratings[a.id]&&!data.hidden.includes(a.id)&&!source.includes(a)),data,byId,filters,source});

// 슬라이더 변환
assert.deepEqual(discoveryParams(0),{alpha:.7,lambda:.85});
const far=discoveryParams(100);assert.equal(far.alpha,0);assert(Math.abs(far.lambda-.65)<1e-12);// 가설 검정 H2로 0.75 → 0.65
assert.equal(centered(50),0);assert.equal(centered(0),-1);assert.equal(centered(100),1);assert.equal(centered(undefined),0);

// 사용자 신호: 사용자 평균 보정, 우선순위(별점 > 내 취향 아님 > 관심 > 나중에)
{const s=userSignals({ratings:{r1:5,f1:1},hidden:['f1','f2'],saved:['album:r1','album:p1','track:x'],later:['album:p1','album:j1']},byId);
 const w=Object.fromEntries(s.signals.map(x=>[x.id,x.weight]));
 assert.equal(s.ratingCount,2);assert.equal(s.mean,3);// (5+1+9)/(2+3)
 assert.deepEqual(w,{r1:1,f1:-1,f2:-.7,p1:.5,j1:.05});}

// 콜드 스타트: 별점이 없으면 인기도가 높은 앨범부터, 계열이 섞인다
{const list=rank(empty);assert.equal(list[0].id,'p1');assert.equal(list[0].coldStart,true);
 const fams=new Set(list.slice(0,4).map(x=>x.album.genreFamily));assert(fams.size>=3,'cold start mixes families');}

// 콜드 스타트에서도 '숨겨진' 끝으로 가면 덜 알려진 앨범이 먼저
{const list=rank(empty,{popular:100});assert(list[0].album.popularity<=20,`got ${list[0].album.popularity}`);}
// 별점이 하나라도 있으면 개인화 점수만 쓴다 (가설 검정 H1)
assert.equal(COLD_START_RATINGS,1);assert.equal(rank({...empty,ratings:{r1:5}})[0].coldStart,false,'one rating is enough');
{const ratings={r1:5,r2:4.5,p2:4,f2:1,j1:2};
 const list=rank({...empty,ratings});assert.equal(list[0].coldStart,false);
 assert.equal(list.findIndex(x=>x.album.genreFamily==='록'),0,'rock lover gets rock first');
 const p=id=>list.find(x=>x.id===id).personal;assert(p('f1')<p('r3'),'folk (like the disliked f2) scores below rock');}

// '숨겨진' 슬라이더: 오른쪽이면 덜 알려진 앨범이 위로
{const ratings={r1:5,r2:4.5,p2:4,f2:1,j1:2};const meanPop=l=>l.slice(0,3).reduce((s,x)=>s+(x.album.popularity??50),0)/3;
 assert(meanPop(rank({...empty,ratings},{popular:100}))<=meanPop(rank({...empty,ratings},{popular:0})));
 const sc=(f,id)=>rank({...empty,ratings},f).find(x=>x.id===id).score;// 가장 덜 알려진 미평가 앨범 r3(인기도 20)
 assert(sc({popular:100},'r3')>sc({popular:50},'r3')&&sc({popular:50},'r3')>sc({popular:0},'r3'),'hidden slider raises obscure albums');}
// '신나는' 슬라이더: 오른쪽이면 신나는 점수가 높은 앨범이 위로
{const ratings={r1:5,r2:4.5,p2:4,f2:1,j1:2};const ex=l=>l.slice(0,3).reduce((s,x)=>s+x.album.excitement,0)/3;
 assert(ex(rank({...empty,ratings},{energy:100}))>=ex(rank({...empty,ratings},{energy:0})));}

// 장소·날씨 효과: 켜면 해당 점수 쪽으로, direction −1 이면 반대로
{const ratings={r1:5,r2:4.5,p2:4,f2:1,j1:2};const top=l=>l.slice(0,3).reduce((s,x)=>s+x.album.situations.focus,0)/3;
 const on=rank({...empty,ratings},{contexts:[{score:'focus',direction:1}]}),off=rank({...empty,ratings}),neg=rank({...empty,ratings},{contexts:[{score:'focus',direction:-1}]});
 assert(top(on)>=top(off)&&top(off)>=top(neg),'focus context raises focus-heavy albums');
 const moodOn=rank({...empty,ratings},{contexts:[{score:'mood',direction:1}]});assert(moodOn.length===off.length,'feature-based context works');
 assert.deepEqual(rank({...empty,ratings},{contexts:[]}).map(x=>x.id),off.map(x=>x.id),'no context = no change');}
// MMR: 같은 아티스트(C)의 두 앨범이 연달아 나오지 않는다
{const list=rank(empty,{},[byId.r1]);const i=list.findIndex(x=>x.album.artistIds[0]==='C');assert.notEqual(list[i+1]?.album.artistIds[0],'C');}
// 기준 앨범(source)이 있으면 그 앨범과 비슷한 것부터
{const list=rank(empty,{},[byId.f1]);assert.equal(list[0].id,'f2');}
// 유사도: 자기 자신과 1, 장르가 같으면 더 가깝다
assert(Math.abs(albumSimilarity(index.items.get('r1'),index.items.get('r1'))-1)<1e-9);
assert(albumSimilarity(index.items.get('r3'),index.items.get('r4'))>albumSimilarity(index.items.get('r3'),index.items.get('p2')));
console.log('PASS recommender: slider mapping; user-mean signals and precedence; cold start popularity + genre mix; cold-start hidden gems; personal ranking from the first rating; hidden-gem slider; excitement slider; place/weather context effects; artist-aware MMR; anchor source; similarity.');
