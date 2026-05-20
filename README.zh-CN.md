<h1 align="center">OpenAPA</h1>

<p align="center">
  Open Agentic Process Automation (Open APA) 是一个跨平台的Computer-Use Agent。
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Python->=3.8-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Cross--Platform-lightgrey?style=flat-square" alt="Platform">
</p>

---

## 概述

OpenAPA (Open Agentic Process Automation) 是一个跨平台的Computer-Use Agent。其核心架构在参考 **Agent-S (Large Multimodal Agents for the Browser and Desktop)** 的设计理念基础上，结合多模态大模型（LMM）的感知与推理能力，实现了复杂 GUI 任务的自动化执行。本报告将重点从知识获取、知识共享、提前规划、Session 剪枝以及多 Agent 协同五个维度阐述 OpenAPA 的技术实现。

## 核心特性

- **跨平台支持**: 原生支持 Windows, macOS, 和 Linux 操作系统。
- **可插拔的模型后端**: 轻松无缝切换 OpenAI, Anthropic, Gemini 等各种大语言模型。
- **精准的视觉定位 (Grounding)**: 利用专用的 Grounding Agent 进行像素级 UI 交互，无需依赖脆弱的 HTML/DOM 结构。
- **SOTA 评测表现**: 其核心架构在严苛的 OSWorld 评测基准中取得了顶尖成绩。

## 系统架构

```mermaid
graph TD
    %% 主流程
    User([用户任务指令]) --> KlickAgent["KlickAgent (核心调度器)"]
    
    subgraph "OpenAPA 核心架构"
        subgraph "KlickAgent 决策循环"
            Reflection["1. 反思 (Reflection)<br>基于当前截图与上一步动作进行评估"]
            Decision["2. 决策 (Decision)<br>基于反思结果与历史轨迹生成下一步动作"]
            Reflection --> Decision
        end
        KlickAgent -.-> Reflection
        
        %% 动作执行与派发中枢
        KlickExecutor["KlickExecutor<br>(动作派发与代码执行)"]
        
        %% 专业 Agent 层
        subgraph "专业 Agent"
            CodeAgent["CodeAgent<br>(复杂数据与代码处理)"]
            GroundingAgent["GroundingAgent<br>(UI 视觉坐标定位)"]
        end
        
        %% LMM 层
        subgraph "多模态大模型层"
            MainLMM(("主模型 LMM<br>(如: Gemini)"))
            GroundingLMM(("Grounding 模型<br>(如: Doubao-seed)"))
        end
    end

    %% 环境
    Environment["目标操作系统 / GUI 环境"]

    %% 节点连接
    Decision -- "3. 将决策动作交由执行器" --> KlickExecutor
    KlickExecutor -- "4a. 若为 Code 操作：委派给 CodeAgent" --> CodeAgent
    CodeAgent -- "返回执行结果" --> KlickExecutor
    KlickExecutor -- "4b. 若为 UI 操作：向 GroundingAgent 查询坐标" --> GroundingAgent
    GroundingAgent -- "返回 (x,y)" --> KlickExecutor
    
    %% 模型连接
    Reflection -. "分析评估" .-> MainLMM
    Decision -. "推理规划" .-> MainLMM
    CodeAgent -. "逻辑推理" .-> MainLMM
    GroundingAgent -. "视觉感知与定位" .-> GroundingLMM
    
    %% 执行闭环
    KlickExecutor -- "5. 调用 exec() 执行<br>pyautogui 或系统指令" --> Environment
    Environment -- "6. 反馈新截图与<br>环境状态观测" --> Reflection
```

## 核心技术实现

- **知识获取与共享 (Knowledge Acquisition and Sharing)**：为了消除大模型的幻觉问题，系统将依赖模型内部知识的行为转化为主动的外部获取。获取到的知识会持久化在全局运行时上下文中，通过提示词注入实现在不同代理以及多步骤间的闭环共享。
- **提前规划执行计划 (Advance Planning)**：系统引入了层次化规划架构。在任务启动阶段，由专门的规划引擎生成高层级的执行计划，强调“目标导向”而非“动作细节”。在执行过程中，反思机制会根据实时轨迹动态更新计划进度，并根据环境反馈及时修正后续步骤，确保代理在长序列任务中不偏离主轴。
- **Session 剪枝 (Session Pruning)**：针对长时会话导致的 Token 爆发，会话管理模块实现了自动化的上下文管理。通过“滑动窗口”策略动态保留核心思维轨迹和最近的高分辨率截图；同时，系统内置了基于 Token 预算的强制剪枝逻辑，优先保留系统指令与最新观察，在大幅降低 API 成本的同时，显著提升了推理响应速度和模型的指令遵循能力。
- **UI-Agent 与 Code-Agent 协调 (Agent Coordination)**：系统构建了清晰的协同作业流水线，强调两者的互补分工。在 Office 办公或复杂 Web 交互等场景中，鉴于单纯代码难以直接驱动复杂 GUI 逻辑，代码代理（Code-Agent）专注于大规模数据的清洗、转换与计算等高性能处理任务；而 UI 交互代理（UI-Agent）则负责高层级的视觉元素定位、复杂工作流编排及交互操作。两者通过“委派-执行-验证”的闭环机制实现协同：代码执行后的结果必须由 UI 代理进行视觉确认。这种“数据归代码，操作归 UI”的分工模式及闭环验证极大增强了复杂任务的鲁棒性。

## 快速开始

### 安装

```bash
git clone https://github.com/laiye-ai/open-apa.git
cd open-apa
pip install -r requirements.txt
pip install -e .
```

### 在本机运行 Agent 测试

要在您的本机环境上单独运行并测试 OpenAPA，您可以使用内置的 `klick_runner.py` 脚本。这是执行独立计算机使用任务的测试入口。

**1. 配置参数**

> **重要提示:** OpenAPA 严重依赖于对桌面环境的视觉观察。您**必须**为主代理配置支持视觉的多模态大模型 (LMMs) (例如: GPT-4o, Claude 3.5 Sonnet, Gemini 1.5/2.0 Pro)。纯文本大模型无法正常工作。

在运行任务之前，请在 `conf/conf.yaml` 中配置您的 API 密钥和所需使用的模型：

```yaml
# 主模型配置（用于推理、规划和生成代码）
model:
  engine_type: "openai"      # 引擎类型, 如 openai, anthropic, gemini
  model: "gemini"            # 模型名称
  base_url: "https://..."    # API 接口地址
  api_key: "your_api_key"    # 您的 API Key

# Grounding 模型配置（用于视觉识别与坐标定位）
grounding:
  engine_type: "openai"
  model: "doubao-seed-1-8-251228"
  base_url: "https://..."
  api_key: "your_api_key"
```

**2. 自定义与运行测试任务**
`klick_runner.py` 脚本底部的 `if __name__ == "__main__":` 代码块中内置了一个 `task_list`。默认情况下，它会执行一个示例任务（如打开记事本打字并保存）。

要测试您自己的任务，请按照以下步骤操作：
1. 打开 `scripts/klick_runner.py` 文件。
2. 找到文件底部的 `task_list` 数组。
3. 修改或新增一个任务字典，输入您的自然语言指令：
   ```python
   {
       'task': "打开 Chrome 浏览器，搜索今天东京的天气，并截图保存到桌面。",
       'output_dir': os.path.join(os.getcwd(), "test_outputs/my-custom-task/"),
       'max_steps': 15  # 设置最大执行步数以防止死循环
   }
   ```
4. 修改 `test_idx` 变量的值，使其指向您新配置的任务索引。
5. 运行脚本：
   ```bash
   python scripts/klick_runner.py
   ```
   Agent 的推理日志以及每一步的屏幕截图都会保存在您指定的 `output_dir` 目录中。

### 使用 `openapa` 命令行工具

完成 `pip install -e .` 之后会注册一个 `openapa` 命令，可以在不改源码的前提下直接跑任务。

**1. 首次配置 — 交互式引导**

```bash
openapa config init                      # 写入 ~/.openapa/conf.yaml
```

向导会按字段逐项引导您填写（主模型、Grounding 模型、截图分辨率、运行器默认值），每一项都做格式校验。括号内是默认值，直接回车即接受；`api_key` 通过 `getpass` 隐藏输入。

其他配置子命令：

```bash
openapa config show                      # 打印当前生效的配置（api_key 脱敏）
openapa config set model.api_key sk-xxx  # 修改单个字段，原有注释保留
openapa config unset screenshot.height
openapa config check                     # 调用主模型 + Grounding 模型做连通性自测
```

配置文件搜索顺序（先命中先用）：`-c <path>` → `$OPENAPA_CONFIG` 环境变量 → `~/.openapa/conf.yaml`。**CWD 下的 `./conf/conf.yaml` 不会被自动读取**——避免"执行结果取决于 shell 当前目录"这种隐式陷阱；若要使用项目本地配置，请显式 `-c conf/conf.yaml`。

`openapa config set/unset` 与附件抽取功能依赖一些额外的包：

```bash
pip install -r requirements-cli.txt      # ruamel.yaml, pypdf, python-docx, openpyxl
```

**2. 运行单个任务**

```bash
# 直接传入任务文本
openapa run "打开记事本，输入 Hello"

# 从文本文件读取（支持长任务 / 多行 / 中文）
openapa run -f tasks/long_task.txt

# 自定义日志目录 + 最大步数
openapa run "..." -o test_outputs/foo -n 50

# 仅加载配置、不调用 LLM，做本地连通性预检
openapa run "..." --dry-run
```

默认输出目录为 `test_outputs/run_<timestamp>/`，包含 `runner.log`、`step_*.png` 截图、`llm_call_log.jsonl`。退出码：`0` = 任务 DONE，`1` = FAIL 或达到最大步数，`2` = 配置/参数错误，`3` = 运行时异常。

**3. 包含附件（PDF/DOCX/XLSX/图片）的任务**

通过 YAML 清单声明附件：

```yaml
# tasks/with_attachments.yaml
name: reimbursement
instruction: |
  请在公司系统上提交一份报销单。
  附件为发票 PDF 与对应的支付截图。
attachments:
  - path: ./files/invoice_01.pdf            # 文档：CLI 抽取文本并嵌入任务描述
  - path: ./files/payment_01.jpg            # 图片：作为多模态内容发给 plan 模型
    label: 支付截图 #1
  - path: ./files/invoice_02.pdf
  - path: ./files/payment_02.jpg
max_steps: 100
```

```bash
openapa run -m tasks/with_attachments.yaml
```

图片以多模态形式送到 plan LMM；PDF / DOCX / XLSX / 纯文本会被抽取为文本，以 `<<<attachment ...>>> ... <<<end attachment>>>` 块嵌入任务指令。

**4. 批量任务**

```yaml
# tasks/regression.yaml
tasks:
  - name: notepad-hello
    instruction: 打开记事本，输入 'Hello'，另存为 test.txt
    max_steps: 20
  - name: image-rearrange
    instruction: 把桌面上 tilearray.png 垂直切成三段……
    max_steps: 20
```

```bash
openapa batch tasks/regression.yaml -o test_outputs/regression --continue-on-error
```

每条子任务独立写入 `<output_base>/<name>/` 目录，根目录额外产出 `batch_summary.json`。

**5. 前置准备代码 `prepare_code`**

清单中可声明 Python 片段，Agent 启动前先执行（例如启动应用、粘贴文本）。因为是 `exec()` 任意代码，CLI 要求显式开关：

```yaml
prepare_code:
  - inline: |
      import pyautogui, time
      pyautogui.hotkey('win'); time.sleep(1)
      pyautogui.write('notepad'); pyautogui.press('enter')
  - path: ./prepare/extra_setup.py
```

```bash
openapa run -m tasks/with_prepare.yaml --allow-prepare
```

不加 `--allow-prepare`，运行会以退出码 2 中止并提示原因。

**6. 常用参数速查**

| 参数 | 适用 | 用途 |
| --- | --- | --- |
| `-c, --config` | run / batch / config | 覆盖配置文件路径 |
| `-o, --log-output-dir` | run | 日志/截图输出目录 |
| `-n, --max-steps` | run | Agent 最大迭代步数 |
| `-f, --task-file` | run | 从文件读任务文本（`-` 表示 stdin） |
| `-m, --manifest` | run | 结构化 YAML/JSON 任务清单 |
| `-p, --prepare` | run | 追加 prepare 代码文件（可重复） |
| `--allow-prepare` | run / batch | 允许执行清单中的 prepare 代码 |
| `--keep-output` | run / batch | 不清空已存在的输出目录 |
| `--dry-run` | run / batch | 加载配置 + 解析附件，不调用 LLM |
| `--only NAMES` | batch | 仅运行指定的子任务（逗号分隔） |
| `--continue-on-error` | batch | 子任务失败后继续往下跑 |

## 目录结构

```text
open-apa/
├── agent_core/             # 核心多智能体框架
│   ├── agents/             # 各类代理的实现 (Klick, Code, Grounding)
│   ├── cli/                # `openapa` 命令行：入口、子命令、任务加载、附件抽取
│   ├── common/             # 通用工具与校验器
│   ├── lmms/               # 大语言模型接口封装 (OpenAI, Anthropic, Gemini)
│   ├── observer/           # 运行时上下文与日志记录
│   └── runner.py           # 库 API：完整封装 run_klick_agent_task
├── benchmark_test/         # 评测基准集成脚本
│   └── osworld_setup/      # OSWorld 评测运行器
├── conf/                   # 配置文件
│   └── conf.yaml           # 模型与运行时配置
├── scripts/                # 执行入口
│   └── klick_runner.py     # 运行 OpenAPA 任务的主脚本
├── tools/                  # 辅助工具与分析器
│   └── osworld_replay/     # 用于回放 OSWorld 轨迹的工具
├── setup.py                # 项目安装脚本
├── requirements.txt        # 核心 Python 依赖
└── requirements-cli.txt    # CLI 可选依赖（附件抽取、ruamel.yaml）
```

## OSWorld 评测成绩

OpenAPA 在 OSWorld 评测基准上进行了测试，评测集包含了 361 个任务（不包含 Google Drive 相关任务）。在跨应用的各项复杂任务中，系统均取得了优异的成绩：

**评测所用模型:**
- **Main Agent & Code Agent:** `gemini-3.1-pro-preview`
- **Grounding Model:** `doubao-seed-1-8-251228`

**整体表现:**
- **总得分 (Total score):** 282.8 / 361
- **平均得分率 (Average score):** 78.34%

**各应用领域得分细则 (Score Breakdown by Domain):**

| 应用领域 (Domain) | 得分 (Score) | 任务总数 (Total Tasks) |
| :--- | :---: | :---: |
| Chrome | 32.96 | 46 |
| GIMP | 22.0 | 26 |
| LibreOffice Calc | 44.0 | 47 |
| LibreOffice Impress | 38.96 | 47 |
| LibreOffice Writer | 17.0 | 23 |
| Multi Apps | 61.14 | 93 |
| OS | 20.0 | 24 |
| Thunderbird | 12.0 | 15 |
| VLC | 15.75 | 17 |
| VS Code | 19.0 | 23 |

### OSWorld 评测集成

OpenAPA 可以无缝集成到 [OSWorld 评测基准](https://github.com/xlang-ai/OSWorld) 中，以在真实的操作系统环境中评估计算机使用智能体。

#### 评测复现步骤

**1. 准备 OSWorld 环境**
首先，请克隆 OSWorld 仓库并按照其官方指南配置好 Docker 环境。

```bash
git clone https://github.com/xlang-ai/OSWorld.git
cd OSWorld
# 按照 OSWorld 官方文档完成 Docker 镜像等基础配置
```

**2. 安装 OpenAPA**
```bash
cd /path/to/open-apa
pip install -r requirements.txt
pip install -e .
```

**3. 同步集成脚本**
将 OpenAPA 提供的评测接入脚本复制到 OSWorld 的根目录下：
```bash
cp benchmark_test/osworld_setup/lib_run_single.py /path/to/OSWorld/
cp benchmark_test/osworld_setup/run.py /path/to/OSWorld/
```

**4. 启动评测**
进入 OSWorld 目录并执行 `run.py`。请务必将下方命令中的 API Key 和 Endpoint 替换为您实际使用的配置。由于我们的评测不包含 Google Drive 任务，请使用 `test_nogdrive.json` 配置文件。

```bash
cd /path/to/OSWorld
python run.py \
  --provider_name docker \
  --headless \
  --num_envs 1 \
  --max_steps 100 \
  --domain "all" \
  --test_all_meta_path evaluation_examples/test_nogdrive.json \
  --model_provider "gemini" \
  --model "gemini-3.1-pro-preview" \
  --model_url "https://your-model-api-endpoint/v1" \
  --model_api_key "your_gemini_api_key" \
  --model_temperature 1.0 \
  --ground_provider "openai" \
  --ground_model "doubao-seed-1-8-251228" \
  --ground_url "https://your-grounding-api-endpoint/v3" \
  --ground_api_key "your_doubao_api_key" \
  --grounding_width 1000 \
  --grounding_height 1000 \
  --sleep_after_execution 3 \
  --result_dir "result-OpenAPA"
```

> **注意:** `--grounding_width` 和 `--grounding_height` 参数必须根据您所使用的具体 Grounding 模型的最佳分辨率要求进行设置。

**5. 查看评测结果**
OpenAPA 提供了一个专用的结果查看器，用于深入分析评测轨迹、LLM 推理过程以及详细的 Token 和时间消耗。

```bash
cd /path/to/open-apa
python tools/osworld_result_viewer/app.py --result-dir /path/to/OSWorld/result-OpenAPA --port 8089
```

启动服务器后，在浏览器中打开 `http://localhost:8089` 即可访问仪表盘并查看详细的任务执行回放。
