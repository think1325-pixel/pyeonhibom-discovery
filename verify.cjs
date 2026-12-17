(()=>{
 const month=m=>typeof m==='string'&&/^20\d\d-(0[1-9]|1[0-2])$/.test(m);
 const num=m=>Number(m.slice(0,4))*12+Number(m.slice(5));
 const count=n=>Number.isSafeInteger(n)&&n>=0;
 const label=s=>typeof s==='string'&&s.length<=220&&!/[\x00-\x1f<>]/.test(s);
 const valid=i=>/^97[89]\d{10}$/.test(i)&&[...i].reduce((a,c,j)=>a+Number(c)*(j%2?3:1),0)%10===0;
 globalThis.pbValidDiscovery=(d,minimum='2026-11')=>{
  try{
   const now=new Date(Date.now()+32400000);
   if(!month(d.month)||d.month<minimum||num(d.month)>=now.getUTCFullYear()*12+now.getUTCMonth()+1)return false;
   if(!Array.isArray(d.months)||d.months.length!==4||!d.months.every((m,i)=>month(m)&&num(m)===num(d.month)-3+i))return false;
   if(!Array.isArray(d.branches)||d.branches.length>40||!d.branches.every(n=>/^[가-힣]{1,15}$/.test(n))||!'군자 능곡 대야 매화 목감 배곧 소래빛 신천 월곶 장곡 정왕어린이 중앙'.split(' ').every(x=>d.branches.includes(x)))return false;
   const ids=new Set();
   return Array.isArray(d.groups)&&d.groups.length===6&&d.groups.every((g,j)=>Array.isArray(g)&&g.length>=3&&g.length<=60&&g.length%3===0&&g.every((r,k)=>{
    if(!Array.isArray(r)||!r.slice(0,7).every(label)||!valid(r[0])||!r[1]||ids.has(r[0])||!d.branches.includes(r[6]))return false;
    ids.add(r[0]);const a=r[7],b=r[8];
    if(j===0)return a===0&&/^\d{4}-\d{2}-\d{2}$/.test(b)&&month(b.slice(0,7))&&num(b.slice(0,7))<=num(d.month)-12;
    if(j===1)return Number(r[4])===Number(d.month.slice(0,4))-10;
    if(j===2)return r[5]==='468'[k%3];
    if(j===3)return [a,b].every(v=>Array.isArray(v)&&v.length===5&&d.branches.includes(v[0])&&v.slice(1).every(count)&&v[4]-v[3]===v[1])&&a[0]===r[6]&&a[0]!==b[0]&&a[1]>=2&&b[1]===0;
    if(j===4)return Array.isArray(a)&&a.length===3&&Array.isArray(b)&&b.length===4&&b.every(count)&&a.every((v,i)=>v===b[i+1]-b[i])&&a[0]>=1&&a[1]===0&&a[2]>a[0];
    return count(a)&&a<=2&&month(b);
   }));
  }catch{return false;}
 };
})();
if(!pbValidDiscovery(require('./discovery/v1.json')))throw Error('Invalid edition');
