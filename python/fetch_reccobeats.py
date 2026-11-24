"""ReccoBeats API로 카탈로그 전체 곡의 오디오 특성과 ISRC를 받아 캐시한다 (키 불필요, 네트워크 사용).

  python python/fetch_reccobeats.py

- 특성이 없는 곡: import_spotify.py 가 ReccoBeats 값으로 채운다.
- 데이터셋 특성이 있는 곡: 데이터셋 값을 쓰되, 두 출처의 일치도 검증(impute_experiment.py)과 ISRC 채우기에 쓴다.
캐시: data/raw/reccobeats/features.json (git 제외) = {spotify_track_id: 특성+ISRC dict 또는 null(없음)}
null 도 저장해 같은 곡을 다시 묻지 않는다. ISRC 가 없던 예전 캐시 항목은 다시 요청한다.
"""
from pathlib import Path
import argparse, json, sys, time, urllib.error, urllib.request
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE_FILE = ROOT / 'data/raw/reccobeats/features.json'
ENDPOINT = 'https://api.reccobeats.com/v1/audio-features?ids='
BATCH = 40
PAUSE = 1.0
FIELDS = ['isrc', 'acousticness', 'danceability', 'energy', 'instrumentalness', 'loudness', 'mode', 'tempo', 'valence']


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
    stale = lambda i: i not in cache or (cache[i] is not None and 'isrc' not in cache[i])
    todo = [i for i in dict.fromkeys(ids) if stale(i)]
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


def targets(source=ROOT / 'data/source'):
    """카탈로그의 모든 곡 ID (Spotify 에서 온 곡은 track_id 가 곧 Spotify 곡 ID)."""
    return pd.read_csv(source / 'tracks.csv', dtype=str, keep_default_na=False).track_id.tolist()


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    fetch(targets())
