import type { FilterState } from "./types/data";

export const events: Record<
  string,
  {
    label: string;
    range: NonNullable<FilterState["dateRange"]>;
  }
> = {
  before: {
    label: "模拟事件前 · 11/07",
    range: ["2016-11-07", "2016-11-07"],
  },
  day: {
    label: "模拟事件日 · 11/08",
    range: ["2016-11-08", "2016-11-08"],
  },
  after: {
    label: "模拟事件后 · 11/09",
    range: ["2016-11-09", "2016-11-09"],
  },
};