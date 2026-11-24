import json, shutil, tempfile, unittest
from pathlib import Path
import pandas as pd
from catalog import load, build, ROOT
from import_spotify import build_source

COLUMNS = ['Unnamed: 0', 'track_id', 'artists', 'album_name', 'track_name', 'popularity', 'duration_ms', 'explicit',
           'danceability', 'energy', 'key', 'loudness', 'mode', 'speechiness', 'acousticness', 'instrumentalness',
           'liveness', 'valence', 'tempo', 'time_signature', 'track_genre']


def row(track_id, artists, album, title, genre, popularity=50, tempo=120.0, **features):
    base = dict(danceability=0.5, energy=0.5, loudness=-8.0, mode=1, acousticness=0.5, instrumentalness=0.2, valence=0.5)
    base.update(features)
    return {'Unnamed: 0': 0, 'track_id': track_id, 'artists': artists, 'album_name': album, 'track_name': title,
            'popularity': popularity, 'duration_ms': 200000, 'explicit': False, 'key': 1, 'speechiness': 0.05,
            'liveness': 0.1, 'tempo': tempo, 'time_signature': 4, 'track_genre': genre, **base}


class ImportSpotifyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.out = self.path / 'source'
        self.out.mkdir()
        shutil.copy(ROOT / 'tests/fixtures/demo_source/tags.json', self.out / 'tags.json')
        rows = [
            # 선정 앨범: Moon Album (k-pop 3곡 + 피처링 곡 1곡 + tempo 0 곡 + 같은 곡 다른 장르 행)
            row('t1', 'Luna', 'Moon Album', 'One', 'k-pop', 90, energy=1.0, acousticness=0.0, valence=0.0, mode=0),
            row('t1', 'Luna', 'Moon Album', 'One', 'chill', 90, energy=1.0, acousticness=0.0, valence=0.0, mode=0),
            row('t2', 'Luna', 'Moon Album', 'Two', 'k-pop', 80, tempo=300.0, loudness=10.0),
            row('t3', 'Luna', 'Moon Album', 'Three', 'k-pop', 70),
            row('t4', 'Luna;Sol', 'Moon Album', 'Four (feat. Sol)', 'study', 60),
            row('t5', 'Luna', 'Moon Album', 'Broken', 'k-pop', 65, tempo=0.0),
            # 같은 앨범 같은 곡명 다른 ID -> 인기도 높은 1곡만
            row('t6', 'luna', 'Moon Album', 'three', 'k-pop', 10),
            # 3곡 미만 앨범 -> 제외
            row('s1', 'Sol', 'Single', 'Alone', 'pop', 99),
            row('s2', 'Sol', 'Single', 'Alone 2', 'pop', 98),
            # 정규화 기준용 (다른 장르)
            row('x1', 'Other', 'Elsewhere', 'Slow', 'metal', 5, tempo=60.0, loudness=-30.0),
            row('x2', 'Other', 'Elsewhere', 'Fast', 'metal', 5, tempo=200.0, loudness=0.0),
        ]
        self.raw = self.path / 'dataset.csv'
        pd.DataFrame(rows, columns=COLUMNS).to_csv(self.raw, index=False)

    def tearDown(self):
        self.temp.cleanup()

    def test_import_rules(self):
        report = build_source(self.raw, self.out, self.path / 'no-spotify', self.path / 'no-recco.json')
        self.assertEqual(report['removedTempoZeroRows'], 1)
        self.assertEqual(report['albums'], 1)
        tracks = pd.read_csv(self.out / 'tracks.csv', dtype=str)
        self.assertEqual(sorted(tracks.track_id), ['t1', 't2', 't3', 't4'])  # t5 tempo 0, t6 중복, s* 2곡 앨범 제외
        self.assertEqual(list(tracks.sort_values('position').track_id), ['t1', 't2', 't3', 't4'])  # 인기도 순

        artists = pd.read_csv(self.out / 'artists.csv', dtype=str)
        self.assertEqual(sorted(artists.name), ['Luna', 'Sol'])  # 'luna' 와 'Luna' 는 한 명
        track_artists = pd.read_csv(self.out / 'track_artists.csv', dtype=str)
        self.assertEqual(len(track_artists[track_artists.track_id == 't4']), 2)
        album_artists = pd.read_csv(self.out / 'album_artists.csv', dtype=str)
        self.assertEqual(len(album_artists), 1)  # Sol 은 한 곡 피처링 -> 곡 크레딧에만

        tags = pd.read_csv(self.out / 'album_tags.csv', dtype=str)
        self.assertEqual(sorted(tags.tag_id), ['chill', 'focus'])  # chill/study 장르 -> 태그
        albums = pd.read_csv(self.out / 'albums.csv', dtype=str, keep_default_na=False)
        self.assertEqual(albums.primary_genre[0], 'K-팝')
        self.assertEqual(albums.year[0], '')

        f = pd.read_csv(self.out / 'track_features.csv').set_index('track_id').drop(columns='source')
        self.assertTrue(((f >= 0) & (f <= 1)).all().all())
        self.assertEqual(set(f.columns), {'energy', 'mood', 'acoustic', 'vocal', 'rhythm', 'tempo', 'loudness'})
        self.assertAlmostEqual(f.at['t1', 'vocal'], 0.8)   # 1 - instrumentalness
        self.assertEqual(f.at['t2', 'tempo'], 1.0)         # 범위 밖은 1로 자름
        self.assertEqual(f.at['t2', 'loudness'], 1.0)

        defs = json.loads((self.out / 'feature_definitions.json').read_text(encoding='utf8'))
        self.assertEqual([d['id'] for d in defs['features']][-2:], ['tempo', 'loudness'])

        # 변환 결과가 카탈로그 검증·빌드를 통과해야 한다
        load(self.out)
        result = build(self.out, self.path / 'generated', self.path / 'public')
        self.assertEqual(result['tracks'], 4)
        catalog = json.loads((self.path / 'public/catalog.json').read_text(encoding='utf8'))
        self.assertIsNone(catalog['albums'][0]['year'])
        self.assertEqual(len(catalog['tracks'][3]['artistIds']), 2)

    def test_spotify_cache_merge(self):
        from import_spotify import key, short_id
        cache = self.path / 'spotify_api'
        (cache / 'albums').mkdir(parents=True)
        album_id = short_id('al', key('Moon Album') + '\x1f' + key('Luna'))
        luna, sol = {'name': 'Luna', 'id': 'spLuna'}, {'name': 'Sol', 'id': 'spSol'}
        item = lambda tid, name, n, artists=(luna,): {'id': tid, 'name': name, 'track_number': n, 'disc_number': 1,
                                                      'duration_ms': 1000 * n, 'artists': list(artists)}
        album = {'id': 'spMoon', 'name': 'Moon Album', 'release_date': '2021-05-01', 'artists': [luna],
                 'images': [{'url': 'https://i.scdn.co/image/moon640'}, {'url': 'https://i.scdn.co/image/moon300'}],
                 'tracks': {'items': [item('t3', 'Three', 4), item('t1', 'One', 1), item('new1', 'Interlude', 2),
                                      item('t2alt', 'Two', 3), item('t4', 'Four (feat. Sol)', 5, (luna, sol))]}}
        (cache / 'albums' / 'spMoon.json').write_text(json.dumps(album), encoding='utf8')
        (cache / 'album_map.json').write_text(json.dumps({album_id: {'spotifyAlbumId': 'spMoon', 'match': 'exact'}}), encoding='utf8')

        recco = self.path / 'recco.json'  # Interlude 의 ReccoBeats 값은 없음 -> 같은 앨범 평균으로 대체
        recco.write_text(json.dumps({'new1': None}), encoding='utf8')
        report = build_source(self.raw, self.out, cache, recco)
        self.assertEqual((report['albumsFromSpotify'], report['albumsWithCover'], report['albumsWithYear']), (1, 1, 1))
        tracks = pd.read_csv(self.out / 'tracks.csv', dtype=str).sort_values('position', key=lambda s: s.astype(int))
        self.assertEqual(list(tracks.track_id), ['t1', 'new1', 't2alt', 't3', 't4'])  # Spotify 트랙 순서, 데이터셋 t2 는 t2alt 로 합쳐짐
        albums = pd.read_csv(self.out / 'albums.csv', dtype=str, keep_default_na=False)
        self.assertEqual((albums.year[0], albums.cover_url[0], albums.spotify_id[0]), ('2021', 'https://i.scdn.co/image/moon640', 'spMoon'))
        features = pd.read_csv(self.out / 'track_features.csv').set_index('track_id')
        self.assertEqual(features.source['t2alt'], 'dataset')         # 같은 곡명의 데이터셋 곡 특성을 연결
        self.assertEqual(features.source['new1'], 'imputed-album')    # 실측값이 없으면 같은 앨범 평균
        self.assertTrue(pd.isna(features.tempo['new1']))              # tempo 는 대체하지 않음
        measured = features[features.source == 'dataset'].energy
        self.assertAlmostEqual(features.energy['new1'], measured.mean(), places=3)
        artists = pd.read_csv(self.out / 'artists.csv', dtype=str)
        self.assertEqual(sorted(artists.spotify_id), ['spLuna', 'spSol'])  # 이름만 있던 데이터셋 'Luna' 도 Spotify ID 로 합쳐짐

        build(self.out, self.path / 'generated', self.path / 'public')
        catalog = json.loads((self.path / 'public/catalog.json').read_text(encoding='utf8'))
        self.assertEqual(catalog['albums'][0]['coverUrl'], 'https://i.scdn.co/image/moon640')
        self.assertEqual(catalog['albums'][0]['year'], 2021)
        self.assertEqual(catalog['albums'][0]['featureSupport']['energy'], 4)
        new1 = next(t for t in catalog['tracks'] if t['id'] == 'new1')
        self.assertEqual(new1['featureSource'], 'imputed-album')
        self.assertIsNone(new1['features']['tempo'])

    def test_reccobeats_values_are_used(self):
        from import_spotify import key, short_id
        cache = self.path / 'spotify_api'; (cache / 'albums').mkdir(parents=True)
        album_id = short_id('al', key('Moon Album') + '' + key('Luna'))
        luna = {'name': 'Luna', 'id': 'spLuna'}
        album = {'id': 'spMoon', 'name': 'Moon Album', 'release_date': '2021', 'artists': [luna], 'images': [],
                 'tracks': {'items': [{'id': i, 'name': n, 'track_number': k, 'disc_number': 1, 'duration_ms': 1, 'artists': [luna]}
                                      for k, (i, n) in enumerate([('t1', 'One'), ('new1', 'Interlude'), ('t3', 'Three')], 1)]}}
        (cache / 'albums' / 'spMoon.json').write_text(json.dumps(album), encoding='utf8')
        (cache / 'album_map.json').write_text(json.dumps({album_id: {'spotifyAlbumId': 'spMoon'}}), encoding='utf8')
        recco = self.path / 'recco.json'
        recco.write_text(json.dumps({'new1': {'isrc': 'kra012345678', 'energy': 0.9, 'valence': 0.1, 'acousticness': 0.2, 'instrumentalness': 0.5,
                                              'danceability': 0.3, 'tempo': 120.0, 'loudness': -8.0, 'mode': 1}}), encoding='utf8')
        build_source(self.raw, self.out, cache, recco)
        new1 = pd.read_csv(self.out / 'track_features.csv').set_index('track_id').loc['new1']
        self.assertEqual(new1.source, 'reccobeats')
        self.assertEqual((new1.energy, new1.mood, new1.vocal), (0.9, 0.1, 0.5))
        self.assertFalse(pd.isna(new1.tempo))  # 실측값이면 tempo 도 포함
        tracks = pd.read_csv(self.out / 'tracks.csv', dtype=str, keep_default_na=False).set_index('track_id')
        self.assertEqual(tracks.isrc['new1'], 'KRA012345678')  # ReccoBeats 의 ISRC (대문자로 정리)


if __name__ == '__main__':
    unittest.main()
