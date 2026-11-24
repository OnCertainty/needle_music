import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';

const WIDTH=264,GAP=6,MARGIN=8;

// 버튼 옆에 붙어 뜨는 작은 창: 기존 플레이리스트를 고르거나 새로 만들어 곡을 담는다.
// anchorRect: 연 버튼의 위치. 화면 아래 공간이 부족하면 버튼 위로 띄운다.
// 바깥을 누르거나 Esc, 스크롤·창 크기 변경 시 닫힌다.
export default function PlaylistPopover({track,playlists,anchorRect,coverOf,onAdd,onCreate,onClose}){
 const box=useRef(null),[pos,setPos]=useState({top:-9999,left:-9999}),[creating,setCreating]=useState(!playlists.length),[name,setName]=useState('');
 // Esc·선택 후에는 연 버튼으로 포커스를 돌려준다 (바깥 클릭·스크롤로 닫힐 때는 그대로 둔다)
 const close=returnFocus=>{onClose();if(returnFocus)requestAnimationFrame(()=>document.querySelector(`[data-picker-track="${track.id}"]`)?.focus());};
 useLayoutEffect(()=>{
  const h=box.current.offsetHeight,below=anchorRect.bottom+GAP,above=anchorRect.top-GAP-h;
  const top=below+h<=window.innerHeight-MARGIN||above<MARGIN?Math.min(below,window.innerHeight-MARGIN-h):above;
  const left=Math.min(Math.max(MARGIN,anchorRect.right-WIDTH),window.innerWidth-MARGIN-WIDTH);
  setPos({top:Math.max(MARGIN,top),left});
 },[anchorRect,creating,playlists.length]);
 useEffect(()=>{
  box.current.querySelector('button:not(:disabled),input')?.focus();
  // 연 버튼을 다시 누르면 그 버튼의 클릭이 토글로 닫으므로 여기서는 무시
  const outside=e=>{if(!box.current.contains(e.target)&&!e.target.closest?.(`[data-picker-track="${track.id}"]`))close(false);};
  const moved=e=>{if(!box.current.contains(e.target))close(false);};
  const resized=()=>close(false);
  document.addEventListener('pointerdown',outside,true);window.addEventListener('scroll',moved,true);window.addEventListener('resize',resized);
  return ()=>{document.removeEventListener('pointerdown',outside,true);window.removeEventListener('scroll',moved,true);window.removeEventListener('resize',resized);};
 },[]);
 const key=e=>{if(e.key==='Escape'){e.stopPropagation();close(true);}};
 const create=()=>{if(name.trim()){onCreate(name.trim());close(true);}};
 return <div ref={box} className="playlist-popover" role="dialog" aria-label={`${track.title} 플레이리스트에 담기`} style={{top:pos.top,left:pos.left,width:WIDTH}} onKeyDown={key}>
  <div className="popover-title">플레이리스트에 담기</div>
  {playlists.length>0&&<div className="popover-list">{playlists.map(p=>{const has=p.trackIds.includes(track.id),cover=coverOf(p);
   return <button key={p.id} className="popover-row" disabled={has} onClick={()=>{onAdd(p);close(true);}}>{cover?<img src={cover} alt=""/>:<span className="popover-thumb">♪</span>}<span className="grow"><strong>{p.name}</strong><small>{has?'이미 담김':`${p.trackIds.length}곡`}</small></span></button>;})}</div>}
  {creating?<div className="popover-new"><input id="popover-new" autoFocus className="text-input" maxLength="60" placeholder="새 플레이리스트 이름" value={name} onChange={e=>setName(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')create();}} aria-label="새 플레이리스트 이름"/><button className="btn primary small" disabled={!name.trim()} onClick={create}>만들기</button></div>
   :<button className="popover-create" onClick={()=>setCreating(true)}>+ 새 플레이리스트</button>}
 </div>;
}
