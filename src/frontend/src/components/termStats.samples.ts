// 差异词手算核对样例（对应接口约定第 5 节的 4 条模拟评论）。
// 运行：node src/frontend/src/components/termStats.samples.ts
import assert from 'node:assert/strict';
import { computeTermComparison } from './termStats.ts';
import type { StatCommunity, StatDocument, StatTerm } from './termStats.ts';

const communities: StatCommunity[] = [
  { communityId: 'community_A', name: 'A', group: 'liberal' },
  { communityId: 'community_B', name: 'B', group: 'conservative' },
];

const documents: StatDocument[] = [
  { docId: 'D001', communityId: 'community_A', tokenCount: 4 }, // The economy looks terrible.
  { docId: 'D002', communityId: 'community_A', tokenCount: 4 }, // The economy looks great.
  { docId: 'D003', communityId: 'community_B', tokenCount: 4 }, // The economy was discussed.
  { docId: 'D004', communityId: 'community_B', tokenCount: 3 }, // Education is improving.
];

// 计词转小写、去句末标点、按空格分词后得到的词频
const terms: StatTerm[] = [
  { docId: 'D001', term: 'the', count: 1 },
  { docId: 'D001', term: 'economy', count: 1 },
  { docId: 'D001', term: 'looks', count: 1 },
  { docId: 'D001', term: 'terrible', count: 1 },
  { docId: 'D002', term: 'the', count: 1 },
  { docId: 'D002', term: 'economy', count: 1 },
  { docId: 'D002', term: 'looks', count: 1 },
  { docId: 'D002', term: 'great', count: 1 },
  { docId: 'D003', term: 'the', count: 1 },
  { docId: 'D003', term: 'economy', count: 1 },
  { docId: 'D003', term: 'was', count: 1 },
  { docId: 'D003', term: 'discussed', count: 1 },
  { docId: 'D004', term: 'education', count: 1 },
  { docId: 'D004', term: 'is', count: 1 },
  { docId: 'D004', term: 'improving', count: 1 },
];

const rows = computeTermComparison(documents, terms, communities);

// 1. 结果按差异绝对值降序
for (let i = 1; i < rows.length; i++) {
  assert.ok(rows[i - 1].diffAbs >= rows[i].diffAbs, '词表未按差异降序排列');
}

// 2. economy：甲组 2/8 = 2500；乙组 1/7 ≈ 1428.57
const economy = rows.find((r) => r.term === 'economy');
assert.ok(economy, '缺少 economy 行');
assert.equal(economy.liberal.rawCount, 2);
assert.equal(economy.liberal.tokenTotal, 8);
assert.equal(economy.liberal.per10k, 2500);
assert.equal(economy.conservative.rawCount, 1);
assert.equal(economy.conservative.tokenTotal, 7);
assert.ok(
  Math.abs((economy.conservative.per10k ?? 0) - 1428.5714) < 0.01,
  '保守派 economy 每万词频次应为约 1428.57',
);

// 3. 停用词 the/is/was 不应出现在结果中，economy 口径保持不变
for (const stop of ['the', 'is', 'was']) {
  assert.equal(
    rows.find((r) => r.term === stop),
    undefined,
    stop + ' 应作为停用词被过滤',
  );
}

console.log('全部断言通过 ✓');
console.log(
  `economy 自由派=${economy.liberal.per10k}，保守派=${(
    economy.conservative.per10k ?? 0
  ).toFixed(2)}，差值=${economy.diffAbs.toFixed(2)}`,
);
