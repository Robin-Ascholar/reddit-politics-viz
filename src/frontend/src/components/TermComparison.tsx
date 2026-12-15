import { Button, Space } from "antd";
import { useFilteredData } from "../hooks/useFilteredData";
import { useFilterStore } from "../store/useFilterStore";
export default function TermComparison() {
  const { terms } = useFilteredData(["keyword"]);
  const { filters, setFilters } = useFilterStore();
  const words = [...new Set(terms.map((t) => t.term))];
  return (
    <Space wrap>
      {words.map((word) => (
        <Button
          key={word}
          type={filters.keyword === word ? "primary" : "default"}
          onClick={() =>
            setFilters({ keyword: filters.keyword === word ? null : word })
          }
        >
          {word}
        </Button>
      ))}
      {!words.length && "暂无词项"}
    </Space>
  );
}
