// 社区互动手算核对样例。
// 在接口约定的 I001、I002 基础上，增加一条无证据的 I003，并把 I001 重复一次，
// 用于验证 interactionId 去重、方向分开计数与证据覆盖率。
// 运行：node src/frontend/src/components/interactionStats.samples.ts
import assert from 'node:assert/strict';
import {
  computeInteractionStats,
  type InteractionCommunity,
  type StatInteraction,
} from './interactionStats.ts';

const communities: InteractionCommunity[] = [
  { communityId: 'community_A', name: 'A', group: 'liberal' },
  { communityId: 'community_B', name: 'B', group: 'conservative' },
];

const documents = [
  { docId: 'D001' },
  { docId: 'D002' },
  { docId: 'D003' },
  { docId: 'D004' },
  { docId: 'D005' },
];

const interactions: StatInteraction[] = [
  {
    interactionId: 'I001',
    date: '2016-11-08',
    sourceCommunityId: 'community_A',
    targetCommunityId: 'community_B',
    type: 'reference',
    evidenceDocId: 'D001',
  },
  // 重复 I001：去重后应被忽略，不增加计数
  {
    interactionId: 'I001',
    date: '2016-11-08',
    sourceCommunityId: 'community_A',
    targetCommunityId: 'community_B',
    type: 'reference',
    evidenceDocId: 'D001',
  },
  {
    interactionId: 'I002',
    date: '2016-11-08',
    sourceCommunityId: 'community_B',
    targetCommunityId: 'community_A',
    type: 'reference',
    evidenceDocId: 'D003',
  },
  // 无文本证据
  {
    interactionId: 'I003',
    date: '2016-11-08',
    sourceCommunityId: 'community_A',
    targetCommunityId: 'community_B',
    type: 'reference',
    evidenceDocId: null,
  },
];

const result = computeInteractionStats(interactions, communities, documents);

// 矩阵社区
assert.deepEqual(result.communityIds.sort(), ['community_A', 'community_B']);

// 社区对 A=>B：去重后 I001、I003 共 2 条，证据 1 条，覆盖率 50%
const ab = result.pairs.find(
  (p) => p.sourceCommunityId === 'community_A' && p.targetCommunityId === 'community_B',
);
assert.ok(ab);
assert.equal(ab.count, 2);
assert.equal(ab.byType.reference, 2);
assert.equal(ab.evidenceCount, 1);
assert.equal(ab.evidenceCoverage, 50);
assert.deepEqual(ab.interactionIds.sort(), ['I001', 'I003']);

// 社区对 B=>A：仅 I002，覆盖率 100%
const ba = result.pairs.find(
  (p) => p.sourceCommunityId === 'community_B' && p.targetCommunityId === 'community_A',
);
assert.ok(ba);
assert.equal(ba.count, 1);
assert.equal(ba.evidenceCount, 1);
assert.equal(ba.evidenceCoverage, 100);

// 跨组方向分开
const lc = result.directions.find((d) => d.direction === 'liberal->conservative');
const cl = result.directions.find((d) => d.direction === 'conservative->liberal');
assert.ok(lc);
assert.equal(lc.count, 2);
assert.equal(lc.evidenceCoverage, 50);
assert.ok(cl);
assert.equal(cl.count, 1);
assert.equal(cl.evidenceCoverage, 100);

console.log('全部断言通过 ✓');
console.log('自由派→保守派：2 条，证据覆盖率 50%');
console.log('保守派→自由派：1 条，证据覆盖率 100%');
