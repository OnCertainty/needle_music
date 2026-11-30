// 개인 기록 API(backend/, Django + DRF) 클라이언트.
// 개발 중에는 Vite가 /api 를 127.0.0.1:8000 으로 넘겨 주므로 같은 출처 요청이다(세션 쿠키 + CSRF 헤더).
// 서버에 저장하는 것은 별점(ratings)과 감상 리뷰(logs)뿐이다. 나머지 기록은 지금처럼 브라우저에 남는다.
const API='/api';
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export const isUuid=id=>UUID.test(String(id));

function cookie(name){return document.cookie.split('; ').find(c=>c.startsWith(name+'='))?.slice(name.length+1)||'';}
function firstMessage(data){
 if(!data||typeof data!=='object')return '';
 if(typeof data.detail==='string')return data.detail;
 for(const v of Object.values(data)){const m=Array.isArray(v)?v[0]:v;if(typeof m==='string')return m;}
 return '';
}
async function request(path,{method='GET',body,fetchImpl=fetch}={}){
 const headers={Accept:'application/json'};
 if(method!=='GET'){
  if(!cookie('csrftoken'))await fetchImpl(API+'/auth/csrf/',{credentials:'same-origin'});
  headers['X-CSRFToken']=decodeURIComponent(cookie('csrftoken'));
 }
 if(body!==undefined)headers['Content-Type']='application/json';
 const res=await fetchImpl(API+path,{method,headers,credentials:'same-origin',body:body===undefined?undefined:JSON.stringify(body)});
 if(res.status===204)return null;
 const json=(res.headers.get('content-type')||'').includes('json')?await res.json().catch(()=>null):null;
 if(!res.ok){const e=new Error(firstMessage(json)||(res.status===403?'보안 확인(CSRF)에 실패했어요. 페이지를 새로 고친 뒤 다시 시도해 주세요.':res.status>=500?'API 서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요.':`서버 오류 (${res.status})`));e.status=res.status;e.data=json;throw e;}
 if(json===null){const e=new Error('API 서버에 연결할 수 없어요.');e.status=res.status;e.offline=true;throw e;}
 return json;
}

// 서버가 켜져 있는지, 누가 로그인했는지. {online:false} | {online:true,user:null|{id,username}}
export async function getSession(){
 try{return {online:true,user:await request('/auth/me/')};}
 catch(e){if(e.status===403||e.status===401)return {online:true,user:null};return {online:false,user:null};}
}
export const signup=(username,password)=>request('/auth/signup/',{method:'POST',body:{username,password}});
export const login=(username,password)=>request('/auth/login/',{method:'POST',body:{username,password}});
export const logout=()=>request('/auth/logout/',{method:'POST'});
export const changeUsername=username=>request('/auth/me/',{method:'PATCH',body:{username}});
export const changePassword=(currentPassword,newPassword,newPasswordConfirm)=>request('/auth/password/',{method:'POST',body:{currentPassword,newPassword,newPasswordConfirm}});

const toLog=r=>({id:r.id,albumId:r.albumId,text:r.text,date:r.date,createdAt:r.createdAt});
export async function pullRecords(){
 const [ratings,reviews]=await Promise.all([request('/me/ratings/'),request('/me/reviews/')]);
 return {ratings:Object.fromEntries(ratings.map(r=>[r.albumId,r.score])),logs:reviews.map(toLog)};
}

// 두 상태의 차이 → 서버에 보낼 요청 목록 (순수 함수, 테스트 대상)
export function diffRecords(prev,next){
 const ops=[],pr=prev.ratings||{},nr=next.ratings||{};
 for(const [albumId,score] of Object.entries(nr))if(pr[albumId]!==score&&score>0)ops.push({kind:'putRating',albumId,score});
 for(const albumId of Object.keys(pr))if(!(albumId in nr)||!(nr[albumId]>0))ops.push({kind:'deleteRating',albumId});
 const pl=new Map((prev.logs||[]).map(l=>[l.id,l])),nl=new Map((next.logs||[]).map(l=>[l.id,l]));
 for(const [id,l] of nl){
  const old=pl.get(id);
  if(!old)ops.push({kind:'createReview',log:l});
  else if(old.text!==l.text||old.date!==l.date)ops.push({kind:'patchReview',id,text:l.text,date:l.date});
 }
 for(const id of pl.keys())if(!nl.has(id)&&isUuid(id))ops.push({kind:'deleteReview',id});
 return ops;
}

// 차이를 서버에 반영한다. 하나가 실패해도 나머지는 계속 보낸다.
// 반환: {idMap: 서버가 새 아이디를 준 리뷰 {옛 아이디: 새 아이디}, errors: [메시지]}
export async function pushRecords(prev,next){
 const idMap={},errors=[];
 for(const op of diffRecords(prev,next)){
  try{
   if(op.kind==='putRating')await request(`/albums/${encodeURIComponent(op.albumId)}/rating/`,{method:'PUT',body:{score:op.score}});
   else if(op.kind==='deleteRating')await request(`/albums/${encodeURIComponent(op.albumId)}/rating/`,{method:'DELETE'}).catch(e=>{if(e.status!==404)throw e;});
   else if(op.kind==='createReview'){
    const {id,albumId,text,date}=op.log;
    // 예전 기록의 아이디가 UUID가 아니면 서버가 새로 만든 아이디를 받는다
    const saved=await request('/me/reviews/',{method:'POST',body:{...(isUuid(id)?{id}:{}),albumId,text,date}});
    if(saved.id!==id)idMap[id]=saved.id;
   }
   else if(op.kind==='patchReview')await request(`/me/reviews/${op.id}/`,{method:'PATCH',body:{text:op.text,date:op.date}});
   else if(op.kind==='deleteReview')await request(`/me/reviews/${op.id}/`,{method:'DELETE'}).catch(e=>{if(e.status!==404)throw e;});
  }catch(e){errors.push(e.message);}
 }
 return {idMap,errors};
}
