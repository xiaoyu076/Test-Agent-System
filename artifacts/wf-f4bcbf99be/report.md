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
| tc-31216212 | createOrder | functional | P0 | passed | 99 |
| tc-17a36768 | createOrder | negative | P0 | failed | 104 |
| tc-c0df649a | createOrder | boundary | P0 | failed | 98 |
| tc-70192ef8 | submitPayment | functional | P0 | passed | 1 |
| tc-c8882dd0 | submitPayment | negative | P0 | failed | 105 |
| tc-023781a6 | submitPayment | boundary | P0 | failed | 95 |
| tc-0764c0bf | queryPaymentStatus | functional | P0 | passed | 98 |
| tc-549e0a33 | queryPaymentStatus | negative | P0 | failed | 95 |
| tc-76712f60 | queryPaymentStatus | boundary | P0 | failed | 99 |

## 失败分析
### tc-17a36768
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。

### tc-c0df649a
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。

### tc-549e0a33
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。

### tc-76712f60
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。

### tc-023781a6
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。

### tc-c8882dd0
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。

## 下一步建议
- 确认失败分类是否准确。
- 将已确认缺陷录入缺陷跟踪系统。
- 修复后优先回归 P0/P1 用例。
- 把本次失败模式沉淀到历史缺陷库。
