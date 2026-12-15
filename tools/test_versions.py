"""Tests hors QGIS. Usage : python test_versions.py Geomapia_Terrain_1.0.0_Public.zip"""
import sys, zipfile, unittest, copy
from types import ModuleType
from pathlib import Path
zpath=Path(sys.argv.pop(1))
with zipfile.ZipFile(zpath) as z:
    assert z.testzip() is None
    m=ModuleType('update_logic'); exec(compile(z.read('geomapia_terrain/update_logic.py'),'update_logic.py','exec'),m.__dict__)

def release(v='1.0.1'):
    tag='v'+v; name='geomapia_terrain.'+v+'.zip'
    return {'draft':False,'prerelease':False,'tag_name':tag,'body':'Nouveautés', 'assets':[{'name':name,'state':'uploaded','browser_download_url':m.RELEASES+'/download/'+tag+'/'+name}]}

class Tests(unittest.TestCase):
    def test_new(self): self.assertEqual(m.release_info(release(),'1.0.0')['version'],'1.0.1')
    def test_same(self): self.assertIsNone(m.release_info(release('1.0.0'),'1.0.0'))
    def test_old(self): self.assertIsNone(m.release_info(release('0.9.0'),'1.0.0'))
    def test_numeric(self): self.assertGreater(m.version_tuple('1.10.0'),m.version_tuple('1.9.0'))
    def test_pre(self):
        d=release();d['prerelease']=True
        with self.assertRaises(ValueError):m.release_info(d,'1.0.0')
    def test_draft(self):
        d=release();d['draft']=True
        with self.assertRaises(ValueError):m.release_info(d,'1.0.0')
    def test_missing(self):
        d=release();d['assets']=[]
        with self.assertRaises(ValueError):m.release_info(d,'1.0.0')
    def test_untrusted(self):
        d=release();d['assets'][0]['browser_download_url']='https://example.org/evil.zip'
        with self.assertRaises(ValueError):m.release_info(d,'1.0.0')
    def test_bad_tag(self):
        d=release();d['tag_name']='v1.0.1-rc1'
        with self.assertRaises(ValueError):m.release_info(d,'1.0.0')
    def test_legacy_asset(self):
        d=release();a=d['assets'][0];a['name']='Geomapia_Terrain_1.0.1.zip';a['browser_download_url']=m.RELEASES+'/download/v1.0.1/'+a['name']
        self.assertIsNotNone(m.release_info(d,'1.0.0'))

if __name__=='__main__':unittest.main(verbosity=2)
