import type { Dataset, CommentRow, Interaction } from "../types/data";
async function read<T>(file: string): Promise<T> {
  const response = await fetch(import.meta.env.BASE_URL + "data/mock/" + file);
  if (!response.ok) throw new Error(file + " " + response.status);
  return response.json();
}
export async function loadData(): Promise<Dataset> {
  const [rows, interactions] = await Promise.all([
    read<CommentRow[]>("comments.json"),
    read<Interaction[]>("interactions.json"),
  ]);
  const terms: Dataset["terms"] = [];
  const documents = rows.map((row) => {
    const tokens = row.text.toLowerCase().match(/[a-z]+/g) ?? [];
    const counts = new Map<string, number>();
    for (const word of tokens) counts.set(word, (counts.get(word) ?? 0) + 1);
    counts.forEach((count, term) =>
      terms.push({ docId: row.record_id, term, count }),
    );
    return {
      ...row,
      docId: row.record_id,
      communityId: row.subreddit,
      tokenCount: tokens.length,
      topicId: "T01",
      date: "2016-11-08",
      created_utc: 1478563200,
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
      { communityId: "community_A", name: "甲组", group: "liberal" },
      { communityId: "community_B", name: "乙组", group: "conservative" },
    ],
  };
}
