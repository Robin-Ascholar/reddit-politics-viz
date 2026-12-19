import type {
  Dataset,
  CommentRow,
  Interaction,
} from "../types/data";

import { demo } from "../demo";

async function read<T>(file: string): Promise<T> {
  const response = await fetch(
    import.meta.env.BASE_URL + "data/mock/" + file,
  );

  if (!response.ok) {
    throw new Error(file + " " + response.status);
  }

  const rows = await response.json();

  if (!Array.isArray(rows)) {
    throw new Error(file + " 应为数组");
  }

  return rows as T;
}

type MockRow = CommentRow & {
  date: string;
  topicId: string;
};

export async function loadSamples() {
  const [base, interactions, extra] = await Promise.all([
    read<CommentRow[]>("comments.json"),
    read<Interaction[]>("interactions.json"),
    read<MockRow[]>("extra.json"),
  ]);

  const rows = base.map((row) => ({
    ...row,
    date: "2016-11-08",
    topicId: "T01",
  }));

  return {
    basic: buildSample(rows, interactions),

    extended: buildSample(
      [...rows, ...extra],
      interactions,
    ),

    demo: demo(),
  };
}

function buildSample(
  rows: MockRow[],
  interactions: Interaction[],
): Dataset {
  const recordIds = new Set(
    rows.map((row) => row.record_id),
  );

  if (recordIds.size !== rows.length) {
    throw new Error("模拟评论 ID 重复");
  }

  const terms: Dataset["terms"] = [];

  const documents = rows.map((row) => {
    const tokens =
      row.text.toLowerCase().match(/[a-z]+/g) ?? [];

    const counts = new Map<string, number>();

    for (const word of tokens) {
      counts.set(word, (counts.get(word) ?? 0) + 1);
    }

    counts.forEach((count, term) => {
      terms.push({
        docId: row.record_id,
        term,
        count,
      });
    });

    return {
      ...row,
      docId: row.record_id,
      communityId: row.subreddit,
      tokenCount: tokens.length,

      created_utc:
        Date.parse(row.date + "T00:00:00Z") / 1000,

      source_id: "mock_comments",
      source_role: "mock" as const,
      record_type: "comment" as const,
      text_kind: "comment_body",
    };
  });

  return {
    documents,
    terms,
    interactions,
    communities: [
      {
        communityId: "community_A",
        name: "甲组",
        group: "liberal",
      },
      {
        communityId: "community_B",
        name: "乙组",
        group: "conservative",
      },
    ],
  };
}

export async function loadData(): Promise<Dataset> {
  return (await loadSamples()).basic;
}