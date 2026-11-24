"""결측치 처리 근거 실험 (보고서용). 네트워크 사용 없음.

  python python/impute_experiment.py
  → data/generated/imputation_report.json, data/generated/imputation_report.md

1. 결측 현황: 곡 특성 출처별 곡 수 (dataset / reccobeats / imputed-* / 결측)
2. 외부 출처 검증: 데이터셋 값이 있는 곡을 ReccoBeats 에서도 받아 원 단위로 비교 (fetch_reccobeats.py --validate N)
3. 대체 방법 비교: 실측값이 있는 곡의 값을 하나씩 가리고(leave-one-out) 각 방법으로 맞혀 본 평균 절대오차(MAE)
4. 대체의 부작용: 대체값은 평균이라 분산이 줄어든다 (표준편차 비교)
"""
from pathlib import Path
import json, sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_spotify import FEATURE_COLUMNS, IMPUTATION_LEVELS, MIN_IMPROVEMENT, NOT_IMPUTED, RAW, RECCOBEATS_CACHE  # noqa: E402

MEASURED = ('dataset', 'reccobeats', 'manual')
RAW_FIELDS = {'energy': 'energy', 'valence': 'mood', 'acousticness': 'acoustic', 'danceability': 'rhythm',
              'instrumentalness': 'vocal(1−x)', 'tempo': 'tempo(BPM)', 'loudness': 'loudness(dB)'}


def load_tracks(source):
    tracks = pd.read_csv(source / 'tracks.csv', dtype=str, keep_default_na=False)
    albums = pd.read_csv(source / 'albums.csv', dtype=str, keep_default_na=False)
    artists = pd.read_csv(source / 'track_artists.csv', dtype=str)
    wide = pd.read_csv(source / 'track_features.csv')  # 곡당 한 줄 -> (track_id, feature_id, value, source) 긴 형식
    features = wide.melt(id_vars=['track_id', 'source'], var_name='feature_id', value_name='value').dropna(subset=['value'])
    first = artists[artists.position == '1'].set_index('track_id').artist_id
    frame = tracks.merge(albums[['album_id', 'primary_genre']], on='album_id').set_index('track_id')
    frame = frame.assign(album=frame.album_id, artist=first.reindex(frame.index), genre=frame.primary_genre)
    return frame, features


def source_counts(frame, features):
    per_track = features.drop_duplicates('track_id').set_index('track_id').source.reindex(frame.index).fillna('missing')
    return per_track.value_counts().to_dict()


def external_agreement(raw_path=RAW, cache_file=RECCOBEATS_CACHE):
    if not Path(cache_file).exists() or not Path(raw_path).exists():
        return None
    cache = json.loads(Path(cache_file).read_text(encoding='utf8'))
    raw = pd.read_csv(raw_path).drop_duplicates('track_id').set_index('track_id')
    both = [t for t, v in cache.items() if v and t in raw.index]
    if not both:
        return None
    recco = pd.DataFrame({t: cache[t] for t in both}).T
    diff = (recco[list(RAW_FIELDS)].astype(float) - raw.loc[both, list(RAW_FIELDS)].astype(float)).abs()
    return {
        'comparedTracks': len(both),
        'meanAbsDiff': {RAW_FIELDS[k]: round(float(v), 4) for k, v in diff.mean().items()},
        'identicalShare': round(float((diff[['energy', 'valence', 'acousticness', 'danceability']] < 1e-3).all(axis=1).mean()), 3),
    }


def leave_one_out(frame, features):
    """실측값만 사용. 각 곡을 자기 자신을 뺀 그룹 평균으로 예측했을 때의 MAE."""
    values = (features[features.source.isin(MEASURED)].pivot(index='track_id', columns='feature_id', values='value')
              .reindex(columns=FEATURE_COLUMNS))
    data = frame[['album', 'artist', 'genre']].join(values, how='inner').dropna(subset=FEATURE_COLUMNS, how='all')

    def loo(column):
        g = data.groupby(column)[FEATURE_COLUMNS]
        total, count = g.transform('sum'), g.transform('count')
        return ((total - data[FEATURE_COLUMNS]) / (count - 1)).where(count > 1)

    estimates = {'global': pd.DataFrame([data[FEATURE_COLUMNS].mean()] * len(data), index=data.index)}
    for level in ('genre', 'artist', 'album'):
        estimates[level] = loo(level)
    hierarchy = estimates['album'].copy()
    for level in ('artist', 'genre', 'global'):
        hierarchy = hierarchy.fillna(estimates[level])
    estimates['hierarchy'] = hierarchy
    labels = {'global': '전체 평균', 'genre': '장르 평균', 'artist': '아티스트 평균', 'album': '같은 앨범 평균',
              'hierarchy': '계층(앨범→아티스트→장르→전체)'}
    table = {}
    for name, est in estimates.items():
        ok = est.notna().all(axis=1)
        mae = (data.loc[ok, FEATURE_COLUMNS] - est[ok]).abs().mean()
        table[labels[name]] = {**{k: round(float(v), 4) for k, v in mae.items()}, 'coverage': round(float(ok.mean()), 3)}
    base, best = table[labels['global']], table[labels['hierarchy']]
    improvement = {f: round(1 - best[f] / base[f], 3) for f in FEATURE_COLUMNS}
    return len(data), table, improvement


def variance_shrink(features):
    pivot = lambda rows: rows.pivot(index='track_id', columns='feature_id', values='value')
    measured = pivot(features[features.source.isin(MEASURED)])
    imputed = pivot(features[features.source.str.startswith('imputed')])
    if imputed.empty:
        return None
    return {f: {'measuredStd': round(float(measured[f].std()), 4), 'imputedStd': round(float(imputed[f].std()), 4)}
            for f in FEATURE_COLUMNS if f in imputed}


def markdown(report):
    lines = ['# 결측치 처리 실험 결과', '', '## 1. 곡 특성 출처', '', '| 출처 | 곡 수 |', '|---|---|']
    lines += [f'| {k} | {v} |' for k, v in report['sources'].items()]
    agreement = report['externalAgreement']
    if agreement:
        lines += ['', f"## 2. ReccoBeats 검증 (데이터셋 값이 있는 {agreement['comparedTracks']}곡)", '',
                  '| 항목 | 평균 절대차 |', '|---|---|'] + [f'| {k} | {v} |' for k, v in agreement['meanAbsDiff'].items()]
        lines += ['', f"주요 4개 특성이 모두 같은 곡 비율: {agreement['identicalShare']:.1%}"]
    lines += ['', f"## 3. 대체 방법 비교 (leave-one-out, 실측 {report['looTracks']}곡, 평균 절대오차)", '',
              '| 방법 | ' + ' | '.join(FEATURE_COLUMNS) + ' | 적용 가능 비율 |', '|---' * (len(FEATURE_COLUMNS) + 2) + '|']
    for name, row in report['leaveOneOut'].items():
        lines.append(f'| {name} | ' + ' | '.join(f'{row[f]:.3f}' for f in FEATURE_COLUMNS) + f" | {row['coverage']:.0%} |")
    lines.append('| 전체 평균 대비 개선율 | ' + ' | '.join(f"{report['improvementOverGlobal'][f]:.0%}" for f in FEATURE_COLUMNS) + ' | |')
    rule = report['notImputedRule']
    lines += ['', '## 4. 채택한 규칙', '', f"- 순서: {' → '.join(IMPUTATION_LEVELS)} (실측값 평균만 사용)",
              f"- 대체하지 않는 특성: {', '.join(rule['applied'])} (전체 평균 대비 개선율 {rule['minImprovement']:.0%} 미만)"
              + ('' if rule['consistent'] else f" ⚠ 이번 실험 기준 권장: {', '.join(rule['suggested']) or '없음'}"),
              '- 대체값은 track_features.source 에 단계를 기록하고, 앨범 특성 집계에서는 제외']
    if report['varianceShrink']:
        lines += ['', '## 5. 대체의 부작용: 분산 축소', '', '| 특성 | 실측 표준편차 | 대체값 표준편차 |', '|---|---|---|']
        lines += [f"| {f} | {v['measuredStd']} | {v['imputedStd']} |" for f, v in report['varianceShrink'].items()]
    return '\n'.join(lines) + '\n'


def run(source=ROOT / 'data/source', output=ROOT / 'data/generated'):
    frame, features = load_tracks(Path(source))
    count, table, improvement = leave_one_out(frame, features)
    recommended = sorted(f for f, v in improvement.items() if v < MIN_IMPROVEMENT)
    report = {'sources': source_counts(frame, features), 'externalAgreement': external_agreement(),
              'looTracks': count, 'leaveOneOut': table, 'improvementOverGlobal': improvement,
              'notImputedRule': {'minImprovement': MIN_IMPROVEMENT, 'suggested': recommended, 'applied': sorted(NOT_IMPUTED),
                                 'consistent': recommended == sorted(NOT_IMPUTED)}, 'varianceShrink': variance_shrink(features)}
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    (output / 'imputation_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    (output / 'imputation_report.md').write_text(markdown(report), encoding='utf8')
    return report


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    print(markdown(run()))
