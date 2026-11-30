// 콘텐츠 기반 추천 (순수 함수). 화면 상태는 main.jsx 가 넘긴다.
// 1) 앨범 벡터 = [오디오 특성 z점수 × √가중치] + 스타일·계열·지역·편성 원-핫 × 가중치
// 2) 사용자 벡터 = 신호(별점·관심·나중에·내 취향 아님) 가중합 → 코사인 점수
// 3) 콜드 스타트: 별점이 COLD_START_RATINGS 개가 될 때까지 인기도 점수와 섞는다
//    가설 검정 H1: 별점 1개로 만든 프로필도 인기도 혼합보다 NDCG@10 이 유의하게 높아(0.365 vs 0.260, p<1e-14)
//    기준을 5개에서 1개로 낮췄다. 별점이 하나도 없을 때만 인기도 순서를 쓴다.
// 4) 슬라이더 보정: '신나는'(excitement), '숨겨진'(popularity) — 가운데(50)면 영향 없음
// 5) MMR 다양성 재정렬 + 아티스트 중복 제한
export const FACET_WEIGHTS={style:.7,family:.5,region:.6,instrumentation:.3};
export const REDUNDANCY_WEIGHTS={...FACET_WEIGHTS};// MMR 중복 판정은 슬라이더와 무관하게 고정
export const SIGNAL_WEIGHTS={heart:.5,later:.05,notForMe:-.7};
export const COLD_START_RATINGS=1;
// 가설 검정 H2: 슬라이더 끝에서 상위 10개 중 3개 이상 바뀌고(체감) 취향 비용(NDCG 하락) 0.05 이하가 되도록 조정
//   '신나는' 0.1 → 0.2 (바뀐 앨범 2.1 → 3.6개), '숨겨진' 0.15 → 0.05 (취향 비용 0.087 → 0.031)
export const EXCITE_GAMMA=.2,HIDDEN_GAMMA=.05,TAG_BONUS=.1,CONTEXT_GAMMA=.1;
export const MMR_POOL=120;
const FACETS=Object.keys(FACET_WEIGHTS);

// '색다른' 슬라이더(0~100): 스타일 가중치 α 0.7→0, MMR λ 0.85→0.65 를 직선으로
//   (가설 검정 H2: λ 끝값 0.75 에서는 상위 10개 중 1.95개만 바뀌어 0.65 로 넓혔다 → 3.2개, 취향 비용 0.017)
export function discoveryParams(distance){const t=Math.min(100,Math.max(0,Number(distance)||0))/100;return {alpha:.7*(1-t),lambda:.85-.2*t};}
// 가운데 50 = 0, 0 = −1, 100 = +1
export const centered=v=>{const n=Number(v);return Number.isFinite(n)&&v!==''&&v!=null?Math.min(1,Math.max(-1,(n-50)/50)):0;};

const styleOf=a=>a.genreFamily===undefined?a.genre??a.primaryGenre??null:(a.genreFamily?a.genre??a.primaryGenre:null);

// 카탈로그가 바뀔 때 한 번 만든다.
export function buildIndex(albums,definitions){
 const defs=definitions.filter(d=>d.enabled&&d.weight>0);
 const stats=defs.map(d=>{const v=albums.map(a=>a.features?.[d.id]).filter(x=>x!=null);const mean=v.reduce((s,x)=>s+x,0)/(v.length||1);const sd=Math.sqrt(v.reduce((s,x)=>s+(x-mean)**2,0)/(v.length||1))||1;return {id:d.id,mean,sd,w:Math.sqrt(d.weight)};});
 const ranked=albums.filter(a=>a.popularity!=null).sort((a,b)=>a.popularity-b.popularity);
 const popRank=new Map();ranked.forEach((a,i)=>popRank.set(a.id,ranked.length>1?i/(ranked.length-1):.5));
 // 같은 인기도는 같은 백분위
 for(let i=0;i<ranked.length;){let j=i;while(j<ranked.length&&ranked[j].popularity===ranked[i].popularity)j++;const p=ranked.length>1?((i+j-1)/2)/(ranked.length-1):.5;for(let k=i;k<j;k++)popRank.set(ranked[k].id,p);i=j;}
 // 상황 모델 점수(집중·느긋)는 확률이 0 근처에 몰려 있어 카탈로그 안 백분위로 바꿔 쓴다
 const pct=key=>{const v=albums.filter(a=>a.situations?.[key]!=null).sort((x,y)=>x.situations[key]-y.situations[key]);const m=new Map();
  for(let i=0;i<v.length;){let j=i;while(j<v.length&&v[j].situations[key]===v[i].situations[key])j++;const r=v.length>1?((i+j-1)/2)/(v.length-1):.5;for(let k=i;k<j;k++)m.set(v[k].id,r);i=j;}return m;};
 const situationKeys=[...new Set(albums.flatMap(a=>Object.keys(a.situations||{})))],situationPct=Object.fromEntries(situationKeys.map(k=>[k,pct(k)]));
 const items=new Map();
 for(const a of albums){
  const z=stats.map(s=>a.features?.[s.id]==null?0:(a.features[s.id]-s.mean)/s.sd*s.w);
  items.set(a.id,{id:a.id,artistIds:a.artistIds||[],z,zz:z.reduce((s,x)=>s+x*x,0),
   facets:{style:styleOf(a),family:a.genreFamily||null,region:a.region||null,instrumentation:a.instrumentation||null},
   popularity:popRank.has(a.id)?popRank.get(a.id):.5,excitement:a.excitement??.5,
   // 장소·날씨 효과가 참조하는 점수: 신남 점수, 상황 모델 점수(집중·느긋), 곡 특성(밝기 등). 모두 0~1
   scores:{...(a.features||{}),...Object.fromEntries(situationKeys.map(k=>[k,situationPct[k].get(a.id)??null])),excitement:a.excitement??null}});
 }
 return {items,dims:stats.length};
}

const facetWeights=(alpha)=>({...FACET_WEIGHTS,style:alpha});
const norm2=(it,w)=>it.zz+FACETS.reduce((s,f)=>s+(it.facets[f]?w[f]**2:0),0);
export function albumSimilarity(a,b,w=REDUNDANCY_WEIGHTS){
 let dot=0;for(let i=0;i<a.z.length;i++)dot+=a.z[i]*b.z[i];
 for(const f of FACETS)if(a.facets[f]&&a.facets[f]===b.facets[f])dot+=w[f]**2;
 const d=Math.sqrt(norm2(a,w)*norm2(b,w));return d?dot/d:0;
}

// 사용자 신호 → [{id, weight}]. 같은 앨범은 별점 > 내 취향 아님 > 관심 > 나중에 순으로 하나만.
export function userSignals(data,byId){
 const out=new Map();
 const rated=Object.entries(data.ratings||{}).filter(([id,r])=>byId[id]&&r>0);
 const n=rated.length,mean=(rated.reduce((s,[,r])=>s+r,0)+3*3)/(n+3);// 기록이 적으면 3점 쪽으로 당긴 사용자 평균
 for(const [id,r] of rated)out.set(id,Math.min(1,Math.max(-1,(r-mean)/2)));
 for(const id of data.hidden||[])if(byId[id]&&!out.has(id))out.set(id,SIGNAL_WEIGHTS.notForMe);
 for(const key of data.saved||[])if(key.startsWith('album:')){const id=key.slice(6);if(byId[id]&&!out.has(id))out.set(id,SIGNAL_WEIGHTS.heart);}
 for(const key of data.later||[])if(key.startsWith('album:')){const id=key.slice(6);if(byId[id]&&!out.has(id))out.set(id,SIGNAL_WEIGHTS.later);}
 return {signals:[...out].filter(([,w])=>w!==0).map(([id,weight])=>({id,weight})),ratingCount:n,mean};
}

function userVector(index,signals,w){
 if(!signals.length)return null;
 const z=new Array(index.dims).fill(0),cats=Object.fromEntries(FACETS.map(f=>[f,new Map()]));
 for(const {id,weight} of signals){const it=index.items.get(id);if(!it)continue;
  // 앨범 벡터를 단위 길이로 맞춘 뒤 더한다 (특성이 큰 앨범이 사용자 벡터를 독차지하지 않게)
  const len=Math.sqrt(norm2(it,w))||1;
  it.z.forEach((x,i)=>{z[i]+=weight*x/len;});
  for(const f of FACETS){const k=it.facets[f];if(k)cats[f].set(k,(cats[f].get(k)||0)+weight*w[f]/len);}}
 const nn=z.reduce((s,x)=>s+x*x,0)+FACETS.reduce((s,f)=>s+[...cats[f].values()].reduce((t,x)=>t+x*x,0),0);
 return nn>0?{z,cats,norm:Math.sqrt(nn)}:null;
}
function personalScore(u,it,w){
 let dot=0;for(let i=0;i<it.z.length;i++)dot+=u.z[i]*it.z[i];
 for(const f of FACETS){const k=it.facets[f];if(k&&u.cats[f].has(k))dot+=u.cats[f].get(k)*w[f];}
 const d=u.norm*Math.sqrt(norm2(it,w));return d?dot/d:0;
}

// λ·점수 − (1−λ)·이미 고른 앨범과의 최대 유사도. 아티스트는 한 바퀴에 한 번씩만.
export function mmr(scored,index,lambda){
 const pool=scored.slice(0,MMR_POOL),rest=scored.slice(MMR_POOL),out=[],maxSim=new Map(pool.map(x=>[x.id,-Infinity]));
 let usedArtists=new Set();
 while(pool.length){
  let free=pool.filter(x=>!index.items.get(x.id).artistIds.some(a=>usedArtists.has(a)));
  if(!free.length){usedArtists=new Set();free=pool;}
  let best=null,bv=-Infinity;
  for(const x of free){const m=maxSim.get(x.id);const v=lambda*x.score-(1-lambda)*(m===-Infinity?0:m);if(v>bv){bv=v;best=x;}}
  out.push(best);pool.splice(pool.indexOf(best),1);
  const b=index.items.get(best.id);b.artistIds.forEach(a=>usedArtists.add(a));
  for(const x of pool){const s=albumSimilarity(index.items.get(x.id),b);if(s>maxSim.get(x.id))maxSim.set(x.id,s);}
 }
 return [...out,...rest];
}

// candidates: 이미 걸러진 앨범 목록. source: 기준 앨범(앵커·플레이리스트)이 있으면 그것만으로 사용자 벡터를 만든다.
export function rankAlbums({index,candidates,data,byId,filters={},source=[]}){
 const {alpha,lambda}=discoveryParams(filters.distance??35);
 const w=facetWeights(alpha);
 let u,personalWeight;
 if(source.length){u=userVector(index,source.map(a=>({id:a.id,weight:1})),w);personalWeight=u?1:0;}
 else{const s=userSignals(data,byId);u=userVector(index,s.signals,w);personalWeight=u?Math.min(1,s.ratingCount/COLD_START_RATINGS):0;}
 const excite=centered(filters.energy),hidden=centered(filters.popular);
 const scored=candidates.map(a=>{const it=index.items.get(a.id);
  // 콜드 스타트의 인기도 기준점: '숨겨진' 쪽으로 갈수록 인기도 우대를 줄여 끝(100)에서는 0
  const personal=u?personalScore(u,it,w):0,popular=(2*it.popularity-1)*(1-Math.max(0,hidden));
  const base=personalWeight*personal+(1-personalWeight)*popular;
  const context=(filters.contexts||[]).reduce((s,e)=>{const x=it.scores[e.score];return s+(x==null?0:CONTEXT_GAMMA*e.direction*(2*x-1));},0);
  const score=base+context+EXCITE_GAMMA*excite*(2*it.excitement-1)+HIDDEN_GAMMA*hidden*(1-2*it.popularity)+(filters.tag&&a.tags?.includes(filters.tag)?TAG_BONUS:0);
  return {id:a.id,album:a,score,personal,coldStart:personalWeight<1};
 }).sort((x,y)=>y.score-x.score||x.id.localeCompare(y.id));
 // 콜드 스타트에는 취향 정보가 없으니 장르를 더 넓게 섞는다 (λ 0.6 쪽으로)
 const lam=personalWeight*lambda+(1-personalWeight)*.6;
 return mmr(scored,index,lam);
}
