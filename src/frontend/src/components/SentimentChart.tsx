import { useFilteredData } from "../hooks/useFilteredData";
import { useFilterStore } from "../store/useFilterStore";
import { Button, Space } from "antd";
export default function SentimentChart() {
  const { documents, communities } = useFilteredData(["group", "sentiment"]);
  const { filters, setFilters } = useFilterStore();
  return (
    <Space direction="vertical">
      {communities.map((c) => (
        <Space key={c.communityId}>
          {c.name}
          {(["negative", "neutral", "positive"] as const).map(
            (sentiment, i) => {
              const selected =
                filters.group === c.group && filters.sentiment === sentiment;
              const count = documents.filter(
                (d) =>
                  d.communityId === c.communityId && d.sentiment === sentiment,
              ).length;
              return (
                <Button
                  key={sentiment}
                  type={selected ? "primary" : "default"}
                  onClick={() =>
                    setFilters(
                      selected
                        ? { group: null, sentiment: null }
                        : { group: c.group, sentiment },
                    )
                  }
                >
                  {["负面", "中性", "正面"][i]} {count}
                </Button>
              );
            },
          )}
        </Space>
      ))}
    </Space>
  );
}
