> Source: https://antigravity.google/docs/sdk/overview
> Mirror maintained by .github/workflows/sync-cli-docs.yml — do not edit by hand.

# Antigravity SDK overview

The Google Antigravity SDK (`google-antigravity`) is an open-source Python library for embedding the Antigravity agent loop directly in your applications, developer tools, and evaluation pipelines. It pairs an async Python API with a stateful runtime harness that manages tool execution, workspace access, context compaction, safety policies, and multi-agent delegation across Gemini and local models.

| Package | Runtime | License | Release status |
| --- | --- | --- | --- |
| [`google-antigravity` on PyPI](https://pypi.org/project/google-antigravity/) (`v0.1.24`) | Python 3.10+ (macOS, Linux, Windows wheels) | [Apache-2.0](https://github.com/google-antigravity/antigravity-sdk-python/blob/main/LICENSE) | Alpha (`0.1.x`) |

Looking for the managed cloud API?

The Python SDK runs the Antigravity agent harness as a local process under your application’s control. If you need a managed cloud REST or gRPC endpoint instead, see the [Gemini API Antigravity Agent documentation](https://ai.google.dev/gemini-api/docs/antigravity-agent).

## Run your first agent

Install the wheel from PyPI (which bundles the compiled `localharness` runtime), export a Gemini API key, and start an `Agent` session:

```bash
pip install google-antigravity
export GEMINI_API_KEY="your_api_key_here"
```

```python
import asyncio
from google.antigravity import Agent, LocalAgentConfig


async def main() -> None:
    async with Agent(LocalAgentConfig()) as agent:
        response = await agent.chat("Summarize README.md in three bullets.")
        print(await response.text())


asyncio.run(main())
```

Follow the [Quickstart](/docs/sdk/quickstart) to set up streaming, multi-turn conversations, workspace permissions, and the interactive terminal loop, or go straight to [Authentication](/docs/sdk/authentication) to connect to Gemini Enterprise Agent Platform (formerly Vertex AI) or [Local models](/docs/sdk/local-models).

* * *

## Three-layer architecture

The SDK organizes its public surface into three layers so you can start with a single context manager and drop down only when you need custom session or transport control:

```text
Your Python app (tools, hooks, policies, triggers)
  |
  v
Layer 1: Agent               Async lifecycle, runner wiring, safety defaults
  |
  v
Layer 2: Conversation        ChatResponse streams, Step history, usage, runners
  |
  v
Layer 3: Connection          ConnectionStrategy <-> localharness (Go binary)
                             over local WebSocket (JSON-serialized protobuf)
```

| Layer | Role | Key classes |
| --- | --- | --- |
| **Layer 1: Simplified** | High-level entry point that validates safety policies, wires custom tools, hooks, and triggers, and owns the async session lifecycle. | `Agent` |
| **Layer 2: Session** | Stateful conversation interface that tracks `Step` trajectories, token usage, compaction events, and independent streaming cursors. | `Conversation`, `ChatResponse`, `Step`, `ToolCall`, `ToolResult`, `AgentConfig`, `HookRunner`, `ToolRunner`, `TriggerRunner` |
| **Layer 3: Adapter** | Transport and backend abstraction that launches the bundled Go `localharness` binary, exchanges JSON-serialized protobuf events over a local WebSocket, and routes model inference to Gemini, on-device LiteRT, or local OpenAI-compatible servers. | `Connection`, `ConnectionStrategy`, `LocalConnection`, `LocalConnectionStrategy` |

All configuration subclasses (`LocalAgentConfig`, `LiteRTAgentConfig`, and `LocalOpenAIAgentConfig`) work with the same `Agent` class and automatically select the matching `ConnectionStrategy` when the session starts.

* * *

## Install the SDK skill for coding agents

The SDK repository ships an official `google-antigravity-sdk` skill (see [`skills/README.md`](https://github.com/google-antigravity/antigravity-sdk-python/blob/main/skills/README.md)) with API references and runnable patterns that AI coding agents (including the Antigravity App and Antigravity CLI) can load while helping you write SDK code:

```bash
# Install with the skills CLI
npx skills add Google-Antigravity/antigravity-sdk-python --skill google-antigravity-sdk --global

# Or install with the Context7 skills CLI
npx ctx7 skills install /Google-Antigravity/antigravity-sdk-python google-antigravity-sdk
```

* * *

## Explore the SDK documentation

### Start here

Install the SDK, authenticate against cloud or on-device backends, and configure models, reasoning effort, and presets.

[

Setup

Quickstart

Install google-antigravity, run multi-turn and streaming chats, configure workspaces, and launch an interactive REPL.

](/docs/sdk/quickstart/)[

Auth

Authentication

Authenticate with Gemini API keys, Gemini Enterprise Express or Standard ADC, custom gateways, or offline local models.

](/docs/sdk/authentication/)[

Config

Models and configuration

Configure ModelTarget routing, ThinkingLevel, ServiceTier, retries, .lightweight() and .eval() presets, and LocalAgentConfig.

](/docs/sdk/models/)[

On-device

Local models

Run agents offline with Gemma 4 and LiteRT (including on-device vision and KV prefix caching) or Ollama, LM Studio, and vLLM.

](/docs/sdk/local-models/)

### Work with agents

Shape agent behavior, stream real-time output and multimodal content, validate structured responses, and persist long-running sessions.

[

Behavior

Personas and instructions

Customize system instructions with templated or replacement prompts, select AgentBehavior modes, and invoke slash commands.

](/docs/sdk/personas/)[

I/O

Streaming and multimodal

Stream tokens, thoughts, tool calls, and chunks, attach images, documents, audio, and video, and cancel in-flight turns.

](/docs/sdk/streaming/)[

Schemas

Structured output

Constrain final responses with Pydantic models or JSON Schema through response\_schema and retrieve validated payloads.

](/docs/sdk/structured-output/)[

State

Sessions and context

Inspect Conversation trajectories, persist and resume sessions, tune CompactionConfig thresholds, and enforce BudgetConfig limits.

](/docs/sdk/sessions/)

### Extend

Connect built-in and custom Python tools, reusable skills, MCP servers, specialized subagents, multi-agent workflows, and event-driven hooks.

[

Tools

Tools and skills

Select BuiltinTools groups, register sync or async Python tools with ToolContext, and load SKILL.md or InlineSkill definitions.

](/docs/sdk/tools/)[

Protocol

MCP

Attach stdio and Streamable HTTP Model Context Protocol servers with tool filtering, eager or lazy loading, and scoped policies.

](/docs/sdk/mcp/)[

Agents

Subagents

Delegate subtasks with dynamic self-cloning or static SubagentConfig definitions with isolated tools, models, and skills.

](/docs/sdk/subagents/)[

Beta

Workflows

Orchestrate deterministic multi-agent pipelines, parallel fan-out, and programmatic tool calls with beta.workflows.

](/docs/sdk/workflows/)[

Events

Lifecycle hooks and triggers

Intercept session, turn, tool, interaction, compaction, and stop events, and push proactive messages from background triggers.

](/docs/sdk/lifecycle/)

### Security and operations

Enforce deterministic runtime boundaries, trace agent execution with OpenTelemetry, run reproducible evaluations, and handle errors.

[

Security

Policies and sandboxing

Control tool execution with allow, deny, ask\_user, workspace\_only, and auto policies plus OS-level command sandboxing.

](/docs/sdk/policies/)[

Operations

Observability, evals, and errors

Track UsageMetadata, export OpenTelemetry spans, standardize benchmarks with .eval(), and handle SDK exceptions.

](/docs/sdk/observability/)

### Reference

Look up public exports, signatures, and runnable end-to-end sample scripts.

[

Reference

API reference

Consolidated index of top-level and submodule exports, classes, functions, enums, exceptions, and environment variables.

](/docs/sdk/reference/)[

Samples

Examples

Catalog of runnable getting-started scripts and deep-dive applications in the official Python SDK repository.

](/docs/sdk/examples/)

* * *

## Additional resources

*   **[GitHub repository](https://github.com/google-antigravity/antigravity-sdk-python)**: Browse the `google-antigravity` source code, runnable examples, agent skills, and issue tracker.
*   **[PyPI package](https://pypi.org/project/google-antigravity/)**: View published versions, supported platform wheels, and dependency metadata.
*   **[Changelog](/docs/changelog)**: Track new features, model defaults, and breaking changes across Antigravity SDK releases (also available in [`CHANGELOG.md`](https://github.com/google-antigravity/antigravity-sdk-python/blob/main/google/antigravity/CHANGELOG.md)).
*   **[Gemini API Antigravity Agent](https://ai.google.dev/gemini-api/docs/antigravity-agent)**: Use the managed cloud REST and gRPC Antigravity Agent API instead of the local Python SDK runtime.
