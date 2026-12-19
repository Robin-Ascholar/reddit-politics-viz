// 情感分布手算核对样例。
// 复用接口约定的 4 条模拟评论（D001–D004），另加 1 条缺失标签的 D005 验证缺失计数。
// 运行：node src/frontend/src/components/sentimentStats.samples.ts
import assert from 'node:assert/strict';
import {
  computeSentimentDifferences,
  computeSentimentStats,
  type SentimentCommunity,
  type SentimentDocument,
} from './sentimentStats.ts';

const communities: SentimentCommunity[] = [
  { communityId: 'community_A', name: 'A', group: 'liberal' },
  { communityId: 'community_B', name: 'B', group: 'conservative' },
];

const documents: SentimentDocument[] = [
  { docId: 'D001', communityId: 'community_A', sentiment: 'negative' },
  { docId: 'D002', communityId: 'community_A', sentiment: 'positive' },
  { docId: 'D003', communityId: 'community_B', sentiment: 'neutral' },
  { docId: 'D004', communityId: 'community_B', sentiment: 'positive' },
  { docId: 'D005', communityId: 'community_A', sentiment: null },
];

const result = computeSentimentStats(documents, communities);

// 甲组：正 1、负 1、中 0，有效分母 2，缺失 1，占比各 50%
assert.equal(result.liberal.counts.positive, 1);
assert.equal(result.liberal.counts.neutral, 0);
assert.equal(result.liberal.counts.negative, 1);
assert.equal(result.liberal.validTotal, 2);
assert.equal(result.liberal.missing, 1);
assert.equal(result.liberal.percentages.positive, 50);
assert.equal(result.liberal.percentages.neutral, 0);
assert.equal(result.liberal.percentages.negative, 50);

// 乙组：正 1、中 1、负 0，有效分母 2，缺失 0
assert.equal(result.conservative.counts.positive, 1);
assert.equal(result.conservative.counts.neutral, 1);
assert.equal(result.conservative.counts.negative, 0);
assert.equal(result.conservative.validTotal, 2);
assert.equal(result.conservative.missing, 0);
assert.equal(result.conservative.percentages.positive, 50);
assert.equal(result.conservative.percentages.neutral, 50);
assert.equal(result.conservative.percentages.negative, 0);

// 情感差异（净分=正面占比−负面占比，差值=自由派−保守派，单位百分点）
const diff = computeSentimentDifferences(result);

// 自由派净分 50−50=0；保守派净分 50−0=50
assert.equal(diff.netScore.liberal, 0);
assert.equal(diff.netScore.conservative, 50);
// 正面占比差 50−50=0；负面占比差 50−0=50；净分差 0−50=−50
assert.equal(diff.positiveGap, 0);
assert.equal(diff.negativeGap, 50);
assert.equal(diff.netScoreGap, -50);

console.log('全部断言通过 ✓');
console.log(
  `自由派：正${result.liberal.percentages.positive}% / 中${result.liberal.percentages.neutral}% / 负${result.liberal.percentages.negative}%（缺失 ${result.liberal.missing} 条）`,
);
console.log(
  `保守派：正${result.conservative.percentages.positive}% / 中${result.conservative.percentages.neutral}% / 负${result.conservative.percentages.negative}%（缺失 ${result.conservative.missing} 条）`,
);
