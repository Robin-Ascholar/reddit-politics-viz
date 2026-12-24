// 跨社区共同活跃手算核对样例。
// 构造 3 个社区、3 个社区对（其中 1 个低支持），验证 support_ok 筛选、
// 无向网络的节点/边归一化，以及对称矩阵的单元格展开。
// 运行：node src/frontend/src/components/coActivityStats.samples.ts
import assert from 'node:assert/strict';
import {
  buildCoActivityNetwork,
  buildSymmetricMatrix,
  selectSupportedPairs,
  type CoActivityData,
  type CoActivityNode,
  type CoActivityPair,
} from './coActivityStats.ts';

// 仅填充纯函数用到的字段，其余给确定的默认值，聚焦手算逻辑
function makeNode(id: string, nActive: number): CoActivityNode {
  return {
    id,
    community: id,
    n_active: nActive,
    degree_with_shared: 0,
    strength_raw_c: 0,
    strength_jaccard: 0,
    mean_lift_supported: null,
    eigenvector_jaccard_exploratory: 0,
    pagerank_jaccard_exploratory: 0,
  };
}

function makePair(
  a: string,
  b: string,
  jaccard: number,
  cAb: number,
  supportOk: boolean,
  tier: string,
): CoActivityPair {
  return {
    a,
    b,
    pair: `${a}--${b}`,
    N_active: 100,
    n_a: 0,
    n_b: 0,
    c_ab: cAb,
    expected_c: 0,
    c_null_mean: 0,
    c_null_sd: 0,
    c_ci_low: 0,
    c_ci_high: 0,
    jaccard,
    jaccard_ci_low: 0,
    jaccard_ci_high: 0,
    lift: null,
    lift_ci_low: null,
    lift_ci_high: null,
    p_hypergeom_two_sided: 0,
    q_BH_hypergeom: 0,
    config_excess: 0,
    p_config_upper: 0,
    p_config_two_sided: 0,
    q_BH_config: 0,
    support_ok: supportOk,
    support_status: '',
    config_enriched: false,
    independence_enriched: false,
    independence_below: false,
    signal_both_baselines: false,
    tier,
    tier_order: 0,
    claim_label: '',
  };
}

const data: CoActivityData = {
  meta: {
    contract_version: 'test',
    display_name: 'test',
    source_id: 'test',
    source_role: 'supplementary_reference',
    official_course_dataset: false,
    period_utc: [],
    directed: false,
    primary_metric: 'jaccard',
    volume_metric: 'c_ab',
    node_count: 3,
    pair_count: 3,
    supported_pair_count: 2,
    low_support_pair_count: 1,
    active_accounts_total: 100,
    tier_counts: {},
    required_tooltips: [],
    forbidden: [],
    empty_state_course_only: '',
  },
  nodes: [makeNode('c1', 10), makeNode('c2', 20), makeNode('c3', 30)],
  pairs: [
    makePair('c1', 'c2', 0.1, 5, true, 'A_双基线一致'),
    makePair('c2', 'c3', 0.2, 8, true, 'B_仅配置零模型'),
    // 低支持对：应被默认筛选排除，不进网络与矩阵
    makePair('c1', 'c3', 0, 0, false, 'NA_低支持'),
  ],
};

// ---------------- 筛选 ----------------
const supported = selectSupportedPairs(data.pairs);
assert.equal(supported.length, 2);
assert.deepEqual(
  supported.map((p) => p.pair),
  ['c1--c2', 'c2--c3'],
);

// ---------------- 无向网络（节点 20-60，边 1-8） ----------------
const network = buildCoActivityNetwork(data, {
  nodeSizeMin: 20,
  nodeSizeMax: 60,
  edgeWidthMin: 1,
  edgeWidthMax: 8,
});

assert.equal(network.nodes.length, 3);
assert.equal(network.links.length, 2);

// n_active 范围 10~30 线性映射到 20~60：
// c1=10→20，c2=20→40，c3=30→60
const n1 = network.nodes.find((n) => n.id === 'c1');
const n2 = network.nodes.find((n) => n.id === 'c2');
const n3 = network.nodes.find((n) => n.id === 'c3');
assert.ok(n1);
assert.ok(n2);
assert.ok(n3);
assert.equal(n1.symbolSize, 20);
assert.equal(n2.symbolSize, 40);
assert.equal(n3.symbolSize, 60);
assert.equal(n1.nActive, 10);

// Jaccard 范围 0.1~0.2 线性映射到线宽 1~8：
// c1--c2（0.1）→1，c2--c3（0.2）→8
const e12 = network.links.find((l) => l.a === 'c1' && l.b === 'c2');
const e23 = network.links.find((l) => l.a === 'c2' && l.b === 'c3');
assert.ok(e12);
assert.ok(e23);
assert.equal(e12.lineWidth, 1);
assert.equal(e12.cAb, 5);
assert.equal(e23.lineWidth, 8);
assert.equal(e23.tier, 'B_仅配置零模型');

// ---------------- 对称矩阵 ----------------
const nodeIds = ['c1', 'c2', 'c3'];
const cells = buildSymmetricMatrix(data, nodeIds);
// 2 个无向对 × 两个对称位置 = 4 格
assert.equal(cells.length, 4);
assert.deepEqual(
  cells.map((c) => [c.x, c.y]),
  [
    [0, 1],
    [1, 0],
    [1, 2],
    [2, 1],
  ],
);
// 对称两格 Jaccard 相同
const cell01 = cells.find((c) => c.x === 0 && c.y === 1);
const cell10 = cells.find((c) => c.x === 1 && c.y === 0);
assert.ok(cell01);
assert.ok(cell10);
assert.equal(cell01.jaccard, 0.1);
assert.equal(cell10.jaccard, 0.1);
assert.equal(cell01.cAb, 5);

// 空输入不报错
assert.deepEqual(
  buildSymmetricMatrix({ ...data, pairs: [] }, nodeIds),
  [],
);

console.log('全部断言通过 ✓');
console.log('筛选：2/3 对通过；网络节点 20/40/60、边宽 1/8；对称矩阵 4 格');
