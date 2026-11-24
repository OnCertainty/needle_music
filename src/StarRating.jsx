import React,{useRef,useState} from 'react';

const STAR='M12 2.4l2.95 6.02 6.63.96-4.8 4.67 1.13 6.6L12 17.53l-5.91 3.12 1.13-6.6-4.8-4.67 6.63-.96z';
// 0.5점 단위 별점에 붙는 짧은 설명
export const RATING_WORDS={0.5:'전혀 안 맞아요',1:'별로예요',1.5:'아쉬워요',2:'그저 그래요',2.5:'나쁘지 않아요',3:'괜찮아요',3.5:'좋아요',4:'마음에 들어요',4.5:'정말 좋아요',5:'최고의 음악'};
const clamp=v=>Math.min(5,Math.max(0.5,v));

// 별 위를 누르거나 끌어서(드래그·스와이프) 0.5점 단위로 별점을 고른다. 키보드: ←/→ 0.5점, Home/End.
export default function StarRating({value,onChange,size=40,label='별점'}){
 const box=useRef(null),dragging=useRef(false),[hover,setHover]=useState(null);
 const valueAt=clientX=>{
  const stars=[...box.current.querySelectorAll('.star')];
  for(let i=0;i<stars.length;i++){const r=stars[i].getBoundingClientRect();if(!r.width)return value;if(clientX<=r.right)return clamp(clientX<r.left?i||0.5:i+(clientX<r.left+r.width/2?0.5:1));}
  return 5;
 };
 const down=e=>{dragging.current=true;e.currentTarget.setPointerCapture?.(e.pointerId);onChange(valueAt(e.clientX));};
 const move=e=>{const v=valueAt(e.clientX);if(dragging.current)onChange(v);else if(e.pointerType==='mouse')setHover(v);};
 const up=e=>{dragging.current=false;e.currentTarget.releasePointerCapture?.(e.pointerId);};
 const key=e=>{const step={ArrowRight:0.5,ArrowUp:0.5,ArrowLeft:-0.5,ArrowDown:-0.5}[e.key];
  if(step!==undefined){e.preventDefault();onChange(clamp(value+step));}else if(e.key==='Home'){e.preventDefault();onChange(0.5);}else if(e.key==='End'){e.preventDefault();onChange(5);}};
 const shown=hover??value;
 return <div ref={box} className="star-rating" role="slider" tabIndex={0} aria-label={label} aria-valuemin={0.5} aria-valuemax={5} aria-valuenow={value} aria-valuetext={`${value.toFixed(1)}점, ${RATING_WORDS[value]}`}
  style={{'--star-size':`${size}px`}} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onPointerLeave={()=>setHover(null)} onKeyDown={key}>
  {[0,1,2,3,4].map(i=>{const fill=Math.min(1,Math.max(0,shown-i));return <span className="star" key={i}>
   <svg viewBox="0 0 24 24" aria-hidden="true"><path className="star-empty" d={STAR}/></svg>
   <span className="star-fill" style={{width:`${fill*100}%`}}><svg viewBox="0 0 24 24" aria-hidden="true"><path d={STAR}/></svg></span>
  </span>;})}
 </div>;
}
