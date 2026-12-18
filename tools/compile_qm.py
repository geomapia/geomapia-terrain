from pathlib import Path
import json,struct,xml.etree.ElementTree as et
def u(n):return struct.pack('>I',n)
def record(tag,b):return bytes([tag])+u(len(b))+b
def elf(key):
 h=0
 for c in key:
  h=(h<<4)+c
  g=h&0xf0000000
  if g:h^=g>>24
  h&=~g
 return h or 1
for f in Path('geomapia_terrain/i18n').glob('*.ts'):
 tree=et.parse(f);ctx=tree.findtext('context/name').encode()
 messages = tree.findall('context/message')
 fallback = {m.findtext('source'): m.findtext('translation') for m in messages}
 if len(messages) != len(fallback) or not all(fallback.values()):
  raise ValueError(f'Incomplete or duplicate translations in {f}')
 f.with_suffix('.json').write_bytes((json.dumps(fallback, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
 data=bytearray();idx=[]
 for row in tree.findall('context/message'):
  src=row.findtext('source').encode()
  idx.append((elf(src),len(data)))
  data+=record(3,row.findtext('translation').encode('utf-16-be'))+record(8,b'')+record(6,src)+record(7,ctx)+b'\x01'
 f.with_suffix('.qm').write_bytes(bytes.fromhex('3cb86418caef9c95cd211cbf60a1bddd')+record(0x42,b''.join(u(h)+u(i) for h,i in sorted(idx)))+record(0x69,data))

