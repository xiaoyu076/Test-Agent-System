# Test Agent System

这是一个软件测试多 Agent 流程原型。当前系统已经完成规则化测试闭环，并接入可选的大模型增强能力。默认仍使用本地规则流程；只有显式传入 LLM 参数时，指定 Agent 才会调用大模型。

## 当前能力

- 文档加载与解析
- 测试计划生成
- 测试用例生成
- 测试计划/用例质量评审
- 执行调度
- 模拟执行器 / 命令执行器
- API mock/dev/staging 适配脚本
- 结果采集
- 规则化失败分析
- 历史缺陷匹配
- 失败模式自动沉淀
- 流程状态与任务追踪
- 中文 Markdown 报告生成
- 大模型增强测试计划、测试用例、失败分析和报告摘要

## 最新大模型接入状态

已完成 A-E 阶段：

- 阶段 A：LLM 基础设施
- 阶段 B：测试计划生成 Agent 接入
- 阶段 C：测试用例生成 Agent 接入
- 阶段 D：失败分析 Agent 增强
- 阶段 E：报告摘要增强

暂不接入：

- `DocumentParserAgent`：文档解析增强影响下游源头数据，后续单独实施。
- `QualityReviewAgent`：继续保持确定性规则评审。
- `ExecutionDispatcherAgent`：继续保持确定性调度。
- `ResultCollectorAgent`：继续保持确定性结果采集。

大模型接入原则：

- 默认关闭：`--llm-provider none`
- 编排器仍由本地代码控制
- LLM 输出必须是 JSON
- LLM 输出必须经过本地校验
- LLM 失败后回退规则实现
- API key 只从环境变量读取

## 目录入口

- `run.py`：命令行入口
- `test_agent_system/cli.py`：参数解析与流程启动
- `test_agent_system/orchestrator.py`：多 Agent 编排器
- `test_agent_system/schemas.py`：核心数据结构
- `test_agent_system/llm/client.py`：统一 LLM 客户端
- `test_agent_system/llm/schemas.py`：LLM 输出校验
- `test_agent_system/llm/prompts/`：LLM prompt 模板
- `scripts/verify_delivery.py`：交付验收脚本
- `scripts/run_project.py`：项目级统一运行入口

## 交付文档入口

- [交付总索引.md](交付总索引.md)
- [快速启动与验收说明.md](快速启动与验收说明.md)
- [系统能力边界说明.md](系统能力边界说明.md)
- [标准示例运行结果说明.md](标准示例运行结果说明.md)
- [工程化接入说明.md](工程化接入说明.md)
- [真实项目落地说明.md](真实项目落地说明.md)
- [平台化闭环说明.md](平台化闭环说明.md)
- [平台真实接口接入准备说明.md](平台真实接口接入准备说明.md)

## 运行规则模式

规则模式是默认模式，不会调用大模型。

```bash
python run.py --input samples/requirements.md
```

使用命令执行器：

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/api_command_executor.json
```

## 启用大模型

PowerShell 示例：

```powershell
$env:OPENAI_API_KEY="your-api-key"

python run.py `
  --input samples/requirements.md `
  --executor command `
  --executor-config samples/api_command_executor.json `
  --llm-provider openai `
  --llm-model gpt-4.1-mini `
  --llm-agents plan,cases
```

启用多个 Agent：

```powershell
$env:OPENAI_API_KEY="your-api-key"

python run.py `
  --input samples/requirements.md `
  --executor command `
  --executor-config samples/api_command_executor.json `
  --llm-provider openai `
  --llm-model gpt-4.1-mini `
  --llm-agents plan,cases,failure,report
```

兼容本地或私有 OpenAI-style 接口：

```powershell
python run.py `
  --input samples/requirements.md `
  --llm-provider local `
  --llm-model your-model `
  --llm-base-url http://127.0.0.1:8000/v1 `
  --llm-agents plan,cases
```

## LLM 参数

- `--llm-provider`：`none`、`openai`、`azure`、`local`
- `--llm-model`：模型名或 Azure deployment 名
- `--llm-base-url`：Azure、本地或兼容接口地址
- `--llm-api-key-env`：读取 API key 的环境变量名，默认 `OPENAI_API_KEY`
- `--llm-agents`：启用的 Agent，支持 `plan,cases,failure,report`
- `--llm-timeout`：超时时间，默认 60 秒
- `--llm-max-retries`：请求失败重试次数，默认 1
- `--llm-api-version`：Azure API version

## 阶段边界与交付条件

阶段 A：LLM 基础设施

- 边界：新增 LLMClient、prompt、JSON 校验、CLI 参数、编排器注入。
- 交付条件：默认规则模式不变；LLM 参数可解析；只对指定 Agent 注入。

阶段 B：测试计划生成

- 边界：只增强 `TestPlanGeneratorAgent`。
- 交付条件：`plan.json` 字段完整；LLM 失败可回退规则逻辑。

阶段 C：测试用例生成

- 边界：只增强 `TestCaseGeneratorAgent`。
- 交付条件：`cases.json` 字段完整；质量评审可继续运行。

阶段 D：失败分析增强

- 边界：规则归因和历史缺陷匹配仍是主路径，LLM 只增强说明和建议。
- 交付条件：`analyses.json` 可生成；历史缺陷匹配结果不丢失；LLM 失败可回退。

阶段 E：报告摘要增强

- 边界：固定 Markdown 报告结构仍由本地代码生成，LLM 只补摘要和下一步建议。
- 交付条件：`report.md` 章节完整；LLM 失败仍能生成报告。

阶段 F：文档解析增强

- 边界：暂不实施。
- 交付条件：后续单独评估和验收。

## 输出产物

产物会写入 `artifacts/<run_id>/`：

- `document.json`：文档解析结果
- `plan.json`：测试计划
- `cases.json`：测试用例
- `quality_review.json`：测试计划/用例质量评审
- `dispatch.json`：调度批次
- `results.json`：执行结果
- `analyses.json`：失败分析
- `defect_candidates.json`：待沉淀失败模式
- `summary.json`：运行摘要
- `report.md`：中文测试报告
- `workflow_trace.json`：流程状态与任务追踪

## 交付验收

运行一次 workflow 后执行：

```bash
python scripts/verify_delivery.py
```

也可以指定产物目录：

```bash
python scripts/verify_delivery.py --artifact-dir artifacts/<run_id>
```

验收条件：

- 核心产物完整
- `workflow_trace.json` 状态为 `passed`
- `summary.json` 状态为 `passed`
- `report.md` 包含质量评审和流程追踪章节

## 接入真实接口测试脚本

当前已提供本地 API 测试脚本示例：`scripts/run_api_case.py`。它会接收 Agent 生成的用例信息，执行后输出结构化 JSON 证据文件。

```bash
python run.py --input samples/requirements.md --executor command --executor-config samples/api_command_executor.json
```

接口环境配置位于 `samples/api_environment.json`：

- `base_url`：接口服务地址；使用 `mock://local` 时不访问真实网络
- `headers`：请求头
- `token`：鉴权 token，会自动放入 `Authorization: Bearer <token>`
- `endpoints`：模块名到接口路径和方法的映射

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
