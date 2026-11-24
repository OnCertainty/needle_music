"""ReccoBeats API로 Spotify 곡 ID의 오디오 특성을 받아 캐시한다 (키 불필요, 네트워크 사용).

사용:
  python python/fetch_reccobeats.py            # data/source 에서 특성이 없는 곡을 조회
  python python/fetch_reccobeats.py --validate 200
      # 데이터셋 특성이 이미 있는 곡 200곡도 조회해 두어, 두 출처의 일치도를 검증할 수 있게 함

캐시: data/raw/reccobeats/features.json (git 제외) = {spotify_track_id: 특성 dict 또는 null(없음)}
null 도 저장해 같은 곡을 다시 묻지 않는다. import_spotify.py 가 이 캐시를 읽어 반영한다.
"""
from pathlib import Path
import argparse, json, random, sys, time, urllib.error, urllib.request
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE_FILE = ROOT / 'data/raw/reccobeats/features.json'
ENDPOINT = 'https://api.reccobeats.com/v1/audio-features?ids='
BATCH = 40
PAUSE = 1.0
FIELDS = ['acousticness', 'danceability', 'energy', 'instrumentalness', 'loudness', 'mode', 'tempo', 'valence']


def request(ids):
    """{spotify_id: 특성} . 응답에 없는 ID 는 결과에 넣지 않는다."""
    url = ENDPOINT + ','.join(ids)
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'NEEDLE-coursework/0.1'})
            with urllib.request.urlopen(req, timeout=30) as response:
                content = json.loads(response.read()).get('content', [])
            return {item['href'].rstrip('/').rsplit('/', 1)[1]: {k: item.get(k) for k in FIELDS} for item in content if item.get('href')}
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = int(e.headers.get('Retry-After', '10'))
                print(f'  429 → {wait}초 대기'); time.sleep(wait + 1); continue
            if e.code >= 500:
                time.sleep(2 ** attempt); continue
            raise
        except urllib.error.URLError:
            time.sleep(2 ** attempt)
    raise RuntimeError('ReccoBeats 재시도 초과')


def fetch(ids, cache_file=CACHE_FILE, fetcher=request):
    cache = json.loads(cache_file.read_text(encoding='utf8')) if cache_file.exists() else {}
    todo = [i for i in dict.fromkeys(ids) if i not in cache]
    print(f'조회 대상 {len(set(ids))}곡 중 새로 요청 {len(todo)}곡 (캐시 {len(set(ids)) - len(todo)}곡)')
    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        found = fetcher(batch)
        for track_id in batch:
            cache[track_id] = found.get(track_id)
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, ensure_ascii=False), encoding='utf8')
        if fetcher is request:
            time.sleep(PAUSE)
    hits = sum(cache.get(i) is not None for i in set(ids))
    print(f'특성 확보 {hits}/{len(set(ids))}곡 ({hits / max(1, len(set(ids))):.1%})')
    return cache


def targets(source=ROOT / 'data/source', validate=0, seed=7):
    tracks = pd.read_csv(source / 'tracks.csv', dtype=str, keep_default_na=False)
    features = pd.read_csv(source / 'track_features.csv', dtype=str, keep_default_na=False)
    measured = set(features[features.source.isin(['dataset', 'reccobeats'])].track_id) if 'source' in features else set(features.track_id)
    from_dataset = set(features[features.source == 'dataset'].track_id) if 'source' in features else measured
    ids = tracks.spotify_id[(tracks.spotify_id != '') & ~tracks.track_id.isin(measured)].tolist()
    if validate:
        pool = sorted(tracks.spotify_id[tracks.track_id.isin(from_dataset) & (tracks.spotify_id != '')])
        ids += random.Random(seed).sample(pool, min(validate, len(pool)))
    return ids


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--validate', type=int, default=0, help='검증용으로 함께 조회할 데이터셋 곡 수')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    fetch(targets(validate=args.validate))
