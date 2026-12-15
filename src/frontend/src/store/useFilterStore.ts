import { create } from "zustand";
import type { FilterState } from "../types/data";
export const initial: FilterState = {
  sourceType: null,
  eventId: null,
  dateRange: null,
  topicId: null,
  group: null,
  keyword: null,
  sentiment: null,
  communityPair: null,
};
interface FilterStore {
  filters: FilterState;
  setFilters: (patch: Partial<FilterState>) => void;
  clearFilter: (key: keyof FilterState) => void;
  resetFilters: () => void;
}
export const useFilterStore = create<FilterStore>((set, get) => ({
  filters: initial,
  setFilters: (patch) =>
    set(({ filters }) => ({ filters: { ...filters, ...patch } })),
  clearFilter: (key) => get().setFilters({ [key]: null }),
  resetFilters: () => set({ filters: initial }),
}));
