"""Only publish a derived ISBN membership index with explicit open terms on the source pages."""
from holdings import *
import subprocess
BASE='https://data4library.kr/'
def curl(*args):
 return subprocess.check_output(['curl','-fsS','--proto','=https','--max-time','125','--retry','2',*map(str,args)])
from urllib.parse import urlencode
from tempfile import TemporaryDirectory

def refresh():
 today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date()
 month=(today.replace(day=1)-datetime.timedelta(days=1)).isoformat()[:7]
 dst=Path('holdings')
 old=json.loads((dst/'latest.json').read_text()) if (dst/'latest.json').exists() else None
 if old and old['month']>=month:
  print('Already current',old['month']);return
 with TemporaryDirectory() as td:
  src=Path(td);jar=src/'cookies'
  page=curl('-c',jar,BASE+'openDataL').decode()
  token=re.search('name="_csrf" value="([^"]+)',page)[1]
  def post(path,**params):
   return curl('-b',jar,'-e',BASE+'openDataL','-H','X-Requested-With: XMLHttpRequest',BASE+path,'-d',urlencode(dict(_csrf=token,**params))).decode()
  result=post('openDataL/search',srchText='시흥',pageNo=1,pageSize=100,region='',dtl_region='',libType='',srchLib='')
  pairs=re.findall(r"""detailView\('(\d+)'\);">시흥시 ([가-힣]+)도서관""",result)
  print('Libraries:',sorted(n for _,n in pairs),flush=True)
  jobs={}
  for code,name in pairs:
   if name not in BR:continue
   html=post('openDataV',libcode=code,ppn=1,pageNo='',pageSize='')
   found=re.findall('시흥시 '+name+r"""도서관 장서 대출목록 \((\d{4})년 (\d{1,2})월\)(?:(?!l_c_tit).)*?data-url='(/comn/fileDownload[?]cn=\d+)'""",html,re.S)
   links=[u for y,m,u in found if y+'-'+m.zfill(2)==month]
   if len(links)!=1:raise ValueError('Waiting for '+name+' '+month)
   text=' '.join(re.sub('<[^>]+>',' ',html).split())
   print('License markers:',re.findall(r'(?:저작자표시|저작권|공공누리|이용허락|CC BY|출처표시).{0,110}',text)[:3])
   rights=re.search(r'이용허락조건.{0,180}',text)
   print(name,month,rights[0] if rights else 'No explicit license on detail page')
   if not rights or not re.search(r'저작자표시\s*\(BY\).*자유이용을 허락|공공누리\s*제?1유형',rights[0]):
    raise ValueError('License review needed. No files published.')
   if name in jobs:raise ValueError('Ambiguous library')
   jobs[name]=BASE+links[0][1:]
  if set(jobs)!=set(BR) or len(set(jobs.values()))!=len(BR):raise ValueError('Incomplete branches')
  for name,url in jobs.items():
   curl('-b',jar,'-e',BASE+'openDataV',url,'-o',src/(month+'_'+name+'.csv'))
  data=build(src,month,old)
  if any(data['counts'][i]<n*.90 for i,n in enumerate([68222,89034,145619,40653,65233,68183,101691,37182,41053,44903,54283,231746])):raise ValueError('Branch count drop')
  write(data,dst)
if __name__=='__main__':refresh()
