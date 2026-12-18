"""Public monthly rankings only. Keeps a separately validated previous month for each filter."""
from pathlib import Path
from urllib.parse import urlsplit
import argparse,calendar,concurrent.futures as cf,csv,datetime as dt,hashlib,io,json,re,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from collect import FILTERS,key,previous_month
HERE=Path(__file__).resolve().parent
CATEGORY={f'monthly:{k}|{a}':(k,a,label) for k,a,label in FILTERS}
BASE='https://data4library.kr'
BIG='https://modu-library-ai-2027.netlify.app/.netlify/functions/curation-books?kind=big'
KY='https://contents.kyobobook.co.kr/sih/fit-in/200x0/pdt/'
BAD_HASH='8ee860c56b42c6d070d9861872113da63cf8dc4887b55aeaf8664df66e9434ef'
def now():return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
def isbn(v):return isinstance(v,str) and bool(re.fullmatch(r'97[89]\d{10}',v)) and sum(int(n)*(1+2*(i%2)) for i,n in enumerate(v))%10==0
def norm(v):return re.sub(r'\s+','',v)
def text(v,n):
 if not isinstance(v,str) or not v.strip() and n==500 or len(v)>n or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]',v):raise ValueError('invalid text')
 return v.strip()
def count(v):
 if not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)',str(v)):raise ValueError('loan count')
 n=int(str(v).replace(',',''))
 if not 0<n<10**12:raise ValueError('loan count')
 return n
def strictrows(rows,competition):
 if len(rows)!=20:raise ValueError('20 books required')
 seen=set();prev_rank=0;prev_loans=None
 for i,r in enumerate(rows,1):
  if not isbn(r['isbn']) or r['isbn'] in seen:raise ValueError('ISBN')
  seen.add(r['isbn']);text(r['title'],500);text(r['author'],500);text(r['publisher'],300)
  n=count(r['loans'])
  if not isinstance(r['rank'],int) or isinstance(r['rank'],bool):raise ValueError('rank type')
  if competition:
   expected=prev_rank if n==prev_loans else i
   if r['rank']!=expected or prev_loans is not None and n>prev_loans:raise ValueError('competition ranking / order')
  elif r['rank']<=prev_rank or not 1<=r['rank']<=10000 or prev_loans is not None and n>prev_loans:raise ValueError('API rank order')
  prev_rank=r['rank'];prev_loans=n
def dataset(kind,age,start,end,source,rows,raw):
 strictrows(rows,True)
 return {'ok':True,'schema':1,'id':f'monthly:{kind}|{age}','source':source,'sourceUrl':BASE+('/loanDataL' if source=='data4library-download' else '/api/loanItemSrch'),'filter':{'kind':kind,'age':age,**({'division':'big'} if kind=='big' else {})},'start':start,'end':end,'fetchedAt':now(),'status':'last-complete-month','requestedCount':20,'coverage':'requested-count-received','sourceSha256':hashlib.sha256(raw).hexdigest(),'books':rows}
def parse_csv(raw,kind,age,start,end):
 if kind!='popular':raise ValueError('division not echoed in public CSV; use confirmed XML')
 rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline='')))
 if rows[0]!=['검색조건']:raise ValueError('missing query metadata')
 head=next(i for i,row in enumerate(rows) if 'ISBN' in row and '대출건수' in row)
 meta={r[0]:','.join(r[1:]) for r in rows[1:head] if len(r)>=2}
 label=CATEGORY[f'monthly:{kind}|{age}'][2]
 if meta.get('대출기간')!=start+' ~ '+end or norm(meta.get('연령',''))!=norm(label):raise ValueError('filter or period mismatch')
 for k in ['성별','지역','ISBN 부가기호','주제']:
  if meta.get(k)!='전체':raise ValueError('unexpected filter '+k)
 attribution=','.join(x for r in rows[:head] for x in r)
 if '제공기관 : 국립중앙도서관' not in attribution or '저작자표시(BY)' not in attribution:raise ValueError('attribution missing')
 expected=['순위','서명','저자','출판사','출판년도','권','ISBN','ISBN부가기호','KDC','대출건수']
 if rows[head][:10]!=expected:raise ValueError('CSV schema')
 result=[]
 for r in rows[head+1:head+21]:
  if len(r)<10:raise ValueError('short row')
  result.append({'rank':int(r[0]),'title':text(r[1],500),'author':r[2].strip(),'publisher':r[3].strip(),'isbn':r[6].strip(),'loans':str(count(r[9])),'cover':'','coverStatus':'unavailable'})
 return dataset(kind,age,start,end,'data4library-download',result,raw)
def allowed_cover(url,code):
 if not isinstance(url,str) or len(url)>600 or re.search(r'[\x00-\x20\x7f]',url):return ''
 try:
  u=urlsplit(url)
  if u.scheme not in ('http','https') or u.username or u.password or u.port or u.fragment:return ''
  if u.hostname=='contents.kyobobook.co.kr':return KY+code+'.jpg' if url==KY+code+'.jpg' else ''
  if u.hostname=='image.aladin.co.kr' and re.fullmatch(r'/product/[^?#]+\.(?:jpe?g|png|webp)',u.path,re.I) or u.hostname=='bookthumb-phinf.pstatic.net' and re.fullmatch(r'/cover/[^?#]+\.(?:jpe?g|png|webp)',u.path,re.I):return 'https://'+u.netloc+u.path+('?' + u.query if u.query else '')
 except ValueError:pass
 return ''
def parse_big(raw,start,end):
 if len(raw)>500000 or re.search(br'<!DOCTYPE|<!ENTITY',raw,re.I):raise ValueError('unsafe XML')
 x=ET.fromstring(raw);r=x.find('request')
 if x.tag!='response' or r is None or x.find('error') is not None or r.findtext('book_dvsn')!='big' or r.findtext('startDt')!=start or r.findtext('endDt')!=end or any(r.find(t) is not None for t in ['age','gender','region','kdc','addCode','dtl_region','dtl_kdc']):raise ValueError('wrong big filter/date')
 if r.findtext('pageNo')!='1' or r.findtext('pageSize')!='20':raise ValueError('wrong page')
 rows=[]
 for d in x.findall('docs/doc'):
  b={'rank':int(d.findtext('ranking','')),'title':d.findtext('bookname','').strip(),'author':d.findtext('authors','').strip(),'publisher':d.findtext('publisher','').strip(),'isbn':d.findtext('isbn13','').strip(),'loans':str(count(d.findtext('loan_count','')))}
  u=allowed_cover(d.findtext('bookImageURL',''),b['isbn'])
  b.update(cover=u,coverStatus='provider-address' if u else 'unavailable');rows.append(b)
 # Official API also sometimes uses competition ranks. Preserve ties exactly when verified.
 return dataset('big','',start,end,'data4library-api',rows,raw)
def validate(d,ident):
 kind,age,_=CATEGORY[ident]
 assert d['id']==ident and d['schema']==1 and d['ok'] is True and d['filter']=={'kind':kind,'age':age,**({'division':'big'} if kind=='big' else {})}
 assert d['source']==('data4library-api' if kind=='big' else 'data4library-download')
 assert d['sourceUrl']==BASE+('/api/loanItemSrch' if kind=='big' else '/loanDataL')
 y,m=map(int,d['start'][:7].split('-'));assert d['start']==f'{y:04d}-{m:02d}-01' and d['end']==f'{y:04d}-{m:02d}-{calendar.monthrange(y,m)[1]:02d}'
 capture=dt.datetime.fromisoformat(d['fetchedAt'].replace('Z','+00:00'))
 assert capture<=dt.datetime.now(dt.timezone.utc) and d['end']==previous_month(capture.astimezone(dt.timezone(dt.timedelta(hours=9))).date())[1]
 assert d['status']=='last-complete-month' and d['requestedCount']==20 and d['coverage']=='requested-count-received' and re.fullmatch('[0-9a-f]{64}',d['sourceSha256'])
 strictrows(d['books'],True)
 for b in d['books']:
  assert b['coverStatus'] in ('unavailable','recent-probe','older-probe','provider-address')
  assert not b['cover'] or allowed_cover(b['cover'],b['isbn'])==b['cover']
  assert bool(b['cover'])==(b['coverStatus']!='unavailable')
def load(path):
 if not path.exists():return {}
 d=json.loads(path.read_text())
 assert d['schema']==1 and d['kind']=='public-monthly-rankings' and isinstance(d['datasets'],dict)
 assert set(d['datasets'])<=set(CATEGORY)
 for k,v in d['datasets'].items():validate(v,k)
 return d['datasets']
def cover_probe(code,cachedirs):
 from PIL import Image
 try:
  p=next((Path(x)/(code+'.jpg') for x in cachedirs if (Path(x)/(code+'.jpg')).is_file()),None)
  if p:raw=p.read_bytes()
  else:
   r=subprocess.run(['curl','-fsS','--proto','=https','--max-filesize','500000','--max-time','9',KY+code+'.jpg'],capture_output=True,timeout=12)
   if r.returncode:return code,''
   raw=r.stdout
  digest=hashlib.sha256(raw).hexdigest()
  if digest==BAD_HASH:return code,''
  with Image.open(io.BytesIO(raw)) as im:
   if im.format!='JPEG' or not(100<=im.width<=450 and 100<=im.height<=800):return code,''
   im.load()
  return code,digest
 except Exception:return code,''
def add_covers(incoming,old,cachedirs,probe=True):
 known={b['isbn']:b['cover'] for d in old.values() for b in d['books'] if b['cover'] and allowed_cover(b['cover'],b['isbn'])==b['cover']}
 rows=[b for d in incoming.values() for b in d['books']]
 # Prefer the exact previously checked address or an official provider address.
 known.update({b['isbn']:b['cover'] for b in rows if b['cover']})
 missing=sorted({b['isbn'] for b in rows if b['isbn'] not in known})
 confirmed={}
 if probe and missing:
  with cf.ThreadPoolExecutor(max_workers=4) as pool:
   found=list(pool.map(lambda c:cover_probe(c,cachedirs),missing))
  freq={}
  for _,digest in found:
   if digest:freq[digest]=freq.get(digest,0)+1
  confirmed={code:KY+code+'.jpg' for code,digest in found if digest and freq[digest]==1}
 for b in rows:
  if b['cover']:continue
  if b['isbn'] in confirmed:b.update(cover=confirmed[b['isbn']],coverStatus='recent-probe')
  elif b['isbn'] in known:b.update(cover=known[b['isbn']],coverStatus='older-probe')
 print('cover addresses',sum(bool(b['cover']) for b in rows),'of',len(rows),'new probe matches',len(confirmed),flush=True)
def fetch_big(path):
 # Fixed anonymous existing relay. No keys, no repeated retry on failure.
 r=subprocess.run(['curl','-fsS','--proto','=https','--max-time','30','--max-filesize','500000',BIG],capture_output=True,timeout=35)
 if r.returncode:raise ValueError('big relay failed')
 path.write_bytes(r.stdout)
def run():
 ap=argparse.ArgumentParser()
 ap.add_argument('--out',default=str(HERE/'v1.json'));ap.add_argument('--csv-dir');ap.add_argument('--big-xml');ap.add_argument('--refresh',action='store_true');ap.add_argument('--no-probe',action='store_true');ap.add_argument('--cache',nargs='*',default=[])
 args=ap.parse_args();out=Path(args.out);old=load(out);start,end=previous_month()
 if args.refresh and len(old)==len(CATEGORY) and all(d['end']==end for d in old.values()):
  print('All ten filters already current. No network requests.');return
 with tempfile.TemporaryDirectory() as tmp:
  temp=Path(tmp);csv_dir=Path(args.csv_dir) if args.csv_dir else temp
  if args.refresh:
   missing=[key(k,a) for ident,(k,a,_) in CATEGORY.items() if k=='popular' and old.get(ident,{}).get('end')!=end]
   if missing:subprocess.run([sys.executable,str(HERE/'collect.py'),'--out',str(csv_dir),'--only',*missing],check=False)
  incoming={}
  for ident,(kind,age,_) in CATEGORY.items():
   if args.refresh and old.get(ident,{}).get('end')==end:continue
   try:
    if kind=='big':
     p=Path(args.big_xml) if args.big_xml else temp/'big.xml'
     if args.refresh and not args.big_xml:fetch_big(p)
     d=parse_big(p.read_bytes(),start,end)
    else:
     p=csv_dir/(key(kind,age)+'.csv');d=parse_csv(p.read_bytes(),kind,age,start,end)
    validate(d,ident);incoming[ident]=d;print(ident,'accepted',len(d['books']),d['sourceSha256'],flush=True)
   except (OSError,ValueError,AssertionError,KeyError,ET.ParseError,subprocess.SubprocessError) as e:print(ident,'retained or missing:',type(e).__name__,str(e)[:80],flush=True)
  if not incoming:
   print('No validated new data; keeping existing file.');return
  add_covers(incoming,old,args.cache,not args.no_probe)
  result={**old,**incoming}
  for ident,d in result.items():validate(d,ident)
  out.parent.mkdir(parents=True,exist_ok=True)
  tmpfile=out.with_suffix('.tmp');tmpfile.write_text(json.dumps({'schema':1,'kind':'public-monthly-rankings','datasets':result},ensure_ascii=False,separators=(',',':'))+'\n');tmpfile.replace(out)
  print('published candidates',len(result),'of',len(CATEGORY),'complete filters',flush=True)
if __name__=='__main__':run()
