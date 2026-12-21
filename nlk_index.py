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
 if os.environ.get("GITHUB_RUN_NUMBER")!="4" or os.environ.get("GITHUB_RUN_ATTEMPT")!="1" or os.environ.get("GITHUB_EVENT_NAME")!="push" or os.environ.get("GITHUB_REPOSITORY")!="think1325-pixel/pyeonhibom-discovery":return
 name='Offline_ttl_20261204.zip'
 assert name in block and 'value="앱 개발"' in page
 base='https://lod.nl.go.kr/home/dataset/'
 curl=['curl','-fsS','--proto','=https','--referer',base+'datadownload.do']
 with tempfile.TemporaryDirectory() as tmp:
  file=tmp+'/offline.zip'
  sp.run(curl+['--max-time','60','--data-urlencode','name=개인(편히봄)','--data-urlencode','purpose=앱 개발','--data-urlencode','fileName='+name,base+'surveyData.do','-o','/dev/null','-w','survey HTTP %{http_code}\n'],check=True)
  sp.run(curl+['-L','--max-time','1300',base+'datasetdownload.do?fileName='+name,'-o',file,'-w','file HTTP %{http_code} bytes %{size_download}\n'],check=True)
  with zipfile.ZipFile(file) as z:
   print('TTL archive members',len(z.namelist()),sum(i.file_size for i in z.infolist()))
   n=0
   for f in z.namelist():
    if not f.lower().endswith('.ttl'):continue
    with z.open(f) as data:
     for line in data:
      if b'isbn' in line.lower():
       if n<3:print('ISBN predicate',re.findall(rb'[^\s]*isbn[^\s]*',line,re.I)[:1][0][:100])
       n+=1
   print('ISBN lines',n)
   assert n>0
if __name__=='__main__':main()
