"""Collect public monthly ranking CSV using the official public download form.
Never persist the anonymous session cookie or CSRF token. No API key or patron data."""
import argparse,csv,datetime as dt,hashlib,io,json,re,subprocess,tempfile,time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
BASE='https://data4library.kr'
FORM=BASE+'/loanDataL'
FILTERS=[('popular','', '전체'),('popular','0;6','영유아(0~5세), 유아(6~7세)'),('popular','a8;a10;a12','1,2학년(8~9세), 3,4학년(10~11세), 5,6학년(12~13세)'),('popular','a14;a17','중등(14~16세), 고등(17~19세)'),('popular','20','20대'),('popular','30','30대'),('popular','40','40대'),('popular','50','50대'),('popular','60','60세 이상'),('big','','전체')]
def key(kind,age):return kind+'_'+(age or 'all').replace(';','_')
class Form(HTMLParser):
 def __init__(self):super().__init__();self.active=False;self.fields={}
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='form' and a.get('id')=='search_form':self.active=True
  if self.active and tag=='input' and a.get('name') and a.get('type')!='checkbox':self.fields[a['name']]=a.get('value','')
 def handle_endtag(self,tag):
  if tag=='form':self.active=False
def req(url,jar,extra=(),timeout=100):
 # Use the documented public UI request only; never bypass an HTTP denial.
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'response';h=Path(td)/'headers'
  r=subprocess.run(['curl','-sS','--proto','=https','--max-time',str(timeout),'-b',str(jar),'-c',str(jar),'-D',str(h),'-o',str(p),'-w','%{http_code} %{time_total}','-e',FORM,*extra,url],capture_output=True,text=True)
  m=re.fullmatch(r'(\d{3}) (\d+\.\d+)',r.stdout.strip())
  status=int(m[1]) if m else 0;seconds=float(m[2]) if m else 0
  if r.returncode or status!=200:raise RuntimeError('HTTP '+str(status)+' after '+str(seconds)+'s')
  if not p.exists() or p.stat().st_size>1500000:raise RuntimeError('response size')
  return p.read_bytes(),seconds,h.read_text(errors='replace')
def previous_month(today=None):
 if today is None:today=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date()
 end=today.replace(day=1)-dt.timedelta(days=1);return end.replace(day=1).isoformat(),end.isoformat()
def collect(kind,age,start,end,jar,form):
 fields=dict(form)
 fields.update(age=age or 'A',bookdvsn='big' if kind=='big' else 'A',period='F',from_loandate=start,to_loandate=end,size='200',dvsn='csv')
 if any(fields.get(k)!='A' for k in ['gender','region','dtl_region','addcode1','kdc100','kdc10','downOpt']):raise ValueError('unexpected non-default form')
 body,t1,_=req(BASE+'/loanCreatefile?'+urlencode(fields),jar,('-H','X-Requested-With: XMLHttpRequest'))
 path=body.decode('ascii').strip()
 if not re.fullmatch(r'/home/biglib/data/open/temp/(\d{14})/BestLoanList_\1\.csv',path):raise ValueError('unrecognized public download response')
 data,t2,headers=req(BASE+'/loan/fileDownload?'+urlencode({'filePath':path}),jar,timeout=45)
 # Content and exact query metadata are validated by the separate parser before publication.
 return data,round(t1,2),round(t2,2)
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',default='evidence326/official');p.add_argument('--only',nargs='*');p.add_argument('--skip-existing',action='store_true');ns=p.parse_args()
 output=Path(ns.out);output.mkdir(parents=True,exist_ok=True);start,end=previous_month()
 with tempfile.TemporaryDirectory() as td:
  jar=Path(td)/'cookies';jar.touch()
  html,_,_=req(FORM,jar,timeout=30)
  parser=Form();parser.feed(html.decode('utf-8'));form=parser.fields
  if not form.get('_csrf') or len(form['_csrf'])>160 or form.get('size')!='200':raise RuntimeError('public form changed')
  for kind,age,label in FILTERS:
   k=key(kind,age);path=output/(k+'.csv')
   if ns.only and k not in ns.only:continue
   if ns.skip_existing and path.exists():continue
   try:
    body,t1,t2=collect(kind,age,start,end,jar,form)
    # Require evident CSV before writing. Exact structured validation happens later.
    text=body.decode('utf-8-sig')
    if not text.startswith('검색조건') or '대출건수' not in text:raise ValueError('not expected public CSV')
    path.write_bytes(body)
    print(k,'OK',t1,t2,len(body),hashlib.sha256(body).hexdigest(),flush=True)
    time.sleep(1)
   except Exception as e:
    print(k,'FAIL',type(e).__name__,str(e)[:130],flush=True)
    if 'HTTP 403' in str(e) or 'HTTP 429' in str(e):break
if __name__=='__main__':main()
