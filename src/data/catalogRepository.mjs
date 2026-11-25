// Read-only catalog. Build through python/catalog.py; no user writes here.
// catalog.json schema v2: artists / albums(artistIds, tagIds, style, features) / tracks / tags / contexts.
import {buildIndex,albumSimilarity,FACET_WEIGHTS,rankAlbums} from './recommender.mjs';
export const CATALOG_SCHEMA_VERSION=2;
export let ALBUMS=[],BYID={},TRACKS=[],TRACKBYID={},GENRES=[],featureDefinitions=[],ARTISTS=[],ARTISTBYID={},TAGS=[],TAGBYID={},CONTEXTS={places:[],weather:[]};
const SHAPES=['orbit','land','rain','sun','grid'];
// 추천·유사도 계산용 앨범 벡터 (카탈로그를 다시 읽으면 새로 만든다)
let INDEX=null,POPULAR=null;
export const recommendIndex=()=>INDEX??=buildIndex(ALBUMS,featureDefinitions);
export async function initializeCatalog(){
 const response=await fetch(`${import.meta.env?.BASE_URL||'/'}data/catalog.json`);
 if(!response.ok)throw new Error(`카탈로그 로딩 실패 (${response.status})`);
 const c=await response.json();
 if(c.schemaVersion!==CATALOG_SCHEMA_VERSION||!c.albums?.length)throw new Error(`지원하지 않거나 비어 있는 카탈로그 (schemaVersion ${c.schemaVersion}, 필요 ${CATALOG_SCHEMA_VERSION}). python python/catalog.py build 를 다시 실행하세요.`);
 featureDefinitions=c.featureDefinitions;INDEX=null;POPULAR=null;
 TAGS=c.tags;TAGBYID=Object.fromEntries(TAGS.map(t=>[t.id,t]));CONTEXTS=c.contexts;
 ARTISTS=c.artists.map(a=>({...a,albumIds:[]}));ARTISTBYID=Object.fromEntries(ARTISTS.map(a=>[a.id,a]));
 const tracksOf=Object.groupBy?Object.groupBy(c.tracks,t=>t.albumId):c.tracks.reduce((m,t)=>((m[t.albumId]??=[]).push(t),m),{});
 ALBUMS=c.albums.map((a,i)=>{
  const tracks=(tracksOf[a.id]||[]).slice().sort((x,y)=>x.position-y.position);
  const style=a.style||{};
  return {...a,number:i+1,genre:a.primaryGenre,artist:a.artistIds.map(id=>ARTISTBYID[id]?.name).filter(Boolean).join(', '),tags:a.tagIds,
   // 메인 추천 규칙은 0~100 척도를 쓴다. 빌드 단계에서 모든 앨범에 energy/mood 가 있음을 보장한다.
   energy:a.features.energy*100,mood:a.features.mood*100,
   color:style.color||'#a7b9c5',color2:style.color2||'#4d586b',shape:SHAPES.includes(style.shape)?style.shape:'orbit',
   firstTrackId:tracks[0]?.id||null,track:tracks[0]?.title||'수록곡 없음',tracks:tracks.map(t=>t.title)};
 });
 BYID=Object.fromEntries(ALBUMS.map(a=>[a.id,a]));
 const names=ids=>ids.map(id=>ARTISTBYID[id]?.name).filter(Boolean).join(', ');
 TRACKS=c.tracks.map(t=>{const artistIds=t.artistIds?.length?t.artistIds:BYID[t.albumId].artistIds;return {...t,artistIds,features:t.features||{},artist:names(artistIds),albumTitle:BYID[t.albumId].title};});
 // 아티스트의 앨범: 앨범 크레딧이 먼저, 곡에만 참여한 앨범은 뒤에.
 for(const a of ALBUMS)for(const id of a.artistIds)ARTISTBYID[id]?.albumIds.push(a.id);
 for(const t of TRACKS)for(const id of t.artistIds){const ar=ARTISTBYID[id];if(ar&&!ar.albumIds.includes(t.albumId))ar.albumIds.push(t.albumId);}
 TRACKBYID=Object.fromEntries(TRACKS.map(t=>[t.id,t]));
 GENRES=[...new Set(ALBUMS.map(a=>a.genre))];
 ARTISTS=ARTISTS.filter(ar=>ar.albumIds.length);ARTISTBYID=Object.fromEntries(ARTISTS.map(a=>[a.id,a]));
 for(const artist of ARTISTS)artist.genres=[...new Set(artist.albumIds.map(id=>BYID[id].genre))];
 const tagCount={};for(const a of ALBUMS)for(const t of a.tags)tagCount[t]=(tagCount[t]||0)+1;
 TAGS=TAGS.map(t=>({...t,albumCount:tagCount[t.id]||0}));TAGBYID=Object.fromEntries(TAGS.map(t=>[t.id,t]));
}
export const tagLabel=id=>TAGBYID[id]?.label??id;
export const primaryArtistId=album=>album?.artistIds?.[0]??null;
const norm=x=>String(x??'').normalize('NFKC').trim().toLowerCase();
export function searchCatalog(query='',genre='전체'){
 const q=norm(query),eligible=a=>genre==='전체'||a.genre===genre;
 return {
  albums:ALBUMS.filter(a=>eligible(a)&&norm(`${a.title} ${a.artist} ${a.genre} ${a.year??''}`).includes(q)),
  tracks:TRACKS.filter(t=>eligible(BYID[t.albumId])&&norm(`${t.title} ${t.artist} ${t.albumTitle} ${BYID[t.albumId].year??''}`).includes(q)),
  artists:ARTISTS.filter(ar=>(genre==='전체'||ar.genres.includes(genre))&&norm(ar.name).includes(q)),
 };
}
// 비슷한 앨범: 추천과 같은 앨범 벡터(오디오 특성 z점수 + 스타일·계열·지역·편성)의 코사인 유사도 순.
export function similarAlbums(album,count=3,exclude=new Set()){
 const index=recommendIndex(),base=index.items.get(album.id);if(!base)return [];
 return ALBUMS.filter(b=>b.id!==album.id&&!exclude.has(b.id))
  .map(b=>({b,score:albumSimilarity(base,index.items.get(b.id),FACET_WEIGHTS)}))
  .sort((x,y)=>y.score-x.score||x.b.id.localeCompare(y.b.id)).slice(0,count).map(x=>x.b);
}
// 곡 특성 목표값과 얼마나 가까운가 (1 − 가중 평균 절대 차이). 비교할 특성이 없으면 null.
export function featureScore(features,target){
 let sum=0,weight=0;const matched=[];
 for(const d of featureDefinitions){const t=target[d.id];if(!d.enabled||d.weight<=0||t==null||t==='')continue;const v=features?.[d.id];if(v==null)continue;sum+=d.weight*Math.abs(v-Number(t));weight+=d.weight;matched.push(d.id);}
 return weight?{score:1-sum/weight,matched}:null;
}
// 취향과 무관한 기본 순서: 콜드 스타트와 같은 순위 (인기도 + 장르 섞기). 앨범 id → 순위.
export function popularOrder(){
 if(POPULAR)return POPULAR;
 const ranked=rankAlbums({index:recommendIndex(),candidates:ALBUMS,data:{ratings:{},hidden:[],saved:[],later:[]},byId:BYID,filters:{}});
 return POPULAR=new Map(ranked.map((x,i)=>[x.id,i]));
}
export const SEARCH_LIMIT=50;
// 아티스트 페이지: 대표 앨범 = 참여 앨범을 인기도 순(없으면 콜드 스타트 순), 대표 곡 = 참여 곡을 곡 인기도 순
// (곡 인기도가 없으면 앨범 인기도 → 수록 순서). 같은 앨범의 곡이 몰리지 않게 앨범당 2곡까지.
export function artistOverview(artistId,{albums=6,tracks=10}={}){
 const artist=ARTISTBYID[artistId];if(!artist)return null;
 const order=popularOrder(),rank=id=>order.get(id)??Infinity;
 const credited=new Set(ALBUMS.filter(a=>a.artistIds.includes(artistId)).map(a=>a.id));
 const albumList=artist.albumIds.map(id=>BYID[id]).filter(Boolean)
  .sort((x,y)=>Number(credited.has(y.id))-Number(credited.has(x.id))||(y.popularity??-1)-(x.popularity??-1)||rank(x.id)-rank(y.id));
 const perAlbum=new Map();
 // 곡: 그 아티스트가 참여한 곡 + 그 아티스트 이름으로 나온 앨범의 곡 (Various Artists 같은 편집 앨범 대비)
 const mine=t=>t.artistIds.includes(artistId)||credited.has(t.albumId);
 const trackList=TRACKS.filter(mine)
  .sort((x,y)=>(y.popularity??-1)-(x.popularity??-1)||(BYID[y.albumId].popularity??-1)-(BYID[x.albumId].popularity??-1)||x.position-y.position)
  .filter(t=>{const n=perAlbum.get(t.albumId)||0;if(n>=2)return false;perAlbum.set(t.albumId,n+1);return true;});
 return {artist,albums:albumList.slice(0,albums),tracks:trackList.slice(0,tracks),albumCount:albumList.length,trackCount:TRACKS.filter(mine).length};
}
// 검색 화면 결과: 검색어·장르로 거른 뒤, 특성 목표가 있으면 특성 일치도 순, 없으면 콜드 스타트 순. 종류별 상위 limit 개.
export function searchResults({query='',genre='전체',target={},limit=SEARCH_LIMIT}={}){
 const {albums,tracks,artists}=searchCatalog(query,genre);
 const order=popularOrder(),rank=id=>order.get(id)??Infinity;
 const active=Object.values(target).some(v=>v!==''&&v!=null);
 let A,T,R;
 if(active){
  const byScore=(list,feat)=>list.map(item=>({item,...featureScore(feat(item),target)})).filter(x=>x.score!=null).sort((x,y)=>y.score-x.score||rank(x.item.albumId??x.item.id)-rank(y.item.albumId??y.item.id));
  A=byScore(albums,a=>a.features);T=byScore(tracks,t=>t.features);
  const albumScore=new Map(byScore(ALBUMS,a=>a.features).map(x=>[x.item.id,x.score]));
  R=artists.map(ar=>({item:ar,score:Math.max(...ar.albumIds.map(id=>albumScore.get(id)??-Infinity))})).filter(x=>x.score>-Infinity).sort((x,y)=>y.score-x.score);
 }else{
  A=albums.map(item=>({item})).sort((x,y)=>rank(x.item.id)-rank(y.item.id));
  // 곡: 인기 앨범의 첫 곡들 → 두 번째 곡들 … 순서 (한 앨범이 목록을 독차지하지 않게)
  const nth=new Map();const tr=[...tracks].sort((x,y)=>rank(x.albumId)-rank(y.albumId)||x.position-y.position).map(t=>{const k=nth.get(t.albumId)??0;nth.set(t.albumId,k+1);return {item:t,round:k};});
  T=tr.sort((x,y)=>x.round-y.round||rank(x.item.albumId)-rank(y.item.albumId));
  R=artists.map(item=>({item,best:Math.min(...item.albumIds.map(rank))})).sort((x,y)=>x.best-y.best||x.item.name.localeCompare(y.item.name));
 }
 return {albums:A.slice(0,limit),tracks:T.slice(0,limit),artists:R.slice(0,limit),total:{albums:A.length,tracks:T.length,artists:R.length},byFeatures:active};
}
export function featureSearch(target){
 const keys=featureDefinitions.filter(d=>d.enabled&&target[d.id]!=null&&target[d.id]!=='').map(d=>d.id);
 return ALBUMS.map(album=>{let sum=0,weight=0;const matched=[];for(const id of keys){const v=album.features[id];if(v==null)continue;const w=featureDefinitions.find(d=>d.id===id).weight;if(w<=0)continue;sum+=w*Math.abs(v-Number(target[id]));weight+=w;matched.push(id);}return {album,score:weight?1-sum/weight:null,matched};}).filter(r=>r.score!=null).sort((a,b)=>b.score-a.score);
}
export function cosineSimilarity(a,b,definitions=featureDefinitions){let dot=0,aa=0,bb=0,count=0;for(const d of definitions){if(!d.enabled||d.weight<=0||a[d.id]==null||b[d.id]==null)continue;const x=a[d.id],y=b[d.id],w=d.weight;dot+=w*x*y;aa+=w*x*x;bb+=w*y*y;count++;}return {score:aa&&bb?dot/Math.sqrt(aa*bb):null,dimensions:count};}
