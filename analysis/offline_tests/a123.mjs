import fs from 'node:fs';
// 실행: node analysis/offline_tests/a123.mjs  → 같은 폴더에 a123.json
const root=new URL('../../',import.meta.url).href;
const real=JSON.parse(fs.readFileSync(new URL('public/data/catalog.json',root),'utf8'));globalThis.fetch=async()=>({ok:true,json:async()=>real});
const repo=await import(root+'src/data/catalogRepository.mjs');await repo.initializeCatalog();
const {albumSimilarity,FACET_WEIGHTS}=await import(root+'src/data/recommender.mjs');
const A=repo.ALBUMS,ix=repo.recommendIndex(),defs=repo.featureDefinitions.filter(d=>d.enabled&&d.weight>0);
const old=(album,count)=>{const dist=b=>{let s=0,w=0;for(const d of defs){const x=album.features[d.id],y=b.features[d.id];if(x==null||y==null)continue;s+=d.weight*(x-y)**2;w+=d.weight;}return w?Math.sqrt(s/w):1;};
 return A.filter(b=>b.id!==album.id).map(b=>({b,s:dist(b)-(b.genre===album.genre?.08:0)-(b.artistIds.some(i=>album.artistIds.includes(i))?.04:0)})).sort((x,y)=>x.s-y.s).slice(0,count).map(x=>x.b);};
const snd=(a,b)=>{const x=ix.items.get(a.id).z,y=ix.items.get(b.id).z;let d=0,n1=0,n2=0;for(let i=0;i<x.length;i++){d+=x[i]*y[i];n1+=x[i]**2;n2+=y[i]**2;}return d/Math.sqrt(n1*n2);};
const rows=A.map(a=>{const o=old(a,3),n=repo.similarAlbums(a,3);const m=l=>({sound:l.reduce((s,b)=>s+snd(a,b),0)/3,genre:l.filter(b=>b.genre===a.genre).length/3,family:a.genreFamily?l.filter(b=>b.genreFamily===a.genreFamily).length/3:null,artist:l.filter(b=>b.artistIds[0]===a.artistIds[0]).length/3});
 return {id:a.id,old:m(o),new:m(n)};});
// A3: rare-style albums, family weight 0.5 vs 0, top5 same-family share
const items=[...ix.items.values()],cnt={};for(const it of items)if(it.facets.style)cnt[it.facets.style]=(cnt[it.facets.style]||0)+1;
const top=(it,w,k)=>items.filter(x=>x.id!==it.id).map(x=>({x,s:albumSimilarity(it,x,w)})).sort((p,q)=>q.s-p.s).slice(0,k).map(p=>p.x);
const w1=FACET_WEIGHTS,w0={...FACET_WEIGHTS,family:0};
const rare=items.filter(it=>it.facets.style&&cnt[it.facets.style]<=3).map(it=>({id:it.id,style:it.facets.style,family:it.facets.family,
 withFam:top(it,w1,5).filter(x=>x.facets.family===it.facets.family).length/5,noFam:top(it,w0,5).filter(x=>x.facets.family===it.facets.family).length/5}));
const allFam=items.filter(it=>it.facets.family).map(it=>({withFam:top(it,w1,5).filter(x=>x.facets.family===it.facets.family).length/5,noFam:top(it,w0,5).filter(x=>x.facets.family===it.facets.family).length/5,
 sndWith:top(it,w1,5).reduce((s,x)=>s+snd({id:it.id},{id:x.id}),0)/5,sndNo:top(it,w0,5).reduce((s,x)=>s+snd({id:it.id},{id:x.id}),0)/5}));
fs.writeFileSync(new URL('a123.json',import.meta.url),JSON.stringify({rows,rare,allFam}));console.log('albums',rows.length,'rare',rare.length,'allFam',allFam.length);
