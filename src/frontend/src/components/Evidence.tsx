import { useState } from "react";

import {
  Button,
  Drawer,
  Input,
  List,
  Space,
  Tag,
  Typography,
  Divider,
  Descriptions,
  Empty,
} from "antd";

import type {
  Dataset,
  DocumentRow,
} from "../types/data";

import {
  searchRows,
  evidenceCsv,
} from "../evidence";

import {
  groupLabels,
  topicLabels,
  sentimentLabels,
} from "../events";

import { useFilterStore } from "../store/useFilterStore";

const { Text } = Typography;

interface Props {
  data: Dataset;
}

export default function Evidence({
  data,
}: Props) {
  const [query, setQuery] = useState("");

  const [newest, setNewest] = useState(true);

  const [doc, open] =
    useState<DocumentRow | null>(null);

  const {
    filters,
    setFilters,
  } = useFilterStore();

  // 当前局部搜索结果
  const rows = searchRows(
    data.documents,
    query,
    newest,
  );

  const groups = new Map(
    data.communities.map((c) => [
      c.communityId,
      c.group,
    ]),
  );

  // 关联当前评论的互动记录
  const edges = doc
    ? data.interactions.filter(
        (e) =>
          e.evidenceDocId === doc.docId,
      )
    : [];

  // ============================
  // CSV 导出
  // ============================

  function download() {
    const blob = new Blob(
      [evidenceCsv(rows, data)],
      {
        type: "text/csv;charset=utf-8",
      },
    );

    const a = document.createElement("a");

    a.href = URL.createObjectURL(blob);

    a.download =
      "reddit-evidence-" +
      rows.length +
      ".csv";

    a.click();

    setTimeout(() => {
      URL.revokeObjectURL(a.href);
    }, 10000);
  }

  // ============================
  // 原文关键词高亮
  // ============================

  function body(d: DocumentRow) {
    return (
      <div
        style={{
          whiteSpace: "pre-wrap",
          overflowWrap: "anywhere",
          margin: "8px 0",
          lineHeight: 1.8,
          fontSize: 15,
        }}
      >
        {d.text
          .split(/([a-z]+)/i)
          .map((s, i) =>
            s.toLowerCase() ===
            filters.keyword?.toLowerCase() ? (
              <mark
                key={i}

                style={{
                  background: "#ffe58f",
                  padding: "2px 4px",
                  borderRadius: 3,
                }}
              >
                {s}
              </mark>
            ) : (
              s
            ),
          )}
      </div>
    );
  }

  // ============================
  // 群体标签
  // ============================

  function groupTag(d: DocumentRow) {
    const group = groups.get(d.communityId);

    if (!group) {
      return <Tag>未知群体</Tag>;
    }

    return (
      <Tag
        color={
          group === "liberal"
            ? "blue"
            : group === "conservative"
              ? "red"
              : "default"
        }
      >
        {groupLabels[group] ?? group}
      </Tag>
    );
  }

  // ============================
  // 情感标签
  // ============================

  function sentimentTag(d: DocumentRow) {
    if (!d.sentiment) {
      return <Tag>未标注</Tag>;
    }

    return (
      <Tag
        color={
          d.sentiment === "positive"
            ? "green"
            : d.sentiment === "negative"
              ? "red"
              : "default"
        }
      >
        {sentimentLabels[d.sentiment]}
      </Tag>
    );
  }

  return (
    <>
      {/* 原文搜索 */}

      <Input
        allowClear

        placeholder="搜索正文、评论 ID 或社区名称"

        value={query}

        onChange={(e) =>
          setQuery(e.target.value)
        }
      />

      {/* 工具栏 */}

      <div
        style={{
          display: "flex",

          justifyContent: "space-between",

          alignItems: "center",

          flexWrap: "wrap",

          gap: 8,

          margin: "14px 0",
        }}
      >
        <Space wrap>
          <Button
            size="small"

            onClick={() =>
              setNewest(!newest)
            }
          >
            {newest
              ? "时间 ↓ 最新优先"
              : "时间 ↑ 最早优先"}
          </Button>

          <Button
            size="small"

            type="primary"

            disabled={!rows.length}

            onClick={download}
          >
            导出 CSV
          </Button>
        </Space>

        <Text
          type="secondary"

          style={{
            fontSize: 13,
          }}
        >
          匹配 {rows.length.toLocaleString()}
          {" / "}
          {data.documents.length.toLocaleString()} 条
        </Text>
      </div>

      {/* 原文列表 */}

      <List
        key={JSON.stringify([query, newest])}

        rowKey="docId"

        dataSource={rows}

        locale={{
          emptyText: (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description="没有匹配的评论"
            />
          ),
        }}

        pagination={{
          pageSize: 6,

          size: "small",

          showSizeChanger: false,

          showTotal: (total) =>
            `共 ${total} 条`,
        }}

        renderItem={(d) => (
          <List.Item>
            <div
              style={{
                width: "100%",
                minWidth: 0,
              }}
            >
              <Space wrap size={5}>
                <Button
                  type="link"

                  style={{
                    padding: 0,
                    height: "auto",
                    fontWeight: 600,
                  }}

                  onClick={() => open(d)}
                >
                  {d.docId} · 详情
                </Button>

                <Text type="secondary">
                  {d.date ?? "日期未知"}
                </Text>

                {groupTag(d)}

                {d.topicId && (
                  <Tag color="purple">
                    {topicLabels[d.topicId] ??
                      d.topicId}
                  </Tag>
                )}

                {sentimentTag(d)}
              </Space>

              {body(d)}

              <Text
                type="secondary"

                style={{
                  fontSize: 12,
                }}
              >
                {d.communityId}
                {" · "}
                {d.source_id}
              </Text>
            </div>
          </List.Item>
        )}
      />

      {/* 右侧详情抽屉 */}

      <Drawer
        title="原文与互动证据"

        width={480}

        open={!!doc}

        onClose={() => open(null)}
      >
        {doc && (
          <>
            <Space wrap>
              <Tag color="cyan">
                {doc.docId}
              </Tag>

              {groupTag(doc)}

              {sentimentTag(doc)}
            </Space>

            <div
              style={{
                marginTop: 18,
                padding: 16,
                borderRadius: 8,
                background: "#f5f8fb",
                borderLeft:
                  "3px solid #086959",
              }}
            >
              {body(doc)}
            </div>

            <Divider />

            <Descriptions
              title="记录信息"

              column={1}

              size="small"

              bordered
            >
              <Descriptions.Item label="记录 ID">
                {doc.record_id}
              </Descriptions.Item>

              <Descriptions.Item label="时间">
                {doc.date ?? "未知"} UTC
              </Descriptions.Item>

              <Descriptions.Item label="所属社区">
                {doc.communityId}
              </Descriptions.Item>

              <Descriptions.Item label="社区分组">
                {groupTag(doc)}
              </Descriptions.Item>

              <Descriptions.Item label="讨论主题">
                {doc.topicId
                  ? topicLabels[doc.topicId] ??
                    doc.topicId
                  : "未知"}
              </Descriptions.Item>

              <Descriptions.Item label="情感">
                {sentimentTag(doc)}
              </Descriptions.Item>

              <Descriptions.Item label="词数">
                {doc.tokenCount}
              </Descriptions.Item>

              <Descriptions.Item label="记录类型">
                {doc.record_type}
              </Descriptions.Item>

              <Descriptions.Item label="数据来源">
                {doc.source_id}
              </Descriptions.Item>

              <Descriptions.Item label="来源角色">
                {doc.source_role}
              </Descriptions.Item>
            </Descriptions>

            <Divider />

            <h3>
              关联互动证据（{edges.length}）
            </h3>

            {!edges.length && (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}

                description="当前筛选下没有关联互动记录"
              />
            )}

            {edges.map((e) => (
              <div
                key={e.interactionId}

                style={{
                  padding: 16,
                  marginBottom: 12,
                  background: "#f7f9fc",
                  borderRadius: 8,
                  border: "1px solid #e5eaf0",
                }}
              >
                <Space wrap>
                  <Text strong>
                    {e.interactionId}
                  </Text>

                  <Tag color="blue">
                    {e.type === "reply"
                      ? "回复"
                      : e.type === "reference"
                        ? "引用"
                        : e.type}
                  </Tag>

                  <Text type="secondary">
                    {e.date}
                  </Text>
                </Space>

                <div
                  style={{
                    margin: "16px 0",
                    fontWeight: 600,
                    fontSize: 15,
                  }}
                >
                  {e.sourceCommunityId}

                  <span
                    style={{
                      color: "#086959",
                      margin: "0 12px",
                    }}
                  >
                    →
                  </span>

                  {e.targetCommunityId}
                </div>

                <Button
                  type="primary"

                  size="small"

                  onClick={() => {
                    open(null);

                    setFilters({
                      communityPair: [
                        e.sourceCommunityId,
                        e.targetCommunityId,
                      ],
                    });
                  }}
                >
                  按此互动方向筛选全页
                </Button>
              </div>
            ))}

            <Divider />

            <Text
              type="secondary"

              style={{
                fontSize: 12,
              }}
            >
              群体标签表示社区所属分组，
              不代表对单个用户政治立场的判断。
              互动记录仅展示具有当前评论证据 ID
              的关联关系。
            </Text>
          </>
        )}
      </Drawer>
    </>
  );
}