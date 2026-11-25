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
        self.assertEqual((albums.genre_family[0], albums.region[0], albums.instrumentation[0]), ('팝', 'K', ''))
        self.assertEqual(albums.popularity[0], '90')  # 수록곡 인기도의 최댓값
        self.assertFalse((self.out / 'excitement_model.json').exists())  # 학습 곡이 부족하면 모델 없음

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
        self.assertEqual((catalog['albums'][0]['popularity'], catalog['albums'][0]['genreFamily']), (90, '팝'))
        self.assertIsNone(catalog['albums'][0]['excitement'])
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


class PopularityAndFacetTests(unittest.TestCase):
    def test_album_popularity_ignores_zero(self):
        from import_spotify import album_popularity
        self.assertEqual(album_popularity([0, 40, float('nan'), 72]), 72)
        self.assertEqual(album_popularity([0, 0]), '')

    def test_most_common_label(self):
        from import_spotify import most_common, REGION_LABELS
        self.assertEqual(most_common(['k-pop', 'pop', 'j-pop', 'k-pop'], REGION_LABELS), 'K')
        self.assertEqual(most_common(['pop'], REGION_LABELS), '')

    def test_every_style_label_has_family(self):
        from import_spotify import GENRE_LABELS, GENRE_FAMILY, FAMILY_LABELS, has_style
        styles = [g for g in GENRE_LABELS if has_style(g)]
        self.assertEqual([g for g in styles if g not in GENRE_FAMILY], [])
        self.assertTrue(set(GENRE_FAMILY.values()) <= set(FAMILY_LABELS))

    def test_excitement_score(self):
        from catalog import excitement
        model = {'intercept': -1.0, 'coefficients': {'energy': 2.0}, 'means': {'energy': 0.5}}
        self.assertAlmostEqual(excitement(model, {'energy': 1.0}), 0.7311, places=4)
        self.assertEqual(excitement(model, {'energy': None}), 0.5)  # 결측은 학습 평균
        self.assertIsNone(excitement(None, {'energy': 1.0}))


class ExpansionTests(unittest.TestCase):
    def test_water_filling_fills_smallest_family_first(self):
        from import_spotify import expansion_keys
        rows = []
        def album(name, genre, n, pop):
            rows.extend({'album_name': name, 'artists': 'A-' + name, 'track_genre': genre, 'popularity': pop - i, 'track_id': f'{name}{i}'} for i in range(n))
        album('base-rock', 'rock', 3, 50); album('base-rock2', 'rock', 3, 50)
        album('jazz1', 'jazz', 3, 10); album('jazz2', 'jazz', 2, 90)   # 재즈는 2곡도 허용
        album('rock1', 'rock', 3, 99); album('pop1', 'pop', 3, 80); album('pop2', 'pop', 1, 99)  # 1곡 앨범은 제외
        unique = pd.DataFrame(rows)
        base = {('base-rock', 'A-base-rock'), ('base-rock2', 'A-base-rock2')}
        added = expansion_keys(unique, base, target=5)
        self.assertEqual(added, [('jazz2', 'A-jazz2'), ('pop1', 'A-pop1'), ('jazz1', 'A-jazz1')])
        self.assertEqual(expansion_keys(unique, base, target=2), [])


class ContextTests(unittest.TestCase):
    def test_real_contexts_have_effects_and_descriptions(self):
        from catalog import load_tags
        vocab = load_tags(ROOT / 'data/source')
        situations = json.loads((ROOT / 'data/source/situation_models.json').read_text(encoding='utf8'))
        self.assertEqual(set(situations), {'focus', 'chill'})
        for kind in ('places', 'weather'):
            for e in vocab['contexts'][kind]:
                self.assertTrue(e.get('description'), e['label'])
        places = {e['label']: e['effect'] for e in vocab['contexts']['places']}
        self.assertIsNone(places['집'])
        self.assertEqual(places['작업 공간'], {'score': 'focus', 'direction': 1})

    def test_unknown_context_score_fails(self):
        import shutil as sh, tempfile as tf
        from catalog import load
        with tf.TemporaryDirectory() as d:
            src = Path(d) / 'src'; sh.copytree(ROOT / 'tests/fixtures/demo_source', src)
            v = json.loads((src / 'tags.json').read_text(encoding='utf-8-sig'))
            v['contexts']['places'][0]['effect'] = {'score': 'no-such-score', 'direction': 1}
            (src / 'tags.json').write_text(json.dumps(v, ensure_ascii=False), encoding='utf8')
            with self.assertRaises(ValueError):
                load(src)


class GenreFillTests(unittest.TestCase):
    def test_style_label_beats_instrumentation(self):
        from import_spotify import primary_genre
        self.assertEqual(primary_genre(['piano', 'piano', 'rock']), 'rock')
        self.assertEqual(primary_genre(['piano', 'chill']), 'piano')  # 스타일이 없으면 편성 라벨
        self.assertEqual(primary_genre(['chill', 'chill', 'sad']), 'chill')

    def test_fill_rules(self):
        from import_spotify import fill_missing_styles
        rec = lambda aid, code, vocal=0.9: {'album_id': aid, 'genre_code': code, 'genre': code, 'vocal': vocal}
        records = [rec('a', 'rock'), rec('b', 'rock'), rec('c', 'piano'),          # c: 같은 아티스트(X)의 스타일 → 록
                   rec('d', 'piano', vocal=0.05), rec('e', 'guitar', vocal=0.1),  # d, e: 연주곡
                   rec('f', 'piano', vocal=0.9), rec('g', 'acoustic', vocal=0.05), rec('h', 'chill')]  # f, g, h: 그대로
        artist = {'a': 'X', 'b': 'X', 'c': 'X', 'd': 'Y', 'e': 'Z', 'f': 'W', 'g': 'V', 'h': 'U'}
        changes = fill_missing_styles(records, artist)
        self.assertEqual(changes, {'c': ('piano', 'rock', 'same-artist'), 'd': ('piano', 'instrumental', 'instrumental'),
                                   'e': ('guitar', 'instrumental', 'instrumental')})
        by = {r['album_id']: r for r in records}
        self.assertEqual((by['c']['genre'], by['d']['genre']), ('록', '연주곡'))
        self.assertEqual([by[k]['genre_code'] for k in 'fgh'], ['piano', 'acoustic', 'chill'])


if __name__ == '__main__':
    unittest.main()
