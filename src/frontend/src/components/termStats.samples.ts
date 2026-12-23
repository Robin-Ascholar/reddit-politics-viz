// 差异词偏好分级与筛选纯函数的手算核对样例。
// 运行：node src/frontend/src/components/termStats.samples.ts
import assert from 'node:assert/strict';
import {
  classifyPreference,
  selectTerms,
  selectA3Terms,
  type TermComparisonRecord,
  type A3TermRecord,
} from './termStats.ts';

// 生成结构完整的记录；纯函数只依赖 zScore，其余字段填固定值
function makeRecord(term: string, z: number): TermComparisonRecord {
  const group = {
    rawCount: 10,
    tokenTotal: 1000,
    per10k: 100,
    docFreq: 5,
    docTotal: 100,
    docRate: 0.05,
  };
  return {
    term,
    zScore: z,
    logOdds: z / 8,
    preferredGroup: 'neutral',
    liberal: { ...group },
    conservative: { ...group },
  };
}

// 1. classifyPreference：各阈值边界（含 2、3 两个临界点）
assert.equal(classifyPreference(4), 'strong-liberal');
assert.equal(classifyPreference(3), 'strong-liberal');
assert.equal(classifyPreference(2.5), 'liberal');
assert.equal(classifyPreference(2), 'liberal');
assert.equal(classifyPreference(1.99), 'neutral');
assert.equal(classifyPreference(0), 'neutral');
assert.equal(classifyPreference(-1.99), 'neutral');
assert.equal(classifyPreference(-2), 'conservative');
assert.equal(classifyPreference(-2.5), 'conservative');
assert.equal(classifyPreference(-3), 'strong-conservative');
assert.equal(classifyPreference(-4), 'strong-conservative');

// 2. selectTerms：筛选口径与按 |z| 降序
const records = [
  makeRecord('a', 1),
  makeRecord('b', -2.5),
  makeRecord('c', 4),
  makeRecord('d', -3.5),
  makeRecord('e', 2.2),
  makeRecord('f', 0.5),
];

const all = selectTerms(records, 'all');
assert.equal(all.length, 6);
assert.deepEqual(
  all.map((r) => r.term),
  ['c', 'd', 'b', 'e', 'a', 'f'],
);

// distinct：|z| ≥ 2
const distinct = selectTerms(records, 'distinct');
assert.deepEqual(
  distinct.map((r) => r.term),
  ['c', 'd', 'b', 'e'],
);

// strong：|z| ≥ 3
const strong = selectTerms(records, 'strong');
assert.deepEqual(
  strong.map((r) => r.term),
  ['c', 'd'],
);

// 3. 不修改原数组
assert.equal(records.length, 6);
assert.equal(records[0].term, 'a');

console.log('试算版断言通过 ✓');
console.log(
  `全部 ${all.length} 条，明显偏好 ${distinct.length} 条，强偏好 ${strong.length} 条`,
);

// ============================================================
// A3 正式版 selectA3Terms：三档探索筛选、排序与加权标记
// ============================================================
function makeA3Record(term: string, z: number, weighted: boolean): A3TermRecord {
  const g = { count: 10, docCount: 5, rate: 0.05 };
  return {
    term,
    wloMain: true,
    qBh: 0.01,
    zScore: z,
    delta: z / 10,
    ciLow: z / 10 - 0.1,
    ciHigh: z / 10 + 0.1,
    direction: z >= 0 ? 'liberal' : 'conservative',
    weighted,
    liberal: { ...g },
    conservative: { ...g },
  };
}

const a3records = [
  makeA3Record('a', 1, false),
  makeA3Record('b', -2.5, false),
  makeA3Record('c', 4, true),
  makeA3Record('d', -3.5, true),
  makeA3Record('e', 2.2, false),
];

const a3all = selectA3Terms(a3records, 'all');
assert.equal(a3all.length, 5);
assert.deepEqual(
  a3all.map((r) => r.term),
  ['c', 'd', 'b', 'e', 'a'],
);

// distinct：|z| ≥ 2
assert.deepEqual(
  selectA3Terms(a3records, 'distinct').map((r) => r.term),
  ['c', 'd', 'b', 'e'],
);

// strong：|z| ≥ 3
assert.deepEqual(
  selectA3Terms(a3records, 'strong').map((r) => r.term),
  ['c', 'd'],
);

// 加权标记保留：c、d 为 R3（weighted=true），其余自然口径
const cRow = a3all.find((r) => r.term === 'c');
const bRow = a3all.find((r) => r.term === 'b');
assert.ok(cRow);
assert.ok(bRow);
assert.equal(cRow.weighted, true);
assert.equal(cRow.wloMain, true);
assert.equal(bRow.weighted, false);

// 不修改原数组
assert.equal(a3records.length, 5);
assert.equal(a3records[0].term, 'a');

console.log('全部断言通过 ✓');
console.log('A3 正式版：自然/R3 三档筛选与排序正确，加权标记保留');
