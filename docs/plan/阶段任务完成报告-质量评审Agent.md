# 阶段任务完成报告：测试计划/用例质量评审 Agent

## 阶段目标

本阶段目标是在测试执行前增加质量评审能力，对测试计划和测试用例进行结构化检查，提前发现范围缺失、策略缺失、用例不可执行、覆盖不足和重复用例等问题，并将评审结果写入报告。

## 完成内容

1. 扩展数据结构：
   - 新增 `QualityIssue` 数据模型。
   - 新增 `QualityReview` 数据模型。
   - `WorkflowResult` 新增 `quality_review` 字段。
2. 新增质量评审 Agent：
   - 文件：`test_agent_system/agents/quality_reviewer.py`
   - 检查测试计划必填项：scope、strategy、risk_items、entry_criteria、exit_criteria。
   - 检查测试策略是否包含 regression。
   - 检查用例关键字段：title、steps、expected_result、priority。
   - 检查测试范围是否都有用例覆盖。
   - 检查核心模块是否覆盖 functional、negative、boundary。
   - 检查重复或高度相似用例。
3. 改造编排器：
   - 在用例生成后、执行调度前运行质量评审。
   - 保存 `quality_review.json`。
   - `summary.json` 新增 quality_score、quality_grade、quality_issue_count。
4. 改造报告生成器：
   - 执行概览展示质量评分和质量问题数。
   - 报告新增“质量评审”章节。
   - 展示通过检查、阻塞问题、警告问题和修复建议。
5. 更新 README：
   - 增加测试计划/用例质量评审说明。

## 验证命令

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/api_command_executor.json
```

## 验证结果

- 最新运行 ID：`wf-ff4cfe7be2`
- 生成用例数：9
- 质量评分：100
- 质量等级：A
- 质量问题数：0
- `quality_review.json` 已生成。
- `summary.json` 已包含质量评审摘要。
- `report.md` 已包含“质量评审”章节。

## 关键产物

- 质量评审 Agent：`test_agent_system/agents/quality_reviewer.py`
- 质量评审结果：`artifacts/wf-ff4cfe7be2/quality_review.json`
- 最新测试报告：`artifacts/wf-ff4cfe7be2/report.md`

## 下阶段任务

下一阶段建议实现“真实系统适配层”：

1. 新增环境变量和密钥读取能力，避免 token 写死在 JSON 文件中。
2. 支持按环境切换测试配置，如 dev、test、staging。
3. 为 API 脚本增加更完整的请求模板，包括 path 参数、query 参数、headers 覆盖。
4. 支持测试数据准备和清理 hook。
5. 增加真实接口调用失败时的网络、鉴权、数据、断言分类。
