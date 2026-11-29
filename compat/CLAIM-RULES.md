# UIBC-compatible (public vectors v0.1.0) — 声明规则

> 目的：让“UIBC-compatible”成为一个**可执行、可复核、无中介**的声明，而不是一句营销词。  
> 本规则不构成认证，不收取费用，不代表 UIBC 或任何组织背书。

## 一、定义

一个实现可以声明 **“UIBC-compatible (public vectors v0.1.0)”**，当且仅当：

1. 它用**本目录 `vectors/vectors.json`** 的 20 条向量运行自己的回执校验逻辑；
2. 结果是 **20/20**：5 条有效回执全部通过，15 条篡改回执全部拒绝；
3. 它公开记录：`vectors_sha256`、`verifier_commit`、`profile_version`、`run_at`。

三条缺一不可。只跑通 19 条 = 未通过。

## 二、声明必须带的东西（少一样即无效）

```text
Claim: UIBC-compatible (public vectors v0.1.0)
vectors_sha256: <sha256 of vectors.json>
verifier_commit: <your repo commit that runs the vectors>
profile_version: uibc-evaluation-receipt/0.1.0
run_at: <ISO 8601>
result: 20/20
```

没有 `vectors_sha256` 的声明**无法核对**，视为无效。

## 三、允许 / 禁止的措辞

| ✅ 可以说 | ❌ 不能说 |
|---|---|
| “Passes UIBC public vectors v0.1.0 (20/20)” | “UIBC 认证/官方认证” |
| “UIBC-compatible receipt format (v0.1.0)” | “UIBC 标准/国际标准” |
| “回执可离线验签，见 vectors_sha256” | “唯一/首家/全面兼容” |

## 四、失效与撤回

出现以下任一情况，声明**立即失效**：
1. `vectors.json` 变更（sha256 不同）；
2. 你的校验逻辑变更但未重跑；
3. 被发现只跑了部分向量；
4. 用本声明暗示认证、排名或官方地位。

**我们不做撤销名单**；失效由声明方自行更正，第三方可用 `vectors_sha256` 核对。

## 五、为什么不做成“认证”

- 认证需要主体、责任、申诉、保险——我们现在都没有；
- 认证会制造“交钱过关”的激励，破坏可复跑性；
- 声明式兼容的成本低，谁都能自证，反而更容易被采用。

## 六、与“必须引用”的关系

我们不要求引用。但**声明里必须带 `vectors_sha256`**——这就是事实上的引用：别人核对时只能指向这份向量集。
