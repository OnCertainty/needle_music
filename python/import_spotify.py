"""Spotify Tracks Dataset(maharshipandya) -> data/source CSV/JSON 변환. 네트워크 사용 없음.

원본: data/raw/spotify_tracks/dataset.csv (git 제외, README 참고)
  https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset (commit 635b034)

선정 규칙 (재현 가능):
 1. 곡명/아티스트/앨범명이 빈 행, tempo == 0 행 제거
 2. 같은 track_id는 1곡으로 (여러 장르에 반복 수록됨). 같은 (곡명, 아티스트) 다른 ID도 인기도 높은 1곡만 남김
 3. 대표 장르가 CORE_GENRES인 곡 중, (앨범명, 아티스트) 기준 3곡 이상인 앨범을 선정
 4. 앨범 = (앨범명, 첫 번째 아티스트). 선정 앨범에 속한 데이터셋 내 모든 곡(장르 무관)을 포함
 5. 상황성 장르(study, sleep, chill ...)는 장르가 아니라 앨범 태그로 변환
"""
from pathlib import Path
import argparse, hashlib, json, unicodedata
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/spotify_tracks/dataset.csv'
DATASET = 'maharshipandya/spotify-tracks-dataset@635b034'

CORE_GENRES = ['k-pop', 'pop', 'indie', 'indie-pop', 'jazz', 'acoustic', 'ambient', 'folk', 'r-n-b', 'soul',
               'electronic', 'rock', 'chill', 'singer-songwriter', 'hip-hop', 'j-pop', 'piano', 'synth-pop', 'alt-rock', 'dance']
MIN_ALBUM_TRACKS = 3
GENRE_LABELS = {
    'k-pop': 'K-팝', 'pop': '팝', 'indie': '인디', 'indie-pop': '인디 팝', 'jazz': '재즈', 'acoustic': '어쿠스틱',
    'ambient': '앰비언트', 'folk': '포크', 'r-n-b': '알앤비', 'soul': '소울', 'electronic': '일렉트로닉', 'rock': '록',
    'singer-songwriter': '싱어송라이터', 'hip-hop': '힙합', 'j-pop': 'J-팝', 'piano': '피아노', 'synth-pop': '신스팝',
    'alt-rock': '얼터너티브 록', 'dance': '댄스', 'chill': '칠아웃',
    # 선정 앨범의 곡이 다른 장르에도 속해 대표 장르가 된 경우
    'grunge': '그런지', 'trip-hop': '트립합', 'garage': '개러지', 'swedish': '스웨디시 팝', 'funk': '펑크(Funk)',
    'punk': '펑크 록', 'punk-rock': '펑크 록', 'mpb': 'MPB', 'ska': '스카', 'j-rock': 'J-록', 'rockabilly': '로커빌리', 'guitar': '기타 연주',
    'sad': '새드', 'british': '브리티시', 'blues': '블루스', 'country': '컨트리', 'house': '하우스', 'edm': 'EDM',
    'instrumental': '연주곡',  # 스타일 결측 보완 규칙 2로만 붙는 장르
    # 앨범 확장(계열 균형)으로 들어오는 장르
    'power-pop': '파워 팝', 'hard-rock': '하드 록', 'rock-n-roll': '로큰롤', 'emo': '이모', 'psych-rock': '사이키델릭 록',
    'heavy-metal': '헤비메탈', 'metal': '메탈', 'punk-rock': '펑크 록', 'gospel': '가스펠', 'bluegrass': '블루그래스',
    'honky-tonk': '홍키통크', 'deep-house': '딥 하우스', 'chicago-house': '시카고 하우스', 'detroit-techno': '디트로이트 테크노',
    'techno': '테크노', 'idm': 'IDM', 'electro': '일렉트로', 'breakbeat': '브레이크비트', 'drum-and-bass': '드럼 앤 베이스',
    'dubstep': '덥스텝', 'j-idol': 'J-아이돌', 'cantopop': '칸토팝', 'mandopop': '만도팝', 'pop-film': '영화 음악(팝)',
    'disco': '디스코', 'new-age': '뉴에이지', 'classical': '클래식', 'metalcore': '메탈코어', 'pagode': '파고지',
}
# 편성(악기) 라벨: 스타일이 아니므로 스타일 라벨이 하나라도 있으면 대표 장르가 되지 않는다.
INSTRUMENTATION = {'acoustic', 'piano', 'guitar'}
# 스타일 결측 보완 (대표 장르가 편성·상황 라벨뿐인 앨범)
#  규칙 1: 같은 대표 아티스트의 다른 앨범 대표 스타일 중 최다 (검증: 스타일이 있는 앨범에서 90% 일치)
#  규칙 2: 피아노·기타 라벨이고 앨범 평균 보컬(1 − instrumentalness) < 0.2 → 연주곡
#  둘 다 해당하지 않으면 기존 라벨을 그대로 둔다.
INSTRUMENTAL_VOCAL_MAX = 0.2
# 계열(스타일의 상위 분류). 스타일 장르에만 붙는다. 새 스타일 라벨이 들어오면 여기에 추가해야 빌드된다.
FAMILY_LABELS = ['팝', '전자', '포크', '록', '알앤비', '힙합', '재즈', '연주곡']
GENRE_FAMILY = {
    'pop': '팝', 'k-pop': '팝', 'j-pop': '팝', 'indie': '팝', 'indie-pop': '팝', 'synth-pop': '팝', 'dance': '팝',
    'swedish': '팝', 'mpb': '팝',
    'electronic': '전자', 'ambient': '전자', 'trip-hop': '전자', 'house': '전자', 'edm': '전자',
    'folk': '포크', 'singer-songwriter': '포크', 'country': '포크',
    'rock': '록', 'alt-rock': '록', 'grunge': '록', 'garage': '록', 'punk': '록', 'punk-rock': '록', 'ska': '록',
    'j-rock': '록', 'rockabilly': '록', 'british': '록',
    'r-n-b': '알앤비', 'soul': '알앤비', 'funk': '알앤비',
    'hip-hop': '힙합',
    'jazz': '재즈', 'blues': '재즈',
    'instrumental': '연주곡',
    # 앨범 확장으로 들어오는 장르
    'power-pop': '록', 'hard-rock': '록', 'rock-n-roll': '록', 'emo': '록', 'psych-rock': '록', 'heavy-metal': '록', 'metal': '록',
    'gospel': '알앤비', 'bluegrass': '포크', 'honky-tonk': '포크',
    'deep-house': '전자', 'chicago-house': '전자', 'detroit-techno': '전자', 'techno': '전자', 'idm': '전자', 'electro': '전자',
    'breakbeat': '전자', 'drum-and-bass': '전자', 'dubstep': '전자',
    'j-idol': '팝', 'cantopop': '팝', 'mandopop': '팝', 'pop-film': '팝', 'disco': '팝',
    'new-age': '연주곡', 'classical': '연주곡', 'metalcore': '록', 'pagode': '팝',
}
# 앨범 확장: 기존 선정(핵심 장르 20개, 3곡 이상)은 그대로 두고, 계열이 있는 장르의 앨범을
# '가장 적은 계열부터 채우기'(water-filling)로 TARGET_ALBUMS 개까지 추가한다. 계열 안에서는 인기도 순.
TARGET_ALBUMS = 1000
SPARSE_FAMILIES = {'힙합', '재즈'}  # 후보가 적은 계열은 수록곡 2곡 앨범도 허용
# 지역: 데이터셋 라벨 중 지역·언어를 뜻하는 것 (앨범 곡들에서 가장 많이 나온 값 하나)
REGION_LABELS = {'k-pop': 'K', 'j-pop': 'J', 'j-rock': 'J', 'anime': 'J', 'indian': 'IN', 'pop-film': 'IN',
                 'swedish': 'SE', 'french': 'FR', 'german': 'DE', 'spanish': 'ES', 'turkish': 'TR',
                 'brazil': 'BR', 'mpb': 'BR'}
INSTRUMENTATION_LABELS = {'piano': '피아노', 'guitar': '기타', 'acoustic': '어쿠스틱'}
# '신나는' 점수: 상황 라벨로 학습한 로지스틱 회귀 (곡 특성 0~1 척도)
EXCITE_POSITIVE = ['party', 'dance', 'happy', 'edm']
EXCITE_NEGATIVE = ['sleep', 'sad', 'study', 'chill']
MIN_EXCITE_CLASS = 50
# 장소용 상황 점수: 데이터셋 상황 라벨 하나 vs 다른 라벨들 (로지스틱 회귀, 신남 점수와 같은 방식)
SITUATION_NEGATIVE_POOL = ['party', 'dance', 'edm', 'pop', 'rock', 'hip-hop', 'sad', 'romance', 'sleep', 'study', 'chill', 'happy']
# 'happy' 라벨은 해피 하드코어(Scooter 등 고에너지 댄스)라 '기분 좋음'으로 쓰지 않는다 → 산책길은 밝기(valence) 특성 사용
SITUATIONS = {'focus': ['study'], 'chill': ['chill']}
# 상황성 장르 -> 앨범 태그 (tags.json 의 id)
SITUATIONAL = {
    'study': 'focus', 'chill': 'chill', 'sleep': 'sleep', 'sad': 'sad', 'happy': 'happy', 'party': 'party', 'romance': 'romance',
}
NEW_TAGS = [
    {'id': 'chill', 'label': '느긋하게', 'group': 'mood'},
    {'id': 'sleep', 'label': '잠들기 전', 'group': 'activity'},
    {'id': 'sad', 'label': '울적한 날', 'group': 'mood'},
    {'id': 'happy', 'label': '기분 좋은 날', 'group': 'mood'},
    {'id': 'party', 'label': '파티', 'group': 'activity'},
    {'id': 'romance', 'label': '설렘', 'group': 'mood'},
]
NORMALIZE_QUANTILES = (0.01, 0.99)


def key(text):
    return unicodedata.normalize('NFKC', str(text)).strip().casefold()


def short_id(prefix, text):
    return f"{prefix}-{hashlib.sha1(text.encode('utf8')).hexdigest()[:10]}"


def split_artists(value):
    seen, names = set(), []
    for name in str(value).split(';'):
        name = name.strip()
        if name and key(name) not in seen:
            seen.add(key(name)); names.append(name)
    return names


def robust_bounds(series):
    low, high = series.quantile(list(NORMALIZE_QUANTILES))
    return float(low), float(high)


def scale(series, bounds):
    low, high = bounds
    return ((series - low) / (high - low)).clip(0, 1)


def clean(raw):
    df = raw.dropna(subset=['artists', 'album_name', 'track_name']).copy()
    removed_tempo = int((df.tempo == 0).sum())
    df = df[df.tempo > 0]
    genres = df.groupby('track_id').track_genre.agg(lambda s: sorted(set(s)))
    unique = (df.sort_values('popularity', ascending=False, kind='stable')
              .drop_duplicates('track_id').drop_duplicates(['track_name', 'artists']))
    return df, unique, genres, removed_tempo


def expansion_keys(unique, base_keys, target=TARGET_ALBUMS):
    """계열 균형 확장. base_keys: 이미 선정된 (앨범명, 아티스트) 집합. 반환: 추가할 키 목록 (결정적)."""
    fam_rows = unique[unique.track_genre.map(lambda g: g in GENRE_FAMILY)]
    grp = fam_rows.groupby(['album_name', 'artists'])
    albums = grp.agg(n=('track_id', 'size'), pop=('popularity', 'max'),
                     genre=('track_genre', lambda x: x.value_counts().sort_index().idxmax()))
    albums['family'] = albums.genre.map(GENRE_FAMILY)
    albums['base'] = [k in base_keys for k in albums.index]
    ok = (albums.n >= MIN_ALBUM_TRACKS) | ((albums.n >= 2) & albums.family.isin(SPARSE_FAMILIES))
    pool = albums[ok & ~albums.base].sort_values(['pop', 'n'], ascending=False, kind='stable')
    have = albums[albums.base].family.value_counts().to_dict()
    slots = target - len(base_keys)
    if slots <= 0:
        return []
    queues = {f: list(g.index) for f, g in pool.groupby('family', sort=True)}
    counts = {f: have.get(f, 0) for f in set(queues) | set(have)}
    added = []
    while len(added) < slots and any(queues.values()):
        # 지금 가장 적은 계열(동률이면 이름순)에서 인기도가 가장 높은 앨범 하나
        f = min((f for f, q in queues.items() if q), key=lambda f: (counts[f], f))
        added.append(queues[f].pop(0)); counts[f] += 1
    return added


def select(unique):
    core = unique[unique.track_genre.isin(CORE_GENRES)]
    sizes = core.groupby(['album_name', 'artists']).track_id.transform('size')
    chosen = core[sizes >= MIN_ALBUM_TRACKS]
    selected_keys = chosen[['album_name', 'artists']].drop_duplicates()
    base = set(map(tuple, selected_keys.to_numpy()))
    album_key = lambda df: df.album_name.map(key) + '\x1f' + df.artists.map(lambda a: key(split_artists(a)[0]))
    # 아티스트 표기만 다른 키는 한 앨범으로 합쳐지므로, 합친 뒤 앨범 수가 TARGET_ALBUMS 에 닿도록 맞춘다
    target, base_df = TARGET_ALBUMS, selected_keys
    for _ in range(5):
        extra = expansion_keys(unique, base, target)
        selected_keys = pd.concat([base_df, pd.DataFrame(extra, columns=['album_name', 'artists'])], ignore_index=True)
        wanted = set(album_key(selected_keys))
        if len(wanted) >= TARGET_ALBUMS or not extra:
            break
        target += TARGET_ALBUMS - len(wanted)
    tracks = unique[album_key(unique).isin(wanted)].copy()
    tracks['album_key'] = album_key(tracks)
    # 같은 앨범 안의 같은 곡명(다른 ID, 피처링 표기 차이 등)은 인기도 높은 1곡만
    tracks = tracks.sort_values('popularity', ascending=False, kind='stable')
    same_title = tracks.assign(title_key=tracks.track_name.map(key)).duplicated(['album_key', 'title_key'])
    return len(selected_keys), tracks[~same_title]


def primary_genre(album_genres):
    """스타일 라벨 중 가장 많이 나온 장르. 동률이면 CORE_GENRES 순서.
    스타일 라벨이 없으면 편성 라벨, 그것도 없으면 상황성 라벨 중 최다 (이 경우 fill_missing_styles 가 보완)."""
    counts = pd.Series(album_genres).value_counts()
    rank = lambda g: (counts[g], g in CORE_GENRES, -CORE_GENRES.index(g) if g in CORE_GENRES else 0)
    style = [g for g in counts.index if g not in SITUATIONAL and g not in INSTRUMENTATION]
    inst = [g for g in counts.index if g in INSTRUMENTATION]
    return max(style or inst or list(counts.index), key=rank)


def most_common(labels, mapping):
    """album_genres 에서 mapping 에 있는 라벨을 값으로 바꿔 가장 많이 나온 값. 동률이면 이름순. 없으면 ''."""
    counts = pd.Series([mapping[g] for g in labels if g in mapping]).value_counts()
    return '' if counts.empty else sorted(counts.index, key=lambda v: (-counts[v], v))[0]


def album_popularity(values):
    """수록곡 데이터셋 인기도(0~100)의 최댓값. 0 은 같은 곡 다른 판본에서 흔해 결측으로 본다."""
    values = [v for v in values if pd.notna(v) and v > 0]
    return int(max(values)) if values else ''


def fit_excitement(df, tempo_bounds, loud_bounds, l2=1.0, iterations=50, positive=None, negative=None):
    """positive 라벨 곡 vs negative 라벨 곡 로지스틱 회귀 (뉴턴법, L2). 양쪽에 다 있는 곡은 제외.
    기본값은 신나는 곡(EXCITE_POSITIVE) vs 아닌 곡(EXCITE_NEGATIVE)."""
    positive, negative = positive or EXCITE_POSITIVE, negative or EXCITE_NEGATIVE
    rows = df[df.track_genre.isin(positive + negative)]
    label = rows.groupby('track_id').track_genre.agg(lambda g: frozenset(x in positive for x in g))
    label = label[label.map(len) == 1].map(lambda v: int(next(iter(v))))
    rows = rows.drop_duplicates('track_id').set_index('track_id').loc[label.index].reset_index()
    X = feature_frame(rows, tempo_bounds, loud_bounds)[FEATURE_COLUMNS].to_numpy(float)
    y = label.loc[rows.track_id].to_numpy(float)
    if min(y.sum(), len(y) - y.sum()) < MIN_EXCITE_CLASS:  # 학습할 곡이 부족하면 모델을 만들지 않는다
        return None
    mean, std = X.mean(0), X.std(0)
    Z = np.hstack([np.ones((len(X), 1)), (X - mean) / std])
    w = np.zeros(Z.shape[1]); reg = np.eye(len(w)) * l2; reg[0, 0] = 0
    for _ in range(iterations):
        p = 1 / (1 + np.exp(-Z @ w))
        step = np.linalg.solve(Z.T @ (Z * (p * (1 - p))[:, None]) + reg, Z.T @ (p - y) + reg @ w)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    score = Z @ w
    order = np.argsort(score); ranks = np.empty(len(score)); ranks[order] = np.arange(1, len(score) + 1)
    pos = y.sum()
    auc = (ranks[y == 1].sum() - pos * (pos + 1) / 2) / (pos * (len(y) - pos))
    coef = w[1:] / std  # 0~1 특성에 바로 곱할 수 있게 표준화를 풀어 둔다
    return {'version': 1, 'features': FEATURE_COLUMNS, 'intercept': round(float(w[0] - (coef * mean).sum()), 6),
            'coefficients': {f: round(float(c), 6) for f, c in zip(FEATURE_COLUMNS, coef)},
            'means': {f: round(float(m), 6) for f, m in zip(FEATURE_COLUMNS, mean)},
            'positiveLabels': positive, 'negativeLabels': negative,
            'trainingTracks': int(len(y)), 'trainingAuc': round(float(auc), 4)}


def has_style(genre):
    return genre not in SITUATIONAL and genre not in INSTRUMENTATION


def fill_missing_styles(records, primary_artist):
    """대표 장르가 편성·상황 라벨뿐인 앨범에 규칙 1(같은 아티스트) → 규칙 2(연주곡)를 적용한다.
    records: genre_code, vocal 을 가진 dict 목록(제자리 수정). primary_artist: album_id -> 대표 아티스트 키.
    반환: {album_id: (이전 장르 코드, 새 장르 코드, 규칙)}"""
    by_artist = {}
    for r in records:
        if has_style(r['genre_code']):
            by_artist.setdefault(primary_artist[r['album_id']], []).append(r['genre_code'])
    changes = {}
    for r in records:
        code = r['genre_code']
        if has_style(code):
            continue
        styles = by_artist.get(primary_artist[r['album_id']])
        if styles:
            new, rule = primary_genre(styles), 'same-artist'
        elif code in ('piano', 'guitar') and r['vocal'] < INSTRUMENTAL_VOCAL_MAX:
            new, rule = 'instrumental', 'instrumental'
        else:
            continue
        changes[r['album_id']] = (code, new, rule)
        r['genre_code'], r['genre'] = new, GENRE_LABELS.get(new, new)
    return changes


def describe(f):
    def level(v, low, high):
        return low if v < 0.4 else high if v > 0.6 else None
    parts = [level(f['energy'], '차분한 에너지', '높은 에너지'), level(f['mood'], '어두운 분위기', '밝은 분위기'),
             level(f['acoustic'], None, '어쿠스틱 중심'), level(f['vocal'], '연주 중심', None)]
    text = ' · '.join(p for p in parts if p)
    return (text + ' · ' if text else '') + f"평균 {f['bpm']:.0f} BPM"


FEATURE_COLUMNS = ['energy', 'mood', 'acoustic', 'vocal', 'rhythm', 'tempo', 'loudness']
SPOTIFY_CACHE = ROOT / 'data/raw/spotify_api'
RECCOBEATS_CACHE = ROOT / 'data/raw/reccobeats/features.json'
# 통계적 대체 순서: 같은 앨범 → 같은 대표 아티스트 → 같은 장르 → 전체. 실측값(dataset/reccobeats)만으로 평균을 낸다.
IMPUTATION_LEVELS = ['album', 'artist', 'genre', 'global']
# 대체 실험(python/impute_experiment.py)에서 계층 평균의 오차가 전체 평균보다 10% 이상 줄지 않은 특성은
# 대체해도 얻는 정보가 거의 없으므로 결측으로 둔다. (tempo: 약 3% 개선)
MIN_IMPROVEMENT = 0.10
NOT_IMPUTED = {'tempo'}


def feature_frame(rows, tempo_bounds, loud_bounds):
    """데이터셋 행 -> 0~1 특성 (index = track_id)."""
    return pd.DataFrame({
        'energy': rows.energy.values, 'mood': rows.valence.values, 'acoustic': rows.acousticness.values,
        'vocal': 1 - rows.instrumentalness.values, 'rhythm': rows.danceability.values,
        'tempo': scale(rows.tempo, tempo_bounds).values, 'loudness': scale(rows.loudness, loud_bounds).values,
    }, index=rows.track_id.values).clip(0, 1).round(4)


def load_spotify_cache(cache):
    """enrich_spotify.py 가 만든 캐시: {album_id: Spotify 앨범 JSON}. 없으면 빈 dict."""
    mapping_file = Path(cache) / 'album_map.json'
    if not mapping_file.exists():
        return {}
    albums = {}
    for aid, m in json.loads(mapping_file.read_text(encoding='utf8')).items():
        path = Path(cache) / 'albums' / f"{m.get('spotifyAlbumId')}.json"
        if m.get('spotifyAlbumId') and path.exists():
            albums[aid] = json.loads(path.read_text(encoding='utf8'))
    return albums


def build_source(raw_path=RAW, out=ROOT / 'data/source', spotify_cache=SPOTIFY_CACHE, reccobeats_cache=RECCOBEATS_CACHE):
    out = Path(out)
    raw = pd.read_csv(raw_path)
    df, unique, genres, removed_tempo = clean(raw)
    selected_count, tracks = select(unique)
    per_track = df.drop_duplicates('track_id')
    tempo_bounds, loud_bounds = robust_bounds(per_track.tempo), robust_bounds(per_track.loudness)
    spotify = load_spotify_cache(spotify_cache)
    recco_raw = json.loads(Path(reccobeats_cache).read_text(encoding='utf8')) if Path(reccobeats_cache).exists() else {}
    recco_rows = pd.DataFrame([{'track_id': k, **v} for k, v in recco_raw.items()
                               if v and all(v.get(c) is not None for c in ('energy', 'valence', 'acousticness', 'instrumentalness', 'danceability', 'tempo', 'loudness'))])
    by_recco = feature_frame(recco_rows, tempo_bounds, loud_bounds) if len(recco_rows) else pd.DataFrame(columns=FEATURE_COLUMNS)
    isrc_of = lambda track_id: ((recco_raw.get(track_id) or {}).get('isrc') or '').upper()

    # 곡 인기도 (데이터셋 0~100). 0 은 같은 곡 다른 판본에서 흔해 결측으로 본다
    track_popularity = {tid: int(p) for tid, p in zip(per_track.track_id, per_track.popularity) if pd.notna(p) and p > 0}
    # 특성 조회표: 1) 같은 Spotify 곡 ID  2) 같은 (곡명, 첫 아티스트) 의 다른 판본
    by_id = feature_frame(per_track, tempo_bounds, loud_bounds)
    first_artist = unique.artists.map(lambda a: key(split_artists(a)[0]))
    by_song = dict(zip(zip(unique.track_name.map(key), first_artist), unique.track_id))

    def features_for(track_id, title, artist_names):
        if track_id in by_id.index:
            return track_id
        return by_song.get((key(title), key(artist_names[0]) if artist_names else ''))

    tracks['artist_list'] = tracks.artists.map(split_artists)
    tracks['album_id'] = tracks.album_key.map(lambda k: short_id('al', k))

    # ---- 앨범별 레코드 (Spotify 캐시가 있으면 전체 수록곡·연도·커버·아티스트 ID 사용)
    records, seen_spotify_albums = [], set()
    for aid, group in sorted(tracks.groupby('album_id'), key=lambda kv: -kv[1].popularity.max()):
        album_genres = [g for tid in group.track_id for g in genres[tid]]
        genre = primary_genre(album_genres)
        means = {'energy': group.energy.mean(), 'mood': group.valence.mean(), 'acoustic': group.acousticness.mean(),
                 'vocal': 1 - group.instrumentalness.mean(), 'bpm': group.tempo.mean()}
        record = {'album_id': aid, 'genre': GENRE_LABELS.get(genre, genre), 'genre_code': genre, 'vocal': means['vocal'],
                  'popularity': album_popularity(group.popularity),
                  'region': most_common(album_genres, REGION_LABELS),
                  'instrumentation': most_common(album_genres, INSTRUMENTATION_LABELS),
                  'description': describe(means),
                  'tags': sorted({SITUATIONAL[g] for g in album_genres if g in SITUATIONAL}),
                  'title': group.album_name.iloc[0], 'year': '', 'cover_url': '', 'spotify_id': '', 'enriched': False}
        group = group.sort_values('popularity', ascending=False, kind='stable')
        dataset_tracks = [{'track_id': r.track_id, 'title': r.track_name, 'duration_ms': r.duration_ms,
                           'artists': [(n, None) for n in r.artist_list], 'feature_id': r.track_id}
                          for r in group.itertuples()]
        album = spotify.get(aid)
        if album and album['id'] not in seen_spotify_albums:
            seen_spotify_albums.add(album['id'])
            items = sorted(album['tracks']['items'], key=lambda t: (t.get('disc_number', 1), t.get('track_number', 0)))
            listed = [{'track_id': item['id'], 'title': item['name'], 'duration_ms': item.get('duration_ms', 0),
                       'artists': [(a['name'], a.get('id')) for a in item['artists']],
                       'feature_id': features_for(item['id'], item['name'], [a['name'] for a in item['artists']])}
                      for item in items if item.get('id') and (item.get('name') or '').strip()]  # 곡명이 빈 응답은 버림
            by_title = {key(t['title']): t for t in listed}
            ids = {t['track_id'] for t in listed}
            for t in dataset_tracks:  # 데이터셋 곡이 다른 판본 ID로 실려 있으면 그 자리에 데이터셋 특성을 연결
                if t['track_id'] in ids:
                    continue
                twin = by_title.get(key(t['title']))
                if twin is not None:
                    twin['feature_id'] = twin['feature_id'] or t['feature_id']
                else:
                    listed.append(t)
            record.update(title=album['name'], year=(album.get('release_date') or '')[:4],
                          cover_url=(album.get('images') or [{}])[0].get('url', ''), spotify_id=album['id'], enriched=True,
                          album_artists=[(a['name'], a.get('id')) for a in album['artists']], tracks=listed)
        else:
            first = group.artist_list.iloc[0][0]
            credited = [first] + [n for n in dict.fromkeys(group.artist_list.iloc[0][1:])
                                  if all(key(n) in map(key, lst) for lst in group.artist_list)]
            record.update(album_artists=[(n, None) for n in credited], tracks=dataset_tracks)
        records.append(record)

    # ---- 아티스트: Spotify 아티스트 ID가 있으면 그 ID로, 없으면 이름(NFKC+casefold)으로 1명.
    #      이름만 있는 아티스트는 같은 이름의 Spotify 아티스트가 정확히 1명이면 그쪽으로 합친다.
    credits = [c for r in records for c in r['album_artists'] + [a for t in r['tracks'] for a in t['artists']]]
    spotify_names = {}
    for name, spid in credits:
        if spid:
            spotify_names.setdefault(key(name), {})[spid] = name

    def entity(name, spid):
        if spid:
            return 'sp:' + spid
        same = spotify_names.get(key(name), {})
        return 'sp:' + next(iter(same)) if len(same) == 1 else 'nm:' + key(name)

    display = {}
    for name, spid in credits:
        counts = display.setdefault(entity(name, spid), {})
        counts[name] = counts.get(name, 0) + 1
    artist_id = {e: short_id('ar', e) for e in display}
    genre_fills = fill_missing_styles(records, {r['album_id']: entity(*r['album_artists'][0]) for r in records})
    unmapped = sorted({r['genre_code'] for r in records if has_style(r['genre_code']) and r['genre_code'] not in GENRE_FAMILY})
    if unmapped:
        raise ValueError(f'계열이 정해지지 않은 스타일 라벨: {unmapped} (GENRE_FAMILY 에 추가하세요)')

    albums, album_artists, album_tags, track_rows, track_artists, used_tracks, measured = [], [], [], [], [], set(), {}
    for r in records:
        aid = r['album_id']
        albums.append({'album_id': aid, 'title': r['title'], 'year': r['year'], 'primary_genre': r['genre'],
                       'genre_family': GENRE_FAMILY.get(r['genre_code'], '') if has_style(r['genre_code']) else '',
                       'region': r['region'], 'instrumentation': r['instrumentation'], 'popularity': r['popularity'],
                       'description': r['description'], 'cover_url': r['cover_url'], 'spotify_id': r['spotify_id'],
                       'source': DATASET + (' + Spotify Web API' if r['enriched'] else ''),
                       'license': 'BSD (dataset card); audio features' + (', tracklist and cover' if r['enriched'] else '') + ' from Spotify',
                       'verification': 'spotify-api' if r['enriched'] else 'dataset'})
        for pos, ent in enumerate(dict.fromkeys(entity(*c) for c in r['album_artists']), 1):
            album_artists.append({'album_id': aid, 'artist_id': artist_id[ent], 'position': pos})
        album_tags += [{'album_id': aid, 'tag_id': tag, 'source': 'dataset'} for tag in r['tags']]
        position = 0
        for t in r['tracks']:
            if t['track_id'] in used_tracks:  # 다른 앨범에 이미 실린 같은 곡 ID
                continue
            used_tracks.add(t['track_id']); position += 1
            track_rows.append({'track_id': t['track_id'], 'album_id': aid, 'title': t['title'], 'position': position,
                               'duration_ms': t['duration_ms'] if t['duration_ms'] and t['duration_ms'] > 0 else '',
                               'isrc': isrc_of(t['track_id']),
                               'popularity': track_popularity.get(t['feature_id'] or t['track_id'], '')})
            for i, ent in enumerate(dict.fromkeys(entity(*a) for a in t['artists']), 1):
                track_artists.append({'track_id': t['track_id'], 'artist_id': artist_id[ent], 'position': i})
            if t['feature_id']:
                measured[t['track_id']] = (by_id.loc[t['feature_id']], 'dataset')
            elif t['track_id'] in by_recco.index:
                measured[t['track_id']] = (by_recco.loc[t['track_id']], 'reccobeats')
    # 모든 곡이 다른 앨범(같은 Spotify 앨범으로 합쳐진 판본·컴필레이션)에 이미 실려 빈 앨범은 제거
    filled = {row['album_id'] for row in track_rows}
    empty_albums = [a['album_id'] for a in albums if a['album_id'] not in filled]
    albums = [a for a in albums if a['album_id'] in filled]
    album_artists = [row for row in album_artists if row['album_id'] in filled]
    album_tags = [row for row in album_tags if row['album_id'] in filled]
    used_artists = {row['artist_id'] for row in track_artists} | {row['artist_id'] for row in album_artists}
    feature_rows = impute(track_rows, track_artists, albums, measured)
    artists = sorted(({'artist_id': artist_id[e], 'name': max(names, key=names.get),
                       'spotify_id': e[3:] if e.startswith('sp:') else ''}
                      for e, names in display.items() if artist_id[e] in used_artists),
                     key=lambda a: (key(a['name']), a['artist_id']))

    definitions = feature_definitions(tempo_bounds, loud_bounds)
    tags = tag_vocabulary(out)
    write_csv(out / 'artists.csv', artists, ['artist_id', 'name', 'spotify_id'])
    write_csv(out / 'albums.csv', albums, ['album_id', 'title', 'year', 'primary_genre', 'genre_family', 'region', 'instrumentation',
                                           'popularity', 'description', 'cover_url', 'spotify_id', 'source', 'license', 'verification'])
    excitement = fit_excitement(df, tempo_bounds, loud_bounds)
    situations = {}
    for name, positive in SITUATIONS.items():
        model = fit_excitement(df, tempo_bounds, loud_bounds, positive=positive,
                               negative=[g for g in SITUATION_NEGATIVE_POOL if g not in positive])
        if model:
            situations[name] = model
    situation_file = out / 'situation_models.json'
    if situations:
        situation_file.write_text(json.dumps(situations, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    else:
        situation_file.unlink(missing_ok=True)
    model_file = out / 'excitement_model.json'
    if excitement:
        model_file.write_text(json.dumps(excitement, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    else:
        model_file.unlink(missing_ok=True)
    write_csv(out / 'album_artists.csv', album_artists, ['album_id', 'artist_id', 'position'])
    write_csv(out / 'tracks.csv', track_rows, ['track_id', 'album_id', 'title', 'position', 'duration_ms', 'isrc', 'popularity'])
    write_csv(out / 'track_artists.csv', track_artists, ['track_id', 'artist_id', 'position'])
    wide = (pd.DataFrame(feature_rows).pivot(index=['track_id', 'source'], columns='feature_id', values='value')
            .reindex(columns=FEATURE_COLUMNS).reset_index())
    wide = wide.set_index('track_id').reindex([r['track_id'] for r in track_rows]).dropna(subset=['source']).reset_index()
    wide.to_csv(out / 'track_features.csv', index=False, encoding='utf8', lineterminator=chr(10))  # 곡당 한 줄, 빈칸 = 결측
    write_csv(out / 'album_tags.csv', album_tags, ['album_id', 'tag_id', 'source'])
    (out / 'album_style.csv').unlink(missing_ok=True)  # 표시 색은 특성에서 자동 생성 (커버가 없을 때 사용)
    (out / 'feature_definitions.json').write_text(json.dumps(definitions, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    (out / 'tags.json').write_text(json.dumps(tags, ensure_ascii=False, indent=2) + '\n', encoding='utf8')

    sources = pd.Series({row['track_id']: row['source'] for row in feature_rows}).reindex([r['track_id'] for r in track_rows]).fillna('missing')
    enriched_ids = {r['album_id'] for r in records if r['enriched']}
    report = {
        'dataset': DATASET, 'rawRows': len(raw),
        'removedEmptyRows': int(len(raw) - raw.dropna(subset=['artists', 'album_name', 'track_name']).shape[0]),
        'removedTempoZeroRows': removed_tempo, 'uniqueSongsAfterDedup': len(unique), 'selectedAlbumKeys': selected_count,
        'albums': len(albums), 'albumsFromSpotify': len(enriched_ids),
        'albumsWithCover': sum(bool(a['cover_url']) for a in albums), 'albumsWithYear': sum(bool(a['year']) for a in albums),
        'skippedDuplicateSpotifyAlbums': sum(1 for aid in spotify if aid not in enriched_ids), 'removedEmptyAlbums': len(empty_albums),
        'tracks': len(track_rows), 'trackFeatureSources': sources.value_counts().to_dict(),
        'reccobeatsCache': {'requested': len(recco_raw), 'found': len(recco_rows)},
        'artists': len(artists), 'albumsWithTags': len({t['album_id'] for t in album_tags}),
        'tempoBoundsBpm': tempo_bounds, 'loudnessBoundsDb': loud_bounds,
        'genres': pd.Series([a['primary_genre'] for a in albums]).value_counts().to_dict(),
        'genreFills': pd.Series([rule for aid, (_, _, rule) in genre_fills.items() if aid in filled]).value_counts().to_dict(),
        'albumsWithPopularity': sum(a['popularity'] != '' for a in albums),
        'excitementModel': {k: excitement[k] for k in ('trainingTracks', 'trainingAuc')} if excitement else None,
        'situationModels': {n: {k: m[k] for k in ('trainingTracks', 'trainingAuc')} for n, m in situations.items()},
        'albumsWithoutStyle': sum(1 for r in records if r['album_id'] in filled and not has_style(r['genre_code'])),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def impute(track_rows, track_artists, albums, measured):
    """실측값 + 계층 평균 대체값 -> track_features 행. 대체값은 source 에 단계 이름(imputed-album 등)을 남긴다."""
    genre_of = {a['album_id']: a['primary_genre'] for a in albums}
    artist_of = {}
    for row in track_artists:
        artist_of.setdefault(row['track_id'], row['artist_id'])
    frame = pd.DataFrame([{'track_id': r['track_id'], 'album': r['album_id'], 'artist': artist_of.get(r['track_id']),
                           'genre': genre_of[r['album_id']]} for r in track_rows]).set_index('track_id')
    values = pd.DataFrame([v[FEATURE_COLUMNS].to_numpy(dtype=float) for v, _ in measured.values()],
                          index=list(measured), columns=FEATURE_COLUMNS).reindex(frame.index)
    source = pd.Series({tid: src for tid, (_, src) in measured.items()}).reindex(frame.index)
    rows = []
    for tid in frame.index[source.notna()]:
        rows += [{'track_id': tid, 'feature_id': f, 'value': float(values.at[tid, f]), 'source': source[tid]} for f in FEATURE_COLUMNS]
    imputable = [f for f in FEATURE_COLUMNS if f not in NOT_IMPUTED]
    missing = frame.index[source.isna()]
    filled = pd.DataFrame(index=missing, columns=imputable, dtype=float)
    level = pd.Series(index=missing, dtype=object)
    for name in IMPUTATION_LEVELS:
        todo = level.index[level.isna()]
        if not len(todo):
            break
        if name == 'global':
            means = pd.DataFrame([values[imputable].mean()] * len(todo), index=todo)
        else:
            group_means = values[imputable].groupby(frame[name]).mean()
            means = group_means.reindex(frame.loc[todo, name]).set_axis(todo)
        ok = means.notna().all(axis=1)
        filled.loc[ok[ok].index] = means[ok]
        level[ok[ok].index] = f'imputed-{name}'
    for tid in missing:
        rows += [{'track_id': tid, 'feature_id': f, 'value': round(float(filled.at[tid, f]), 4), 'source': level[tid]} for f in imputable]
    order = {tid: i for i, tid in enumerate(frame.index)}
    return sorted(rows, key=lambda r: (order[r['track_id']], FEATURE_COLUMNS.index(r['feature_id'])))


def feature_definitions(tempo_bounds, loud_bounds):
    """곡 특성 정의. low/high 는 0 과 1 쪽 끝이 무엇을 뜻하는지 (검색 화면의 양 끝 설명)."""
    t0, t1 = tempo_bounds; l0, l1 = loud_bounds
    item = lambda id, label, low, high, desc, weight=1: {'id': id, 'label': label, 'enabled': True, 'weight': weight,
                                                         'low': low, 'high': high, 'description': desc}
    return {'version': 4, 'source': DATASET, 'features': [
        item('energy', '에너지', '차분하고 잔잔한', '강렬하고 활동적인', '0 차분함 ↔ 1 활동적. Spotify energy'),
        item('mood', '밝기', '어둡고 무거운', '밝고 경쾌한', '0 어두움 ↔ 1 밝음. Spotify valence'),
        item('acoustic', '어쿠스틱', '전자음·밴드 사운드', '어쿠스틱 악기 사운드', 'Spotify acousticness'),
        item('vocal', '보컬', '연주곡 (보컬 거의 없음)', '보컬 중심', '1 − Spotify instrumentalness'),
        item('rhythm', '리듬감', '리듬이 느슨한', '춤추기 좋은 리듬', 'Spotify danceability'),
        item('tempo', '템포', f'느린 곡 (약 {t0:.0f} BPM)', f'빠른 곡 (약 {t1:.0f} BPM)',
             f'BPM을 데이터셋 1~99 백분위({t0:.1f}~{t1:.1f} BPM)로 0~1 정규화, 범위 밖은 0/1로 자름', 0.5),
        item('loudness', '음량', f'조용한 소리 (약 {l0:.0f} dB)', f'큰 소리 (약 {l1:.0f} dB)',
             f'dB를 데이터셋 1~99 백분위({l0:.1f}~{l1:.1f} dB)로 0~1 정규화, 범위 밖은 0/1로 자름', 0.5),
    ]}


def tag_vocabulary(out):
    path = out / 'tags.json'
    vocab = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {'version': 1, 'tags': [], 'contexts': {}}
    known = {t['id'] for t in vocab['tags']}
    added = [t for t in NEW_TAGS if t['id'] not in known]
    if added:
        vocab['tags'] += added
        vocab['version'] += 1
    return vocab


def write_csv(path, rows, columns):
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding='utf8', lineterminator='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--raw', default=RAW)
    parser.add_argument('--out', default=ROOT / 'data/source')
    parser.add_argument('--spotify-cache', default=SPOTIFY_CACHE, help='enrich_spotify.py 캐시 (없으면 데이터셋만 사용)')
    parser.add_argument('--reccobeats-cache', default=RECCOBEATS_CACHE, help='fetch_reccobeats.py 캐시 (없으면 건너뜀)')
    args = parser.parse_args()
    build_source(Path(args.raw), Path(args.out), Path(args.spotify_cache), Path(args.reccobeats_cache))
