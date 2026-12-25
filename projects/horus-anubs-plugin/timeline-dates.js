// HÓRUS synthetic timeline only. Calendar validation, not clinical inference.
// Accepted: YYYY-MM-DD, or ISO/RFC3339 timestamp with explicit Z/+HH:MM/-HH:MM,
// seconds mandatory, optional 1..9 fractional digits. No leap seconds, 24:00,
// ambiguous timezone-less times, locale dates, or unknown offset -00:00.
// Date-only sorts at midnight UTC as a convention, not an observed event time.
const DATE=/^(\d{4})-(\d{2})-(\d{2})(?:[Tt](\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?([Zz]|[+-]\d{2}:\d{2}))?$/;
function leap(y){return y%4===0&&(y%100!==0||y%400===0);}
export function dateOrder(value) {
  if(typeof value!=="string") return null;
  const m=DATE.exec(value);
  if(!m || m[0]!==value) return null;
  const [,ys,ms,ds,hs,mins,ss,frac,zone]=m;
  const y=Number(ys),month=Number(ms),day=Number(ds);
  const days=[31,leap(y)?29:28,31,30,31,30,31,31,30,31,30,31];
  if(month<1||month>12||day<1||day>days[month-1]) return null;
  const base=Date.parse(`${ys}-${ms}-${ds}T00:00:00Z`)/1000;
  if(!Number.isFinite(base)) return null;
  if(hs===undefined) return [base,0];
  const h=Number(hs),minute=Number(mins),sec=Number(ss);
  if(h>23||minute>59||sec>59) return null;
  let offset=0;
  if(zone.toUpperCase()!=="Z"){
    if(zone==="-00:00") return null;
    const oh=Number(zone.slice(1,3)),om=Number(zone.slice(4,6));
    if(oh>23||om>59) return null;
    offset=(oh*60+om)*(zone[0]==="+"?1:-1);
  }
  return [base+h*3600+minute*60+sec-offset*60,Number((frac||"").padEnd(9,"0"))];
}
export function normalizeTimeline(events){
  const decorated=events.map((event,i)=>({event,index:i,order:dateOrder(event.date)}));
  decorated.sort((a,b)=>{
    if(a.order===null||b.order===null){
      if(a.order===null&&b.order===null) return a.index-b.index;
      return a.order===null?1:-1;
    }
    return a.order[0]-b.order[0]||a.order[1]-b.order[1]||a.index-b.index;
  });
  return decorated.map(({event,index,order})=>({...event,id:`synthetic-${index+1}`,date_valid:order!==null}));
}
