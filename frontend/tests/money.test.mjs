import {test} from 'node:test'
import assert from 'node:assert/strict'
import {sum,money} from '../dist/money.js'
test('empty drafts',()=>assert.equal(sum([]),'$0.00'))
test('exact cents',()=>assert.equal(sum([{total:'0.10'},{total:'0.20'}]),'$0.30'))
test('grouped dollars',()=>assert.equal(money('1000000.05'),'$1,000,000.05'))

import {dailyDrafts} from '../dist/money.js'
const now=new Date('2026-01-01T01:00:00Z')
const stamp=Number(now)/1000
test('UTC year boundary and exact cents',()=>{
  const rows=['0.10','0.20'].map(total=>({total,events:[['PROPOSED',stamp-86400],['MOCK_DRAFT_CREATED',stamp]]}))
  assert.deepEqual(dailyDrafts(rows,2,true,now).map(b=>b.cents),[0n,30n])
})
test('exclude unverified and older drafts',()=>{
  const rows=[{total:'1.00',events:[['UNKNOWN',stamp]]},{total:'2.00',events:[['PROVIDER_DRAFT_CREATED',stamp-86400]]}]
  assert.equal(dailyDrafts(rows,1,true,now)[0].count,0)
})
import {timing,duration,reason} from '../dist/timeline.js'
test('separate waiting for review from execution',()=>{
  const t=timing([['PROPOSED',1],['APPROVED',80],['EXECUTING',80],['MOCK_DRAFT_CREATED',82]])
  assert.equal(t.execution,'2s')
  assert.equal(t.slowest,1)
  assert.equal(t.elapsed,'1m 21s')
})
test('unknown and rejected do not imply execution success',()=>{
  assert.equal(timing([['PROPOSED',1],['REJECTED',1]]).execution,'No attempt')
  assert.equal(timing([['EXECUTING',1],['UNKNOWN',3],['PROVIDER_DRAFT_CREATED',90]]).execution,'Unconfirmed')
  assert.match(reason('FAILED',422),/HTTP 422/)
  assert.match(reason('UNKNOWN',null),/Reconcile/)
})
test('same second and reverse timestamps do not invent latency',()=>{
  assert.equal(duration(0),'Same second')
  assert.equal(duration(-1),'Clock order uncertain')
  assert.equal(timing([['PROPOSED',1]]).slowest,-1)
})
