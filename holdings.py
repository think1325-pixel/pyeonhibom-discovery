"""ISBN to library membership only. Source: National Library of Korea, https://data4library.kr/openDataL"""
import csv,datetime,json,re,os,sys,gzip,collections,hashlib
from pathlib import Path
BR='군자 능곡 대야 매화 목감 배곧 소래빛 신천 월곶 장곡 정왕어린이 중앙'.split()
def valid(i):
 return re.fullmatch('97[89][0-9]{10}',i) and sum(int(c)*(1+2*(j%2)) for j,c in enumerate(i))%10==0
def build(src,month,old=None):
 matches={};counts=[];raw=[]
 for k,name in enumerate(BR):
  f=src/(month+'_'+name+'.csv');present=set()
  with f.open(encoding='utf-8-sig',newline='') as fp:
   rows=csv.reader(fp,strict=True);h=next(rows)
   if h[5]!='ISBN' or h[10]!='도서권수':raise ValueError(name+' header')
   n=0
   for row in rows:
    n+=1
    if len(row)<13:raise ValueError(name+' short row')
    i=row[5].strip().replace('-','')
    if row[10].isdigit() and int(row[10])>0 and valid(i):present.add(i)
  print(name,n,len(present),flush=True)
  if len(present)<15000 or len(present)<n*0.55 or (old and len(present)<old['counts'][k]*0.9):raise ValueError(name+' incomplete')
  raw.append(n);counts.append(len(present))
  for i in present:matches[i]=matches.get(i,0)|(1<<k)
 if len(matches)<150000 or old and len(matches)<old['size']*.90:raise ValueError('size')
 return dict(version=1,month=month,branches=BR,counts=counts,size=len(matches),source='국립중앙도서관 도서관 정보나루 https://data4library.kr/openDataL',matches=matches)
def write(data,dst):
 dst.mkdir(parents=True,exist_ok=True)
 b=gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode(),compresslevel=6,mtime=0)
 index={k:v for k,v in data.items() if k!='matches'}
 index.update(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
 print(index)
 (dst/(data['month']+'.json.gz')).write_bytes(b)
 (dst/'latest.json').write_text(json.dumps(index,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
 write(build(Path(sys.argv[1]),sys.argv[2]),Path(sys.argv[3]))
