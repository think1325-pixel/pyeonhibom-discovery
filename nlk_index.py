"""Read the official National Library offline holdings dataset description and verify the Siheung publication."""
import subprocess as sp, re, json, gzip, hashlib
from pathlib import Path
def get(url):
 return sp.check_output(['curl','-fsSL','--proto','=https','--max-time','120',url])
def verify_city():
 meta=json.loads(Path('holdings/latest.json').read_bytes())
 file='holdings/'+meta['month']+'.json.gz'
 b=Path(file).read_bytes()
 assert hashlib.sha256(b).hexdigest()==meta['sha256']
 data=json.loads(gzip.decompress(b))
 assert len(data['matches'])==meta['size']
 print('Verified city archive',len(data['matches']),hashlib.sha256(json.dumps(data['matches'],sort_keys=True,separators=(',',':')).encode()).hexdigest())
def main():
 verify_city()
 page=get('https://lod.nl.go.kr/home/dataset/datadownload.do').decode()
 start=page.index('오프라인 자료 데이터셋')
 block=page[start:page.index('온라인 자료 데이터셋',start)]
 assert 'Offline_sample.ttl' in block and '/home/js/dataset/datadownload.js' in page
 import os,zipfile,tempfile
 for line in page.splitlines():
  if re.search('공공누리|이용조건|저작권|라이선|출처|creativecommons|license|koreaopen',line,re.I): print(line.strip()[:230])
 sample=get('https://lod.nl.go.kr/home/dataset/datasetdownload.do?fileName=Offline_sample.ttl')
 print('sample',len(sample))
 for line in [x for x in sample.splitlines() if b'bibo:isbn' in x][:6]:print(line[:160])
 print(re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',page))[0:800])
if __name__=='__main__':main()
