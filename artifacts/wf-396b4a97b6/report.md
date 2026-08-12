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
- 待沉淀失败模式：`2`

## 测试计划
- 测试范围：createOrder, submitPayment, queryPaymentStatus
- 测试策略：smoke, functional, regression, security, boundary, negative
- 风险点：支付超时, 权限异常, 边界金额输入, auth, payment, order, environment, negative, boundary
- 准入标准：requirements are readable; test environment is available; core references are confirmed
- 准出标准：critical cases are executed; blockers are analyzed; report is generated

## 用例明细
| 用例 ID | 模块 | 类型 | 优先级 | 状态 | 耗时(ms) |
| --- | --- | --- | --- | --- | --- |
| tc-217b6cc5 | createOrder | functional | P0 | passed | 32 |
| tc-02ab8005 | createOrder | negative | P0 | failed | 37 |
| tc-ceb190fd | createOrder | boundary | P0 | failed | 33 |
| tc-bb7d06bb | submitPayment | functional | P0 | passed | 33 |
| tc-4fc0dd7f | submitPayment | negative | P0 | failed | 30 |
| tc-4513adc4 | submitPayment | boundary | P0 | failed | 31 |
| tc-f54e2345 | queryPaymentStatus | functional | P0 | passed | 31 |
| tc-8bb97681 | queryPaymentStatus | negative | P0 | failed | 34 |
| tc-3622d685 | queryPaymentStatus | boundary | P0 | failed | 33 |

## 失败分析
### tc-02ab8005
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。
- 相似历史缺陷：未匹配到

### tc-ceb190fd
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。
- 相似历史缺陷：未匹配到

### tc-3622d685
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。
- 相似历史缺陷：未匹配到

### tc-8bb97681
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。
- 相似历史缺陷：未匹配到

### tc-4513adc4
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。
- 相似历史缺陷：未匹配到

### tc-4fc0dd7f
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。
- 相似历史缺陷：未匹配到

## 待沉淀失败模式
### cand-eb0652f3
- 标题：待确认失败模式：negative / product / assertionerror validation
- 状态：`pending_review`
- 归因类型：`product`
- 用例类型：`negative`
- 涉及模块：createOrder, queryPaymentStatus, submitPayment
- 影响用例：tc-02ab8005, tc-8bb97681, tc-4fc0dd7f
- 建议负责人：支付服务负责人
- 触发原因：失败分析未匹配到历史缺陷，系统自动生成待确认候选。
- 样例日志：AssertionError: validation failed for tc-02ab8005; AssertionError: validation failed for tc-8bb97681; AssertionError: validation failed for tc-4fc0dd7f

### cand-4b1c1b51
- 标题：待确认失败模式：boundary / product / assertionerror boundary check
- 状态：`pending_review`
- 归因类型：`product`
- 用例类型：`boundary`
- 涉及模块：createOrder, queryPaymentStatus, submitPayment
- 影响用例：tc-ceb190fd, tc-3622d685, tc-4513adc4
- 建议负责人：支付服务负责人
- 触发原因：失败分析未匹配到历史缺陷，系统自动生成待确认候选。
- 样例日志：AssertionError: boundary check failed for tc-ceb190fd; AssertionError: boundary check failed for tc-3622d685; AssertionError: boundary check failed for tc-4513adc4


## 下一步建议
- 确认失败分类是否准确。
- 将已确认缺陷录入缺陷跟踪系统。
- 修复后优先回归 P0/P1 用例。
- 把本次失败模式沉淀到历史缺陷库。
