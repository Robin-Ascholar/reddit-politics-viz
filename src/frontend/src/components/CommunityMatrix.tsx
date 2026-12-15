import { useFilteredData } from "../hooks/useFilteredData";
import { useFilterStore } from "../store/useFilterStore";
import { Button } from "antd";
export default function CommunityMatrix() {
  const { interactions } = useFilteredData(["communityPair"]);
  const { filters, setFilters } = useFilterStore();
  if (!interactions.length) return <>暂无引用记录</>;
  return (
    <>
      {interactions.map(
        ({ sourceCommunityId: from, targetCommunityId: to, interactionId }) => {
          const active =
            filters.communityPair?.[0] === from &&
            filters.communityPair[1] === to;
          return (
            <Button
              key={interactionId}
              type={active ? "primary" : "default"}
              onClick={() =>
                setFilters({ communityPair: active ? null : [from, to] })
              }
            >
              {from} → {to}
            </Button>
          );
        },
      )}
    </>
  );
}
