import { useFilterStore } from "../store/useFilterStore";
import { useDataStore } from "../store/useDataStore";
import type { FilterState, Dataset } from "../types/data";
export function selectData(
  data: Dataset,
  filters: FilterState,
  ignore: (keyof FilterState)[] = [],
): Dataset {
  const f = { ...filters };
  for (const key of ignore) f[key] = null;
  const inRange = (day: string | null) =>
    !f.dateRange || (!!day && day >= f.dateRange[0] && day <= f.dateRange[1]);
  const edges = data.interactions.filter(
    (edge) =>
      inRange(edge.date) &&
      (!f.communityPair ||
        (edge.sourceCommunityId === f.communityPair[0] &&
          edge.targetCommunityId === f.communityPair[1])),
  );
  const evidence = new Set(edges.map((edge) => edge.evidenceDocId));
  const hits = new Set(
    data.terms.filter((t) => t.term === f.keyword).map((t) => t.docId),
  );
  const groups = new Map(data.communities.map((c) => [c.communityId, c.group]));
  const documents = data.documents.filter(
    (d) =>
      inRange(d.date) &&
      (!f.sourceType || d.record_type === f.sourceType) &&
      (!f.keyword || hits.has(d.docId)) &&
      (!f.group || groups.get(d.communityId) === f.group) &&
      (!f.topicId || d.topicId === f.topicId) &&
      (!f.sentiment || d.sentiment === f.sentiment) &&
      (!f.communityPair || evidence.has(d.docId)),
  );
  const ids = new Set(documents.map((d) => d.docId));
  const needsEvidence =
    f.keyword || f.group || f.topicId || f.sentiment || f.sourceType;
  return {
    documents,
    communities: data.communities,
    terms: data.terms.filter((t) => ids.has(t.docId)),
    interactions: needsEvidence
      ? edges.filter(
          (e) => e.evidenceDocId !== null && ids.has(e.evidenceDocId),
        )
      : edges,
  };
}
export function useFilteredData(ignore: (keyof FilterState)[] = []) {
  const data = useDataStore();
  const filters = useFilterStore((s) => s.filters);
  return selectData(data, filters, ignore);
}
