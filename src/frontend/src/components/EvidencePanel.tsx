import { createContext, useContext, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Drawer,
  Input,
  Pagination,
  Progress,
  Select,
  Space,
  Tag,
} from "antd";
import {
  csvRow,
  topicNames,
  topicTags,
  highlightedParts,
  headers,
  kinds,
  searchA6,
  webUrl,
  type Query,
  type Entry,
} from "../services/a6";

export const EvidenceContext = createContext<(q: Query) => void>(() => {});
export function EvidenceButton({
  query,
  label,
}: {
  query: Query;
  label: string;
}) {
  const open = useContext(EvidenceContext);
  return <Button onClick={() => open(query)}>{label}</Button>;
}
export function EvidenceCard() {
  return (
    <Card
      title="分享与文本证据"
      extra={<Tag color="cyan">V6 · A6 非测试集</Tag>}
      style={{ marginTop: 20 }}
    >
      <p>
        1,222 条摘录来自 991
        条分享。可按主题、词项、事件或议题对查看选例，也可在 220,162
        条分享中按日期、社区和来源查找记录。
      </p>
      <Space wrap>
        <EvidenceButton query={{}} label="浏览代表性摘录" />
        <EvidenceButton query={{ index: true }} label="检索分享索引" />
      </Space>
    </Card>
  );
}
export function EvidencePanel({
  initial,
  close,
  exportCSV,
}: {
  initial: Query;
  close: () => void;
  exportCSV: (name: string, rows: string[][]) => void;
}) {
  const [q, set] = useState(initial);
  const [request, run] = useState<Query | null>(initial.index ? null : initial);
  const [rows, save] = useState<Entry[]>([]);
  const [info, tell] = useState("");
  const [error, fail] = useState("");
  const [ready, done] = useState(false);
  const [percent, setPercent] = useState(0);
  const liberal = useMemo(
    () => rows.reduce((n, r) => n + Number(r.g === "L"), 0),
    [rows],
  );
  const [page, go] = useState(1);
  const update = (patch: Query) => {
    set({ ...q, ...patch });
    run(null);
    done(false);
    save([]);
    fail("");
    tell("");
    go(1);
  };
  const reset = (value: Query) => {
    update({});
    set(value);
    if (!value.index) run(value);
  };
  useEffect(() => {
    if (!request) return;
    const ctrl = new AbortController();
    setPercent(0);
    tell("正在读取…");
    fail("");
    done(false);
    go(1);
    searchA6(request, ctrl.signal, (msg, n) => {
      if (!ctrl.signal.aborted) {
        tell(msg);
        setPercent(n);
      }
    })
      .then((data) => {
        if (!ctrl.signal.aborted) {
          save(data);
          done(true);
          tell("");
        }
      })
      .catch((err) => {
        if (!ctrl.signal.aborted) {
          fail(String(err));
          tell("");
        }
      });
    return () => ctrl.abort();
  }, [request]);
  const options = Object.entries(kinds).map(([value, label]) => ({
    value,
    label,
  }));
  const topicOptions = Object.entries(topicNames).map(([value, name]) => ({
    value,
    label: value + " " + name,
  }));
  return (
    <Drawer
      open
      width="min(760px, 100vw)"
      title="V6 · 分享与文本证据"
      onClose={close}
    >
      <Space direction="vertical" size={14} style={{ width: "100%" }}>
        <Space wrap>
          <Button
            type={!q.index ? "primary" : "default"}
            onClick={() => reset({})}
          >
            代表性摘录
          </Button>
          <Button
            type={q.index ? "primary" : "default"}
            onClick={() => reset({ index: true })}
          >
            分享索引
          </Button>
          <Button type="link" onClick={() => reset(initial)}>
            恢复入口条件
          </Button>
        </Space>
        <Alert
          type="info"
          showIcon
          message={
            q.index
              ? "分享索引只含元数据。按 UTC 日期与社区分片读取，全时段查询需要下载较多数据。"
              : "摘录按特定规则选取，不能用于估算总体比例。示例仅覆盖 115 个词项，按分享时间（UTC）筛选。"
          }
        />
        <Space wrap>
          <Select
            aria-label="社区"
            style={{ width: 126 }}
            value={q.g || ""}
            options={[
              { value: "", label: "两组社区" },
              { value: "L", label: "自由派" },
              { value: "C", label: "保守派" },
            ]}
            onChange={(g) => update({ g })}
          />
          {!q.index && (
            <Select
              aria-label="证据类型"
              style={{ width: 132 }}
              value={q.kind || ""}
              options={[{ value: "", label: "全部类型" }, ...options]}
              onChange={(kind) =>
                update({ kind: (kind || undefined) as Query["kind"] })
              }
            />
          )}
          <Select
            aria-label="主题"
            placeholder={q.index ? "主题标签" : "选例主题"}
            allowClear
            style={{ width: 220 }}
            options={topicOptions}
            value={q.topic}
            onChange={(topic) => update({ topic })}
          />
          {!q.index && (
            <Input
              style={{ width: 156 }}
              placeholder="精确词项"
              allowClear
              value={q.term || ""}
              onChange={(e) => update({ term: e.target.value })}
            />
          )}
        </Space>
        <Space wrap>
          <label>
            起日（含）
            <Input
              type="date"
              style={{ width: 152 }}
              value={q.start || ""}
              onChange={(e) => update({ start: e.target.value })}
            />
          </label>
          <label>
            止日（不含）
            <Input
              type="date"
              style={{ width: 152 }}
              value={q.end || ""}
              onChange={(e) => update({ end: e.target.value })}
            />
          </label>
        </Space>
        {q.event && (
          <Tag closable onClose={() => update({ event: undefined })}>
            事件 {q.event}
          </Tag>
        )}
        {q.hash && (
          <Tag closable onClose={() => update({ hash: undefined })}>
            同一正文 {q.hash.slice(0, 12)}…
          </Tag>
        )}
        <Input
          allowClear
          placeholder={
            q.index
              ? "分享 ID、正文哈希、来源或网址"
              : "搜索摘录、词项、来源、网址或编号"
          }
          value={q.text || ""}
          onChange={(e) => update({ text: e.target.value })}
          onPressEnter={() => run({ ...q })}
        />
        <Space wrap>
          <Button
            type="primary"
            disabled={!!info}
            onClick={() => run({ ...q })}
          >
            查询
          </Button>
          <Button onClick={() => reset({ index: q.index })}>清空条件</Button>
          {info && <Button onClick={() => update({})}>取消查询</Button>}
          <Button
            disabled={!ready || !rows.length}
            onClick={() =>
              exportCSV(q.index ? "A6_shares" : "A6_examples", [
                headers,
                ...rows.map(csvRow),
              ])
            }
          >
            导出全部匹配 CSV
          </Button>
        </Space>
        {info && (
          <div role="status">
            {info}
            {q.index && (
              <Progress percent={percent} strokeColor="#086959" size="small" />
            )}
          </div>
        )}
        {error && (
          <Alert
            type="error"
            message={error}
            description="没有展示部分结果，请重试。"
          />
        )}
        {ready &&
          (!rows.length ? (
            <Alert
              type="warning"
              message={
                q.index
                  ? "当前非测试集索引无匹配，测试集已隔离、未参与检索。"
                  : "暂无匹配的预选摘录，不能据此判断全库没有相关分享。"
              }
            />
          ) : (
            <>
              <Space wrap>
                <strong>
                  {rows.length.toLocaleString()} 条{q.index ? "分享" : "摘录"}
                </strong>
                <Tag color="blue">自由派 {liberal.toLocaleString()}</Tag>
                <Tag color="red">
                  保守派 {(rows.length - liberal).toLocaleString()}
                </Tag>
              </Space>
              <Pagination
                current={page}
                total={rows.length}
                pageSize={8}
                showSizeChanger={false}
                onChange={go}
                size="small"
              />
              {rows.slice((page - 1) * 8, page * 8).map((r) => (
                <Card
                  size="small"
                  key={r.evidence_id || r.share_id}
                  style={{ overflowWrap: "anywhere" }}
                >
                  <Space wrap>
                    <Tag color={r.g === "L" ? "blue" : "red"}>
                      {r.g === "L" ? "自由派" : "保守派"}
                    </Tag>
                    <strong>{r.date_utc}</strong>
                    {webUrl(r.url) ? (
                      <a
                        href={webUrl(r.url)}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {r.source || "来源"} ↗
                      </a>
                    ) : (
                      r.source
                    )}
                    <span>{r.share_id}</span>
                    {r.evidence_type && <Tag>{kinds[r.evidence_type]}</Tag>}
                  </Space>
                  <div style={{ margin: "10px 0" }}>
                    <Space wrap size={[4, 6]}>
                      {r.term && <Tag color="gold">词项　{r.term}</Tag>}
                      {r.event_id && (
                        <Tag color="purple">
                          {r.event_id} ·{" "}
                          {r.phase === "before"
                            ? "前窗"
                            : r.phase === "after"
                              ? "后窗"
                              : r.phase}
                        </Tag>
                      )}
                      {topicTags(r).length === 0 && <Tag>主题未标注</Tag>}
                      {topicTags(r).map((id) => (
                        <Tag key={id} color="cyan">
                          {id} {topicNames[id]}
                        </Tag>
                      ))}
                    </Space>
                  </div>
                  {r.excerpt && (
                    <p
                      lang="en"
                      style={{
                        lineHeight: 1.8,
                        fontSize: 15,
                        color: "#263f51",
                      }}
                    >
                      {highlightedParts(r.excerpt, r.term).map((part, i) =>
                        i % 2 ? (
                          <mark
                            key={i}
                            style={{ background: "#ffedac", color: "#533800" }}
                          >
                            {part}
                          </mark>
                        ) : (
                          part
                        ),
                      )}
                    </p>
                  )}
                  <details>
                    <summary>查看正文标识与记录说明</summary>
                    <p>
                      {r.evidence_id}　{r.body_hash}
                    </p>
                    <p>{r.selection_rule}</p>
                    <p>{r.caveat}</p>
                  </details>
                  {r.excerpt && (
                    <Button
                      type="link"
                      onClick={() => reset({ index: true, hash: r.body_hash })}
                    >
                      按正文哈希查找同文分享
                    </Button>
                  )}
                </Card>
              ))}
              <Pagination
                current={page}
                total={rows.length}
                pageSize={8}
                showSizeChanger={false}
                onChange={go}
                size="small"
              />
            </>
          ))}
      </Space>
    </Drawer>
  );
}
