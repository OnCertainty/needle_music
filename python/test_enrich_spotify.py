import tempfile, unittest
from pathlib import Path
import pandas as pd
import enrich_spotify as es


class FakeApi:
    """Spotify 응답을 흉내 낸다. 호출한 경로를 기록."""
    def __init__(self, responses):
        self.responses, self.calls = responses, []

    def get(self, url):
        self.calls.append(url)
        return self.responses.get(url)


class EnrichSpotifyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.saved_cache, es.CACHE = es.CACHE, Path(self.temp.name)

    def tearDown(self):
        es.CACHE = self.saved_cache
        self.temp.cleanup()

    def test_match_prefers_same_album_name(self):
        group = pd.DataFrame({'track_id': ['a', 'b'], 'album_name': ['Moon Album', 'Moon Album']})
        api = FakeApi({
            '/tracks/a': {'album': {'id': 'single', 'name': 'One (Single)', 'total_tracks': 1}},
            '/tracks/b': {'album': {'id': 'moon', 'name': 'Moon Album', 'total_tracks': 9}},
        })
        self.assertEqual(es.match_album(api, group), ('moon', 'exact'))

    def test_match_by_base_title_and_missing(self):
        group = pd.DataFrame({'track_id': ['a'], 'album_name': ['Moon Album (Deluxe)']})
        api = FakeApi({'/tracks/a': {'album': {'id': 'moon', 'name': 'Moon Album', 'total_tracks': 9}}})
        self.assertEqual(es.match_album(api, group), ('moon', 'base-title'))
        self.assertEqual(es.match_album(FakeApi({}), pd.DataFrame({'track_id': ['zz'], 'album_name': ['X']})), (None, 'track-not-found'))

    def test_album_pages_and_cache(self):
        api = FakeApi({
            '/albums/moon': {'id': 'moon', 'tracks': {'items': [{'id': 't1'}], 'next': 'https://api.spotify.com/v1/albums/moon/tracks?offset=50'}},
            'https://api.spotify.com/v1/albums/moon/tracks?offset=50': {'items': [{'id': 't2'}], 'next': None},
        })
        album = es.get_album(api, 'moon')
        self.assertEqual([t['id'] for t in album['tracks']['items']], ['t1', 't2'])
        es.get_album(api, 'moon')  # 두 번째는 캐시에서
        self.assertEqual(len(api.calls), 2)


class FetchReccoBeatsTests(unittest.TestCase):
    def test_cache_keeps_misses_and_skips_known(self):
        import json
        from fetch_reccobeats import fetch
        with tempfile.TemporaryDirectory() as tmp:
            cache_file = Path(tmp) / 'features.json'
            asked = []
            def fake(ids):
                asked.append(list(ids))
                return {'a': {'isrc': 'X', 'energy': 0.5}}
            fetch(['a', 'b'], cache_file, fake)
            self.assertEqual(json.loads(cache_file.read_text(encoding='utf8')), {'a': {'isrc': 'X', 'energy': 0.5}, 'b': None})
            fetch(['a', 'b', 'c'], cache_file, fake)  # a, b 는 캐시(없음도 기록) -> c 만 요청
            self.assertEqual(asked, [['a', 'b'], ['c']])
            cache_file.write_text(json.dumps({'old': {'energy': 0.1}}), encoding='utf8')
            fetch(['old'], cache_file, fake)  # ISRC 가 없던 예전 캐시 항목은 다시 요청
            self.assertEqual(asked[-1], ['old'])

if __name__ == '__main__':
    unittest.main()
