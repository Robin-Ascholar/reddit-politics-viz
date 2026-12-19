import type {
  Dataset,
  DocumentRow,
} from "./types/data";

// 搜索及时间排序
export function searchRows(
  rows: DocumentRow[],
  query: string,
  newest: boolean,
) {
  const q = query.trim().toLowerCase();

  return rows
    .filter((d) =>
      [
        d.docId,
        d.text,
        d.communityId,
      ].some((s) =>
        s.toLowerCase().includes(q),
      ),
    )
    .sort((a, b) => {
      const x = a.created_utc;
      const y = b.created_utc;

      // 时间缺失的记录放在最后
      if (x == null || y == null) {
        return Number(x == null) -
          Number(y == null);
      }

      return newest
        ? y - x
        : x - y;
    });
}

// 生成 CSV 文件内容
export function evidenceCsv(
  rows: DocumentRow[],
  data: Dataset,
) {
  const groups = new Map(
    data.communities.map((c) => [
      c.communityId,
      c.group,
    ]),
  );

  // 建立评论 ID 与互动 ID 的对应关系
  const links = new Map<string, string[]>();

  for (const e of data.interactions) {
    const id = e.evidenceDocId;

    if (!id) {
      continue;
    }

    const list = links.get(id) ?? [];

    list.push(e.interactionId);

    links.set(id, list);
  }

  // CSV 字段转义
  function cell(value: unknown) {
    const s = String(value ?? "");

    const safe =
      /^\s*[=+@-]|^[\t\r\n]/.test(s)
        ? "'" + s
        : s;

    return (
      '"' +
      safe.replaceAll('"', '""') +
      '"'
    );
  }

  const lines = [
    [
      "source_id",
      "source_role",
      "record_type",
      "record_id",
      "docId",
      "date",
      "created_utc",
      "communityId",
      "group",
      "topicId",
      "sentiment",
      "interactionIds",
      "text",
    ].join(","),
  ];

  for (const d of rows) {
    lines.push(
      [
        d.source_id,
        d.source_role,
        d.record_type,
        d.record_id,
        d.docId,
        d.date,
        d.created_utc,
        d.communityId,
        groups.get(d.communityId),
        d.topicId,
        d.sentiment,
        links.get(d.docId)?.join("|"),
        d.text,
      ]
        .map(cell)
        .join(","),
    );
  }

  // 添加 UTF-8 BOM，兼容 Excel 中文显示
  return "\uFEFF" + lines.join("\r\n");
}