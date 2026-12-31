export const money = (value:string) => '$' + value.replace(/\B(?=(\d{3})+\.)/g,',')
export function sum(rows: {total:string}[]) {
  const cents = rows.reduce((n,w) => n + BigInt(w.total.replace('.','')), 0n)
  return money(String(cents / 100n) + '.' + String(cents % 100n).padStart(2,'0'))
}

// Bucket by the recorded draft event, not the earlier proposal time.
export function dailyDrafts(rows:{total:string,events:[string,number][]}[], days:number, utc:boolean, now=new Date()) {
  const day=(date:Date)=>utc?date.toISOString().slice(0,10):date.toDateString()
  const buckets=new Map<string,{date:Date,cents:bigint,count:number}>()
  for(let i=days-1;i>=0;i--){
    const date=new Date(now)
    if(utc)date.setUTCDate(date.getUTCDate()-i)
    else date.setDate(date.getDate()-i)
    buckets.set(day(date),{date,cents:0n,count:0})
  }
  for(const row of rows){
    const event=row.events.find(([stage])=>stage.endsWith('_DRAFT_CREATED'))
    if(!event)continue
    const bucket=buckets.get(day(new Date(event[1]*1000)))
    if(bucket){
      bucket.count++
      bucket.cents+=BigInt(row.total.replace('.',''))
    }
  }
  return [...buckets.values()]
}
