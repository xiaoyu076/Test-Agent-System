# Test Agent System

这是一个软件测试多 Agent 流程原型，当前已经包含：

- 文档加载与解析
- 测试计划生成
- 测试用例生成
- 测试计划/用例质量评审
- 执行调度
- 模拟执行器 / 命令执行器
- 结果采集
- 规则化失败分析
- 历史缺陷匹配与失败模式沉淀
- 流程状态与任务追踪
- 中文 Markdown 报告生成

## 交付文档入口

- [交付总索引.md](交付总索引.md)
- [快速启动与验收说明.md](快速启动与验收说明.md)
- [系统能力边界说明.md](系统能力边界说明.md)
- [标准示例运行结果说明.md](标准示例运行结果说明.md)
- [工程化接入说明.md](工程化接入说明.md)
- [真实项目落地说明.md](真实项目落地说明.md)
- [平台化闭环说明.md](平台化闭环说明.md)
- [平台真实接口接入准备说明.md](平台真实接口接入准备说明.md)
- [大模型接入实施边界与交付条件.md](大模型接入实施边界与交付条件.md)

## 运行模拟流程

```bash
python run.py --input samples/requirements.md
```

## 运行命令执行器

命令执行器可用于接入 pytest、playwright、接口测试脚本等真实测试工具。

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/command_executor.json
```

## 输出产物

产物会写入 `artifacts/<run_id>/`：

- `document.json`：文档解析结果
- `plan.json`：测试计划
- `cases.json`：测试用例
- `dispatch.json`：调度批次
- `results.json`：执行结果
- `analyses.json`：失败分析
- `summary.json`：运行摘要
- `report.md`：中文测试报告
- `workflow_trace.json`：流程状态与任务追踪

## 配置文件

- `test_agent_system/rules/failure_rules.json`：失败归因规则
- `test_agent_system/rules/report_profile.json`：报告章节和下一步建议
- `samples/command_executor.json`：命令执行器示例配置

## 接入真实接口测试脚本

当前已提供一个本地 API 测试脚本示例：`scripts/run_api_case.py`。它会接收 Agent 生成的用例信息，执行后输出结构化 JSON 证据文件。

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/api_command_executor.json
```

这条链路会把每条用例的命令、退出码、日志、覆盖率和证据文件路径写入 `results.json`，再交给失败分析 Agent 和报告 Agent 使用。

## 接口环境配置

`samples/api_environment.json` 用来描述真实接口环境：

- `base_url`：接口服务地址；使用 `mock://local` 时不访问真实网络。
- `headers`：请求头。
- `token`：鉴权 token，会自动放入 `Authorization: Bearer <token>`。
- `endpoints`：模块名到接口路径和方法的映射。

接真实后端时，只需要把 `base_url` 改成实际服务地址，例如：

```json
{
  "base_url": "http://127.0.0.1:8080",
  "token": "your-token"
}
```

## 用例数据池与断言规则

`samples/api_case_data.json` 用来配置请求参数和预期断言：

- `defaults`：所有用例的默认 payload 和断言。
- `case_types`：按 functional、negative、boundary、performance 覆盖默认配置。
- `modules`：按接口模块覆盖或补充请求参数。

脚本会按 `defaults -> case_types -> modules -> 当前用例信息` 的顺序合并 payload。断言当前支持：

- `expected_status_range`：期望 HTTP 状态码范围。
- `body_contains`：期望响应体包含指定字段。
- `max_duration_ms`：预留性能断言字段，后续可接入耗时校验。

## 证据目录隔离

命令执行器支持在 `artifact_dir` 中使用 `{run_id}` 占位符，例如：

```json
"artifact_dir": "artifacts/api_case_evidence/{run_id}"
```

这样每次 workflow 运行都会拥有独立证据目录，避免不同批次的 JSON 证据文件混在一起。

## 历史缺陷库

历史缺陷库用于增强失败分析 Agent。默认规则文件位于 `test_agent_system/rules/history_defects.json`，也可以通过命令行传入自定义文件：

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/command_executor.json --history-defects samples/history_defects.json
```

历史缺陷匹配会综合以下信息打分：

- 模块是否相同
- 用例类型是否匹配
- 归因类型是否一致
- 日志关键词是否命中

匹配结果会写入 `analyses.json` 和最终 `report.md`。

## 失败模式自动沉淀

当失败分析没有匹配到历史缺陷时，系统会自动生成 `defect_candidates.json`。候选缺陷会按根因、用例类型和日志签名去重，并在报告的“待沉淀失败模式”章节展示。

可以用空历史缺陷库验证该能力：

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/command_executor.json --history-defects samples/empty_history_defects.json
```

人工确认后，可将 `defect_candidates.json` 中的 `suggested_history_defect` 合并到历史缺陷库。

## 测试计划/用例质量评审

系统会在用例执行前自动生成 `quality_review.json`，用于检查测试计划和测试用例质量。当前评审内容包括：

- 测试计划是否包含范围、策略、风险、准入/准出标准。
- 用例是否包含标题、步骤、优先级和预期结果。
- 每个测试范围是否都有用例覆盖。
- 核心模块是否覆盖 functional、negative、boundary。
- 是否存在重复或高度相似用例。

质量评审结果会写入最终 `report.md` 的“质量评审”章节。

## 真实系统适配层

`scripts/run_api_case.py` 现在支持更接近真实项目的接入方式：

- `--profile`：选择 `mock`、`dev`、`staging` 等环境 profile。
- `API_TOKEN` 等环境变量：配置文件里可以用 `${API_TOKEN}` 读取密钥，避免写死。
- `samples/api_request_templates.json`：定义 path 参数、query 参数和 header 覆盖。
- `hooks.setup / hooks.teardown`：为测试数据准备和清理留出入口。

建议先用 mock 跑通，再切换 dev 或 staging：

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/api_command_executor.json
```

如果要切换到 dev 环境，可以把 `samples/api_command_executor.json` 里的 `--profile` 改成 `dev`，并在运行前设置 `API_TOKEN`。

## 快速启动与验收

如果你想直接按交付流程走，建议先看这份说明：

- [快速启动与验收说明.md](快速启动与验收说明.md)

交付验收脚本：

```bash
python scripts/verify_delivery.py --artifact-dir artifacts/wf-52dae3bac6
```

## 工程化运行入口

真实项目建议使用项目级配置统一运行：

```bash
python scripts/run_project.py --project-config samples/projects/order_payment_mock.json
```

运行成功后可自动验收并归档核心产物到 `artifacts/archive/<project_id>/<run_id>/`。

## 真实项目接入

先做配置校验，再替换真实项目资料：

```bash
python scripts/validate_real_project.py --project-config samples/projects/real_project_template.json --allow-template
```

真实项目资料替换完成后，再运行统一入口：

```bash
python scripts/run_project.py --project-config samples/projects/real_project_template.json
```

## 平台化闭环

先生成本地平台闭环产物，再接真实 Jira、禅道、Tapd 或报告平台：

```bash
python scripts/platform_close_loop.py --platform-config samples/platform/platform_config.json --artifact-dir artifacts/projects/order-payment/wf-538506741d --include-history
```

## 平台真实接口接入准备

把本地平台闭环产物转换为 Jira、禅道、Tapd、企业微信、飞书、邮件和看板平台的请求规格：

```bash
python scripts/platform_api_adapter.py --integration-config samples/platform/platform_integrations_config.json --run-id wf-538506741d --allow-template --emit-curl
```

