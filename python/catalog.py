"""CSV -> validated pandas frames -> SQLite + NumPy + browser JSON. No network."""
from pathlib import Path
import argparse,json,sqlite3,os,tempfile
from contextlib import closing
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
def load(source):
    frames={n:pd.read_csv(source/(n+'.csv'),dtype=str,keep_default_na=False,encoding='utf-8-sig').apply(lambda col:col.str.strip()) for n in ['albums','tracks','album_features']}
    a,t,f=(frames[n] for n in ['albums','tracks','album_features'])
    defs=json.loads((source/'feature_definitions.json').read_text(encoding='utf-8-sig'))
    ds=defs['features']; ids=[d['id'] for d in ds]
    if len(set(ids))!=len(ids) or not ids:raise ValueError('중복/빈 feature ID')
    for d in ds:
        if not isinstance(d.get('enabled'),bool) or not d.get('label') or not d.get('description'):raise ValueError('특성 enabled/label/description 오류')
        if not d['id'] or d['min']!=0 or d['max']!=1 or not np.isfinite(float(d['weight'])) or float(d['weight'])<0:raise ValueError('특성 정의 범위/가중치 오류')
    for df,key in [(a,'album_id'),(t,'track_id')]:
        if df.empty or df[key].eq('').any() or df[key].duplicated().any():raise ValueError('빈 ID 또는 중복 ID: '+key)
    for df,cols in [(a,['title','artist','genre','source','license','verification']),(t,['title'])]:
        if df[cols].eq('').any().any():raise ValueError('필수 필드 누락')
    for df in [t,f]:
        if not set(df.album_id)<=set(a.album_id):raise ValueError('존재하지 않는 album_id 참조')
    if not set(f.feature_id)<=set(ids):raise ValueError('정의되지 않은 feature_id')
    if f.duplicated(['album_id','feature_id']).any():raise ValueError('특성 중복')
    for df,key in [(a,'year'),(t,'position')]:
        v=pd.to_numeric(df[key],errors='raise')
        if not np.isfinite(v).all() or (v%1!=0).any() or (v<1).any():raise ValueError(key+' 정수 오류')
        df[key]=v.astype(int)
    if (a.year>2100).any():raise ValueError('year 범위 오류')
    if t.duplicated(['album_id','position']).any():raise ValueError('트랙 순서 중복')
    for v in t.duration_ms:
        if v and (not v.isdigit() or int(v)<=0):raise ValueError('duration_ms 양의 정수 또는 빈칸')
    f['value']=pd.to_numeric(f.value.mask(f.value.eq(''),np.nan),errors='raise')
    valid=f.value.dropna()
    if not np.isfinite(valid).all() or not valid.between(0,1).all():raise ValueError('특성 값은 0~1 또는 빈칸')
    return a,t,f,defs

def build(source=ROOT/'data/source',output=ROOT/'data/generated',public=ROOT/'public/data'):
    a,t,f,defs=load(Path(source));output=Path(output);public=Path(public);output.mkdir(parents=True,exist_ok=True);public.mkdir(parents=True,exist_ok=True)
    ids=[d['id'] for d in defs['features']]
    tfpath=Path(source)/'track_features.csv'
    tf=pd.read_csv(tfpath,dtype=str,keep_default_na=False,encoding='utf-8-sig') if tfpath.exists() else pd.DataFrame(columns=['track_id','feature_id','value'])
    if set(tf.columns)!=set(['track_id','feature_id','value']):raise ValueError('track_features 헤더 오류')
    if not set(tf.track_id)<=set(t.track_id) or not set(tf.feature_id)<=set(ids):raise ValueError('track_features 외래키 오류')
    if tf.duplicated(['track_id','feature_id']).any():raise ValueError('트랙 특성 중복')
    tf['value']=pd.to_numeric(tf.value.mask(tf.value.eq(''),np.nan),errors='raise')
    tv=tf.value.dropna()
    if not np.isfinite(tv).all() or not tv.between(0,1).all():raise ValueError('트랙 특성 범위 오류')
    tm=tf.pivot(index='track_id',columns='feature_id',values='value').reindex(index=t.track_id,columns=ids).to_numpy(dtype=float)
    np.save(output/'track_vectors.npy',tm,allow_pickle=False)
    (output/'track_vectors_manifest.json').write_text(json.dumps({'trackIds':t.track_id.tolist(),'featureIds':ids,'featureVersion':defs['version'],'missing':'NaN','inheritAlbumFeatures':False},ensure_ascii=False,indent=2),encoding='utf8')
    matrix=f.pivot(index='album_id',columns='feature_id',values='value').reindex(index=a.album_id,columns=ids).to_numpy(dtype=float)
    # NaN means unknown, never silently imputed to zero.
    np.save(output/'album_vectors.npy',matrix,allow_pickle=False)
    manifest={'schemaVersion':1,'albumIds':a.album_id.tolist(),'featureIds':ids,'featureVersion':defs['version'],'missing':'NaN','definition':'self-authored annotations, not extracted audio features'}
    (output/'vectors_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    db=output/'catalog.sqlite.tmp';db.unlink(missing_ok=True)
    with closing(sqlite3.connect(db)) as con:
        con.executescript('CREATE TABLE albums(album_id TEXT PRIMARY KEY,title TEXT NOT NULL,artist TEXT NOT NULL,genre TEXT NOT NULL,year INTEGER,tags TEXT,description TEXT,color TEXT,color2 TEXT,shape TEXT,source TEXT,license TEXT,verification TEXT); CREATE TABLE tracks(track_id TEXT PRIMARY KEY,album_id TEXT REFERENCES albums(album_id),title TEXT,position INTEGER,duration_ms INTEGER,UNIQUE(album_id,position)); CREATE TABLE feature_definitions(feature_id TEXT PRIMARY KEY,label TEXT,weight REAL,enabled INTEGER,description TEXT); CREATE TABLE album_features(album_id TEXT REFERENCES albums(album_id),feature_id TEXT REFERENCES feature_definitions(feature_id),value REAL CHECK(value BETWEEN 0 AND 1),PRIMARY KEY(album_id,feature_id)); PRAGMA foreign_keys=ON;')
        a.to_sql('albums',con,if_exists='append',index=False)
        td=t.copy();td['duration_ms']=td.duration_ms.replace('',None);td.to_sql('tracks',con,if_exists='append',index=False)
        pd.DataFrame([dict(feature_id=d['id'],label=d['label'],weight=d['weight'],enabled=d['enabled'],description=d['description']) for d in defs['features']]).to_sql('feature_definitions',con,if_exists='append',index=False)
        f.to_sql('album_features',con,if_exists='append',index=False)
        con.execute('CREATE TABLE track_features(track_id TEXT REFERENCES tracks(track_id),feature_id TEXT REFERENCES feature_definitions(feature_id),value REAL CHECK(value BETWEEN 0 AND 1),PRIMARY KEY(track_id,feature_id))')
        tf.to_sql('track_features',con,if_exists='append',index=False)
        con.execute('CREATE INDEX album_search ON albums(title,artist,genre,year)')
        if con.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('외래키 검증 실패')
        con.commit()
    os.replace(db,output/'catalog.sqlite')
    albums=[]
    for _,row in a.iterrows():
        r=row.to_dict();aid=r.pop('album_id');r['id']=aid;r['tags']=r['tags'].split('|') if r['tags'] else []
        r['features']={k:(None if np.isnan(v) else float(v)) for k,v in zip(ids,matrix[len(albums)])}
        albums.append(r)
    records=t.to_dict('records')
    for i,r in enumerate(records):r['features']={k:None if np.isnan(v) else float(v) for k,v in zip(ids,tm[i])}
    payload={'schemaVersion':1,'featureDefinitions':defs,'albums':albums,'tracks':records}
    temp=public/'catalog.json.tmp';temp.write_text(json.dumps(payload,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8');os.replace(temp,public/'catalog.json')
    report={'albums':len(a),'tracks':len(t),'features':len(ids),'missingFeatureCells':int(np.isnan(matrix).sum()),'featureCoverage':{k:float(np.isfinite(matrix[:,i]).mean()) for i,k in enumerate(ids)}}
    (output/'quality.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False))
    return report

def search(db,query):
    with closing(sqlite3.connect(db)) as con:
        con.row_factory=sqlite3.Row
        rows=con.execute("SELECT track_id,tracks.title,albums.title AS album,artist,genre,year FROM tracks JOIN albums USING(album_id) WHERE instr(lower(tracks.title||' '||albums.title||' '||artist||' '||genre||' '||year),lower(?))>0 LIMIT 50",(query,)).fetchall()
        return [dict(r) for r in rows]

def cosine(matrix,target):
    """Pairwise common dimensions only; no overlap/zero vector -> NaN."""
    scores=[]
    for row in np.asarray(matrix,float):
        mask=np.isfinite(row)&np.isfinite(target)
        x,y=row[mask],np.asarray(target)[mask];den=np.linalg.norm(x)*np.linalg.norm(y)
        scores.append(float(x@y/den) if den else np.nan)
    return np.array(scores)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['build','search']);p.add_argument('--query',default='');args=p.parse_args()
    if args.command=='build':build()
    else:print(json.dumps(search(ROOT/'data/generated/catalog.sqlite',args.query),ensure_ascii=False,indent=2))
