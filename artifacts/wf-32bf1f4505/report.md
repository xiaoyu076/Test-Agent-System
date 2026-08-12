# 测试报告 - 订单支付接口需求

## 执行概览
- 来源文档：`requirements.md`
- 用例总数：`9`
- 通过：`3`
- 失败：`6`
- 阻塞：`0`
- 跳过：`0`
- 通过率：`33.33%`
- 风险等级：`高`

## 测试计划
- 测试范围：createOrder, submitPayment, queryPaymentStatus
- 测试策略：smoke, functional, regression, security, boundary, negative
- 风险点：支付超时, 权限异常, 边界金额输入, auth, payment, order, environment, negative, boundary
- 准入标准：requirements are readable; test environment is available; core references are confirmed
- 准出标准：critical cases are executed; blockers are analyzed; report is generated

## 用例明细
| 用例 ID | 模块 | 类型 | 优先级 | 状态 | 耗时(ms) |
| --- | --- | --- | --- | --- | --- |
| tc-7c6a54d6 | createOrder | functional | P0 | passed | 431 |
| tc-77a7f06c | createOrder | negative | P0 | failed | 140 |
| tc-179bb56b | createOrder | boundary | P0 | failed | 234 |
| tc-382ef00c | submitPayment | functional | P0 | passed | 262 |
| tc-cf6fe5ca | submitPayment | negative | P0 | failed | 494 |
| tc-a024d190 | submitPayment | boundary | P0 | failed | 304 |
| tc-4f6295ac | queryPaymentStatus | functional | P0 | passed | 153 |
| tc-6eaf9b48 | queryPaymentStatus | negative | P0 | failed | 164 |
| tc-adedd601 | queryPaymentStatus | boundary | P0 | failed | 130 |

## 失败分析
### tc-179bb56b
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。

### tc-77a7f06c
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。

### tc-6eaf9b48
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。

### tc-adedd601
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。

### tc-a024d190
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。

### tc-cf6fe5ca
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。

## 下一步建议
- 确认失败分类是否准确。
- 将已确认缺陷录入缺陷跟踪系统。
- 修复后优先回归 P0/P1 用例。
- 把本次失败模式沉淀到历史缺陷库。
