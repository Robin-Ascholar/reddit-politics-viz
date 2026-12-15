import { create } from "zustand";
import { events } from "../events";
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

  setFilters: (
    patch: Partial<FilterState>,
  ) => void;

  clearFilter: (
    key: keyof FilterState,
  ) => void;

  resetFilters: () => void;
}

export const useFilterStore = create<FilterStore>(
  (set, get) => ({
    filters: initial,

    setFilters: (patch) =>
      set(({ filters }) => {
        const next = {
          ...filters,
          ...patch,
        };

        // 选择事件时同步更新日期范围
        if ("eventId" in patch) {
          next.dateRange = patch.eventId
            ? (events[patch.eventId]?.range ?? null)
            : null;
        }

        // 手动选择日期时解除事件绑定
        else if ("dateRange" in patch) {
          next.eventId = null;
        }

        return {
          filters: next,
        };
      }),

    clearFilter: (key) => {
      get().setFilters({
        [key]: null,
      });
    },

    resetFilters: () => {
      set({
        filters: initial,
      });
    },
  }),
);