from pathlib import Path
import sys
w=Path(__file__).resolve().parent
exec(compile((w/'init.py').read_text('utf8').split('\ndef run():')[0],'init.py','exec'))
try:
 obj=install(new,'1.2.1')
 from geomapia_terrain import plugin as pl, bridge
 for platform in ['linux','darwin']:
  with patch.object(pl.sys,'platform',platform):
   dialog=pl.TerrainDialog(iface,obj.updater)
   dialog.export.setChecked(True)
   assert not dialog.launch.isEnabled() and not dialog.launch.isChecked()
   dialog.close()
   print('PASS simulated',platform,'launch disabled')
 assert bridge.quote('/tmp/zone à tester/raster.tif')=='"/tmp/zone à tester/raster.tif"'
 unload(obj)
 print('PASS END portability')
finally:
 project.clear();iface.canvas.stopRendering();iface.win.close();app.processEvents()

