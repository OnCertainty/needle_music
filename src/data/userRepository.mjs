// Persistence boundary: catalog never belongs in this document.
export const USER_KEY='needle-user-db-v3';
const LEGACY_KEY='needle-prototype-v1';
export const BASE={ratings:{},logs:[],saved:[],hidden:[],playlists:[],seeds:[],place:'집',weather:'비 오는 날',onboarded:false};
const clone=x=>JSON.parse(JSON.stringify(x));
let current=null;
export function emptyDatabase(){return {schemaVersion:3,user:{id:'local-user',mode:'local-demo'},preferences:{seedAlbumIds:[],featureTargets:{},onboarded:false},context:{place:'집',weather:'비 오는 날'},ratings:[],reviews:[],bookmarks:[],recommendationFeedback:[],playlists:[],playlistItems:[],updatedAt:null};}
function validate(db){
 if(db?.schemaVersion!==3||db?.user?.id!=='local-user')throw new Error('지원하지 않는 사용자 데이터 형식');
 for(const k of ['ratings','reviews','bookmarks','recommendationFeedback','playlists','playlistItems'])if(!Array.isArray(db[k]))throw new Error('개인 기록 배열 오류: '+k);
 if(!db.preferences||!Array.isArray(db.preferences.seedAlbumIds)||!db.context)throw new Error('개인 설정 형식 오류');
 if(db.ratings.some(r=>!r.albumId||!Number.isFinite(r.score)||r.score<0.5||r.score>5||r.score*2%1))throw new Error('평가 범위 오류');
 if(new Set(db.ratings.map(r=>r.albumId)).size!==db.ratings.length)throw new Error('평가 중복');
 return db;
}
function toView(db){return {...clone(BASE),ratings:Object.fromEntries(db.ratings.map(r=>[r.albumId,r.score])),logs:clone(db.reviews),saved:db.bookmarks.map(b=>`${b.entityType}:${b.entityId}`),hidden:db.recommendationFeedback.filter(f=>f.type==='not-for-me').map(f=>f.albumId),playlists:db.playlists.map(p=>({...p,trackIds:db.playlistItems.filter(i=>i.playlistId===p.id).sort((a,b)=>a.position-b.position).map(i=>i.trackId)})),seeds:[...db.preferences.seedAlbumIds],place:db.context.place,weather:db.context.weather,onboarded:db.preferences.onboarded};}
function fromView(view,previous=emptyDatabase()){
 const now=new Date().toISOString(),d={...clone(BASE),...view},userId=previous.user.id;
 const db={...clone(previous),updatedAt:now,preferences:{...previous.preferences,seedAlbumIds:[...d.seeds],onboarded:!!d.onboarded},context:{place:d.place,weather:d.weather},
 ratings:Object.entries(d.ratings).map(([albumId,score])=>({userId,albumId,score,updatedAt:previous.ratings.find(r=>r.albumId===albumId&&r.score===score)?.updatedAt||now})),
 reviews:clone(d.logs).map(r=>({...r,userId})),bookmarks:d.saved.map(s=>{const i=s.indexOf(':');return {userId,entityType:s.slice(0,i),entityId:s.slice(i+1)}}),
 recommendationFeedback:d.hidden.map(albumId=>({userId,albumId,type:'not-for-me'})),
 playlists:d.playlists.map(({trackIds,...p})=>({...clone(p),ownerId:userId,visibility:'private'})),playlistItems:d.playlists.flatMap(p=>(p.trackIds||[]).map((trackId,position)=>({playlistId:p.id,trackId,position}))) };
 return validate(db);
}
export function loadUserData(){
 const raw=localStorage.getItem(USER_KEY);
 if(raw){current=validate(JSON.parse(raw));return toView(current);}
 const legacy=localStorage.getItem(LEGACY_KEY);let view=clone(BASE);
 if(legacy){const old=JSON.parse(legacy);if(![1,2].includes(old.version)||!old.data)throw new Error('이전 기록 형식 오류');view={...view,...old.data};
 if(old.version===1){view.logs=Object.entries(view.reviews||{}).filter(([,s])=>s?.trim()).map(([albumId,text])=>({id:globalThis.crypto?.randomUUID?.()||`legacy-${albumId}`,albumId,text,date:view.logs.find(l=>l.albumId===albumId)?.date||new Date().toISOString(),createdAt:new Date().toISOString()}));view.weather=view.weather==='맑음'?'맑은 날':'비 오는 날';view.place='집';}}
 current=fromView(view);localStorage.setItem(USER_KEY,JSON.stringify(current));return toView(current);
}
export function saveUserData(view){const next=fromView(view,current||emptyDatabase());localStorage.setItem(USER_KEY,JSON.stringify(next));current=next;}
export function exportUserData(view){return {exportedAt:new Date().toISOString(),...fromView(view,current||emptyDatabase())};}
export function resetUserData(){localStorage.removeItem(LEGACY_KEY);localStorage.removeItem(USER_KEY);current=emptyDatabase();return toView(current);}
// Missing catalog references are kept in persistent storage/export; UI hides them.
export function visibleUserData(view,albumIds,trackIds,artistIds=[]){const a=new Set(albumIds),t=new Set(trackIds),ar=new Set(artistIds);return {...view,logs:view.logs.filter(r=>a.has(r.albumId)),playlists:view.playlists.map(p=>({...p,trackIds:p.trackIds.filter(id=>t.has(id))})),saved:view.saved.filter(s=>{const i=s.indexOf(':'),kind=s.slice(0,i),id=s.slice(i+1);return kind==='track'?t.has(id):kind==='artist'?ar.has(id):a.has(id)})};}
// Catalog v1 had no artist entity: 'artist:<albumId>' bookmarks pointed at an album. Remap them to the album's primary artist.
export function migrateArtistBookmarks(view,albumToArtist,artistIds){const known=new Set(artistIds);const saved=[...new Set(view.saved.map(s=>{if(!s.startsWith('artist:'))return s;const id=s.slice(7);return known.has(id)||!albumToArtist[id]?s:`artist:${albumToArtist[id]}`;}))];return saved.length===view.saved.length&&saved.every((s,i)=>s===view.saved[i])?view:{...view,saved};}
export function getStoredDatabase(){return clone(current||emptyDatabase());}
