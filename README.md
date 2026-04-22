[🇨🇳 简体中文](./README.zh-CN.md)

<h1 align="center">OpenAPA</h1>

<p align="center">
  Open Agentic Process Automation (Open APA) is a practical and extensible framework for building computer use agents that can reliably execute long-horizon, real-world tasks across applications, interfaces, and workflows. Built on top of our first-place performance in the OSWorld Benchmark.
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Python->=3.8-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Cross--Platform-lightgrey?style=flat-square" alt="Platform">
</p>

---

## Overview

OpenAPA (Open Agentic Process Automation) is a cross-platform Computer-Use Agent. Built upon the architectural principles of **Agent-S (Large Multimodal Agents for the Browser and Desktop)**, it combines the perception and reasoning capabilities of Large Multimodal Models (LMMs) to achieve automated execution of complex GUI tasks. This report elaborates on the technical implementation of OpenAPA across five dimensions: knowledge acquisition, knowledge sharing, advance planning, session pruning, and multi-agent coordination.

## Key Features

- **Cross-Platform**: Supports Windows, macOS, and Linux out of the box.
- **Pluggable LLM Backend**: Easily switch between OpenAI, Anthropic, Gemini, and local models.
- **Robust Grounding**: Utilizes a specialized Grounding Agent for pixel-perfect UI interactions, eliminating reliance on brittle HTML/DOM structures.
- **State-of-the-Art Benchmark Performance**: Core architecture powers top-tier performance on the rigorous OSWorld benchmark.

## System Architecture

```mermaid
graph TD
    %% Main Flow
    User([User Task / Instruction]) --> KlickAgent["KlickAgent (Main Orchestrator)"]
    
    subgraph "OpenAPA Core Architecture"
        subgraph "KlickAgent Loop"
            Reflection["1. Reflection<br>(Analyze previous step & current screenshot)"]
            Decision["2. Decision Making<br>(Determine next action based on reflection & history)"]
            Reflection --> Decision
        end
        KlickAgent -.-> Reflection
        
        %% Executor acts as the central hub for dispatching
        KlickExecutor["KlickExecutor<br>(Action Dispatcher & Executor)"]
        
        %% Agents Layer
        subgraph "Specialized Agents"
            CodeAgent["CodeAgent<br>(Planning & Coding)"]
            GroundingAgent["GroundingAgent<br>(Visual Localization)"]
        end
        
        %% LLM Layer
        subgraph "LMM Engine Layer"
            MainLMM(("Main Model<br>(e.g., Gemini)"))
            GroundingLMM(("Grounding Model<br>(e.g., Doubao-seed)"))
        end
    end

    %% Environment
    Environment["OS / Application GUI"]

    %% Connections
    Decision -- "3. Passes action to executor" --> KlickExecutor
    KlickExecutor -- "4a. If action is Code: Delegates task" --> CodeAgent
    CodeAgent -- "Returns execution result" --> KlickExecutor
    KlickExecutor -- "4b. If action is UI: Queries Coordinates" --> GroundingAgent
    GroundingAgent -- "Returns (x,y)" --> KlickExecutor
    
    %% Model connections
    Reflection -. "Analyze" .-> MainLMM
    Decision -. "Planning" .-> MainLMM
    CodeAgent -. "Reasoning" .-> MainLMM
    GroundingAgent -. "Vision" .-> GroundingLMM
    
    %% Execution Loop
    KlickExecutor -- "5. exec() pyautogui/<br>OS commands" --> Environment
    Environment -- "6. New Screenshot /<br>Observation" --> Reflection
```

## Core Technology Implementation

- **Knowledge Acquisition and Sharing**: To eliminate Large Multimodal Model (LMM) hallucinations, the system transforms reliance on internal model knowledge into active external acquisition. Acquired knowledge is persisted within a global runtime context and shared across different agents and multiple steps through prompt injection, ensuring a closed-loop consistency.
- **Advance Planning**: The system introduces a hierarchical planning architecture. During the task initiation phase, a specialized planning engine generates high-level execution plans focusing on "goals" rather than "action details." Throughout execution, a reflection mechanism dynamically updates plan progress based on real-time trajectories and adjusts subsequent steps based on environmental feedback, preventing the agent from deviating during long-sequence tasks.
- **Session Pruning**: Addressing the "token explosion" in long sessions, the session management module implements automated context management. A "sliding window" strategy is used to dynamically retain core reasoning trajectories and recent high-resolution screenshots. Simultaneously, a token-budget-based pruning logic prioritizes system instructions and the latest observations, significantly reducing API costs while boosting inference response speed and model instruction-following performance.
- **Agent Coordination**: OpenAPA establishes a clear collaborative pipeline emphasizing complementary roles between agents. In scenarios such as Office suites or complex Web interactions—where pure code execution struggle to drive intricate GUI logic—the **Code-Agent** focuses on high-performance data processing (e.g., cleaning, transformation, and calculation), while the **UI-Agent** handles high-level visual element localization, complex workflow orchestration, and interactive operations. The two collaborate through a "delegate-execute-verify" loop: any results from code execution must be visually confirmed by the UI agent. This "Data to Code, Operation to UI" division of labor, combined with closed-loop verification, greatly enhances the robustness of complex tasks.

## Quick Start

### Installation

```bash
git clone https://github.com/laiye-ai/open-apa.git
cd open-apa
pip install -r requirements.txt
pip install -e .
```

### Running an Agent locally

To run and test the OpenAPA agent locally on your machine, you can use the built-in `klick_runner.py` script. This serves as an entry point for standalone tasks.

**1. Configuration**
Before running tasks, configure your API keys and models in `conf/conf.yaml`:

```yaml
# Model Configuration (Main reasoning & planning)
model:
  engine_type: "openai"      # e.g., openai, anthropic, gemini
  model: "gemini"            # The model name
  base_url: "https://..."    # API endpoint
  api_key: "your_api_key"    # Your API Key

# Grounding Configuration (Vision & coordinate alignment)
grounding:
  engine_type: "openai"
  model: "doubao-seed-1-8-251228"
  base_url: "https://..."
  api_key: "your_api_key"
```

**2. Customizing and Running Tasks**
The `klick_runner.py` script contains a built-in `task_list` in its `if __name__ == "__main__":` block. By default, it runs a test task (e.g., opening Notepad, typing text, and saving). 

To test your own tasks:
1. Open `scripts/klick_runner.py`.
2. Locate the `task_list` array at the bottom of the file.
3. Modify or add a task dictionary with your natural language instruction:
   ```python
   {
       'task': "Open Chrome, search for the weather in Tokyo today, and take a screenshot.",
       'output_dir': os.path.join(os.getcwd(), "test_outputs/my-custom-task/"),
       'max_steps': 15
   }
   ```
4. Change the `test_idx` variable to point to your new task in the array.
5. Run the script:
   ```bash
   python scripts/klick_runner.py
   ```
   The agent's reasoning logs and step-by-step screenshots will be saved to the specified `output_dir`.

## Directory Structure

```text
open-apa/
├── agent_core/             # Core multi-agent framework
│   ├── agents/             # Agent implementations (Klick, Code, Grounding)
│   ├── common/             # Shared utilities and checkers
│   ├── lmms/               # Language Model API wrappers (OpenAI, Anthropic, Gemini)
│   └── observer/           # Runtime and logging context
├── benchmark_test/         # Benchmark integration scripts
│   └── osworld_setup/      # OSWorld evaluation runners
├── conf/                   # Configuration files
│   └── conf.yaml           # Model and runtime configurations
├── scripts/                # Execution entry points
│   └── klick_runner.py     # Main script to run OpenAPA tasks
├── tools/                  # Auxiliary tools and analyzers
│   └── osworld_replay/     # Scripts for replaying OSWorld trajectories
├── setup.py                # Package installation script
└── requirements.txt        # Python dependencies
```

## OSWorld Benchmark Performance

OpenAPA was evaluated on the OSWorld benchmark using a subset of 361 tasks (excluding Google Drive tasks). The core architecture achieved top-tier performance across a wide range of applications.

**Models Evaluated:**
- **Main Agent & Code Agent:** `gemini-3.1-pro-preview`
- **Grounding Model:** `doubao-seed-1-8-251228`

**Overall Performance:**
- **Total score:** 282.8 / 361
- **Average score:** 78.34%

**Score Breakdown by Domain:**

| Domain | Score | Total Tasks |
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

### OSWorld Integration

OpenAPA integrates with the OSWorld Benchmark. See `benchmark_test/osworld_setup/README.md` for detailed evaluation instructions.

---

# OpenAPA (Chinese Version)

## 概述

OpenAPA (Open Agentic Process Automation) 是一个跨平台的Computer-Use Agent。其核心架构在参考 **Agent-S (Large Multimodal Agents for the Browser and Desktop)** 的设计理念基础上，结合多模态大模型（LMM）的感知与推理能力，实现了复杂 GUI 任务的自动化执行。本报告将重点从知识获取、知识共享、提前规划、Session 剪枝以及多 Agent 协同五个维度阐述 OpenAPA 的技术实现。

## 核心特性

- **跨平台支持**: 原生支持 Windows, macOS, 和 Linux 操作系统。
- **可插拔的模型后端**: 轻松无缝切换 OpenAI, Anthropic, Gemini 等各种大语言模型。
- **精准的视觉定位 (Grounding)**: 利用专用的 Grounding Agent 进行像素级 UI 交互，无需依赖脆弱的 HTML/DOM 结构。
- **SOTA 评测表现**: 其核心架构在严苛的 OSWorld 评测基准中取得了顶尖成绩。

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

## 目录结构

```text
open-apa/
├── agent_core/             # 核心多智能体框架
│   ├── agents/             # 各类代理的实现 (Klick, Code, Grounding)
│   ├── common/             # 通用工具与校验器
│   ├── lmms/               # 大语言模型接口封装 (OpenAI, Anthropic, Gemini)
│   └── observer/           # 运行时上下文与日志记录
├── benchmark_test/         # 评测基准集成脚本
│   └── osworld_setup/      # OSWorld 评测运行器
├── conf/                   # 配置文件
│   └── conf.yaml           # 模型与运行时配置
├── scripts/                # 执行入口
│   └── klick_runner.py     # 运行 OpenAPA 任务的主脚本
├── tools/                  # 辅助工具与分析器
│   └── osworld_replay/     # 用于回放 OSWorld 轨迹的工具
├── setup.py                # 项目安装脚本
└── requirements.txt        # Python 依赖项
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

OpenAPA 可以无缝集成到 OSWorld 评测基准中。有关详细说明，请参阅 `benchmark_test/osworld_setup/README.md`。