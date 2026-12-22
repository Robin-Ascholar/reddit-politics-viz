// 差异词偏好分级与筛选纯函数的手算核对样例。
// 运行：node src/frontend/src/components/termStats.samples.ts
import assert from 'node:assert/strict';
import {
  classifyPreference,
  selectTerms,
  type TermComparisonRecord,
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

console.log('全部断言通过 ✓');
console.log(
  `全部 ${all.length} 条，明显偏好 ${distinct.length} 条，强偏好 ${strong.length} 条`,
);
