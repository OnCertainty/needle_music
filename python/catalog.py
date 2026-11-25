"""data/source (CSV/JSON) -> 검증 -> SQLite + NumPy + 브라우저용 catalog.json. 네트워크 사용 없음.

원본(진실의 원천)은 data/source 뿐이다. 앨범 특성은 직접 입력하지 않고 곡 특성의 평균으로 집계한다.
"""
from pathlib import Path
from contextlib import closing
import argparse, colorsys, json, math, os, re, sqlite3, zlib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = 2
SHAPES = ('orbit', 'land', 'rain', 'sun', 'grid')
TAG_SOURCES = ('manual', 'lastfm', 'dataset')
MEASURED_SOURCES = ('manual', 'dataset', 'reccobeats')  # 실측(또는 사람이 입력한) 값
IMPUTED_SOURCES = ('imputed-album', 'imputed-artist', 'imputed-genre', 'imputed-global')  # 통계적 대체값: 앨범 집계에서 제외
HEX = re.compile(r'^#[0-9a-fA-F]{6}$')

COLUMNS = {
    'artists': ['artist_id', 'name', 'spotify_id'],
    'albums': ['album_id', 'title', 'year', 'primary_genre', 'genre_family', 'region', 'instrumentation', 'popularity',
               'description', 'cover_url', 'spotify_id', 'source', 'license', 'verification'],
    'album_artists': ['album_id', 'artist_id', 'position'],  # 피처링은 track_artists 에만
    'tracks': ['track_id', 'album_id', 'title', 'position', 'duration_ms', 'isrc', 'popularity'],  # Spotify 곡은 track_id = Spotify 곡 ID
    'track_artists': ['track_id', 'artist_id', 'position'],
    'album_tags': ['album_id', 'tag_id', 'source'],
    'album_style': ['album_id', 'color', 'color2', 'shape'],
}
OPTIONAL = {'album_style', 'track_artists'}
# 없어도 되는 열 (예전 원본 호환): 빈칸으로 채운다
OPTIONAL_COLUMNS = {'albums': ['genre_family', 'region', 'instrumentation', 'popularity'], 'tracks': ['popularity']}
FAMILIES = ['팝', '전자', '포크', '록', '알앤비', '힙합', '재즈', '연주곡']  # 없으면: 표시 색 자동 생성 / 곡 아티스트 = 앨범 아티스트


def fail(message):
    raise ValueError(message)


def read_table(source, name):
    path = source / f'{name}.csv'
    if not path.exists():
        if name in OPTIONAL:
            return pd.DataFrame(columns=COLUMNS[name], dtype=str)
        fail(f'{name}.csv 파일이 없습니다')
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
    optional = OPTIONAL_COLUMNS.get(name, [])
    required = set(COLUMNS[name]) - set(optional)
    if not required <= set(df.columns) <= set(COLUMNS[name]):
        fail(f'{name}.csv 헤더 오류: {list(df.columns)} (필요: {COLUMNS[name]})')
    for column in optional:
        if column not in df.columns:
            df[column] = ''
    return df[COLUMNS[name]].apply(lambda col: col.str.strip())


def positive_int(df, column, name, upper=None, allow_blank=False):
    blank = df[column].eq('')
    values = pd.to_numeric(df[column].mask(blank), errors='coerce')
    if allow_blank:
        if (values.isna() & ~blank).any():
            fail(f'{name}.{column}: 정수 또는 빈칸이어야 합니다')
        checked = values.dropna()
        if (checked % 1 != 0).any() or (checked < 1).any() or (upper and (checked > upper).any()):
            fail(f'{name}.{column}: 1 이상의 정수여야 합니다' + (f' (최대 {upper})' if upper else ''))
        return values.astype('Int64')
    if values.isna().any() or (values % 1 != 0).any() or (values < 1).any() or (upper and (values > upper).any()):
        fail(f'{name}.{column}: 1 이상의 정수여야 합니다' + (f' (최대 {upper})' if upper else ''))
    return values.astype(int)


def check_unique_id(df, key, name):
    if df[key].eq('').any() or df[key].duplicated().any():
        fail(f'{name}.{key}: 빈 값 또는 중복 ID')


def check_required(df, columns, name):
    for column in columns:
        if df[column].eq('').any():
            fail(f'{name}.{column}: 필수 값 누락')


def check_refs(df, column, valid, name):
    missing = set(df[column]) - set(valid)
    if missing:
        fail(f'{name}.{column}: 존재하지 않는 참조 {sorted(missing)[:5]}')


def check_external_ids(df, name):
    # ISRC 는 녹음 단위라 같은 녹음이 여러 앨범에 실리면 겹칠 수 있다 -> 형식만 검사
    if 'spotify_id' in df:
        filled = df.spotify_id[df.spotify_id != '']
        if filled.duplicated().any():
            fail(f'{name}.spotify_id: 외부 ID 중복')
    if 'isrc' in df and not df.isrc[df.isrc != ''].str.fullmatch(r'[A-Z]{2}[A-Z0-9]{3}\d{7}').all():
        fail(f'{name}.isrc: ISRC 형식(예: USSM11300080)이 아닙니다')


def unit_values(df, name):
    values = pd.to_numeric(df['value'].mask(df['value'].eq(''), np.nan), errors='coerce')
    bad = values.isna() & df['value'].ne('')
    if bad.any() or not values.dropna().between(0, 1).all():
        fail(f'{name}.value: 0~1 숫자 또는 빈칸이어야 합니다')
    return values


def read_track_features(source, feature_ids):
    """track_features.csv: 곡당 한 줄 (track_id, source, <특성 ID 열들>). 빈칸 = 미측정.
    내부 계산은 (track_id, feature_id, value, source) 긴 형식으로 바꿔서 한다."""
    path = source / 'track_features.csv'
    wide = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig').apply(lambda c: c.str.strip())
    expected = ['track_id', 'source'] + feature_ids
    if list(wide.columns) != expected:
        fail(f'track_features.csv 헤더 오류: {list(wide.columns)} (필요: {expected}, 특성 열은 feature_definitions 순서)')
    if wide.track_id.eq('').any() or wide.track_id.duplicated().any():
        fail('track_features.track_id: 빈 값 또는 중복 (곡당 한 줄)')
    if not wide.source.isin(MEASURED_SOURCES + IMPUTED_SOURCES).all():
        fail(f'track_features.source: {MEASURED_SOURCES + IMPUTED_SOURCES} 중 하나여야 합니다')
    long = wide.melt(id_vars=['track_id', 'source'], var_name='feature_id', value_name='value')
    long['value'] = unit_values(long, 'track_features')
    return long.dropna(subset=['value'])[['track_id', 'feature_id', 'value', 'source']].reset_index(drop=True)


def load_definitions(source):
    defs = json.loads((source / 'feature_definitions.json').read_text(encoding='utf-8-sig'))
    features = defs.get('features') or fail('feature_definitions.features 가 비어 있습니다')
    ids = [d.get('id') for d in features]
    if not all(ids) or len(set(ids)) != len(ids):
        fail('특성 ID 중복 또는 빈 값')
    for d in features:
        if not isinstance(d.get('enabled'), bool) or not d.get('label') or not d.get('description'):
            fail(f"특성 {d['id']}: enabled/label/description 오류")
        if not np.isfinite(float(d['weight'])) or float(d['weight']) < 0:  # 모든 특성 값은 0~1 (unit_values 에서 검사)
            fail(f"특성 {d['id']}: 가중치 오류")
    return defs


def load_tags(source):
    vocab = json.loads((source / 'tags.json').read_text(encoding='utf-8-sig'))
    tags = vocab.get('tags') or fail('tags.json 의 tags 가 비어 있습니다')
    ids = [t.get('id') for t in tags]
    if not all(ids) or len(set(ids)) != len(ids) or not all(t.get('label') for t in tags):
        fail('tags.json: 태그 ID 중복 또는 id/label 누락')
    contexts = vocab.get('contexts') or {}
    for kind in ('places', 'weather'):
        entries = contexts.get(kind) or fail(f'tags.json: contexts.{kind} 가 비어 있습니다')
        labels = [e.get('label') for e in entries]
        if not all(labels) or len(set(labels)) != len(labels):
            fail(f'tags.json: contexts.{kind} label 중복 또는 누락')
        for e in entries:
            if e.get('tagId') is not None and e['tagId'] not in ids:
                fail(f"tags.json: contexts.{kind} 의 알 수 없는 tagId {e['tagId']}")
            for key in ('energy', 'mood'):
                if key in e and not (isinstance(e[key], (int, float)) and 0 <= e[key] <= 100):
                    fail(f'tags.json: contexts.{kind}.{key} 는 0~100')
    return vocab


def load(source=ROOT / 'data/source'):
    """모든 원본을 읽고 검증한다. 검증은 이 함수 한 곳에서만 한다."""
    source = Path(source)
    t = {name: read_table(source, name) for name in COLUMNS}
    defs, vocab = load_definitions(source), load_tags(source)
    feature_ids = [d['id'] for d in defs['features']]
    tag_ids = [x['id'] for x in vocab['tags']]
    artists, albums, links, tracks = t['artists'], t['albums'], t['album_artists'], t['tracks']

    check_unique_id(artists, 'artist_id', 'artists'); check_required(artists, ['name'], 'artists')
    check_unique_id(albums, 'album_id', 'albums')
    check_required(albums, ['title', 'primary_genre', 'source', 'license', 'verification'], 'albums')
    check_unique_id(tracks, 'track_id', 'tracks'); check_required(tracks, ['title'], 'tracks')
    for df, name in ((artists, 'artists'), (albums, 'albums'), (tracks, 'tracks')):
        check_external_ids(df, name)
    albums['year'] = positive_int(albums, 'year', 'albums', upper=2100, allow_blank=True)  # 미상은 빈칸
    pop = albums.popularity
    if not pop.map(lambda v: v == '' or (v.isdigit() and 0 <= int(v) <= 100)).all():
        fail('albums.popularity: 0~100 정수 또는 빈칸')
    if not albums.genre_family.map(lambda v: v == '' or v in FAMILIES).all():
        fail(f'albums.genre_family: {FAMILIES} 중 하나 또는 빈칸')
    if not albums.cover_url.map(lambda u: u == '' or u.startswith('https://')).all():
        fail('albums.cover_url: https:// 주소 또는 빈칸이어야 합니다')

    check_refs(links, 'album_id', albums.album_id, 'album_artists')
    check_refs(links, 'artist_id', artists.artist_id, 'album_artists')
    if links.duplicated(['album_id', 'artist_id']).any() or links.duplicated(['album_id', 'position']).any():
        fail('album_artists: 같은 앨범에 아티스트 또는 순서 중복')
    links['position'] = positive_int(links, 'position', 'album_artists')
    uncredited_albums = set(albums.album_id) - set(links.album_id)
    if uncredited_albums:
        fail(f'album_artists: 아티스트가 없는 앨범 {sorted(uncredited_albums)[:5]}')

    check_refs(tracks, 'album_id', albums.album_id, 'tracks')
    tracks['position'] = positive_int(tracks, 'position', 'tracks')
    if tracks.duplicated(['album_id', 'position']).any():
        fail('tracks: 같은 앨범 안에서 position 중복')
    if not tracks.popularity.map(lambda v: v == '' or (v.isdigit() and 0 <= int(v) <= 100)).all():
        fail('tracks.popularity: 0~100 정수 또는 빈칸')
    if not tracks.duration_ms.map(lambda v: v == '' or (v.isdigit() and int(v) > 0)).all():
        fail('tracks.duration_ms: 양의 정수 또는 빈칸')

    track_links = t['track_artists']
    if track_links.empty:  # 곡별 크레딧이 없으면 앨범 아티스트를 그대로 쓴다
        track_links = (tracks[['track_id', 'album_id']].merge(links[['album_id', 'artist_id', 'position']], on='album_id')
                       .drop(columns='album_id').astype({'position': str}))
    check_refs(track_links, 'track_id', tracks.track_id, 'track_artists')
    check_refs(track_links, 'artist_id', artists.artist_id, 'track_artists')
    if track_links.duplicated(['track_id', 'artist_id']).any() or track_links.duplicated(['track_id', 'position']).any():
        fail('track_artists: 같은 곡에 아티스트 또는 순서 중복')
    track_links['position'] = positive_int(track_links, 'position', 'track_artists')
    uncredited = set(tracks.track_id) - set(track_links.track_id)
    if uncredited:
        fail(f'track_artists: 아티스트가 없는 곡 {sorted(uncredited)[:5]}')
    t['track_artists'] = track_links

    t['track_features'] = tf = read_track_features(source, feature_ids)
    check_refs(tf, 'track_id', tracks.track_id, 'track_features')

    tags = t['album_tags']
    check_refs(tags, 'album_id', albums.album_id, 'album_tags')
    check_refs(tags, 'tag_id', tag_ids, 'album_tags')
    if not tags.source.isin(TAG_SOURCES).all():
        fail(f'album_tags.source: {TAG_SOURCES} 중 하나여야 합니다')
    if tags.duplicated(['album_id', 'tag_id']).any():
        fail('album_tags: (album_id, tag_id) 중복')

    style = t['album_style']
    check_refs(style, 'album_id', albums.album_id, 'album_style')
    if style.album_id.duplicated().any():
        fail('album_style: album_id 중복')
    if not (style.color.str.fullmatch(HEX).all() and style.color2.str.fullmatch(HEX).all()):
        fail('album_style.color/color2: #RRGGBB 형식이어야 합니다')
    if not style['shape'].isin(SHAPES).all():
        fail(f'album_style.shape: {SHAPES} 중 하나여야 합니다')

    situation_path = source / 'situation_models.json'
    situations = json.loads(situation_path.read_text(encoding='utf8')) if situation_path.exists() else {}
    for name, m in situations.items():
        if set(m['coefficients']) - set(feature_ids):
            fail(f'situation_models.json: {name} 가 특성 정의에 없는 특성을 씁니다')
    model_path = source / 'excitement_model.json'
    model = json.loads(model_path.read_text(encoding='utf8')) if model_path.exists() else None
    if model and set(model['coefficients']) - set(feature_ids):
        fail('excitement_model.json: 특성 정의에 없는 특성을 씁니다')
    known = {'excitement'} | set(situations) | set(feature_ids)  # 상황 모델 점수 또는 곡 특성
    for kind in ('places', 'weather'):
        for e in vocab['contexts'][kind]:
            eff = e.get('effect')
            if eff and (eff.get('score') not in known or eff.get('direction') not in (1, -1)):
                fail(f"tags.json: contexts.{kind} '{e['label']}' 의 effect 는 score {sorted(known)} 와 direction 1/-1")
    return {**t, 'definitions': defs, 'tags': vocab, 'excitement': model, 'situations': situations}


def aggregate(data):
    """곡 특성 행렬(NaN=미측정, 대체값 포함)과 앨범 특성 행렬·지원 곡 수.
    앨범 특성은 **실측값만**의 곡 평균이다. 대체값을 섞으면 대체 결과가 다시 대체의 근거가 되므로 제외한다."""
    ids = [d['id'] for d in data['definitions']['features']]
    tracks, albums, tf = data['tracks'], data['albums'], data['track_features']
    pivot = lambda rows: rows.pivot(index='track_id', columns='feature_id', values='value').reindex(index=tracks.track_id, columns=ids).astype(float)
    track_matrix = pivot(tf)
    measured_matrix = pivot(tf[tf.source.isin(MEASURED_SOURCES)])
    grouped = measured_matrix.groupby(tracks.set_index('track_id').album_id)
    album_matrix = grouped.mean().reindex(index=albums.album_id, columns=ids)
    support = grouped.count().reindex(index=albums.album_id, columns=ids).fillna(0).astype(int)
    return ids, track_matrix, album_matrix, support


def derive_style(album_id, features):
    """album_style.csv 에 없는 앨범의 표시용 색·모양. mood 는 색상, energy 는 채도로 쓴다."""
    mood = features.get('mood') if features.get('mood') is not None else 0.5
    energy = features.get('energy') if features.get('energy') is not None else 0.5
    hue = (210 - 180 * mood) % 360 / 360
    to_hex = lambda rgb: '#' + ''.join(f'{round(c * 255):02x}' for c in rgb)
    return {
        'color': to_hex(colorsys.hls_to_rgb(hue, 0.68, 0.3 + 0.4 * energy)),
        'color2': to_hex(colorsys.hls_to_rgb(hue, 0.3, 0.25 + 0.3 * energy)),
        'shape': SHAPES[zlib.crc32(album_id.encode()) % len(SHAPES)],
        'derived': True,
    }


def excitement(model, features):
    """excitement_model.json(로지스틱 회귀)을 앨범 특성에 적용한 '신나는' 점수 0~1. 모델이 없으면 None."""
    if not model:
        return None
    z = model['intercept'] + sum(c * (features.get(f) if features.get(f) is not None else model['means'][f])
                                 for f, c in model['coefficients'].items())
    return round(1 / (1 + math.exp(-z)), 4)


def external_ids(row, columns):
    camel = {'spotify_id': 'spotifyId', 'isrc': 'isrc'}
    return {camel[c]: row[c] for c in columns if row.get(c)}


def nullable(value):
    return None if pd.isna(value) else float(value)


def to_payload(data, ids, track_matrix, album_matrix, support):
    defs, vocab = data['definitions'], data['tags']
    links = data['album_artists'].sort_values(['album_id', 'position'])
    album_artists = links.groupby('album_id').artist_id.apply(list).to_dict()
    album_tags = data['album_tags'].groupby('album_id').tag_id.apply(list).to_dict()
    styles = data['album_style'].set_index('album_id').to_dict('index')
    order = {aid: i for i, aid in enumerate(data['albums'].album_id)}

    albums = []
    for _, row in data['albums'].iterrows():
        aid = row.album_id
        features = {k: nullable(album_matrix.at[aid, k]) for k in ids}
        style = {**styles[aid], 'derived': False} if aid in styles else derive_style(aid, features)
        albums.append({
            'id': aid, 'title': row.title, 'year': None if pd.isna(row.year) else int(row.year), 'primaryGenre': row.primary_genre,
            'genreFamily': row.genre_family or None, 'region': row.region or None, 'instrumentation': row.instrumentation or None,
            'popularity': int(row.popularity) if row.popularity else None,
            'excitement': excitement(data.get('excitement'), features),
            'situations': {name: excitement(m, features) for name, m in (data.get('situations') or {}).items()},
            'description': row.description, 'coverUrl': row.cover_url or None, 'artistIds': album_artists[aid], 'tagIds': album_tags.get(aid, []),
            'externalIds': external_ids(row, ('spotify_id',)),
            'provenance': {'source': row.source, 'license': row.license, 'verification': row.verification},
            'style': style, 'features': features,
            'featureSupport': {k: int(support.at[aid, k]) for k in ids},
        })
    feature_source = data['track_features'].groupby('track_id').source.agg(lambda v: v.mode().iloc[0]).to_dict()
    track_artists = data['track_artists'].sort_values(['track_id', 'position']).groupby('track_id').artist_id.apply(list).to_dict()
    tracks = []
    for _, row in data['tracks'].sort_values('position').sort_values('album_id', key=lambda s: s.map(order), kind='stable').iterrows():
        tracks.append({
            'id': row.track_id, 'albumId': row.album_id, 'title': row.title, 'position': int(row.position),
            'artistIds': track_artists[row.track_id],
            'durationMs': int(row.duration_ms) if row.duration_ms else None,
            'popularity': int(row.popularity) if row.popularity else None,
            'externalIds': external_ids(row, ('isrc',)),
            'features': {k: nullable(track_matrix.at[row.track_id, k]) for k in ids},
            'featureSource': feature_source.get(row.track_id),
        })
    artists = [{'id': r.artist_id, 'name': r['name'], 'externalIds': external_ids(r, ('spotify_id',))}
               for _, r in data['artists'].iterrows()]
    return {
        'schemaVersion': SCHEMA_VERSION,
        'featureVersion': defs['version'], 'tagVersion': vocab['version'],
        'featureDefinitions': defs['features'],
        'albumFeatureAggregation': 'mean of track features; null when no track has a value',
        'tags': vocab['tags'], 'contexts': vocab['contexts'],
        'artists': artists, 'albums': albums, 'tracks': tracks,
    }


def write_text_atomic(path, text):
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(text, encoding='utf8')
    os.replace(temp, path)


def write_sqlite(path, data, album_matrix, support):
    temp = path.with_name(path.name + '.tmp'); temp.unlink(missing_ok=True)
    defs = data['definitions']['features']
    with closing(sqlite3.connect(temp)) as con:
        con.executescript('''
PRAGMA foreign_keys=ON;
CREATE TABLE artists(artist_id TEXT PRIMARY KEY, name TEXT NOT NULL, spotify_id TEXT);
CREATE TABLE albums(album_id TEXT PRIMARY KEY, title TEXT NOT NULL, year INTEGER, primary_genre TEXT NOT NULL,
  genre_family TEXT, region TEXT, instrumentation TEXT, popularity INTEGER CHECK(popularity BETWEEN 0 AND 100),
  description TEXT, cover_url TEXT, spotify_id TEXT, source TEXT, license TEXT, verification TEXT);
CREATE TABLE album_artists(album_id TEXT REFERENCES albums, artist_id TEXT REFERENCES artists, position INTEGER,
  PRIMARY KEY(album_id, artist_id));
CREATE TABLE tracks(track_id TEXT PRIMARY KEY, album_id TEXT REFERENCES albums, title TEXT NOT NULL, position INTEGER,
  duration_ms INTEGER, isrc TEXT, popularity INTEGER CHECK(popularity BETWEEN 0 AND 100), UNIQUE(album_id, position));
CREATE TABLE track_artists(track_id TEXT REFERENCES tracks, artist_id TEXT REFERENCES artists, position INTEGER,
  PRIMARY KEY(track_id, artist_id));
CREATE TABLE feature_definitions(feature_id TEXT PRIMARY KEY, label TEXT, weight REAL, enabled INTEGER, description TEXT);
CREATE TABLE track_features(track_id TEXT REFERENCES tracks, feature_id TEXT REFERENCES feature_definitions,
  value REAL CHECK(value BETWEEN 0 AND 1), source TEXT NOT NULL, PRIMARY KEY(track_id, feature_id));
CREATE TABLE album_features(album_id TEXT REFERENCES albums, feature_id TEXT REFERENCES feature_definitions,
  value REAL, support INTEGER, PRIMARY KEY(album_id, feature_id));
CREATE TABLE tags(tag_id TEXT PRIMARY KEY, label TEXT NOT NULL, tag_group TEXT);
CREATE TABLE album_tags(album_id TEXT REFERENCES albums, tag_id TEXT REFERENCES tags, source TEXT, PRIMARY KEY(album_id, tag_id));
''')
        nulls = lambda df: df.replace('', None)
        nulls(data['artists']).to_sql('artists', con, if_exists='append', index=False)
        nulls(data['albums']).to_sql('albums', con, if_exists='append', index=False)
        data['album_artists'].to_sql('album_artists', con, if_exists='append', index=False)
        nulls(data['tracks']).to_sql('tracks', con, if_exists='append', index=False)
        data['track_artists'].to_sql('track_artists', con, if_exists='append', index=False)
        pd.DataFrame([{'feature_id': d['id'], 'label': d['label'], 'weight': d['weight'], 'enabled': d['enabled'],
                       'description': d['description']} for d in defs]).to_sql('feature_definitions', con, if_exists='append', index=False)
        data['track_features'].dropna(subset=['value']).to_sql('track_features', con, if_exists='append', index=False)
        long = pd.concat({'value': album_matrix.stack(future_stack=True), 'support': support.stack(future_stack=True)}, axis=1)
        long = long.dropna(subset=['value']).reset_index()
        long.columns = ['album_id', 'feature_id', 'value', 'support']
        long.to_sql('album_features', con, if_exists='append', index=False)
        pd.DataFrame([{'tag_id': x['id'], 'label': x['label'], 'tag_group': x.get('group')} for x in data['tags']['tags']]
                     ).to_sql('tags', con, if_exists='append', index=False)
        data['album_tags'].to_sql('album_tags', con, if_exists='append', index=False)
        con.execute('CREATE INDEX album_search ON albums(title, primary_genre, year)')
        if con.execute('PRAGMA foreign_key_check').fetchall():
            fail('SQLite 외래키 검증 실패')
        con.commit()
    os.replace(temp, path)


def build(source=ROOT / 'data/source', output=ROOT / 'data/generated', public=ROOT / 'public/data'):
    data = load(source)
    output, public = Path(output), Path(public)
    output.mkdir(parents=True, exist_ok=True); public.mkdir(parents=True, exist_ok=True)
    ids, track_matrix, album_matrix, support = aggregate(data)
    required = [k for k in ('energy', 'mood') if k in ids]  # 앱의 메인 추천이 쓰는 특성
    lacking = album_matrix.index[album_matrix[required].isna().any(axis=1)].tolist()
    if lacking:
        fail(f'energy/mood 실측값이 있는 곡이 하나도 없는 앨범 {lacking[:5]} (메인 추천에 필요)')

    write_sqlite(output / 'catalog.sqlite', data, album_matrix, support)

    payload = to_payload(data, ids, track_matrix, album_matrix, support)
    write_text_atomic(public / 'catalog.json', json.dumps(payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')

    report = {
        'artists': len(data['artists']), 'albums': len(data['albums']), 'tracks': len(data['tracks']), 'features': len(ids),
        'trackFeatureCoverage': {k: round(float(track_matrix[k].notna().mean()), 4) for k in ids},
        'trackFeatureSources': data['track_features'].drop_duplicates('track_id').source.value_counts().to_dict(),
        'tracksWithoutAnyFeature': int(track_matrix.isna().all(axis=1).sum()),
        'albumFeatureCoverage': {k: round(float(album_matrix[k].notna().mean()), 4) for k in ids},
        'albumsWithoutTags': int((~data['albums'].album_id.isin(data['album_tags'].album_id)).sum()),
        'derivedStyles': sum(a['style']['derived'] for a in payload['albums']),
    }
    write_text_atomic(output / 'quality.json', json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False))
    return report


def search(db, query):
    with closing(sqlite3.connect(db)) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute('''
SELECT t.track_id, t.title, al.title AS album, group_concat(ar.name, ', ') AS artist, al.primary_genre AS genre, al.year
FROM tracks t JOIN albums al USING(album_id)
JOIN track_artists ta ON ta.track_id = t.track_id JOIN artists ar ON ar.artist_id = ta.artist_id
GROUP BY t.track_id
HAVING instr(lower(t.title || ' ' || al.title || ' ' || group_concat(ar.name, ' ') || ' ' || al.primary_genre || ' ' || ifnull(al.year, '')), lower(?)) > 0
ORDER BY al.album_id, t.position LIMIT 50''', (query,)).fetchall()
        return [dict(r) for r in rows]


def cosine(matrix, target):
    """공통으로 측정된 차원만 비교. 공통 차원이 없거나 영벡터면 NaN."""
    scores = []
    for row in np.asarray(matrix, float):
        mask = np.isfinite(row) & np.isfinite(target)
        x, y = row[mask], np.asarray(target)[mask]
        den = np.linalg.norm(x) * np.linalg.norm(y)
        scores.append(float(x @ y / den) if den else np.nan)
    return np.array(scores)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['build', 'validate', 'search'])
    parser.add_argument('--query', default='')
    parser.add_argument('--source', default=ROOT / 'data/source', type=Path)
    parser.add_argument('--output', default=ROOT / 'data/generated', type=Path)
    parser.add_argument('--public', default=ROOT / 'public/data', type=Path)
    args = parser.parse_args()
    if args.command == 'build':
        build(args.source, args.output, args.public)
    elif args.command == 'validate':
        load(args.source); print(f'OK: {args.source} 검증 통과')
    else:
        print(json.dumps(search(ROOT / 'data/generated/catalog.sqlite', args.query), ensure_ascii=False, indent=2))
