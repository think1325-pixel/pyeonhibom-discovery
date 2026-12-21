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
 for line in block.splitlines():
  if re.search('TTL|Turtle|Sample|갱신일|건수|onclick|json-ld|href|[.]zip|data-',line,re.I):print(line.strip()[:270])
 for line in page.splitlines():
  if re.search(r'function .*down|url.*download|src=.*dataset',line,re.I):print(line.strip()[:200])
if __name__=='__main__':main()
