import {test} from 'node:test'
import assert from 'node:assert/strict'
import {sum,money} from '../dist/money.js'
test('empty drafts',()=>assert.equal(sum([]),'$0.00'))
test('exact cents',()=>assert.equal(sum([{total:'0.10'},{total:'0.20'}]),'$0.30'))
test('grouped dollars',()=>assert.equal(money('1000000.05'),'$1,000,000.05'))
