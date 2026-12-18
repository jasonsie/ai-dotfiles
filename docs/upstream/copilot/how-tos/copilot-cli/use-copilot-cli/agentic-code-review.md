> Source: https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/agentic-code-review
> Mirror maintained by .github/workflows/sync-cli-docs.yml — do not edit by hand.

# Requesting a code review with GitHub Copilot CLI

Use Copilot CLI to review your code changes directly from the terminal.

## About agentic code review

You can use the `/review` slash command to have Copilot analyze code changes without leaving the CLI. This lets you get quick feedback on your changes prior to committing.

1. Type `/review` and optionally specify a prompt, path, or file pattern to narrow the review scope, then press <kbd>Enter</kbd>.
2. If Copilot asks for permission to run a command (for example, to inspect a diff or verify a file), review the command. In the standard command approval prompt, use the arrow keys to choose an option and press <kbd>Enter</kbd>.
   * Select **Yes** to run the command.
   * Select **No, and tell Copilot what to do differently** to skip the command and give feedback.
3. Read the feedback that Copilot provides about your changes and apply any suggested improvements in your code editor.

## Further reading

* [Automating tasks with Copilot CLI and GitHub Actions](/en/copilot/how-tos/copilot-cli/automate-copilot-cli/automate-with-actions)
* [Adding custom instructions for GitHub Copilot CLI](/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)
