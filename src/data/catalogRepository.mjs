// Read-only catalog. Build through python/catalog.py; no user writes here.
export let ALBUMS=[],BYID={},TRACKS=[],TRACKBYID={},GENRES=[],featureDefinitions=[];
export async function initializeCatalog(){
 const response=await fetch(`${import.meta.env?.BASE_URL||'/'}data/catalog.json`);
 if(!response.ok)throw new Error(`카탈로그 로딩 실패 (${response.status})`);
 const c=await response.json();if(c.schemaVersion!==1||!c.albums?.length)throw new Error('지원하지 않거나 비어 있는 카탈로그');
 featureDefinitions=c.featureDefinitions.features;
 TRACKS=c.tracks.map(t=>({id:t.track_id,albumId:t.album_id,title:t.title,position:+t.position,features:t.features||{},durationMs:t.duration_ms?+t.duration_ms:null}));
 ALBUMS=c.albums.map(a=>({...a,energy:a.features.energy==null?50:a.features.energy*100,mood:a.features.mood==null?50:a.features.mood*100,color:a.color||'#a7b9c5',color2:a.color2||'#4d586b',shape:['orbit','land','rain','sun','grid'].includes(a.shape)?a.shape:'orbit',track:TRACKS.find(t=>t.albumId===a.id)?.title||'수록곡 없음',tracks:TRACKS.filter(t=>t.albumId===a.id).sort((x,y)=>x.position-y.position).map(t=>t.title)}));
 BYID=Object.fromEntries(ALBUMS.map(a=>[a.id,a]));TRACKS=TRACKS.map(t=>({...t,artist:BYID[t.albumId].artist,albumTitle:BYID[t.albumId].title}));TRACKBYID=Object.fromEntries(TRACKS.map(t=>[t.id,t]));GENRES=[...new Set(ALBUMS.map(a=>a.genre))];
}
const norm=x=>String(x??'').normalize('NFKC').trim().toLowerCase();
export function searchCatalog(query='',genre='전체'){
 const q=norm(query),eligible=a=>genre==='전체'||a.genre===genre;
 return {albums:ALBUMS.filter(a=>eligible(a)&&norm(`${a.title} ${a.artist} ${a.genre} ${a.year}`).includes(q)),tracks:TRACKS.filter(t=>eligible(BYID[t.albumId])&&norm(`${t.title} ${t.artist} ${t.albumTitle} ${BYID[t.albumId].year}`).includes(q)),artists:ALBUMS.filter(a=>eligible(a)&&norm(a.artist).includes(q)).filter((a,i,all)=>all.findIndex(b=>b.artist===a.artist)===i)};
}
export function featureSearch(target){
 const keys=featureDefinitions.filter(d=>d.enabled&&target[d.id]!=null&&target[d.id]!=='').map(d=>d.id);
 return ALBUMS.map(album=>{let sum=0,weight=0;const matched=[];for(const id of keys){const v=album.features[id];if(v==null)continue;const w=featureDefinitions.find(d=>d.id===id).weight;if(w<=0)continue;sum+=w*Math.abs(v-Number(target[id]));weight+=w;matched.push(id);}return {album,score:weight?1-sum/weight:null,matched};}).filter(r=>r.score!=null).sort((a,b)=>b.score-a.score);
}
export function cosineSimilarity(a,b,definitions=featureDefinitions){let dot=0,aa=0,bb=0,count=0;for(const d of definitions){if(!d.enabled||d.weight<=0||a[d.id]==null||b[d.id]==null)continue;const x=a[d.id],y=b[d.id],w=d.weight;dot+=w*x*y;aa+=w*x*x;bb+=w*y*y;count++;}return {score:aa&&bb?dot/Math.sqrt(aa*bb):null,dimensions:count};}
