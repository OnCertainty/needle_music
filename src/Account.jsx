// 계정 로그인과 서버 동기화 (별점·리뷰만).
// - 로그인 전·API 서버가 꺼져 있을 때: 지금처럼 브라우저에만 저장
// - 로그인하면 서버의 별점·리뷰를 불러와 화면에 쓴다. 계정이 비어 있으면 이 브라우저의 별점·리뷰를 올린다
// - 로그인한 동안 별점·리뷰를 바꾸면 바뀐 것만 서버에 보낸다
// - 로그아웃하면 이 브라우저에서 별점·리뷰를 비운다(다음 사람이 보지 못하게)
import React, { useEffect, useRef, useState } from 'react';
import {getSession,login,signup,logout,pullRecords,pushRecords,diffRecords,changeUsername,changePassword} from './data/serverApi.mjs';

const records=d=>({ratings:d.ratings||{},logs:d.logs||[]});

export function useServerSync({stored,setData,notify}){
 const [session,setSession]=useState({online:false,user:null,checking:true});
 const synced=useRef(null),queue=useRef(Promise.resolve()),latest=useRef(stored);
 latest.current=stored;

 async function adopt(user){
  const server=await pullRecords(),local=records(latest.current);
  const serverEmpty=!Object.keys(server.ratings).length&&!server.logs.length,localCount=Object.keys(local.ratings).length+local.logs.length;
  if(serverEmpty&&localCount){
   synced.current={ratings:{},logs:[]};// 아래 효과가 이 브라우저의 기록을 올린다
   notify(`이 브라우저의 별점·리뷰 ${localCount}개를 계정에 올려요.`);
  }else{
   synced.current=server;
   setData(d=>({...d,...server}));
  }
  setSession({online:true,user,checking:false});
 }

 useEffect(()=>{let live=true;getSession().then(s=>{if(!live)return;if(s.user)adopt(s.user).catch(e=>{notify(e.message);setSession({...s,checking:false});});else setSession({...s,checking:false});});return ()=>{live=false;};},[]);

 useEffect(()=>{
  if(!session.user||!synced.current)return;
  const prev=synced.current,next=records(stored);
  if(!diffRecords(prev,next).length)return;
  synced.current=next;
  queue.current=queue.current.then(()=>pushRecords(prev,next)).then(({idMap,errors})=>{
   if(Object.keys(idMap).length){
    const remap=l=>idMap[l.id]?{...l,id:idMap[l.id]}:l;
    if(synced.current)synced.current={...synced.current,logs:synced.current.logs.map(remap)};
    setData(d=>({...d,logs:d.logs.map(remap)}));
   }
   if(errors.length)notify(`서버에 저장하지 못한 기록이 있어요: ${errors[0]}`);
  });
 },[stored,session.user]);

 const enter=action=>async(username,password)=>{const user=await action(username,password);await adopt(user);return user;};
 return {session,
  login:enter(login),signup:enter(signup),
  async changeUsername(username){const user=await changeUsername(username);setSession(s=>({...s,user}));return user;},
  changePassword,
  async logout(){
   await queue.current;// 보내는 중인 기록을 마저 보낸 뒤
   await logout();synced.current=null;
   setSession(s=>({...s,user:null}));
   setData(d=>({...d,ratings:{},logs:[]}));
  }};
}

export function AccountPanel({sync,notify}){
 const {session}=sync,[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [username,setUsername]=useState(''),[password,setPassword]=useState('');
 const [newName,setNewName]=useState(''),[nameError,setNameError]=useState('');
 const [pw,setPw]=useState({current:'',next:'',confirm:''}),[pwError,setPwError]=useState('');
 useEffect(()=>{setNewName(session.user?.username||'');},[session.user?.username]);
 const run=async(action,done,onError=setError)=>{setBusy(true);onError('');try{await action();notify(done);return true;}catch(e){onError(e.message);return false;}finally{setBusy(false);}};
 const title=<h2 id="login">로그인</h2>;
 if(session.checking)return <div className="settings-panel">{title}<p className="small-note">서버 연결을 확인하는 중…</p></div>;
 if(!session.online)return <div className="settings-panel">{title}<div className="setting-row"><div><strong>API 서버가 꺼져 있어요</strong><p>기록은 이 브라우저에만 저장됩니다. 로그인하려면 backend 폴더에서 <code>python manage.py runserver</code> 로 서버를 켜 주세요.</p></div></div></div>;
 if(session.user){
  const mismatch=!!pw.confirm&&pw.next!==pw.confirm,pwReady=!!(pw.current&&pw.next&&pw.confirm)&&!mismatch;
  const trimmed=newName.trim(),nameReady=!!trimmed&&trimmed!==session.user.username;
  const saveName=e=>{e.preventDefault();if(nameReady)run(()=>sync.changeUsername(trimmed),'아이디를 바꿨어요.',setNameError);};
  const savePw=async e=>{e.preventDefault();if(!pwReady)return;if(await run(()=>sync.changePassword(pw.current,pw.next,pw.confirm),'비밀번호를 바꿨어요.',setPwError))setPw({current:'',next:'',confirm:''});};
  const field=(key,label,id,auto)=><><label htmlFor={id}>{label}</label><input id={id} className="text-input" type="password" autoComplete={auto} maxLength="128" aria-invalid={key==='confirm'&&mismatch} value={pw[key]} onChange={e=>setPw({...pw,[key]:e.target.value})}/></>;
  return <div className="settings-panel">{title}
   <div className="setting-row"><div className="account-who"><span className="avatar user-avatar" aria-hidden="true"><UserIcon/></span><div><strong>{session.user.username} 으로 로그인했어요</strong><p>별점과 감상 리뷰가 서버에 저장돼서 다른 브라우저에서 로그인해도 보여요. 관심·나중에·플레이리스트는 아직 이 브라우저에만 저장됩니다.</p></div></div><button className="btn small" disabled={busy} onClick={()=>run(sync.logout,'로그아웃했어요. 이 브라우저의 별점·리뷰를 비웠어요.')}>로그아웃</button></div>
   <form className="account-form" onSubmit={saveName} aria-label="아이디 바꾸기">
    <h3 className="account-sub">아이디 바꾸기</h3>
    <label htmlFor="account-new-username">새 아이디</label><input id="account-new-username" className="text-input" autoComplete="username" maxLength="30" value={newName} onChange={e=>setNewName(e.target.value)}/>
    {nameError&&<p className="account-error" role="alert">{nameError}</p>}
    <div className="account-actions"><button type="submit" className="btn small" disabled={busy||!nameReady}>아이디 저장</button></div>
   </form>
   <form className="account-form" onSubmit={savePw} aria-label="비밀번호 바꾸기">
    <h3 className="account-sub">비밀번호 바꾸기</h3>
    {field('current','현재 비밀번호','account-current-password','current-password')}
    {field('next','새 비밀번호','account-new-password','new-password')}
    {field('confirm','새 비밀번호 확인','account-new-password-confirm','new-password')}
    {mismatch&&<p className="account-error" role="alert">새 비밀번호가 서로 달라요.</p>}
    {pwError&&<p className="account-error" role="alert">{pwError}</p>}
    <p className="account-hint">새 비밀번호를 두 번 똑같이 입력해야 바꿀 수 있어요. 8자 이상이어야 하고, 숫자만 있거나 흔한 비밀번호는 쓸 수 없어요. 바꾸면 다른 기기의 로그인은 풀립니다.</p>
    <div className="account-actions"><button type="submit" className="btn small" disabled={busy||!pwReady}>비밀번호 변경</button></div>
   </form></div>;
 }
 const submit=kind=>e=>{e?.preventDefault?.();if(!username.trim()||!password)return setError('아이디와 비밀번호를 입력해 주세요.');run(async()=>{await sync[kind](username.trim(),password);setPassword('');},kind==='signup'?'가입하고 로그인했어요.':'로그인했어요.');};
 return <div className="settings-panel">{title}
  <p className="small-note">로그인하면 별점과 감상 리뷰를 서버에 저장해요. 처음 로그인한 빈 계정에는 이 브라우저의 별점·리뷰를 올립니다.</p>
  <form className="account-form" onSubmit={submit('login')}>
   <label htmlFor="account-username">아이디</label><input id="account-username" className="text-input" autoComplete="username" maxLength="30" value={username} onChange={e=>setUsername(e.target.value)}/>
   <label htmlFor="account-password">비밀번호</label><input id="account-password" className="text-input" type="password" autoComplete="current-password" maxLength="128" value={password} onChange={e=>setPassword(e.target.value)}/>
   {error&&<p className="account-error" role="alert">{error}</p>}
   <div className="account-actions"><button type="submit" className="btn small" disabled={busy}>로그인</button><button type="button" className="btn small" disabled={busy} onClick={submit('signup')}>회원가입</button></div>
  </form></div>;
}

// 빈 사용자 아이콘 (머리 + 어깨 윤곽)
export function UserIcon({size=18}){
 return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>;
}

// 상단 오른쪽: 로그인 전에는 '로그인하세요' 버튼, 로그인 뒤에는 빈 사용자 아이콘
export function AccountButton({sync,onOpen}){
 const user=sync.session.user;
 if(user)return <button className="avatar user-avatar" onClick={onOpen} aria-label={`${user.username} 계정 설정`} title={user.username}><UserIcon/></button>;
 return <button className="btn small login-cta" onClick={onOpen} disabled={sync.session.checking}>로그인하세요</button>;
}
