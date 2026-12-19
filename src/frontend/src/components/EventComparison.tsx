import {
  Card,
  Table,
  Tag,
  Typography,
  Space,
} from "antd";

import { events } from "../events";

import { useFilterStore } from "../store/useFilterStore";
import { useFilteredData } from "../hooks/useFilteredData";

const { Text } = Typography;

interface ComparisonRow {
  key: string;
  name: string;
  before: number;
  current: number;
  after: number;
  difference: number;
  change: number | null;
}

const groups = [
  {
    key: "liberal",
    name: "自由派",
    color: "#1677ff",
  },
  {
    key: "conservative",
    name: "保守派",
    color: "#cf3339",
  },
];

export default function EventComparison() {
  const { filters } = useFilterStore();

  // 保留两个群体进行比较
  // 时间窗口由当前事件单独确定
  const { documents, communities } =
    useFilteredData([
      "dateRange",
      "eventId",
      "group",
    ]);

  const event = filters.eventId
    ? events[filters.eventId]
    : undefined;

  if (!event?.date) {
    return null;
  }

  const eventDate = event.date;

  const [start, end] = event.range;

  const groupOf = new Map(
    communities.map((c) => [
      c.communityId,
      c.group,
    ]),
  );

  const rows: ComparisonRow[] = groups.map(
    (group) => {
      let before = 0;
      let current = 0;
      let after = 0;

      for (const d of documents) {
        if (!d.date) {
          continue;
        }

        if (
          groupOf.get(d.communityId) !== group.key
        ) {
          continue;
        }

        if (d.date < start || d.date > end) {
          continue;
        }

        if (d.date < eventDate) {
          before++;
        } else if (d.date === eventDate) {
          current++;
        } else {
          after++;
        }
      }

      const difference = after - before;

      const change =
        before === 0
          ? null
          : (difference / before) * 100;

      return {
        key: group.key,
        name: group.name,
        before,
        current,
        after,
        difference,
        change,
      };
    },
  );

  const columns = [
    {
      title: "社区群体",
      dataIndex: "name",
      key: "name",

      render: (
        value: string,
        row: ComparisonRow,
      ) => (
        <Tag
          color={
            row.key === "liberal"
              ? "#1677ff"
              : "#cf3339"
          }
        >
          {value}
        </Tag>
      ),
    },

    {
      title: "事件前 7 天",
      dataIndex: "before",
      key: "before",
    },

    {
      title: "事件当天",
      dataIndex: "current",
      key: "current",
    },

    {
      title: "事件后 7 天",
      dataIndex: "after",
      key: "after",
    },

    {
      title: "变化量",
      dataIndex: "difference",
      key: "difference",

      render: (value: number) => (
        <span
          style={{
            fontWeight: 600,

            color:
              value > 0
                ? "#087f5b"
                : value < 0
                  ? "#c2413b"
                  : "#64748b",
          }}
        >
          {value > 0 ? "+" : ""}
          {value}
        </span>
      ),
    },

    {
      title: "变化率",
      dataIndex: "change",
      key: "change",

      render: (value: number | null) => {
        if (value === null) {
          return <Text type="secondary">—</Text>;
        }

        return (
          <Tag
            color={
              value > 0
                ? "green"
                : value < 0
                  ? "red"
                  : "default"
            }
          >
            {value > 0 ? "+" : ""}
            {value.toFixed(2)}%
          </Tag>
        );
      },
    },
  ];

  return (
    <Card
      style={{
        marginTop: 20,
      }}

      title="事件前后讨论量对比"

      extra={
        <Tag color="cyan">
          UTC · 前后各 7 天
        </Tag>
      }
    >
      <Space
        wrap
        style={{
          marginBottom: 12,
        }}
      >
        <Text strong>{event.label}</Text>

        <Tag color="blue">{eventDate}</Tag>

        <Text type="secondary">
          {event.description}
        </Text>
      </Space>

      <Table<ComparisonRow>
        columns={columns}

        dataSource={rows}

        pagination={false}

        size="middle"

        scroll={{
          x: 650,
        }}
      />

      <div
        style={{
          marginTop: 16,
          color: "#64748b",
          fontSize: 13,
          lineHeight: 1.8,
        }}
      >
        <div>
          统计范围：{start} 至 {end}（UTC）
        </div>

        <div>
          变化率 =（事件后评论量 − 事件前评论量）
          ÷ 事件前评论量 × 100%
        </div>

        <div>
          事件当天单独统计。事件前评论量为零时，
          变化率显示为 —。
        </div>

        <div>
          保留两组进行对照，其余内容筛选条件继续生效。
          当前数据为模拟数据。
        </div>
      </div>
    </Card>
  );
}