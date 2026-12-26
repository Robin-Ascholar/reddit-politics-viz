import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

import {
  RESIDUAL_TOPIC_CODES,
  buildDailySeries,
  buildTopicBars,
  getIncludedEvidence,
  getOtherCandidateEvidence,
  getUnclassifiedEvidence,
  getVisibleCrossPairs,
  selectDefaultCrossPair,
  summarizeCrossPair,
  summarizeDailyByTopic,
} from "../src/components/crossParticipationStats.ts";

const data = JSON.parse(
  await readFile(
    new URL("../public/data/cross_participation_2024.json", import.meta.url),
    "utf8",
  ),
);

const pairOf = (name) => data.pairs.find((p) => p.pair === name);

test("复核版 JSON：3 个社区纳入两党方向对照，18 个未分类，直接回复仍不可观测", () => {
  assert.equal(data.schema_version, 2);
  assert.equal(data.communities.length, 23);
  assert.equal(data.labels.democrats, "自由派方向");
  assert.equal(data.labels.conservative, "保守方向");
  assert.equal(data.labels.republican, "保守方向");
  assert.equal(data.labels.socialism, "左翼非两党");
  assert.equal(data.labels.progressive, "进步派候选");
  assert.equal(data.classification.included_count, 3);
  assert.equal(data.classification.candidate_count, 5);
  assert.equal(data.classification.unclassified_count, 18);
  assert.deepEqual(data.classification.included_communities, [
    "conservative",
    "democrats",
    "republican",
  ]);

  const included = getIncludedEvidence(data);
  assert.deepEqual(
    included.map((c) => [c.community, c.candidate, c.confidence]),
    [
      ["conservative", "保守方向", "中"],
      ["democrats", "自由派方向", "中"],
      ["republican", "保守方向", "高"],
    ],
  );
  assert.ok(included.every((c) => c.in_directional_comparison && c.review_status === "pending"));

  const other = getOtherCandidateEvidence(data);
  assert.deepEqual(
    other.map((c) => [c.community, c.candidate, c.confidence]),
    [
      ["socialism", "左翼非两党", "高"],
      ["progressive", "进步派候选", "低"],
    ],
  );
  assert.ok(other.every((c) => !c.in_directional_comparison));
  assert.equal(getUnclassifiedEvidence(data).length, 18);
  assert.ok(getUnclassifiedEvidence(data).every((c) => c.candidate === "未分类"));

  assert.equal(data.review.annotation_method, "ai_assisted_contextual_multilabel");
  assert.equal(data.review.independent_review, "pending");
  assert.equal(data.review.original_keyword_labels, null);
  assert.equal(data.direct_replies, null);
  assert.match(data.limitation, /父节点/);
  assert.match(data.limitation, /直接回复/);
});

test("方向对照只产生 2 个真实存在的组合，默认选达到支持门槛的一组", () => {
  assert.equal(data.pairs.length, 2);
  const visible = getVisibleCrossPairs(data);
  assert.deepEqual(
    visible.map((p) => [p.pair, p.shared_accounts, p.support]),
    [
      ["conservative--democrats", 17, "supported"],
      ["democrats--republican", 4, "low_support"],
    ],
  );
  assert.equal(selectDefaultCrossPair(data)?.pair, "conservative--democrats");
  assert.equal(selectDefaultCrossPair(null), null);
  assert.equal(data.unique_shared_accounts, 21);
  assert.equal(
    data.pairs.reduce((sum, p) => sum + p.shared_accounts, 0),
    data.unique_shared_accounts,
  );
});

test("逐条复核摘要：主题、多标签、标题同文与社区分侧消息量一致", () => {
  assert.equal(Object.keys(data.topic_taxonomy).length, 10);
  for (const code of ["E", "P", "I", "M", "S", "F", "J", "V", "O", "U"]) {
    assert.equal(typeof data.topic_taxonomy[code], "string");
    assert.equal(typeof data.topic_definitions[code], "string");
  }

  const p1 = pairOf("conservative--democrats");
  assert.equal(p1.messages, 140);
  assert.deepEqual(p1.topics, {
    E: 86, P: 19, I: 31, M: 32, S: 7, F: 1, J: 7, V: 14, O: 6, U: 4,
  });
  assert.equal(p1.multi_label_messages, 54);
  assert.equal(p1.title_matches, 8);
  assert.deepEqual(
    p1.by_community.map((c) => [c.community, c.messages, c.accounts]),
    [
      ["conservative", 43, 17],
      ["democrats", 97, 17],
    ],
  );

  const p2 = pairOf("democrats--republican");
  assert.equal(p2.messages, 33);
  assert.deepEqual(p2.topics, {
    E: 13, P: 4, I: 16, M: 7, S: 1, F: 2, J: 1, V: 5, O: 1, U: 1,
  });
  assert.equal(p2.multi_label_messages, 13);
  assert.equal(p2.title_matches, 7);
  assert.deepEqual(
    p2.by_community.map((c) => [c.community, c.messages, c.accounts]),
    [
      ["democrats", 22, 4],
      ["republican", 11, 4],
    ],
  );

  for (const pair of data.pairs) {
    assert.equal(
      pair.by_community.reduce((sum, c) => sum + c.messages, 0),
      pair.messages,
      pair.pair,
    );
    assert.deepEqual(summarizeDailyByTopic(pair), pair.topics, pair.pair);
    const topicSum = Object.values(pair.topics).reduce((a, b) => a + b, 0);
    assert.equal(
      pair.daily.reduce((sum, row) => sum + row.message_count, 0),
      topicSum,
      pair.pair,
    );
    assert.ok(topicSum >= pair.messages, pair.pair);
  }
});

test("多标签摘要：p1 主题命中 207 次、多标签 54 条、额外命中 67 次", () => {
  assert.deepEqual(summarizeCrossPair(pairOf("conservative--democrats")), {
    messages: 140,
    topicHits: 207,
    multiLabelMessages: 54,
    extraHits: 67,
    titleMatches: 8,
    residualMessages: 10,
  });
  assert.deepEqual(summarizeCrossPair(pairOf("democrats--republican")), {
    messages: 33,
    topicHits: 51,
    multiLabelMessages: 13,
    extraHits: 18,
    titleMatches: 7,
    residualMessages: 2,
  });
});

test("话题条形图：按命中数降序，O/U 兜底类别排最后并用灰色", () => {
  const bars = buildTopicBars(
    pairOf("conservative--democrats"),
    data.topic_taxonomy,
  );
  assert.equal(bars.length, 10);
  assert.deepEqual(bars.slice(0, 4).map((b) => [b.code, b.label, b.count]), [
    ["E", "选举与竞选", 86],
    ["M", "媒体与社区", 32],
    ["I", "意识形态与身份", 31],
    ["P", "政策与治理", 19],
  ]);
  assert.deepEqual(bars.slice(-2).map((b) => [b.code, b.count]), [
    ["O", 6],
    ["U", 4],
  ]);
  assert.ok(bars.slice(-2).every((b) => b.isResidual && RESIDUAL_TOPIC_CODES.has(b.code)));
  assert.equal(bars[0].color, "#5B8FF9");
  assert.equal(bars.find((b) => b.code === "O").color, "#9CA3AF");
  assert.ok(Math.abs(bars[0].share - 86 / 140) < 1e-12);
  for (let i = 1; i < bars.length - 2; i += 1) {
    assert.ok(bars[i - 1].count >= bars[i].count);
  }
});

test("按日堆叠：全社区合计等于 topics，分社区等于该侧主题命中", () => {
  const p1 = pairOf("conservative--democrats");
  const taxonomy = data.topic_taxonomy;
  const all = buildDailySeries(p1, "all", taxonomy);
  const sum = (series) =>
    series.series.reduce(
      (total, s) => total + s.data.reduce((a, b) => a + b, 0),
      0,
    );
  assert.equal(sum(all), 207);
  assert.deepEqual(all.series.slice(-2).map((s) => s.code), ["O", "U"]);
  for (const s of all.series) {
    assert.equal(s.data.length, all.dates.length);
    assert.equal(s.data.reduce((a, b) => a + b, 0), p1.topics[s.code]);
    assert.equal(s.label, taxonomy[s.code]);
  }

  // conservative 43 条消息 → 66 次主题命中；democrats 97 条 → 141 次。
  assert.equal(sum(buildDailySeries(p1, "a", taxonomy)), 66);
  assert.equal(sum(buildDailySeries(p1, "b", taxonomy)), 141);

  const p2 = pairOf("democrats--republican");
  assert.equal(sum(buildDailySeries(p2, "a", taxonomy)), 32);
  assert.equal(sum(buildDailySeries(p2, "b", taxonomy)), 19);

  assert.deepEqual(buildDailySeries({ ...p1, daily: [] }, "all", taxonomy), {
    dates: [],
    series: [],
  });
});

test("按日序列日期升序且同一天多社区会合并计数", () => {
  const taxonomy = data.topic_taxonomy;
  const all = buildDailySeries(
    pairOf("conservative--democrats"),
    "all",
    taxonomy,
  );
  assert.deepEqual(all.dates, [...all.dates].sort());
  assert.equal(new Set(all.dates).size, all.dates.length);

  // 2024-07-07 当天：保守派“其他/语境不足”与民主派多个代码的合并计数必须等于 daily 原始汇总。
  const p1 = pairOf("conservative--democrats");
  const rows = p1.daily.filter((r) => r.date === "2024-07-07");
  for (const s of all.series) {
    const idx = all.dates.indexOf("2024-07-07");
    const expected = rows
      .filter((r) => r.topic === s.code)
      .reduce((sum, r) => sum + r.message_count, 0);
    assert.equal(s.data[idx], expected, s.code);
  }
  assert.ok(rows.length > 0);

  const sideA = buildDailySeries(p1, "a", taxonomy);
  assert.ok(sideA.series.every((s) => s.data.every((v) => v >= 0)));
  // 只含 conservative 的 daily 行，不含 democrats。
  assert.equal(sideA.series.reduce((t, s) => t + s.data.reduce((a, b) => a + b, 0), 0), 66);
});
