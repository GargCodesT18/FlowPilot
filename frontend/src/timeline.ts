import type {Workflow,Status} from './types.js'

export function duration(seconds:number){
  if(seconds<0)return 'Clock order uncertain'
  if(seconds===0)return 'Same second'
  const minutes=Math.floor(seconds/60)
  if(minutes>=60)return Math.floor(minutes/60)+'h '+minutes%60+'m'
  return minutes?minutes+'m '+seconds%60+'s':seconds+'s'
}

// Deltas use persisted second-resolution timestamps. No wall-clock estimates.
export function timing(events:Workflow['events']){
  const gaps=events.map(([,at],i)=>i?at-events[i-1][1]:0)
  const longest=Math.max(...gaps)
  const executing=events.findIndex(([state])=>state==='EXECUTING')
  const next=events[executing+1]
  return {
    gaps,
    slowest:longest>0?gaps.indexOf(longest):-1,
    execution:executing<0?'No attempt':!next?'Open':
      next[0]==='UNKNOWN'?'Unconfirmed':duration(gaps[executing+1]),
    elapsed:events.length<2?'One event':duration(events.at(-1)![1]-events[0][1])
  }
}

export function reason(state:Status,code:number|null){
  const http=code?' · HTTP '+code:''
  switch(state){
    case 'PROPOSED':return 'Submitted for human review'
    case 'APPROVED':return 'Reviewer approved the bound proposal'
    case 'EXECUTING':return 'Execution claimed once'
    case 'REJECTED':return 'Reviewer declined the proposal'
    case 'EXPIRED':return 'Approval window closed'
    case 'FAILED':return 'Draft creation failed'+http+(code?'':' · No provider reason recorded')
    case 'UNKNOWN':return 'Outcome uncertain · Reconcile before any retry'+http
    default:return 'Draft recorded · No payment inferred'+http
  }
}
