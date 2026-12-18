"""Siheung monthly editorial build. Python 3.10+, curl. No patron data."""
from pathlib import Path
import subprocess as sp, re, csv, json, tempfile, concurrent.futures as cf, os, sys, datetime, collections
from urllib.parse import urlencode
ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'cache'
BASE='https://data4library.kr/'
def curl(*args):
 return sp.check_output(['curl','-fsS','--max-time','125','--retry','2',*map(str,args)])
def fetch():
 CACHE.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory() as td:
  jar=Path(td)/'cookies'
  page=curl('-c',jar,BASE+'openDataL').decode()
  token=re.search('name="_csrf" value="([^"]+)',page)[1]
  def post(path,**params):
   return curl('-b',jar,'-e',BASE+'openDataL','-H','X-Requested-With: XMLHttpRequest',BASE+path,'-d',urlencode(dict(_csrf=token,**params))).decode()
  search=post('openDataL/search',srchText='시흥',pageNo=1,pageSize=100,region='',dtl_region='',libType='',srchLib='')
  pairs=re.findall(r"""detailView\('(\d+)'\);">시흥시 ([가-힣]+)도서관""",search)
  required=set('군자 능곡 대야 매화 목감 배곧 소래빛 신천 월곶 장곡 정왕어린이 중앙'.split())
  assert required.issubset({n for c,n in pairs})
  def links(pair):
   code,name=pair
   html=post('openDataV',libcode=code,ppn=1,pageNo='',pageSize='')
   matches=re.findall('시흥시 '+name+r"""도서관 장서 대출목록 \((\d{4})년 (\d{1,2})월\)(?:(?!l_c_tit).)*?data-url='(/comn/fileDownload[?]cn=\d+)'""",html,re.S)
   if len(matches)<4:raise ValueError(name+' missing history')
   return name,{y+'-'+m.zfill(2):BASE+p[1:] for y,m,p in matches[:4]}
  def download(job):
   name,month,url=job
   f=CACHE/(month+'_'+name+'.csv')
   if f.exists() and f.with_suffix('.url').read_text()==url:return
   tmp=f.with_suffix('.tmp')
   curl('-b',jar,'-e',BASE+'openDataV',url,'-o',tmp)
   with tmp.open(encoding='utf-8-sig') as fp:
    if '대출건수' not in fp.readline() or tmp.stat().st_size<100000:raise ValueError(str(f))
   tmp.replace(f);f.with_suffix('.url').write_text(url)
   print(month,name,flush=True)
  with cf.ThreadPoolExecutor(3) as pool:
   src=dict(pool.map(links,pairs))
   months=sorted(next(iter(src.values())))
   if any(sorted(a)!=months for a in src.values()):raise ValueError('Different reporting dates')
   def index(m):return int(m[:4])*12+int(m[-2:])
   assert index(months[-1])-index(months[0])==3
   jobs=[(n,m,src[n][m]) for n in src for m in months[::-1]]
   list(pool.map(download,jobs))
   (CACHE/'source.json').write_text(json.dumps(src,ensure_ascii=False),encoding='utf8')
def read(f,latest=False):
 counts={};meta={};length=0
 with f.open(encoding='utf-8-sig',newline='') as fp:
  it=csv.reader(fp);head=next(it)
  if head[10:13]!=['도서권수','대출건수','등록일자']:raise ValueError(f)
  for x in it:
   length+=1
   if len(x)<13:raise ValueError(f)
   i=x[5].strip().replace('-','')
   if len(i)!=13 or not i.isascii() or not i.isdigit():continue
   if i in counts or not x[11].isdigit() or not x[10].isdigit() or int(x[10])<1:
    counts[i]=None;meta.pop(i,None);continue
   counts[i]=(int(x[11]),int(x[10]),x[12])
   if latest:meta[i]=[i,x[1],x[2],x[3],x[4],x[9][:1],x[8]]
 if length<1000:raise ValueError(f)
 return counts,meta,length
def okay(r):
 i,t,a,p,y,k,vol=r
 return (i.startswith(('978','979')) and 2<=len(t)<=32 and a and len(a)<=36 and
  re.fullmatch('20[012]\\d',y) and k in ['4','6','8'] and not re.search(r'큰글|큰 글|세트|[0-9]$|\[|DVD|오디오|수험|시리즈|합본|\|',t) and
  sum(int(n)*(1+2*(j%2)) for j,n in enumerate(i))%10==0)
import hashlib,io,functools
from PIL import Image
seen_covers={}
@functools.lru_cache(None)
def available(isbn):
 if not re.fullmatch('97[89][0-9]{10}',isbn):return False
 try:
  url='https://contents.kyobobook.co.kr/sih/fit-in/200x0/pdt/'+isbn+'.jpg'
  local=Path(os.environ.get('TEST_COVERS',''))/(isbn+'.jpg')
  if 'TEST_COVERS' in os.environ and local.is_file():raw=local.read_bytes()
  else:
   raw=sp.check_output(['curl','-fsS','--max-filesize','500000','--max-time','10','--retry','1',url],timeout=25)
   if 'TEST_COVERS' in os.environ:local.write_bytes(raw)
  digest=hashlib.sha256(raw).hexdigest()
  if digest=='8ee860c56b42c6d070d9861872113da63cf8dc4887b55aeaf8664df66e9434ef' or digest in seen_covers:return False
  with Image.open(io.BytesIO(raw)) as im:
   if im.format!='JPEG' or not (100<=im.width<=450 and 100<=im.height<=800):return False
   im.load()
  seen_covers[digest]=isbn
  return True
 except (OSError,sp.SubprocessError,ValueError):return False

def peer_use(records,month,branches):
 """One other lending branch per ISBN. Cumulative totals, never monthly changes."""
 wanted={r[0]:r for r in records}; result={}
 for branch in sorted(branches):
  found={}
  with (CACHE/(month+'_'+branch+'.csv')).open(encoding='utf-8-sig',newline='') as fp:
   it=csv.reader(fp)
   if next(it)[10:13]!=['도서권수','대출건수','등록일자']:raise ValueError('Unexpected columns')
   for x in it:
    i=x[5].strip().replace('-','')
    if i not in wanted:continue
    if i in found:
     found[i]=None
     continue
    found[i]=x
  for i,x in found.items():
   r=wanted[i]
   if x is None or r[6]==branch:continue
   if not x[10].isdigit() or int(x[10])<1 or not x[11].isdigit():continue
   title=x[1]+(' · '+x[8] if x[8] and len(x[8])<14 else '')
   if title.strip()!=r[1].strip():continue
   n=int(x[11])
   if 0<n<=1000000 and n>result.get(i,['',0])[1]:result[i]=[branch,n]
 return result

def build():
 src=json.loads((CACHE/'source.json').read_text(encoding='utf8'))
 staff=json.loads((ROOT/'staff.json').read_text(encoding='utf8'))
 months=sorted(next(iter(src.values())))
 end=months[-1]; year=int(end[:4])
 import calendar,random,itertools
 cutoff=f'{year-1}-{end[-2:]}-{calendar.monthrange(year-1,int(end[-2:]))[1]:02d}'
 rng=random.Random(end)
 sets=[[] for _ in range(6)]; volumes={}; totals={}
 for idx,n in enumerate(sorted(src)):
  print('processing',n,flush=True)
  old=[]
  for m in months:
   counts,meta,num=read(CACHE/(m+'_'+n+'.csv'),m==end)
   totals[m+n]=num
   if m!=end:old.append(counts)
  if min(totals[m+n] for m in months)<max(totals[m+n] for m in months)*.8:raise ValueError('incomplete '+n)
  local=[[] for _ in sets]
  for i,r in meta.items():
   v=counts[i];loans,copies,date=v
   vol=r.pop()
   if vol and len(vol)<14:r[1]+=' · '+vol
   if i in staff and re.sub(r'\W','',staff[i][0])==re.sub(r'\W','',r[1]) and loans<=2:
    local[5].append(r+[n,loans,staff[i][3],date])
   if not okay(r+[vol]) or not re.fullmatch(r'20\d\d-\d\d-\d\d',date):continue
   if loans==0 and date<=cutoff and int(r[4])>=2015:local[0].append(r+[n,loans,date])
   if int(r[4])==year-10:local[1].append(r+[n])
   if r[5]=='468'[idx%3] and int(r[4])>=year-4:local[2].append(r+[n])
   series=[a.get(i) for a in old]+[v]
   if not all(z and z[1:]==v[1:] for z in series):continue
   dif=[b[0]-a[0] for a,b in zip(series,series[1:])]
   if min(dif)<0:continue
   if dif[0]>=1 and dif[1]==0 and dif[2]>=2 and dif[2]>dif[0]:
    local[4].append(r+[n,dif,[z[0] for z in series]])
   if dif[-1]==0 or dif[-1]>=2:
    volumes.setdefault(i,[]).append((n,dif[-1],copies,series[-2][0],loans))
  for j in (0,1,2,4,5):
   rng.shuffle(local[j])
   if j==4:local[j].sort(key=lambda v:-v[7][-1])
   if j==5:local[j].sort(key=lambda v:v[7])
   sets[j].append(local[j][:70])
  del old,counts,meta
 eligible={}
 for i,vs in volumes.items():
  if len(vs)<2:continue
  best=max(vs,key=lambda z:z[1]);least=min(vs,key=lambda z:z[1])
  if best[1]>=2 and least[1]==0:eligible[i]=(best,least)
 del volumes
 for n in sorted(src):
  candidates={i:v for i,v in eligible.items() if v[0][0]==n}
  group=[]
  if candidates:
   with (CACHE/(end+'_'+n+'.csv')).open(encoding='utf-8-sig',newline='') as fp:
    for x in csv.reader(fp):
     i=x[5].strip().replace('-','')
     if i in candidates:group.append([i,x[1]+(' · '+x[8] if x[8] and len(x[8])<14 else ''),x[2],x[3],x[4],x[9][:1],n,*candidates[i]])
  group.sort(key=lambda v:-v[7][1]);sets[3].append(group[:50])
 titles=set();used=set();result=[[] for _ in sets]
 for j in [5,4,3,0,1,2]:
  for group in sets[j]:
   for r in group:
    if r[0] not in used and r[1] not in titles and available(r[0]):
     result[j].append(r);used.add(r[0]);titles.add(r[1]);break
  for r in sorted((r for g in itertools.zip_longest(*sets[j]) for r in g if r) if j!=5 else (r for g in sets[j] for r in g),key=lambda v:v[7] if j==5 else 0):
   if len(result[j])>=(12 if j==5 else 24):break
   if r[0] not in used and r[1] not in titles and (j!=2 or r[5]=='468'[len(result[j])%3]):
    if j!=5 and sum(x[6]==r[6] for x in result[j])>=2:continue
    if not available(r[0]):continue
    result[j].append(r);used.add(r[0]);titles.add(r[1])
  result[j]=result[j][:len(result[j])//3*3]
  print(j,len(result[j]),flush=True)
  if not result[j]:raise ValueError('no matches')
 if len({r[6] for r in result[0]})!=len(src):raise ValueError('coverage')
 return dict(month=end,months=months,groups=result,branches=sorted(src),rows=totals,peerUse=peer_use(result[0],end,src))

def publish(data):
 target=ROOT/'discovery'/'v1.json'
 old=json.loads(target.read_text(encoding='utf8')) if target.exists() else None
 if old and old['month']>=data['month']:raise ValueError("Not newer than published edition")
 if len(data['groups'])!=6 or any(not g or len(g)%3 for g in data['groups']):raise ValueError("Incomplete edition")
 if sum(map(len,data['groups']))<90:raise ValueError('Too few confirmed titles')
 temp=target.with_suffix('.tmp')
 temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 temp.replace(target)

def main():
 from datetime import datetime,timedelta,timezone
 now=datetime.now(timezone(timedelta(hours=9))).date()
 month=(now.replace(day=1)-timedelta(days=1)).isoformat()[:7]
 path=ROOT/'discovery'/'v1.json'
 if path.exists() and json.loads(path.read_text(encoding='utf8'))['month']>=month:
  print('Already current');return
 fetch()
 sources=json.loads((CACHE/'source.json').read_text(encoding='utf8'))
 if any(max(v)!=month for v in sources.values()):raise ValueError('Waiting for source month '+month)
 publish(build())

if __name__=='__main__':main()
