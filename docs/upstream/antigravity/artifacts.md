> Source: https://antigravity.google/docs/artifacts
> Mirror maintained by .github/workflows/sync-cli-docs.yml — do not edit by hand.

# Artifacts

Available on: Antigravity App, Antigravity CLI, Web, IDE extensions (VS Code, Visual Studio, Eclipse), Antigravity IDE

An **artifact** is a structured deliverable created by the agent to accomplish its task and communicate its progress and thinking to you. Artifacts include rich Markdown plans (implementation plans), code diffs, architecture diagrams, images, and browser recordings.

As agents become more autonomous and execute complex tasks over longer periods, artifacts enable asynchronous collaboration. You don’t need to carefully monitor every individual tool call or step synchronously; instead, you review high-level deliverables at key milestones.

## Reviewing artifacts across surfaces

Artifacts are primarily generated during the agent’s **Planning mode** and are accessible across both the Antigravity App and the Antigravity CLI.

### Antigravity App

The desktop app features a visual sidebar and review pane specifically optimized for displaying, organizing, and managing rich artifacts:

*   **Capabilities**: You can inspect interactive plans, review visual code diffs, and play back browser recordings of the agent’s UI actions directly within the app interface.
*   **Interactive HTML**: You can open interactive widgets that the agent builds, for example with [`/generative_ui`](/docs/commands/generative-ui), and use them in the side panel.

### Antigravity CLI

In the lightweight terminal interface, you manage artifacts using a fast, keyboard-driven review panel:

*   **Workflow**: When the agent generates or modifies files that require your approval, a notification appears in your terminal status bar.

## Interactive steering and feedback

Feedback is a core mechanism of the artifact workflow. Depending on your configuration, the agent pauses at intermediate milestones and requests review on its plans or code edits before executing them:

*   **Steering the agent**: If an artifact (such as an implementation plan) doesn’t align with your goal, you can provide inline text feedback to steer the agent’s thinking in the proper direction before it modifies any local files.
*   **Granular control**: This approval loop ensures that you remain in the driver’s seat, allowing the agent to operate with high autonomy while maintaining strict human-in-the-loop validation.
