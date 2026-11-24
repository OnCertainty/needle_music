import React from 'react';
import {featureDefinitions} from './data/catalogRepository.mjs';

// 검색 화면의 '곡 특성으로 찾기' 옵션. 내 취향과 관계없이 곡의 소리 특성만으로 찾는다.
// target: {특성id: 0~1 | null}. 켠 특성만 비교한다.
export default function FeatureSearch({target,setTarget}){
 const defs=featureDefinitions.filter(d=>d.enabled&&d.weight>0);
 const on=id=>target[id]!=null&&target[id]!=='';
 return <div className="feature-filter" role="group" aria-label="곡 특성으로 찾기">
  <div className="feature-filter-head"><p>내 취향과 관계없이 <b>곡의 소리 특성만으로</b> 찾아요. 원하는 특성을 켜고 막대를 움직여 보세요.</p>
   {defs.some(d=>on(d.id))&&<button className="text-btn" onClick={()=>setTarget({})}>모두 끄기</button>}</div>
  <div className="slider-grid feature-grid">{defs.map(d=>{const value=on(d.id)?Math.round(target[d.id]*100):50;
   return <div className={`slider-field feature-field ${on(d.id)?'':'off'}`} key={d.id}>
    <label className="feature-check"><input type="checkbox" checked={on(d.id)} onChange={e=>setTarget(t=>({...t,[d.id]:e.target.checked?0.5:null}))}/>{d.label}<span>{on(d.id)?value:'끔'}{on(d.id)&&<small> / 100</small>}</span></label>
    <input id={`feature-${d.id}`} aria-label={`${d.label} 목표값`} type="range" min="0" max="100" disabled={!on(d.id)} value={value}
     onChange={e=>setTarget(t=>({...t,[d.id]:+e.target.value/100}))} style={{'--value':`${value}%`}}/>
    <div className="range-labels"><span>{d.low||'낮음'}</span><span>{d.high||'높음'}</span></div>
   </div>;})}</div>
 </div>;
}
