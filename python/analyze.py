"""오프라인 분석 보조 (pandas). 네트워크·음원 사용 없음.

  python python/analyze.py                                  # 앨범 특성 요약 통계
  python python/analyze.py --user-export needle-records.json  # 내보낸 개인 기록으로 취향 방향 계산
"""
from pathlib import Path
import argparse, json, sys
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import ROOT, aggregate, load  # noqa: E402


def album_features(source=ROOT / 'data/source'):
    """앨범 x 특성 (실측값만의 곡 평균, NaN = 미측정). catalog.py build 와 같은 계산."""
    _, _, album_matrix, _ = aggregate(load(source))
    return album_matrix


def profile(export_path, frame=None):
    """평가 3점을 중립(0)으로 둔 signed 취향: 특성별 (점수-3)/2 가중 평균. 범위 -1~1.
    앱의 메인 추천(양의 평가 평균)과는 다른 연구용 계산이다."""
    data = json.loads(Path(export_path).read_text(encoding='utf8'))
    if data.get('schemaVersion') != 3:
        raise ValueError('v3 사용자 내보내기가 필요합니다')
    frame = album_features() if frame is None else frame
    ratings = pd.DataFrame(data['ratings'])
    if ratings.empty:
        return {'ratedCount': 0, 'featurePreferences': {}, 'note': '평가 없음'}
    ratings = ratings[ratings.albumId.isin(frame.index)]
    values = frame.reindex(ratings.albumId).to_numpy()
    weights = (ratings.score.to_numpy(float) - 3) / 2
    preferences = {}
    for j, key in enumerate(frame.columns):
        mask = np.isfinite(values[:, j]) & (weights != 0)
        den = np.abs(weights[mask]).sum()
        preferences[key] = {'value': float(np.dot(weights[mask], values[mask, j]) / den) if den else None, 'support': int(mask.sum())}
    return {'ratedCount': len(ratings), 'featurePreferences': preferences, 'range': '-1..1; missing=null',
            'note': '중립 3점, 평가가 적으면 불안정. 앱 추천을 대체하지 않는 연구용 계산'}


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('--user-export')
    args = parser.parse_args()
    if args.user_export:
        print(json.dumps(profile(args.user_export), ensure_ascii=False, indent=2))
    else:
        print(album_features().describe().round(3).to_string())
