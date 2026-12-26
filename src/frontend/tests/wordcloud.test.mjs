import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  CLOUD_DEFAULT_FONT,
  cloudFontSize,
  estimateTextWidth,
  layoutCloud,
  selectCloudWords,
} from "../src/components/wordCloudLayout.ts";

function load(name) {
  return JSON.parse(
    readFileSync(new URL("../public/data/" + name, import.meta.url), "utf8"),
  );
}

const natural = load("term_comparison_natural.json");
const r3 = load("term_comparison_r3.json");

const WIDTH = 620;
const HEIGHT = 440;
const PADDING = 4;
const EPS = 0.25;

test("差异词云：从 A3 正式自然榜两侧各取 |z| 最高的 24 个词", () => {
  const { liberal, conservative } = selectCloudWords(natural.records, 24);

  assert.equal(liberal.length, 24);
  assert.equal(conservative.length, 24);
  assert.ok(liberal.every((w) => w.zScore > 0));
  assert.ok(conservative.every((w) => w.zScore < 0));

  for (let i = 1; i < liberal.length; i++) {
    assert.ok(
      Math.abs(liberal[i - 1].zScore) >= Math.abs(liberal[i].zScore),
      "自由派侧应按 |z| 降序",
    );
  }
  for (let i = 1; i < conservative.length; i++) {
    assert.ok(
      Math.abs(conservative[i - 1].zScore) >= Math.abs(conservative[i].zScore),
      "保守派侧应按 |z| 降序",
    );
  }

  // 词项和 z-score 必须与分析端正式表逐项一致，前端不改数。
  const byTerm = new Map(natural.records.map((r) => [r.term, r.zScore]));
  for (const word of [...liberal, ...conservative]) {
    assert.equal(word.zScore, byTerm.get(word.term));
  }

  const expectedLiberalHead = natural.records
    .filter((r) => r.zScore > 0)
    .sort((a, b) => Math.abs(b.zScore) - Math.abs(a.zScore))[0];
  assert.equal(liberal[0].term, expectedLiberalHead.term);
  assert.equal(liberal[0].term, "donation");
});

test("差异词云：字号两侧共用尺度，sqrt 单调且范围 12–46px", () => {
  const { liberal, conservative } = selectCloudWords(natural.records, 24);
  const all = [...liberal, ...conservative];
  const magnitudes = all.map((w) => Math.abs(w.zScore));
  const min = Math.min(...magnitudes);
  const max = Math.max(...magnitudes);

  assert.equal(Math.max(...all.map((w) => w.fontSize)), CLOUD_DEFAULT_FONT.max);
  assert.equal(Math.min(...all.map((w) => w.fontSize)), CLOUD_DEFAULT_FONT.min);

  for (const word of all) {
    assert.equal(
      word.fontSize,
      cloudFontSize(Math.abs(word.zScore), min, max),
    );
  }

  assert.ok(cloudFontSize(45, 20, 49) > cloudFontSize(25, 20, 49));
  assert.equal(cloudFontSize(30, 20, 49), cloudFontSize(30, 20, 49));
  assert.ok(estimateTextWidth("corporations", 36) > estimateTextWidth("dig", 36));
});

for (const [label, file] of [
  ["自然构成", natural],
  ["来源平衡 R3", r3],
]) {
  test(`差异词云布局（${label}）：24+24 个词全部放下，不越界、不重叠`, () => {
    const sized = selectCloudWords(file.records, 24);
    const sides = [
      ["conservative", sized.conservative, 2.6],
      ["liberal", sized.liberal, 0.4],
    ];

    for (const [side, words, startAngle] of sides) {
      assert.equal(words.length, 24, side + " 应有 24 个词");
      const layout = layoutCloud(words, {
        width: WIDTH,
        height: HEIGHT,
        startAngle,
      });

      assert.equal(layout.omitted.length, 0, side + " 不应放弃词项");
      assert.equal(layout.placements.length, 24);
      assert.equal(
        new Set(layout.placements.map((p) => p.term)).size,
        24,
        "同一词不重复放置",
      );

      for (const p of layout.placements) {
        assert.ok(
          p.x - p.width / 2 >= PADDING - EPS,
          p.term + " 左边界越界",
        );
        assert.ok(
          p.x + p.width / 2 <= WIDTH - PADDING + EPS,
          p.term + " 右边界越界",
        );
        assert.ok(
          p.y - p.height / 2 >= PADDING - EPS,
          p.term + " 上边界越界",
        );
        assert.ok(
          p.y + p.height / 2 <= HEIGHT - PADDING + EPS,
          p.term + " 下边界越界",
        );
      }

      for (let i = 0; i < layout.placements.length; i++) {
        for (let j = i + 1; j < layout.placements.length; j++) {
          const a = layout.placements[i];
          const b = layout.placements[j];
          const separated =
            Math.abs(a.x - b.x) * 2 >= a.width + b.width - EPS ||
            Math.abs(a.y - b.y) * 2 >= a.height + b.height - EPS;
          assert.ok(separated, `${a.term} 与 ${b.term} 重叠`);
        }
      }

      // 同一输入必须得到同一布局（无随机种子、无 DOM 依赖）。
      const again = layoutCloud(words, {
        width: WIDTH,
        height: HEIGHT,
        startAngle,
      });
      assert.deepEqual(again, layout);
    }
  });
}

test("差异词云：空输入与单侧缺失不会报错", () => {
  assert.deepEqual(selectCloudWords([], 24), {
    liberal: [],
    conservative: [],
  });
  const onlyLiberal = selectCloudWords(
    [{ term: "alpha", zScore: 5 }, { term: "beta", zScore: -4 }],
    24,
  );
  assert.equal(onlyLiberal.liberal.length, 1);
  assert.equal(onlyLiberal.conservative.length, 1);
  const layout = layoutCloud(onlyLiberal.liberal, {
    width: WIDTH,
    height: HEIGHT,
  });
  assert.equal(layout.placements.length, 1);
  assert.equal(layout.placements[0].term, "alpha");
});
