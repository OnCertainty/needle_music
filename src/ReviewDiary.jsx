import React,{useLayoutEffect,useMemo,useRef,useState} from 'react';
import ReviewCalendar,{dayKey} from './ReviewCalendar.jsx';

const norm=x=>String(x??'').normalize('NFKC').trim().toLowerCase();
const byDateDesc=(a,b)=>new Date(b.date)-new Date(a.date);

// 시드로 정해지는 섞기: 같은 시드면 다시 렌더링해도 순서가 바뀌지 않는다.
function shuffled(list,seed){
 let x=seed>>>0||1;const rand=()=>{x^=x<<13;x^=x>>>17;x^=x<<5;return (x>>>0)/4294967296;};
 const out=[...list];for(let i=out.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[out[i],out[j]]=[out[j],out[i]];}return out;
}

// 리뷰가 앨범 제목·아티스트·수록곡 제목·리뷰 본문 중 하나에 검색어를 담고 있는지
const matches=(log,album,q)=>[album.title,album.artist,...(album.tracks||[]),log.text].some(v=>norm(v).includes(q));

// 감상 달력 + 감상 리뷰 패널.
// 기본: 달력 높이에 들어가는 만큼 리뷰를 무작위로 보여 준다.
// 날짜를 누르면 그날 리뷰, 검색어를 넣으면 앨범·아티스트·곡·본문으로 찾은 리뷰를 보여 준다(둘 다 있으면 둘 다 만족).
export default function ReviewDiary({logs,byId,art,onOpenAlbum,onAddReview,onDelete}){
 const [selected,setSelected]=useState(null),[query,setQuery]=useState(''),[showAll,setShowAll]=useState(false);
 const [seed,setSeed]=useState(()=>Math.floor(Math.random()*2**31)),[fit,setFit]=useState(4);
 const listRef=useRef(null);
 const valid=useMemo(()=>logs.filter(l=>byId[l.albumId]),[logs,byId]);
 const q=norm(query),filtering=Boolean(selected||q);
 const shown=useMemo(()=>{
  if(filtering)return valid.filter(l=>(!selected||dayKey(new Date(l.date))===selected)&&(!q||matches(l,byId[l.albumId],q))).sort(byDateDesc);
  if(showAll)return [...valid].sort(byDateDesc);
  return shuffled(valid,seed).slice(0,fit);
 },[valid,selected,q,showAll,seed,fit,filtering,byId]);

 // 목록 칸의 높이(=달력 높이)에 리뷰 카드가 몇 개 들어가는지 재서 기본 개수를 정한다.
 useLayoutEffect(()=>{
  const list=listRef.current;if(!list||typeof ResizeObserver==='undefined')return;
  const measure=()=>{const item=list.querySelector('.diary-item');if(!item||!list.clientHeight)return;const gap=parseFloat(getComputedStyle(list).rowGap)||0;
   const n=Math.max(2,Math.floor((list.clientHeight+gap)/(item.offsetHeight+gap)));setFit(f=>f===n?f:n);};
  measure();const ro=new ResizeObserver(measure);ro.observe(list);return ()=>ro.disconnect();
 },[valid.length>0]);

 const [y,m,d]=selected?selected.split('-'):[];
 const heading=selected&&q?`${m}월 ${d}일 · “${query.trim()}” 검색 결과`:selected?`${m}월 ${d}일의 감상 리뷰`:q?`“${query.trim()}” 검색 결과`:showAll?'모든 감상 리뷰':'과거의 리뷰를 찾아봐요';

 return <div className="review-diary">
  <ReviewCalendar logs={valid} byId={byId} art={art} onOpen={onOpenAlbum} selected={selected} onSelect={setSelected}/>
  <div className="diary-panel-wrap"><div className="diary-panel" aria-label="감상 리뷰">
   <input className="text-input diary-search" type="search" aria-label="감상 리뷰 검색" placeholder="앨범·아티스트·곡 이름이나 리뷰 내용으로 찾기" value={query} onChange={e=>setQuery(e.target.value)}/>
   <div className="diary-head"><strong>{heading}<small> · {shown.length}개</small></strong>
    <span className="diary-actions">
     {selected&&<button className="text-btn" onClick={()=>setSelected(null)}>날짜 선택 해제</button>}
     {!filtering&&!showAll&&valid.length>fit&&<button className="text-btn" onClick={()=>setSeed(s=>s+1)}>↻ 다른 리뷰</button>}
     {!filtering&&valid.length>fit&&<button className="text-btn" onClick={()=>setShowAll(v=>!v)}>{showAll?'무작위로 보기':`전체 ${valid.length}개 보기`}</button>}
    </span>
   </div>
   <div className="diary-list" ref={listRef} aria-live="polite">
    {shown.map(l=>{const a=byId[l.albumId];return <article className="diary-item" key={l.id}>
     <img src={art(a)} alt=""/>
     <div className="grow">
      <button className="title-link" onClick={()=>onOpenAlbum(a)}>{a.title}</button>
      <p className="diary-meta">{a.artist} · {new Date(l.date).toLocaleDateString('ko-KR',{year:'numeric',month:'long',day:'numeric'})}</p>
      <p className="diary-text" title={l.text}>{l.text}</p>
     </div>
     <div className="diary-item-actions"><button className="icon-btn" aria-label="이 감상 리뷰 삭제" onClick={()=>onDelete(l)}>×</button><button className="text-btn" aria-label={`${a.title} 재감상 기록 추가`} title="같은 앨범 재감상 기록" onClick={()=>onAddReview(a)}>+ 재감상</button></div>
    </article>;})}
    {!shown.length&&<p className="diary-empty">{valid.length?'조건에 맞는 감상 리뷰가 없어요.':'아직 남긴 감상 리뷰가 없어요.'}</p>}
   </div>
  </div></div>
 </div>;
}
