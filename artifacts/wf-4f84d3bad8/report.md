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
| tc-c66d7d14 | createOrder | functional | P0 | passed | 34 |
| tc-3413d207 | createOrder | negative | P0 | failed | 40 |
| tc-acbe5b4e | createOrder | boundary | P0 | failed | 45 |
| tc-c75cc675 | submitPayment | functional | P0 | passed | 33 |
| tc-58f6f91b | submitPayment | negative | P0 | failed | 36 |
| tc-9c138db2 | submitPayment | boundary | P0 | failed | 30 |
| tc-321e0544 | queryPaymentStatus | functional | P0 | passed | 32 |
| tc-5f89483e | queryPaymentStatus | negative | P0 | failed | 31 |
| tc-581e09b1 | queryPaymentStatus | boundary | P0 | failed | 33 |

## 失败分析
### tc-3413d207
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。 历史缺陷参考：优先回归未登录支付、空 token、过期 token 三类场景。
- 相似历史缺陷：
  - `BUG-PAY-001` 支付接口未拒绝空 token 请求 相似度 `1.0`，状态 `closed`，负责人：支付服务负责人，匹配原因：模块相同, 用例类型匹配, 归因类型一致, 日志关键词匹配：assertionerror, validation
    回归参考：优先回归未登录支付、空 token、过期 token 三类场景。
  - `BUG-PAY-002` 金额边界值 0 被支付接口错误接受 相似度 `0.65`，状态 `closed`，负责人：订单支付负责人，匹配原因：模块相同, 归因类型一致, 日志关键词匹配：assertionerror
    回归参考：回归金额为 0、负数、最大金额和精度边界。

### tc-acbe5b4e
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。 历史缺陷参考：回归金额为 0、负数、最大金额和精度边界。
- 相似历史缺陷：
  - `BUG-PAY-002` 金额边界值 0 被支付接口错误接受 相似度 `1.0`，状态 `closed`，负责人：订单支付负责人，匹配原因：模块相同, 用例类型匹配, 归因类型一致, 日志关键词匹配：assertionerror, boundary, boundary check
    回归参考：回归金额为 0、负数、最大金额和精度边界。
  - `BUG-PAY-001` 支付接口未拒绝空 token 请求 相似度 `0.65`，状态 `closed`，负责人：支付服务负责人，匹配原因：模块相同, 归因类型一致, 日志关键词匹配：assertionerror
    回归参考：优先回归未登录支付、空 token、过期 token 三类场景。

### tc-581e09b1
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。 历史缺陷参考：回归金额为 0、负数、最大金额和精度边界。
- 相似历史缺陷：
  - `BUG-PAY-002` 金额边界值 0 被支付接口错误接受 相似度 `0.75`，状态 `closed`，负责人：订单支付负责人，匹配原因：用例类型匹配, 归因类型一致, 日志关键词匹配：assertionerror, boundary, boundary check
    回归参考：回归金额为 0、负数、最大金额和精度边界。

### tc-5f89483e
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。 历史缺陷参考：优先回归未登录支付、空 token、过期 token 三类场景。
- 相似历史缺陷：
  - `BUG-PAY-001` 支付接口未拒绝空 token 请求 相似度 `0.65`，状态 `closed`，负责人：支付服务负责人，匹配原因：用例类型匹配, 归因类型一致, 日志关键词匹配：assertionerror, validation
    回归参考：优先回归未登录支付、空 token、过期 token 三类场景。

### tc-58f6f91b
- 归因类型：`product`
- 置信度：`0.91`
- 归因说明：系统未正确拒绝非法输入，疑似产品校验逻辑缺失或实现不一致。
- 回归建议：补充或修正服务端/前端校验逻辑，然后重新执行该反向用例。 历史缺陷参考：优先回归未登录支付、空 token、过期 token 三类场景。
- 相似历史缺陷：
  - `BUG-PAY-001` 支付接口未拒绝空 token 请求 相似度 `1.0`，状态 `closed`，负责人：支付服务负责人，匹配原因：模块相同, 用例类型匹配, 归因类型一致, 日志关键词匹配：assertionerror, validation
    回归参考：优先回归未登录支付、空 token、过期 token 三类场景。
  - `BUG-PAY-002` 金额边界值 0 被支付接口错误接受 相似度 `0.65`，状态 `closed`，负责人：订单支付负责人，匹配原因：模块相同, 归因类型一致, 日志关键词匹配：assertionerror
    回归参考：回归金额为 0、负数、最大金额和精度边界。

### tc-9c138db2
- 归因类型：`product`
- 置信度：`0.88`
- 归因说明：边界输入的实际行为与预期不一致，疑似业务规则或边界处理缺陷。
- 回归建议：复核需求中的边界规则，修复后补充回归用例。 历史缺陷参考：回归金额为 0、负数、最大金额和精度边界。
- 相似历史缺陷：
  - `BUG-PAY-002` 金额边界值 0 被支付接口错误接受 相似度 `1.0`，状态 `closed`，负责人：订单支付负责人，匹配原因：模块相同, 用例类型匹配, 归因类型一致, 日志关键词匹配：assertionerror, boundary, boundary check
    回归参考：回归金额为 0、负数、最大金额和精度边界。
  - `BUG-PAY-001` 支付接口未拒绝空 token 请求 相似度 `0.65`，状态 `closed`，负责人：支付服务负责人，匹配原因：模块相同, 归因类型一致, 日志关键词匹配：assertionerror
    回归参考：优先回归未登录支付、空 token、过期 token 三类场景。

## 下一步建议
- 确认失败分类是否准确。
- 将已确认缺陷录入缺陷跟踪系统。
- 修复后优先回归 P0/P1 用例。
- 把本次失败模式沉淀到历史缺陷库。
