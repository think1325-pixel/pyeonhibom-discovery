"""Conservative extraction from NLK offline LOD Turtle, accepting only ISBN literals."""
import re, gzip, hashlib, json, zipfile
from pathlib import Path
def isbn13(i):
 i=i.replace('-','')
 if re.fullmatch('[0-9]{9}[0-9Xx]',i):
  if sum((10-k)*(10 if c in 'xX' else int(c)) for k,c in enumerate(i))%11:return
  i='978'+i[:-1]
 elif not re.fullmatch('97[89][0-9]{10}',i):return
 check=str(-sum(int(c)*(1+2*(k%2)) for k,c in enumerate(i[:12]))%10)
 if len(i)==12 or i[-1]==check:return i[:12]+check
def identifiers(line):
 if not re.match(rb'^\s*bibo:isbn(?:10|13)?\s+',line):return
 for literal in re.findall(rb'"([^"]+)"',line):
  m=re.match(rb'^\s*([0-9][0-9Xx-]{8,21})(?=$|\s|\(|:)',literal)
  if m:
   s=isbn13(m[1].decode())
   if s:yield s
def collect(file):
 found=set()
 with zipfile.ZipFile(file) as z:
  for f in z.namelist():
   if not f.lower().endswith('.ttl'):continue
   with z.open(f) as data:
    for line in data:
     if b'bibo:isbn' in line:found.update(identifiers(line))
 return found
def encode(found):
 # The last check digit is uniquely determined by the first twelve.
 last=978000000000
 out=bytearray()
 for i in sorted(found):
  x=int(i[:12]);d=x-last;last=x
  while d>=128:
   out.append(128|(d&127));d>>=7
  out.append(d)
 return gzip.compress(bytes(out),compresslevel=6,mtime=0)
import subprocess as sp,os,tempfile,datetime
root=Path('nlk')
source='https://lod.nl.go.kr/home/dataset/datadownload.do'
def publish(paths,message):
 sp.run(['git','add','--',*paths],check=True)
 sp.run(['git','commit','-m',message],check=True)
 sp.run(['git','push','origin','HEAD:main'],check=True)
def main():
 if os.getenv('NLK_MONTHLY')!='yes' or os.getenv('GITHUB_REPOSITORY')!='think1325-pixel/pyeonhibom-discovery' or os.getenv('GITHUB_REF')!='refs/heads/main':return
 today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()
 curl=['curl','-fsS','--proto','=https','--referer',source]
 page=sp.check_output(curl+['--max-time','100',source]).decode()
 block=page.split('오프라인 자료 데이터셋',1)[1].split('온라인 자료 데이터셋',1)[0]
 if '공공누리 제1유형' not in page or 'https://creativecommons.org/publicdomain/zero/1.0/' not in page or 'value="앱 개발"' not in page:raise ValueError('Check licence and survey')
 day,=set(re.findall(r'Offline_ttl_([0-9]{8})\.zip',block))
 date=datetime.datetime.strptime(day,'%Y%m%d').date()
 if not datetime.date(2026,12,4)<=date<=today:raise ValueError('Check date')
 root.mkdir(exist_ok=True)
 latest=root/'latest.json'
 old=json.loads(latest.read_text()) if latest.exists() else {}
 path=root/'attempt.json'
 prior=json.loads(path.read_text()) if path.exists() else {}
 now=today.strftime('%Y-%m')
 if day<=old.get('day','') or day<=prior.get('day','') or now<=prior.get('month',''):
  print('No new eligible file',day,prior)
  return
 name='Offline_ttl_'+day+'.zip'
 base=source.rsplit('/',1)[0]+'/'
 path.write_text(json.dumps(dict(day=day,month=now))+'\n')
 publish([path],'Reserve one NLK survey for '+day)
 with tempfile.TemporaryDirectory() as tmp:
  file=tmp+'/offline.zip'
  sp.run(curl+['--max-time','60','--data-urlencode','name=개인(편히봄)','--data-urlencode','purpose=앱 개발','--data-urlencode','fileName='+name,base+'surveyData.do','-o','/dev/null','-w','survey HTTP %{http_code}\n'],check=True)
  sp.run(curl+['-L','--max-time','1300',base+'datasetdownload.do?fileName='+name,'-o',file,'-w','file HTTP %{http_code} bytes %{size_download}\n'],check=True)
  found=collect(file)
 print('Distinct ISBN',len(found),'check 9791192579504', '9791192579504' in found)
 if not max(500000,old.get('size',0)*.90)<=len(found)<=5000000:raise ValueError('Review coverage')
 b=encode(found)
 if len(b)>10000000:raise ValueError('Size')
 data=root/(day+'.bin.gz')
 data.write_bytes(b)
 meta=dict(version=1,day=day,source='국립중앙도서관 국가서지 LOD 오프라인 자료 · '+source,size=len(found),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
 latest.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
 print(meta)
 sp.run(['git','pull','--rebase','--autostash','origin','main'],check=True)
 publish([data,latest],'Publish offline ISBN membership from National Library of Korea '+day)
if __name__=='__main__':main()
