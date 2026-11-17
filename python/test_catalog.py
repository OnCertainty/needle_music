import unittest,tempfile,shutil,json,sqlite3
from pathlib import Path
from contextlib import closing
import numpy as np
import pandas as pd
from catalog import load,build,search,cosine,ROOT
class CatalogTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name);self.source=self.path/'source';shutil.copytree(ROOT/'data/source',self.source)
 def tearDown(self):self.temp.cleanup()
 def edit(self,name,fn):
  p=self.source/(name+'.csv');df=pd.read_csv(p,dtype=str,keep_default_na=False);df=fn(df);df.to_csv(p,index=False)
 def test_build_search_and_add(self):
  def add(a):
   row=a.iloc[0].copy();row.album_id='new-album';row.title='추가 검증';return pd.concat([a,pd.DataFrame([row])],ignore_index=True)
  self.edit('albums',add);out=self.path/'generated';public=self.path/'public';report=build(self.source,out,public);self.assertEqual(report['albums'],13)
  self.assertEqual(len(search(out/'catalog.sqlite','Blue')),4);v=np.load(out/'album_vectors.npy');self.assertEqual(v.shape,(13,6));self.assertTrue(np.isnan(v[-1]).all())
  with closing(sqlite3.connect(out/'catalog.sqlite')) as c:self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
 def test_duplicates(self):
  self.edit('albums',lambda d:pd.concat([d,d.iloc[:1]]));self.assertRaises(ValueError,load,self.source)
 def test_bad_range(self):
  self.edit('album_features',lambda d:d.assign(value='1.2'));self.assertRaises(ValueError,load,self.source)
 def test_bad_reference(self):
  self.edit('tracks',lambda d:d.assign(album_id='missing'));self.assertRaises(ValueError,load,self.source)
 def test_empty_not_zero(self):
  self.edit('album_features',lambda d:d.assign(value=''));self.assertTrue(load(self.source)[2].value.isna().all())
 def test_bad_year(self):
  self.edit('albums',lambda d:d.assign(year='2024.5'));self.assertRaises(ValueError,load,self.source)
 def test_bad_position(self):
  self.edit('tracks',lambda d:d.assign(position='1'));self.assertRaises(ValueError,load,self.source)
 def test_track_features(self):
  pd.DataFrame([{'track_id':'a1-t0','feature_id':'vocal','value':0.8}]).to_csv(self.source/'track_features.csv',index=False)
  build(self.source,self.path/'g',self.path/'p');payload=json.loads((self.path/'p/catalog.json').read_text(encoding='utf8'));self.assertEqual(payload['tracks'][0]['features']['vocal'],0.8);self.assertIsNone(payload['albums'][0]['features']['vocal'])
 def test_cosine(self):
  result=cosine([[1,0],[0,1],[np.nan,np.nan],[0,0]],[1,0]);self.assertEqual(result[0],1);self.assertEqual(result[1],0);self.assertTrue(np.isnan(result[2:] ).all())
if __name__=='__main__':unittest.main()
