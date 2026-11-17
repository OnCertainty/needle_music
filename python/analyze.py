"""Offline NumPy/pandas helpers. Never reads Spotify data or audio."""
from pathlib import Path
import argparse,json
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
def load_vectors(directory=ROOT/'data/generated'):
    directory=Path(directory)
    meta=json.loads((directory/'vectors_manifest.json').read_text(encoding='utf8'))
    return pd.DataFrame(np.load(directory/'album_vectors.npy',allow_pickle=False),index=meta['albumIds'],columns=meta['featureIds'])
def profile(export_path):
    data=json.loads(Path(export_path).read_text(encoding='utf8'))
    if data.get('schemaVersion')!=3:raise ValueError('v3 사용자 내보내기가 필요합니다')
    frame=load_vectors();ratings=pd.DataFrame(data['ratings'])
    if ratings.empty:return {'ratedCount':0,'featurePreferences':{},'note':'평가 없음'}
    ratings=ratings[ratings.albumId.isin(frame.index)]
    values=frame.reindex(ratings.albumId).to_numpy();weights=(ratings.score.to_numpy(float)-3)/2
    preferences={}
    for j,key in enumerate(frame.columns):
        mask=np.isfinite(values[:,j])&(weights!=0)
        den=np.abs(weights[mask]).sum()
        # Signed preference is NOT a 0..1 album feature; keep schema distinct.
        preferences[key]={'value':float(np.dot(weights[mask],values[mask,j])/den) if den else None,'support':int(mask.sum())}
    return {'ratedCount':len(ratings),'featurePreferences':preferences,'range':'-1..1; missing=null','note':'중립 3점, 평가 부족에 주의. UI 기존 추천을 대체하지 않는 연구용 계산'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--user-export');args=p.parse_args()
    if args.user_export:print(json.dumps(profile(args.user_export),ensure_ascii=False,indent=2))
    else:print(load_vectors().describe().to_string())
