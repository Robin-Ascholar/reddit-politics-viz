import type { FilterState } from "./types/data";
import { day, peaks } from "./demo";

export interface EventInfo {
  label: string;
  range: NonNullable<FilterState["dateRange"]>;
  date?: string;
  description?: string;
}

export const events: Record<string, EventInfo> = {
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

  demoEconomy: {
    label: "模拟事件 A · 经济议题",
    date: day(peaks[0]),

    range: [
      day(peaks[0] - 7),
      day(peaks[0] + 7),
    ],

    description:
      "模拟经济议题集中讨论期间的社区活动变化。",
  },

  demoEducation: {
    label: "模拟事件 B · 教育议题",
    date: day(peaks[1]),

    range: [
      day(peaks[1] - 7),
      day(peaks[1] + 7),
    ],

    description:
      "模拟教育议题集中讨论期间的社区活动变化。",
  },
};

export const extendedEventIds = [
  "before",
  "day",
  "after",
];

export const demoEventIds = [
  "demoEconomy",
  "demoEducation",
];

export const topicLabels: Record<string, string> = {
  economy: "经济",
  education: "教育",
  health: "医疗",
  climate: "气候",
  housing: "住房",
  jobs: "就业",

  T01: "主题 T01",
  T02: "主题 T02",
};

export const groupLabels: Record<string, string> = {
  liberal: "自由派",
  conservative: "保守派",
};

export const sentimentLabels: Record<string, string> = {
  positive: "正面",
  neutral: "中性",
  negative: "负面",
};