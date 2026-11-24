// Derived, never source of truth. Recalculate when ratings/catalog/features change.
// 별점 3.5 이상 앨범(없으면 온보딩에서 고른 앨범)의 별점 가중 평균 energy/mood 와 장르 목록.
export function deriveTaste(data,seedIds,byId){
 const rated=Object.entries(data.ratings).filter(([id,r])=>byId[id]&&r>0);
 const positive=rated.filter(([,r])=>r>=3.5);
 const seeds=positive.length?positive:seedIds.filter(id=>byId[id]&&(!data.ratings[id]||data.ratings[id]>=3.5)).map(id=>[id,4]);
 const avg=key=>{const rows=seeds.filter(([id])=>byId[id].features[key]!=null);const den=rows.reduce((n,[,r])=>n+r,0);return den?rows.reduce((n,[id,r])=>n+byId[id].features[key]*r,0)/den:null;};
 // 아직 취향 정보가 없으면(콜드 스타트) 약간 차분하고 중간 밝기에서 시작
 return {energy:(avg('energy')??0.4)*100,mood:(avg('mood')??0.5)*100,genres:seeds.map(([id])=>byId[id].genre),seeds};
}
