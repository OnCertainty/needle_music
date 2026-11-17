// Derived, never source of truth. Recalculate when ratings/catalog/features change.
export function deriveTaste(data,seedIds,byId,definitions){
 const rated=Object.entries(data.ratings).filter(([id,r])=>byId[id]&&r>0);
 const positive=rated.filter(([,r])=>r>=3.5);
 const seeds=positive.length?positive:seedIds.filter(id=>byId[id]&&(!data.ratings[id]||data.ratings[id]>=3.5)).map(id=>[id,4]);
 const avg=key=>{const rows=seeds.filter(([id])=>byId[id].features[key]!=null);const den=rows.reduce((n,[,r])=>n+r,0);return den?rows.reduce((n,[id,r])=>n+byId[id].features[key]*r,0)/den:null;};
 const featurePreferences=Object.fromEntries(definitions.map(d=>[d.id,avg(d.id)]));
 return {energy:(featurePreferences.energy??0.4)*100,mood:(featurePreferences.mood??0.5)*100,genres:seeds.map(([id])=>byId[id].genre),seeds,featurePreferences,ratingCount:rated.length,confidence:rated.length/(rated.length+10),featureSchema:'catalog-current',note:'positive weighted means; low ratings handled by legacy ranker separately'};
}
