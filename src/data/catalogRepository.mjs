// Read-only catalog. Build through python/catalog.py; no user writes here.
// catalog.json schema v2: artists / albums(artistIds, tagIds, style, features) / tracks / tags / contexts.
export const CATALOG_SCHEMA_VERSION=2;
export let ALBUMS=[],BYID={},TRACKS=[],TRACKBYID={},GENRES=[],featureDefinitions=[],ARTISTS=[],ARTISTBYID={},TAGS=[],TAGBYID={},CONTEXTS={places:[],weather:[]};
const SHAPES=['orbit','land','rain','sun','grid'];
export async function initializeCatalog(){
 const response=await fetch(`${import.meta.env?.BASE_URL||'/'}data/catalog.json`);
 if(!response.ok)throw new Error(`카탈로그 로딩 실패 (${response.status})`);
 const c=await response.json();
 if(c.schemaVersion!==CATALOG_SCHEMA_VERSION||!c.albums?.length)throw new Error(`지원하지 않거나 비어 있는 카탈로그 (schemaVersion ${c.schemaVersion}, 필요 ${CATALOG_SCHEMA_VERSION}). python python/catalog.py build 를 다시 실행하세요.`);
 featureDefinitions=c.featureDefinitions;
 TAGS=c.tags;TAGBYID=Object.fromEntries(TAGS.map(t=>[t.id,t]));CONTEXTS=c.contexts;
 ARTISTS=c.artists.map(a=>({...a,albumIds:[]}));ARTISTBYID=Object.fromEntries(ARTISTS.map(a=>[a.id,a]));
 const tracksOf=Object.groupBy?Object.groupBy(c.tracks,t=>t.albumId):c.tracks.reduce((m,t)=>((m[t.albumId]??=[]).push(t),m),{});
 ALBUMS=c.albums.map((a,i)=>{
  const tracks=(tracksOf[a.id]||[]).slice().sort((x,y)=>x.position-y.position);
  const style=a.style||{};
  return {...a,number:i+1,genre:a.primaryGenre,artist:a.artistIds.map(id=>ARTISTBYID[id]?.name).filter(Boolean).join(', '),tags:a.tagIds,
   // 기존 추천 규칙 호환: 0~1 특성을 0~100으로, 미측정은 중간값 50.
   energy:a.features.energy==null?50:a.features.energy*100,mood:a.features.mood==null?50:a.features.mood*100,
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
export function featureSearch(target){
 const keys=featureDefinitions.filter(d=>d.enabled&&target[d.id]!=null&&target[d.id]!=='').map(d=>d.id);
 return ALBUMS.map(album=>{let sum=0,weight=0;const matched=[];for(const id of keys){const v=album.features[id];if(v==null)continue;const w=featureDefinitions.find(d=>d.id===id).weight;if(w<=0)continue;sum+=w*Math.abs(v-Number(target[id]));weight+=w;matched.push(id);}return {album,score:weight?1-sum/weight:null,matched};}).filter(r=>r.score!=null).sort((a,b)=>b.score-a.score);
}
export function cosineSimilarity(a,b,definitions=featureDefinitions){let dot=0,aa=0,bb=0,count=0;for(const d of definitions){if(!d.enabled||d.weight<=0||a[d.id]==null||b[d.id]==null)continue;const x=a[d.id],y=b[d.id],w=d.weight;dot+=w*x*y;aa+=w*x*x;bb+=w*y*y;count++;}return {score:aa&&bb?dot/Math.sqrt(aa*bb):null,dimensions:count};}
