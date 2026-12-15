# Reddit 前端可视分析系统

本模块负责 Reddit 政治倾向与话题演化的交互式可视分析，
支持时间、主题、关键词、情感及社区关系等维度的联合筛选。

当前阶段使用人工构造的模拟评论进行前端联调。

## 1. 技术栈

| 技术 | 用途 |
| --- | --- |
| React | 前端组件开发 |
| TypeScript | 类型定义 |
| Vite | 开发与构建 |
| Ant Design | 基础界面组件 |
| ECharts | 数据可视化 |
| Zustand | 共享筛选状态管理 |

## 2. 环境配置

推荐使用 Node.js 22 和 npm。

从仓库根目录进入前端目录：

```bash
cd src/frontend
npm ci
```

启动本地开发服务器：

```bash
npm run dev
```

执行自动化测试：

```bash
npm test
```

执行生产构建：

```bash
npm run build
```

预览生产构建结果：

```bash
npm run preview
```

Windows PowerShell 可使用 npm.cmd 执行上述命令。

## 3. 目录结构

```text
src/frontend/
├── public/data/mock/       # 联调模拟数据
├── src/
│   ├── components/         # 可视化组件
│   ├── hooks/              # 公共筛选逻辑
│   ├── services/           # 数据加载
│   ├── store/              # 全局状态
│   ├── types/              # 公共类型
│   ├── events.ts           # 模拟事件配置
│   └── App.tsx             # 页面入口
├── tests/                  # 自动化测试
└── package.json
```

## 4. 公共筛选接口

通过 useFilterStore 获取当前筛选状态。

```typescript
const {
  filters,
  setFilters,
  clearFilter,
  resetFilters,
} = useFilterStore();
```

支持以下筛选字段：

| 字段 | 含义 |
| --- | --- |
| sourceType | 记录类型 |
| eventId | 事件窗口 |
| dateRange | 日期范围 |
| topicId | 主题 |
| group | 社区分组 |
| keyword | 关键词 |
| sentiment | 情感类别 |
| communityPair | 有方向的社区对 |

不同筛选条件取交集，null 表示该维度不受限制。

```typescript
setFilters({ keyword: "economy" });

clearFilter("keyword");

resetFilters();
```

## 5. 公共数据接口

```typescript
const {
  documents,
  terms,
  communities,
  interactions,
} = useFilteredData();
```

各视图可以通过忽略自身筛选维度保留对照范围。

| 视图 | 忽略字段 |
| --- | --- |
| V3 差异词分析 | keyword |
| V4 情感分布 | group、sentiment |
| V5 社区互动 | communityPair |
| V6 原文详情 | 无 |

例如：

```typescript
const { documents, terms } =
  useFilteredData(["keyword"]);
```

## 6. 模拟数据与联调

基础模式包含 4 条固定模拟评论。

扩展模式追加 4 条评论，覆盖三个日期及两个主题。

| 操作 | 预期结果 |
| --- | --- |
| 基础模式初始状态 | 4 条 |
| 选择 economy | 3 条 |
| 继续选择甲组负面 | D001 |
| 全局重置 | 4 条 |
| 切换扩展模式 | 8 条 |
| 选择模拟事件前和 T02 | D005 |
| 手动选择 2016-11-08 至 2016-11-09，保留 T02 | D008 |

日期范围使用 UTC 日历日，包含起止日期。

## 7. 数据来源与限制

正式数据遵循[数据交付约定](../../docs/data-contract.md)。

课程指定语料与补充参考语料分别统计，
保留来源标识、记录类型和抽样信息。

跨社区参与、跨社区引用和直接回复分别定义。

当前模拟数据仅用于功能验证，不参与正式实验结论。

## 8. 提交前检查

在前端目录执行：

```bash
npm test
npm run build
```

在仓库根目录执行：

```bash
python -X utf8 scripts/check_repository.py
```

## 9. 后续开发

- 时间趋势图及时间刷选
- 主题演化分析
- 差异词可视化
- 情感分布对比
- 社区互动矩阵
- 原文详情与关键词高亮
- 正式数据接入
- GitHub Pages 自动部署