import json, shutil, sqlite3, tempfile, unittest
from contextlib import closing
from pathlib import Path
import numpy as np
import pandas as pd
from catalog import load, build, search, cosine, ROOT

FIXTURE = ROOT / 'tests/fixtures/demo_source'  # 고정된 데모 데이터로 파이프라인 규칙만 검사


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.source = self.path / 'source'
        shutil.copytree(FIXTURE, self.source)

    def tearDown(self):
        self.temp.cleanup()

    def edit(self, name, fn):
        p = self.source / (name + '.csv')
        df = pd.read_csv(p, dtype=str, keep_default_na=False, encoding='utf-8-sig')
        fn(df).to_csv(p, index=False)

    def append(self, name, row):
        self.edit(name, lambda d: pd.concat([d, pd.DataFrame([row])], ignore_index=True))

    def build(self):
        return build(self.source, self.path / 'generated', self.path / 'public')

    def catalog(self):
        return json.loads((self.path / 'public/catalog.json').read_text(encoding='utf8'))

    def test_build_search_and_add_album(self):
        self.append('albums', {'album_id': 'new-album', 'title': '추가 검증', 'year': '2024', 'primary_genre': '재즈',
                               'source': 'test', 'license': 'test', 'verification': 'fictional'})
        self.append('album_artists', {'album_id': 'new-album', 'artist_id': 'ar03', 'role': 'primary', 'position': '1'})
        report = self.build()
        self.assertEqual(report['albums'], 13)
        self.assertEqual(report['derivedStyles'], 1)
        self.assertEqual(report['albumsWithoutTags'], 1)
        self.assertEqual(len(search(self.path / 'generated/catalog.sqlite', 'Blue')), 4)
        self.assertEqual({r['artist'] for r in search(self.path / 'generated/catalog.sqlite', '여울')}, {'여울'})
        v = np.load(self.path / 'generated/album_vectors.npy')
        self.assertEqual(v.shape, (13, 6))
        self.assertTrue(np.isnan(v[-1]).all())
        new = self.catalog()['albums'][-1]
        self.assertTrue(new['style']['derived'])
        self.assertRegex(new['style']['color'], r'^#[0-9a-f]{6}$')
        with closing(sqlite3.connect(self.path / 'generated/catalog.sqlite')) as c:
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(c.execute("SELECT count(*) FROM album_features WHERE album_id='new-album'").fetchone()[0], 0)

    def test_payload_is_camel_case_and_normalized(self):
        self.build()
        c = self.catalog()
        self.assertEqual(c['schemaVersion'], 2)
        album, track = c['albums'][0], c['tracks'][0]
        self.assertEqual(set(album) >= {'id', 'primaryGenre', 'artistIds', 'tagIds', 'style', 'features', 'featureSupport'}, True)
        self.assertEqual(set(track) >= {'id', 'albumId', 'durationMs', 'features'}, True)
        self.assertNotIn('album_id', json.dumps(c))
        self.assertEqual(album['artistIds'], ['ar01'])
        self.assertEqual(album['tagIds'], ['night-alone', 'rainy'])

    def test_album_features_are_track_means(self):
        def change(d):
            d.loc[(d.track_id == 'a1-t0') & (d.feature_id == 'energy'), 'value'] = '1'
            d.loc[(d.track_id == 'a1-t1') & (d.feature_id == 'energy'), 'value'] = ''
            return d
        self.edit('track_features', change)
        self.append('track_features', {'track_id': 'a1-t0', 'feature_id': 'vocal', 'value': '0.8', 'source': 'manual'})
        self.build()
        a1 = self.catalog()['albums'][0]
        self.assertAlmostEqual(a1['features']['energy'], (1 + 0.26 + 0.26) / 3)
        self.assertEqual(a1['featureSupport']['energy'], 3)
        self.assertEqual(a1['features']['vocal'], 0.8)
        self.assertEqual(a1['featureSupport']['vocal'], 1)
        self.assertIsNone(self.catalog()['tracks'][1]['features']['energy'])

    def test_imputed_values_excluded_from_album_features(self):
        def change(d):
            d.loc[(d.track_id == 'a1-t0') & (d.feature_id == 'energy'), ['value', 'source']] = ['1', 'imputed-album']
            return d
        self.edit('track_features', change)
        self.build()
        a1 = self.catalog()['albums'][0]
        self.assertAlmostEqual(a1['features']['energy'], 0.26)  # 대체값 1.0 은 앨범 평균에 섞이지 않음
        self.assertEqual(a1['featureSupport']['energy'], 3)
        self.assertEqual(self.catalog()['tracks'][0]['featureSource'], 'imputed-album')

    def test_unknown_feature_source(self):
        self.edit('track_features', lambda d: d.assign(source='guess'))
        self.assertRaises(ValueError, load, self.source)

    def test_empty_values_stay_missing(self):
        self.edit('track_features', lambda d: d.assign(value=''))
        self.assertTrue(load(self.source)['track_features'].value.isna().all())
        self.build()
        self.assertIsNone(self.catalog()['albums'][0]['features']['energy'])

    def test_duplicate_album(self):
        self.edit('albums', lambda d: pd.concat([d, d.iloc[:1]]))
        self.assertRaises(ValueError, load, self.source)

    def test_bad_feature_range(self):
        self.edit('track_features', lambda d: d.assign(value='1.2'))
        self.assertRaises(ValueError, load, self.source)

    def test_bad_track_reference(self):
        self.edit('tracks', lambda d: d.assign(album_id='missing'))
        self.assertRaises(ValueError, load, self.source)

    def test_album_without_primary_artist(self):
        self.edit('album_artists', lambda d: d[d.album_id != 'a1'])
        self.assertRaises(ValueError, load, self.source)

    def test_unknown_artist(self):
        self.edit('album_artists', lambda d: d.assign(artist_id=d.artist_id.where(d.album_id != 'a1', 'nobody')))
        self.assertRaises(ValueError, load, self.source)

    def test_unknown_tag(self):
        self.append('album_tags', {'album_id': 'a1', 'tag_id': 'unknown', 'source': 'manual'})
        self.assertRaises(ValueError, load, self.source)

    def test_bad_style(self):
        self.edit('album_style', lambda d: d.assign(color='blue'))
        self.assertRaises(ValueError, load, self.source)
        shutil.copy(FIXTURE / 'album_style.csv', self.source / 'album_style.csv')
        self.edit('album_style', lambda d: d.assign(shape='star'))
        self.assertRaises(ValueError, load, self.source)

    def test_style_file_is_optional(self):
        (self.source / 'album_style.csv').unlink()
        self.assertEqual(self.build()['derivedStyles'], 12)

    def test_bad_external_id(self):
        self.edit('artists', lambda d: d.assign(mbid=d.mbid.where(d.artist_id != 'ar01', 'not-a-uuid')))
        self.assertRaises(ValueError, load, self.source)

    def test_bad_header(self):
        self.edit('tracks', lambda d: d.rename(columns={'title': 'name'}))
        self.assertRaises(ValueError, load, self.source)

    def test_bad_year_and_position(self):
        self.edit('albums', lambda d: d.assign(year='2024.5'))
        self.assertRaises(ValueError, load, self.source)
        shutil.copy(FIXTURE / 'albums.csv', self.source / 'albums.csv')
        self.edit('tracks', lambda d: d.assign(position='1'))
        self.assertRaises(ValueError, load, self.source)

    def test_cosine(self):
        result = cosine([[1, 0], [0, 1], [np.nan, np.nan], [0, 0]], [1, 0])
        self.assertEqual(result[0], 1)
        self.assertEqual(result[1], 0)
        self.assertTrue(np.isnan(result[2:]).all())


if __name__ == '__main__':
    unittest.main()
