# A7 降维聚类输入包

面向 A7 降维聚类的本地输入文件已原样打包，供接收方按哈希核对后直接使用；没有重算、截取或改写源文件。大型附件通过同仓库的 [a7-inputs-2026-12-25 Release](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/a7-inputs-2026-12-25) 分发，不进入 Git 历史。

| 附件 | 大小 | 内容 |
| --- | ---: | --- |
| [A7_input_bundle.zip](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/a7-inputs-2026-12-25/A7_input_bundle.zip) | 642,617,826 字节 | 5 个数据文件、逐文件 `SHA256SUMS.txt` 和中文交付说明 |
| [A7_input_bundle.zip.sha256](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/a7-inputs-2026-12-25/A7_input_bundle.zip.sha256) | 86 字节 | ZIP 自身的 SHA-256 |
| [A7_input_bundle_SHA256SUMS.txt](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/a7-inputs-2026-12-25/A7_input_bundle_SHA256SUMS.txt) | 416 字节 | 包内 5 个数据文件的 SHA-256，与 ZIP 内的 `SHA256SUMS.txt` 相同 |

ZIP 的 SHA-256：

```text
040bfa855d5fbb25a0b9a1d5de40a2501408eccc40e333b91270ce2b4c110415
```

| 包内数据文件 | 字节数 | 是否必需 | 用途 |
| --- | ---: | --- | --- |
| `A6_分享实体索引.csv.gz` | 42,270,983 | 必给 | 220,832 行 × 49 列；含 T01~T13、`body_hash`、`body_id` 等字段 |
| `texts.joblib` | 1,181,409,281 | 可选 | 219,851 条正文；用于语义投影和代表新闻 |
| `hashes.joblib` | 14,732,487 | 可选 | 219,851 个唯一且升序的正文 SHA-256 指纹 |
| `t1_counts.npz` | 492,068,217 | 可选 | A3 T1 计数矩阵，219,851 × 75,220 CSR，`int32`，61,398,444 个非零项 |
| `t1_vocab.joblib` | 809,839 | 可选 | 75,220 个 T1 词项，与计数矩阵列对齐 |

`hashes[j]` 对应 `texts[j]` 和 `t1_counts` 第 `j` 行；A6 的唯一 `body_hash` 按 `body_id=0..219,850` 排序后与之完全一致，因此可按 `body_hash` 去重、用 `body_id` 回连正文和 T1 词项。A6 CSV.GZ 的 SHA-256 与项目 `A6_E1_索引说明.json` 公布值一致。逐文件大小、SHA-256、Release 附件和行对齐信息见 [manifest.json](manifest.json)，Git 仓库中的 [SHA256SUMS](SHA256SUMS) 记录 ZIP 校验值。

下载页的 3 个附件应放在同一目录，先校验 ZIP，再解压并校验成员：

```bash
sha256sum -c A7_input_bundle.zip.sha256
unzip A7_input_bundle.zip
(cd A7_input_bundle && sha256sum -c SHA256SUMS.txt)
```

Windows PowerShell 可使用 `Get-FileHash -Algorithm SHA256 -Path .\A7_input_bundle.zip`，解压后对 `A7_input_bundle` 内的 5 个文件逐一比较下载页的 `A7_input_bundle_SHA256SUMS.txt`。ZIP 已通过往返解压核验，5 个成员均与源文件及校验清单一致。
