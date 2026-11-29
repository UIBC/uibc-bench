# 与 RFC 9162（CT Merkle）对齐说明 v0.1.0

> 目的：回答“为什么不用 RFC9162_SHA256，而用 MMR”。  
> 结论：**两者不是同一构造，我们不声称等价**；回执字段可映射，锚不可互换。

## 一、构造差异

| 项 | RFC 9162（CT） | 我们的 `bag-sha256-v1`（MMR） |
|---|---|---|
| 树形 | 完全二叉树 + 空叶填充规则 | Merkle Mountain Range（峰 + 背包） |
| 叶哈希 | `SHA256(0x00 || leaf)` | `SHA256(0x00 || pos_be8 || SHA256(ts) || entry_digest)` |
| 内部节点 | `SHA256(0x01 || left || right)` | 峰合并按 MMR 规则，root 由峰背包 |
| 证明 | inclusion / consistency proof | inclusion proof（MMR 路径）+ root |
| 规模 2 的边界 | 有专门定义 | 我们踩过的坑：tree_size=2 时 root ≠ 两叶简单拼接 |

**因此：CT 的 root 与 MMR 的 root 不可互相校验。**

## 二、回执字段映射

| 回执字段 | 在 CT 语义下的对应物 | 可映射？ |
|---|---|---|
| `run_id` | 无（CT 无运行概念） | ✗ |
| `files_digest` | 被提交数据摘要 | ~（可作 leaf 输入） |
| `subject_head` | 无 | ✗ |
| `bench_commit` | 无 | ✗ |
| `anchor` | SCT / inclusion proof / root | **仅当 anchor 类型为 CT** |
| `sig` | 签名者（CT 无） | ✗ |

**结论**：字段级只能部分映射；**锚级不可映射**。

## 三、什么时候用哪个

| 场景 | 建议 |
|---|---|
| 只需“某条记录被写进公开日志” | RFC9162/SCITT COSE receipt |
| 需要“多次评测结果的批量锚 + 可扩展追加” | MMR（我们的用法） |
| 需要与 SCITT 生态互操作 | 提供 CT profile 的适配器，而不是改 MMR |

## 四、我们不做的事

- 不声称 MMR 是“更好的 RFC9162”；
- 不把 MMR root 当作 CT root 验证；
- 不要求 SCITT 接受我们的 profile。

## 五、待补

- CT profile 适配器（把回执转成 RFC9162 leaf + inclusion proof）——**未实现**；
- 与 `draft-ietf-scitt-receipts-mmr-profile` 的逐条对照表——**未做**。
