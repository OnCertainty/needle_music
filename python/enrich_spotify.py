"""Spotify Web API로 선정 앨범의 전체 수록곡·발매일·커버·아티스트 ID를 받아 캐시한다.

사용:
  python python/enrich_spotify.py check   # 키 확인 + API 1~2회 호출로 동작 여부 확인
  python python/enrich_spotify.py fetch   # 전체 앨범 수집 (캐시가 있으면 이어서)

키: 프로젝트 루트 .env (git 제외) 의 SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET.
    VITE_ 접두사를 붙이지 말 것 (붙이면 브라우저 번들에 노출됨).
캐시: data/raw/spotify_api/ (git 제외). 이 결과를 import_spotify.py 가 읽어 data/source 에 반영한다.
2026-02 개발자 모드 변경으로 여러 곡/앨범 일괄 조회가 막혀 앨범마다 곡 1회 + 앨범 1회씩 조회한다.
"""
from pathlib import Path
import argparse, base64, json, os, sys, time, urllib.error, urllib.parse, urllib.request
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_spotify import RAW, ROOT, clean, key, select, short_id  # noqa: E402

API = 'https://api.spotify.com/v1'
CACHE = ROOT / 'data/raw/spotify_api'
MAP_FILE = CACHE / 'album_map.json'
PAUSE = 0.15          # 요청 간 최소 간격(초)
TRIES_PER_ALBUM = 3   # 앨범 이름이 맞는 Spotify 앨범을 찾기 위해 조회해 볼 데이터셋 곡 수


def load_env(path=ROOT / '.env'):
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                name, value = line.split('=', 1)
                os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))
    cid, secret = os.environ.get('SPOTIFY_CLIENT_ID'), os.environ.get('SPOTIFY_CLIENT_SECRET')
    if not cid or not secret:
        sys.exit('.env 에 SPOTIFY_CLIENT_ID 와 SPOTIFY_CLIENT_SECRET 을 넣어 주세요 (.env.example 참고).')
    return cid, secret


class Spotify:
    def __init__(self, cid, secret):
        self.basic = base64.b64encode(f'{cid}:{secret}'.encode()).decode()
        self.token, self.expires, self.calls, self.last = None, 0, 0, 0.0

    def authorize(self):
        body = urllib.parse.urlencode({'grant_type': 'client_credentials'}).encode()
        request = urllib.request.Request('https://accounts.spotify.com/api/token', data=body, headers={
            'Authorization': f'Basic {self.basic}', 'Content-Type': 'application/x-www-form-urlencoded'})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.loads(response.read())
        except urllib.error.HTTPError as e:
            sys.exit(f'토큰 발급 실패 ({e.code}): {e.read().decode(errors="replace")[:200]}  → Client ID/Secret 을 확인하세요.')
        self.token, self.expires = data['access_token'], time.time() + data.get('expires_in', 3600) - 60

    def get(self, url):
        """GET. 404 는 None. 429 는 Retry-After 만큼 기다렸다가 재시도. 401 은 토큰 재발급."""
        url = url if url.startswith('http') else API + url
        for attempt in range(6):
            if not self.token or time.time() > self.expires:
                self.authorize()
            time.sleep(max(0.0, PAUSE - (time.time() - self.last)))
            self.last = time.time(); self.calls += 1
            request = urllib.request.Request(url, headers={'Authorization': f'Bearer {self.token}'})
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    return json.loads(response.read())
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors='replace')[:300]
                if e.code == 404:
                    return None
                if e.code == 401:
                    self.token = None; continue
                if e.code == 429:
                    wait = int(e.headers.get('Retry-After', '5'))
                    if 'QUOTA_EXCEEDED' in detail or wait > 600:
                        sys.exit(f'Spotify 할당량 초과(429). {wait}초 뒤 다시 실행하면 캐시부터 이어서 진행합니다.')
                    print(f'  429 → {wait}초 대기'); time.sleep(wait + 1); continue
                if e.code >= 500:
                    time.sleep(2 ** attempt); continue
                raise RuntimeError(f'Spotify API {e.code} {url}: {detail}') from None
            except urllib.error.URLError:
                time.sleep(2 ** attempt)
        raise RuntimeError(f'재시도 초과: {url}')


def cached(path, fetch):
    if path.exists():
        return json.loads(path.read_text(encoding='utf8'))
    data = fetch()
    if data is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
    return data


def get_track(api, track_id):
    return cached(CACHE / 'tracks' / f'{track_id}.json', lambda: api.get(f'/tracks/{track_id}'))


def get_album(api, album_id):
    """앨범 + 전체 수록곡 (50곡 넘으면 tracks.next 로 이어 받음)."""
    def fetch():
        album = api.get(f'/albums/{album_id}')
        if album is None:
            return None
        page = album['tracks']
        while page.get('next'):
            page = api.get(page['next'])
            album['tracks']['items'] += page['items']
        album['tracks']['next'] = None
        return album
    return cached(CACHE / 'albums' / f'{album_id}.json', fetch)


def base_title(text):
    return key(text.split(' (')[0].split(' - ')[0])


def selected_albums(raw_path=RAW):
    """import_spotify.py 와 같은 규칙으로 선정한 앨범별 데이터셋 곡 (인기도 순)."""
    _, unique, _, _ = clean(pd.read_csv(raw_path))
    _, tracks = select(unique)
    tracks['album_id'] = tracks.album_key.map(lambda k: short_id('al', k))
    return {aid: g.sort_values('popularity', ascending=False) for aid, g in tracks.groupby('album_id')}


def match_album(api, group):
    """데이터셋 곡을 조회해 그 곡이 실린 Spotify 앨범을 찾는다. 앨범 이름이 같은 것을 우선."""
    wanted, seen = key(group.album_name.iloc[0]), {}
    for track_id in group.track_id.head(TRIES_PER_ALBUM):
        track = get_track(api, track_id)
        if not track:
            continue
        album = track['album']
        seen[album['id']] = album
        if key(album['name']) == wanted:
            return album['id'], 'exact'
    loose = [a for a in seen.values() if base_title(a['name']) == base_title(group.album_name.iloc[0])]
    if loose:
        return max(loose, key=lambda a: a.get('total_tracks', 0))['id'], 'base-title'
    return None, 'no-match' if seen else 'track-not-found'


def command_check(api):
    sample = '2QjOHCTQ1Jl3zawyYOpxh6'  # 데이터셋의 The Neighbourhood - Sweater Weather
    api.authorize(); print('1) 토큰 발급: OK (Client Credentials)')
    track = api.get(f'/tracks/{sample}')
    print(f"2) GET /tracks/{{id}}: {track['name']} / 앨범 {track['album']['name']} / 발매 {track['album'].get('release_date')}")
    album = api.get(f"/albums/{track['album']['id']}")
    items = album['tracks']['items']
    print(f"3) GET /albums/{{id}}: 수록곡 {album.get('total_tracks')}곡 중 {len(items)}곡 수신, 커버 {album['images'][0]['url'] if album.get('images') else '없음'}")
    print(f"   첫 곡: {items[0]['track_number']}. {items[0]['name']} — {', '.join(a['name'] for a in items[0]['artists'])} (artist id {items[0]['artists'][0]['id']})")
    print(f'API 호출 {api.calls}회. 정상 동작합니다.')


def command_fetch(api):
    albums = selected_albums()
    mapping = json.loads(MAP_FILE.read_text(encoding='utf8')) if MAP_FILE.exists() else {}
    todo = [aid for aid in albums if aid not in mapping]
    print(f'앨범 {len(albums)}개 중 {len(todo)}개 수집 (캐시 {len(albums) - len(todo)}개)')
    for i, aid in enumerate(todo, 1):
        spotify_id, how = match_album(api, albums[aid])
        if spotify_id and get_album(api, spotify_id) is None:
            spotify_id, how = None, 'album-not-found'
        mapping[aid] = {'spotifyAlbumId': spotify_id, 'match': how, 'datasetTitle': albums[aid].album_name.iloc[0]}
        if i % 20 == 0 or i == len(todo):
            CACHE.mkdir(parents=True, exist_ok=True)
            MAP_FILE.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding='utf8')
            print(f'  {i}/{len(todo)} 완료 (API {api.calls}회)')
    MAP_FILE.write_text(json.dumps(mapping, ensure_ascii=False, indent=1), encoding='utf8')
    summary = pd.Series([m['match'] for m in mapping.values()]).value_counts().to_dict()
    print('매칭 결과:', summary, f'| API 호출 {api.calls}회')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['check', 'fetch'])
    args = parser.parse_args()
    client = Spotify(*load_env())
    command_check(client) if args.command == 'check' else command_fetch(client)
