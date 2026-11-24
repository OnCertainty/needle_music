import React,{useState} from 'react';

const WEEKDAYS=['일','월','화','수','목','금','토'];
export const dayKey=date=>`${date.getFullYear()}-${date.getMonth()+1}-${date.getDate()}`;

// 감상 리뷰 달력: 리뷰를 남긴 날에는 그 앨범 아트를, 오늘은 동그라미로 표시한다.
// 하루에 리뷰가 여러 개면 가장 최근 리뷰의 앨범을 보여주고 나머지 개수를 붙인다.
// onSelect가 있으면 날짜를 누를 때 그 날짜를 선택하고(다시 누르면 해제), 없으면 앨범 상세를 연다.
export default function ReviewCalendar({logs,byId,art,onOpen,onSelect,selected=null,today=new Date()}){
 const [month,setMonth]=useState(()=>new Date(today.getFullYear(),today.getMonth(),1));
 const byDay={};
 for(const log of logs){const album=byId[log.albumId];if(!album)continue;const k=dayKey(new Date(log.date));(byDay[k]??=[]).push({log,album});}
 for(const list of Object.values(byDay))list.sort((a,b)=>new Date(b.log.date)-new Date(a.log.date));
 const year=month.getFullYear(),m=month.getMonth(),first=new Date(year,m,1).getDay(),days=new Date(year,m+1,0).getDate();
 const cells=[...Array(first).fill(null),...Array.from({length:days},(_,i)=>new Date(year,m,i+1))];
 const monthCount=cells.filter(Boolean).reduce((n,d)=>n+(byDay[dayKey(d)]?.length||0),0);
 const shift=n=>setMonth(new Date(year,m+n,1));
 return <div className="review-calendar">
  <div className="calendar-head"><button className="icon-btn" aria-label="이전 달" onClick={()=>shift(-1)}>‹</button><strong aria-live="polite">{year}년 {m+1}월<small> · 리뷰 {monthCount}개</small></strong><button className="icon-btn" aria-label="다음 달" onClick={()=>shift(1)}>›</button></div>
  <div className="calendar-grid" role="grid" aria-label={`${year}년 ${m+1}월 감상 달력`}>
   {WEEKDAYS.map(w=><span className="calendar-weekday" key={w} role="columnheader">{w}</span>)}
   {cells.map((date,i)=>{if(!date)return <span key={`blank-${i}`} className="calendar-cell blank"/>;
    const key=dayKey(date),entries=byDay[key]||[],isToday=key===dayKey(today),top=entries[0],isSelected=key===selected;
    const label=`${m+1}월 ${date.getDate()}일${isToday?' (오늘)':''}${top?`, 리뷰 ${entries.length}개: ${entries.map(e=>e.album.title).join(', ')}`:''}`;
    const body=<>{top&&<img src={art(top.album)} alt=""/>}<span className={`calendar-day ${isToday?'today':''}`}>{date.getDate()}</span>{entries.length>1&&<span className="calendar-more">+{entries.length-1}</span>}</>;
    return top?<button key={i} className={`calendar-cell has-review ${isSelected?'selected':''}`} role="gridcell" aria-label={label} aria-pressed={onSelect?isSelected:undefined} title={label} onClick={()=>onSelect?onSelect(isSelected?null:key):onOpen(top.album)}>{body}</button>
     :<span key={i} className="calendar-cell" role="gridcell" aria-label={label}>{body}</span>;})}
  </div>
 </div>;
}
