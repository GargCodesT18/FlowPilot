export type Status = 'PROPOSED'|'APPROVED'|'EXECUTING'|'EXPIRED'|'MOCK_DRAFT_CREATED'|'PROVIDER_DRAFT_CREATED'|'REJECTED'|'UNKNOWN'|'FAILED'
export interface Account {
  demo:boolean
  provider:string
  actor:string
  tenant:string
  recipient:string|null
  until:number
  started:number
  activity:[string,number][]
}
interface Proposal {
  id:string
  proposal:string
  operation:string
  digest:string
  invoice:{customer_name:string,amount:string,currency:'USD',discount_percent:string,description:string|null}
  total:string
  status:Status
  created:number
  expires:number
  provider_id:string|null
}
export interface Workflow extends Proposal { cursor:string; events:[Status,number][] }
export interface Detail extends Proposal { history:Status[] }
