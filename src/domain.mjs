export const uid=()=>globalThis.crypto?.randomUUID?.()||`${Date.now()}-${Math.random().toString(36).slice(2)}`;
export function appendReview(data,albumId,text,listenedAt){
 const content=text.trim();if(!content)throw new Error('리뷰 내용을 입력해 주세요.');
 const date=new Date(listenedAt);if(Number.isNaN(date.getTime()))throw new Error('감상 날짜를 확인해 주세요.');
 const entry={id:uid(),albumId,text:content,date:date.toISOString(),createdAt:new Date().toISOString()};
 return {...data,logs:[entry,...data.logs].sort((a,b)=>new Date(b.date)-new Date(a.date))};
}
export function negativePenalty(album,hidden,catalog){
 const scores=hidden.map(id=>catalog[id]).filter(Boolean).map(other=>{
  const sonic=Math.max(0,1-(Math.abs(album.energy-other.energy)+Math.abs(album.mood-other.mood))/200);
  const tagUnion=new Set([...album.tags,...other.tags]).size;
  const tags=tagUnion?album.tags.filter(t=>other.tags.includes(t)).length/tagUnion:0;
  const similarity=(album.genre===other.genre?.45:0)+sonic*.4+tags*.15;
  return 36*Math.max(0,(similarity-.4)/.6);
 });
 return Math.min(45,scores.reduce((s,n)=>s+n,0));
}
const norm=x=>String(x??'').normalize('NFKC').trim().toLocaleLowerCase();
export function parseCSV(text){
 const rows=[];let row=[],cell='',quoted=false;const s=text.replace(/^\uFEFF/,'');
 for(let i=0;i<s.length;i++){const c=s[i];if(c==='"'){if(quoted&&s[i+1]==='"'){cell+='"';i++;}else if(!quoted&&cell.length)throw new Error('CSV 따옴표 형식을 확인해 주세요.');else quoted=!quoted;}else if(c===','&&!quoted){row.push(cell);cell='';}else if((c==='\n'||c==='\r')&&!quoted){if(c==='\r'&&s[i+1]==='\n')i++;row.push(cell);if(row.some(v=>v.trim()))rows.push(row);row=[];cell='';}else cell+=c;}
 if(quoted)throw new Error('닫히지 않은 CSV 따옴표가 있어요.');row.push(cell);if(row.some(v=>v.trim()))rows.push(row);
 if(rows.length<2)throw new Error('헤더와 한 개 이상의 곡이 필요해요.');
 const headers=rows.shift().map(norm);if(new Set(headers).size!==headers.length)throw new Error('중복 CSV 헤더를 제거해 주세요.');
 return rows.map((r,i)=>{if(r.length!==headers.length)throw new Error(`CSV ${i+2}행의 열 수가 달라요.`);return Object.fromEntries(headers.map((h,j)=>[h,r[j]]));});
}
export function providerFromUrl(value){
 let u;try{u=new URL(value);}catch{throw new Error('올바른 플레이리스트 URL을 입력해 주세요.');}
 if(u.protocol!=='https:'||u.username||u.password||u.port)throw new Error('인증 정보 없는 HTTPS URL만 지원합니다.');
 if(['youtube.com','www.youtube.com','music.youtube.com'].includes(u.hostname)&&u.searchParams.get('list')&&['/playlist','/watch'].includes(u.pathname))return 'YouTube';
 if(u.hostname==='open.spotify.com'&&/^\/(?:intl-[^/]+\/)?playlist\/[^/]+\/?$/.test(u.pathname))return 'Spotify';
 if(u.hostname==='music.apple.com'&&u.pathname.includes('/playlist/'))return 'Apple Music';
 throw new Error('YouTube, Spotify, Apple Music의 플레이리스트 URL을 입력해 주세요.');
}
function safeUrl(v){if(!v)return '';try{const u=new URL(v);return ['https:','http:'].includes(u.protocol)?u.href:'';}catch{return '';}}
export function normalizeImport(text,format,source,catalogTracks){
 let raw;try{raw=format==='csv'?parseCSV(text):JSON.parse(text);}catch(e){throw new Error(format==='json'?'JSON 형식을 확인해 주세요.':e.message);}
 const rows=Array.isArray(raw)?raw:raw.tracks;
 if(!Array.isArray(rows)||!rows.length)throw new Error('tracks 목록에 한 개 이상의 곡이 필요해요.');
 if(rows.length>5000)throw new Error('한 번에 최대 5,000곡까지 가져올 수 있어요.');
 const pick=(r,keys)=>{for(const k of keys){const v=Object.entries(r).find(([key])=>norm(key)===k)?.[1];if(v!==undefined)return v;}return '';};
 const seen=new Set();let duplicates=0;
 const importedTracks=rows.map((r,i)=>{
  if(!r||typeof r!=='object')throw new Error(`${i+1}번째 곡 형식이 잘못됐어요.`);
  const title=String(pick(r,['title','track name','track_name','name','곡명'])).trim();
  const artists=pick(r,['artist','artist name(s)','artist name','artists','아티스트']);
  const artist=Array.isArray(artists)?artists.map(x=>typeof x==='string'?x:x?.name||'').join(', '):String(artists).trim();
  if(!title||!artist)throw new Error(`${i+1}번째 곡에 title과 artist가 필요해요. 비공개·삭제 항목은 제거해 주세요.`);
  const album=String(pick(r,['album','album name','앨범'])).trim();
  const sourceId=String(pick(r,['sourceid','source_id','id','track uri','uri']));
  const key=`${norm(title)}|${norm(artist)}|${norm(album)}`;
  if(seen.has(key)){duplicates++;return null;}seen.add(key);
  const matches=catalogTracks.filter(t=>norm(t.title)===norm(title)&&norm(t.artist)===norm(artist)&&(!album||norm(t.albumTitle)===norm(album)));
  return {id:uid(),title,artist,album,sourceId,url:safeUrl(pick(r,['url','track url'])),matchedId:matches.length===1?matches[0].id:null};
 }).filter(Boolean);
 return {name:String(raw.name||raw.title||`${source}에서 가져온 음악`).slice(0,100),provider:source,sourceUrl:safeUrl(raw.sourceUrl),importedTracks,trackIds:[...new Set(importedTracks.map(t=>t.matchedId).filter(Boolean))],duplicates,importedAt:new Date().toISOString()};
}
