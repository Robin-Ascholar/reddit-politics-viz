import type { Dataset } from "./types/data";

export const topics = [
  "economy",
  "education",
  "health",
  "climate",
  "housing",
  "jobs",
];

export const peaks = [18, 43];

export const day = (i: number) =>
  new Date(Date.UTC(2016, 9, 1 + i))
    .toISOString()
    .slice(0, 10);

export function demo(): Dataset {
  let seed = 42;

  // 固定种子的伪随机数生成器
  function pick(n: number) {
    seed =
      (Math.imul(seed, 1664525) + 1013904223) >>> 0;

    return Math.floor(
      (seed / 4294967296) * n,
    );
  }

  // 两个群体，各三个模拟社区
  const communities = Array.from(
    { length: 6 },
    (_, i) => ({
      communityId: "sim_" + i,
      name: "模拟社区 " + i,
      group: i < 3
        ? "liberal"
        : "conservative",
    }),
  );

  const data: Dataset = {
    communities,
    documents: [],
    terms: [],
    interactions: [],
  };

  const tones = [
    "negative",
    "neutral",
    "positive",
  ] as const;

  for (let i = 0; i < 3000; i++) {
    const event = pick(5);

    // 在两个模拟事件附近增加讨论量
    const offset =
      event < 2
        ? peaks[event] + pick(9) - 4
        : pick(60);

    const date = day(offset);

    const source = pick(6);

    const subreddit =
      communities[source].communityId;

    // 两个事件分别提高经济和教育主题的出现概率
    const topic =
      event < 2 && pick(3) > 0
        ? event
        : pick(6);

    const tone = pick(3);

    const words = [
      topics[topic],
      source < 3 ? "public" : "local",
      ["bad", "average", "good"][tone],
    ];

    const docId = "M" + i;

    data.documents.push({
      record_id: docId,
      docId,
      date,
      subreddit,
      communityId: subreddit,

      source_id: "mock_60d",
      source_role: "mock",

      record_type: "comment",
      text_kind: "comment_body",

      created_utc: Date.parse(date) / 1000,

      topicId: topics[topic],
      sentiment: tones[tone],

      tokenCount: words.length,
      text: words.join(" "),
    });

    // 生成词频记录
    for (const term of words) {
      data.terms.push({
        docId,
        term,
        count: 1,
      });
    }

    // 每五条评论生成一条模拟跨社区引用
    if (i % 5 === 0) {
      data.interactions.push({
        interactionId: "R" + i,
        date,
        type: "reference",
        evidenceDocId: docId,

        sourceCommunityId: subreddit,

        targetCommunityId:
          communities[
            (source < 3 ? 3 : 0) + pick(3)
          ].communityId,
      });
    }
  }

  return data;
}