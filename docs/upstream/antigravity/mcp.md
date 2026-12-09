> Source: https://antigravity.google/docs/mcp
> Mirror maintained by .github/workflows/sync-cli-docs.yml — do not edit by hand.

# Model Context Protocol (MCP)

Available on: Antigravity App, Antigravity CLI, IDE extensions (VS Code, Visual Studio, Eclipse, JetBrains, Android Studio, Zed, Xcode), Antigravity IDE

Antigravity supports the [Model Context Protocol (MCP)](https://modelcontextprotocol.io), an open standard that lets AI agents and editors securely connect to local developer tools, databases, file parsers, and external remote APIs. This integration provides the AI model with real-time context and execution capabilities beyond your immediate workspace.

In this guide, you’ll learn how to connect and configure MCP servers across Antigravity products.

## What is MCP?

MCP acts as a universal bridge between Antigravity and your broader development environment. Instead of manually copying and pasting database schemas, logs, or API specifications into prompts or chat panels, MCP lets Antigravity fetch structured context directly or execute safe actions on your behalf when needed.

### Add context

With MCP, Antigravity can use live data from connected MCP servers to inform its reasoning and suggestions:

*   When writing a SQL query, Antigravity can inspect your live Neon, Supabase, or AlloyDB schema to suggest correct table and column names.
*   When debugging deployment failures, Antigravity can pull recent build logs directly from Netlify or Heroku.

### Add custom tools

With MCP, Antigravity can execute specific, safe actions defined by your connected servers:

*   Create a Linear issue for a `TODO` item.
*   Search Notion or GitHub for authentication patterns.

### Add interactive UIs (MCP Apps)

With [MCP Apps](/docs/mcp-apps), an MCP tool can point to a `ui://` HTML resource on the same server so the Antigravity App renders an interactive view inline in chat, in the side panel, full-page from the left sidebar, or as a custom file viewer. Non-UI surfaces such as the Antigravity CLI run the same tools using their plain-text `content` results.

## Getting started by surface

### Antigravity App

In the Antigravity App, you can manage your MCP servers in the **MCP Servers** section of the **Customizations** page.

To view and update your MCP servers:

1.  Click **Customizations** in the sidebar.
2.  Click **Installed** and scroll to the **MCP Servers** section.

To install an MCP server from the **MCP Servers** section:

1.  Click **Add MCP Server** (**+**). This opens a searchable list of available MCP servers.
2.  Search or scroll to an MCP server you’d like to install.
3.  Click **Add**.

To manage an MCP server, click **More actions** (**⋮**) next to it, and then choose **Restart**, **Disable**, or **Delete**. To find your configuration file, click **Copy Config File Path** in the section header.

### Antigravity CLI

Antigravity CLI supports both local `stdio` processes and remote Streamable HTTP MCP servers. You can manage MCP servers interactively with `/mcp`, from your terminal with `agy mcp`, or by editing your global or workspace `mcp_config.json` directly.

#### Interactive MCP manager

Type `/mcp` inside the prompt panel and press Enter to open the interactive **MCP Manager** panel. The panel reloads your configuration and lists servers grouped under **Configured** (`~/.gemini/config/mcp_config.json`) and **Plugins** (`~/.gemini/config/plugins`), displaying each server’s connection status (`✓` connected, `initializing...`, `✗` error, or `-` disabled), authentication badge (`[Authed]` or `[Auth Needed]`), and enabled tools.

Use the following keyboard controls inside `/mcp`:

*   ↑ / ↓: Select a configured or plugin MCP server.
*   Enter: Open the inline action menu for the selected server, or confirm the highlighted action.
*   ← / →: Cycle through the available actions for the selected server:
    *   **Restart**: Reconnect and reload the server (or enable and start a disabled server).
    *   **Disable** / **Enable**: Toggle the server’s `disabled` state in `mcp_config.json` without removing its configuration.
    *   **Authenticate**: Start the interactive [OAuth](/docs/mcp#oauth) sign-in flow in your browser (or copy the authorization URL in remote terminals) and paste the authorization code directly in the CLI.
    *   **Sign Out**: Clear the stored OAuth token for an authenticated server (confirm with y or cancel with n).
*   Esc: Close the inline action menu or exit the `/mcp` panel.

#### Manage MCP servers from the terminal (`agy mcp`)

You can also add, inspect, enable, disable, or remove MCP servers in `~/.gemini/config/mcp_config.json` directly from your shell using `agy mcp`:

| Subcommand | Description |
| --- | --- |
| **`agy mcp add [flags] <name> <commandOrUrl> [args...]`** | Add or update an MCP server in `~/.gemini/config/mcp_config.json`. |
| **`agy mcp remove <name>`** | Remove a configured MCP server. |
| **`agy mcp list`** | List all configured MCP servers with their transport type, status, and command or URL. |
| **`agy mcp enable <name>`** | Enable a disabled MCP server. |
| **`agy mcp disable <name>`** | Disable an MCP server (including plugin-provided servers) without deleting its entry. |

`agy mcp add` accepts the following flags before `<name>`:

| Flag | Description |
| --- | --- |
| **`-t`, `--type <stdio|http>`** | Transport type (`stdio` by default). Targets starting with `http://` or `https://` are detected as `http` automatically. |
| **`-e`, `--env <KEY=value>`** | Set an environment variable for a local `stdio` server (repeatable). |
| **`-H`, `--header <Key: Value>`** | Attach an HTTP request header to a remote `http` server (repeatable; accepts `Key: Value` or `Key=Value`). |
| **`--`** | Stop flag parsing so commands or arguments starting with `-` are passed to the `stdio` server executable. |

For example, to register a local `stdio` server with environment variables and flags, or a remote Streamable HTTP server with a bearer token:

```bash
# Add a local stdio server (use -- before server arguments that start with -)
agy mcp add -e GITHUB_PERSONAL_ACCESS_TOKEN=ghp_xxx github -- npx -y @modelcontextprotocol/server-github

# Add a remote Streamable HTTP server with a custom header
agy mcp add --type http -H "Authorization: Bearer YOUR_API_TOKEN" my-remote-server https://api.example.com/mcp/
```

#### Global and workspace server configs

Antigravity CLI loads MCP server definitions from two configuration files:

*   **Global configuration**: `~/.gemini/config/mcp_config.json`, which applies to all your projects.
*   **Workspace configuration**: `<workspace>/.agents/mcp_config.json`, which applies only to that workspace.

Enabled [plugins](/docs/plugins) can also add MCP servers (defined in a plugin’s `<plugin-root>/mcp_config.json` file; see [Build plugins](/docs/build-plugins#mcp-servers)).

Edit either file directly using the standard [MCP server configuration structure](/docs/mcp#mcp-configuration-structure). For example, the following entry connects to a remote server and raises its [timeout](/docs/mcp#mcp-server-timeouts) to 600 seconds (10 minutes) for long-running tools:

```json
{
  "mcpServers": {
    "my-remote-server": {
      "serverUrl": "https://api.example.com/mcp/",
      "headers": {
        "Authorization": "Bearer YOUR_API_TOKEN"
      },
      "timeoutSeconds": 600
    }
  }
}
```

Remote servers

Remote MCP servers must use the Streamable HTTP transport. Set the server’s endpoint in `serverUrl` (`url` also works). The legacy HTTP+SSE transport and the `httpUrl` and `sseUrl` fields aren’t supported.

### Antigravity IDE

In Antigravity IDE, the easiest way to manage MCP servers is through the built-in MCP Store. In the MCP Store, you can browse, discover, and install supported MCP servers. You can also install custom servers by updating your `mcp_config.json`.

To use the MCP Store:

1.  Click **…** at the top of the editor’s agent side panel and select **MCP Servers**.
2.  Hover over any supported server and click **Install** (or click a server to view details and then click **Install**).
3.  Follow any on-screen prompts.

Once installed, resources and tools from the server are automatically available to the editor.

To connect to a custom MCP server not listed in the store:

1.  Click **…** at the top of the editor’s agent side panel and select **MCP Servers**.
2.  Click **Manage MCP Servers**.
3.  Click **View raw config**.
4.  Modify the `mcp_config.json` file with your custom [MCP server configuration](/docs/mcp#mcp-configuration-structure).

The configuration file is located globally at `~/.gemini/config/mcp_config.json` (or locally in your workspace under `.agents/mcp_config.json`).

Antigravity SDK

In Python applications built with the [Antigravity SDK](/docs/sdk/overview), configure MCP servers programmatically using `mcp_servers=[...]` on `LocalAgentConfig` (or other `AgentConfig` subclasses). The SDK supports local `stdio` servers (`McpStdioServer`) and remote Streamable HTTP servers (`McpStreamableHttpServer`) in the same tool execution pipeline as built-in tools and custom Python functions, and does not automatically load user (`~/.gemini/config/mcp_config.json`) or workspace (`.agents/mcp_config.json`) files. For configuration options, tool filtering, and policy rules, see the [Antigravity SDK MCP guide](/docs/sdk/mcp).

## MCP configuration structure

Whether configuring custom servers for the Antigravity App, Antigravity IDE, Antigravity CLI, or a [plugin](/docs/plugins) (`<plugin-root>/mcp_config.json`), `mcp_config.json` follows a standardized JSON schema. The root object contains an `mcpServers` map where each key is a unique server identifier:

```json
{
  "mcpServers": {
    "sqlite-explorer": {
      "command": "node",
      "args": ["/usr/local/bin/sqlite-mcp-server.js"],
      "env": {
        "SQLITE_DB_PATH": "/var/data/app.db"
      }
    },
    "my-remote-server": {
      "serverUrl": "https://api.example.com/mcp/",
      "headers": {
        "Authorization": "Bearer YOUR_API_TOKEN"
      }
    }
  }
}
```

### MCP configuration properties

Each server entry under `mcpServers` must specify **one transport property** (`command` for a local `stdio` server, or `serverUrl` for a remote Streamable HTTP server) and can include any of the optional properties below:

| Property | Type | Default | Description |
| --- | --- | --- | --- |
| **`command`** | `string` | _Required for `stdio`_ | Executable path or command name used to launch a local `stdio` MCP server process. |
| **`serverUrl`** | `string` | _Required for remote_ | Endpoint URL of a remote MCP server that uses the Streamable HTTP transport. You can also use `url`. |
| **`args`** | `string[]` | `[]` | Command-line arguments passed to the `command` executable (`stdio` transport only). |
| **`env`** | `object` | `{}` | Key-value map of environment variables injected into the local `stdio` server process. |
| **`cwd`** | `string` | — | Working directory used when spawning a local `stdio` server process. |
| **`headers`** | `object` | `{}` | Custom HTTP request headers sent with remote `serverUrl` connections (for example, `Authorization` or API key headers). |
| **`authProviderType`** | `string` | — | Built-in authentication provider. Set to `"google_credentials"` to attach Google Application Default Credentials (ADC). |
| **`oauth`** | `object` | — | Manual OAuth 2.0 client credentials (`clientId` and optional `clientSecret`) for remote servers that do not support Client ID Metadata Documents (CIMD) or Dynamic Client Registration (DCR). |
| **`disabled`** | `boolean` | `false` | When `true`, suspends the server connection without removing its configuration from `mcp_config.json`. |
| **`enabledTools`** | `string[]` | — | Allowlist of tool names exposed to the agent from this server. When set, all other tools on the server are hidden. |
| **`disabledTools`** | `string[]` | `[]` | Denylist of tool names withheld from the agent. |
| **`tools`** | `object` | — | Per-tool settings keyed by tool name (`tools.<toolName>`). `eager` (boolean) registers the tool upfront instead of lazily (see [Tool loading](/docs/mcp#tool-loading-lazy-vs-eager)). `background` (`"off"` or `"always"`) controls background execution: `"always"` runs the tool’s calls as background tasks, and `"off"` runs them in the foreground. |
| **`timeoutSeconds`** | `integer` | `180` per tool call, `300` to connect | Timeout, in seconds, for connecting to the server and listing its tools, and for each tool call. A negative value, such as `-1`, turns both off. See [MCP server timeouts](/docs/mcp#mcp-server-timeouts). |

### MCP server timeouts

By default, Antigravity waits up to 5 minutes for an MCP server to connect and list its tools, and up to 3 minutes for each tool call. A tool call that runs longer fails with an error that names the server and the limit, for example:

```text
MCP tool call to server "sqlite-explorer" timed out after 3m0s
```

If a server’s tools need more time, set `timeoutSeconds` in that server’s entry:

*   A positive value, in seconds, replaces both limits. For example, `600` lets each tool call run for up to 10 minutes.
*   A negative value, such as `-1`, turns off both limits.
*   `0`, or leaving `timeoutSeconds` unset, keeps the defaults.

Because the same value limits how long the server has to connect, a small value can stop a slow-starting server from connecting.

The following example lets each tool call on the `sqlite-explorer` server run for up to 10 minutes:

```json
{
  "mcpServers": {
    "sqlite-explorer": {
      "command": "node",
      "args": ["/usr/local/bin/sqlite-mcp-server.js"],
      "timeoutSeconds": 600
    }
  }
}
```

## Tool loading: lazy vs. eager

Connected MCP servers can expose dozens of tools with large JSON schemas. Loading every tool definition into the model’s context window on every turn consumes tokens and increases latency, even when those tools aren’t used. To keep context usage low, Antigravity supports both **lazy** and **eager** tool loading.

### Lazy loading (default)

By default, all enabled MCP tools are **lazy-loaded**:

1.  **Schema caching on disk**: When an MCP server connects, Antigravity writes each tool’s JSON schema (`name`, `description`, and `parameters`) to `<app-data-dir>/mcp/<serverName>/<toolName>.json` (`~/.gemini/antigravity/mcp/<serverName>/` in the Antigravity App and Antigravity IDE, or `~/.gemini/antigravity-cli/mcp/<serverName>/` in the Antigravity CLI), along with an optional `instructions.md` file if the server provides instructions during initialization.
2.  **Compact system prompt**: Antigravity includes the exact `<app-data-dir>/mcp/<serverName>` directory path in the agent’s system prompt (so you don’t need to know the path for the agent to work) and lists each server’s tool names, grouped under `Eager` and `Lazy`, instead of full declarations.
3.  **On-demand invocation**: When the agent needs a lazy-loaded tool, it reads `<app-data-dir>/mcp/<serverName>/<toolName>.json` to inspect the tool’s parameters and then invokes the tool through the built-in `call_mcp_tool` tool (passing `ServerName`, `ToolName`, and `Arguments`).

### Eager loading

When an enabled tool is configured with `"eager": true`, Antigravity registers its full description and parameter schema upfront in the model’s native tool declarations as `mcp_<serverName>_<toolName>` (listed under `Eager` in the system prompt).

*   **Direct invocation**: The agent calls `mcp_<serverName>_<toolName>` directly in a single turn without reading the schema file from disk or calling `call_mcp_tool`.
*   **Higher token footprint**: Because the tool’s full schema is sent to the model on every turn, reserve eager loading for frequently used core tools where saving an extra file-read step outweighs the per-turn token cost.

Note

If Antigravity is unable to write a server’s tool schema files to disk during initialization, it automatically falls back to eagerly loading all enabled tools for that server.

### Configure eager tools

To eagerly load specific tools from an MCP server, add a `tools` map to the server’s entry in `mcp_config.json` and set `"eager": true` for each tool you want pre-registered:

```json
{
  "mcpServers": {
    "sqlite-explorer": {
      "command": "node",
      "args": ["/usr/local/bin/sqlite-mcp-server.js"],
      "env": {
        "SQLITE_DB_PATH": "/var/data/app.db"
      },
      "tools": {
        "read_query": {
          "eager": true
        },
        "list_tables": {
          "eager": true
        }
      }
    }
  }
}
```

Any enabled tools on the server not listed with `"eager": true` remain lazy-loaded by default. Eager vs. lazy loading is evaluated after `enabledTools` and `disabledTools` are applied, so `"eager": true` only affects enabled tools; a tool marked `"eager": true` that is also in `disabledTools`, or missing from a non-empty `enabledTools` list, stays hidden.

### Dynamic tool updates

Antigravity listens for MCP `notifications/tools/list_changed` events from connected servers. When a server adds, removes, or updates its tools at runtime and emits `notifications/tools/list_changed`, Antigravity automatically re-fetches `tools/list`, validates the updated schemas, and refreshes the tools available to the agent without requiring you to restart the server.

## MCP authentication

Connected MCP servers can securely authenticate against external services using built-in Google credentials, automatic OAuth flows, or custom HTTP headers.

### Google credentials

Set `authProviderType` to `"google_credentials"` to use Google Application Default Credentials (ADC):

```json
{
  "mcpServers": {
    "my-gcp-service": {
      "serverUrl": "https://example.googleapis.com/mcp/",
      "authProviderType": "google_credentials"
    }
  }
}
```

This requires Application Default Credentials to be configured locally. To set them up, run:

```bash
gcloud auth application-default login
```

If you previously logged in, ensure your quota project is set by running:

```bash
gcloud auth application-default set-quota-project {QUOTA_PROJECT}
```

To protect your credentials, Antigravity only attaches Google Application Default Credentials when `serverUrl` points to a trusted Google domain (such as `*.googleapis.com` or `*.google.com`), `localhost`, or a local `unix://` socket.

### OAuth

Antigravity automatically handles OAuth 2.0 with Proof Key for Code Exchange (PKCE) for remote MCP servers that support [Client ID Metadata Documents (CIMD)](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-client-id-metadata-document) or [Dynamic Client Registration (DCR)](https://datatracker.ietf.org/doc/html/rfc7591). For these servers, no additional client configuration is needed:

```json
{
  "mcpServers": {
    "oauth-server": {
      "serverUrl": "https://api.example.com/mcp/"
    }
  }
}
```

When connecting to an OAuth-protected MCP server, Antigravity discovers the server’s Protected Resource Metadata (`/.well-known/oauth-protected-resource`, whose `resource` value must match the MCP server URL) and the first entry in `authorization_servers` (`/.well-known/oauth-authorization-server` or `/.well-known/openid-configuration`), then resolves client credentials in the following order:

1.  **Manual or pre-registered client credentials**: Uses `oauth.clientId` (and optional `oauth.clientSecret`) if specified in `mcp_config.json`, or a pre-registered OAuth client configured for a built-in or Marketplace integration.
2.  **Client ID Metadata Document (CIMD)** _(local surfaces only)_: Uses Antigravity’s hosted metadata URL as the `client_id` if the authorization server metadata includes `"client_id_metadata_document_supported": true` (supported in Antigravity App, Antigravity CLI, and Antigravity IDE 2.6.0 or later; not used by [Remote Agents](/docs/remote-agents)).
3.  **Dynamic Client Registration (DCR)**: Registers a client dynamically via [RFC 7591](https://datatracker.ietf.org/doc/html/rfc7591) if the authorization server metadata includes a `registration_endpoint`.

#### Redirect URIs and Dynamic Client Registration

Antigravity uses different OAuth redirect URIs and DCR client names on local surfaces versus [Remote Agents](/docs/remote-agents):

| Antigravity surface | OAuth redirect URI | DCR `client_name` | Supported client registration |
| --- | --- | --- | --- |
| **Antigravity App, CLI, and IDE** (local) | `https://antigravity.google/oauth-callback` | `Google Antigravity` | Manual `oauth` credentials, CIMD, or DCR |
| **[Remote Agents](/docs/remote-agents)** (`antigravity.google.com`) | `https://antigravity.google.com/oauth/callback` | `Google Antigravity Remote` | Pre-registered OAuth client or DCR |

Configure your OAuth authorization server based on how it handles client registration and redirect URIs:

*   **Open Dynamic Client Registration (RFC 7591)**: If your authorization server exposes a `registration_endpoint` and accepts any `https://` redirect URI, no manual allowlist entry or pre-registered client is needed. Antigravity dynamically registers its own client (`Google Antigravity` locally and `Google Antigravity Remote` on Remote Agents) and sends the matching callback URI automatically.
*   **Dynamic Client Registration with a redirect URI allowlist**: If your authorization server restricts `redirect_uris` during registration, allowlist **both** `https://antigravity.google/oauth-callback` (local surfaces) and `https://antigravity.google.com/oauth/callback` (Remote Agents) so sign-in succeeds across every surface.
*   **No Dynamic Client Registration**: Register **both** redirect URIs (`https://antigravity.google/oauth-callback` and `https://antigravity.google.com/oauth/callback`) on your OAuth client. On local surfaces, you can alternatively support [CIMD](#client-id-metadata-document-cimd) or provide manual `oauth` credentials in `mcp_config.json`. Because Remote Agents does not use CIMD, servers without DCR require a pre-registered OAuth client for Remote Agents (for published Marketplace plugins, see [OAuth for local surfaces and Remote Agents](/docs/build-plugins#oauth-for-local-surfaces-and-remote-agents)).

#### Client ID Metadata Document (CIMD)

Antigravity publishes its OAuth Client ID Metadata Document for local surfaces (Antigravity App, Antigravity CLI, and Antigravity IDE 2.6.0 or later) at the following URL (Remote Agents uses Dynamic Client Registration or a pre-registered OAuth client instead of CIMD):

```text
https://antigravity.google/oauth/client-metadata.json
```

MCP servers and OAuth authorization servers can use CIMD to authenticate local Antigravity clients without requiring dynamic client registration or manual per-user `clientId` setup:

1.  Advertise `"client_id_metadata_document_supported": true`, `"code_challenge_methods_supported": ["S256"]` (PKCE is required), and a non-empty `issuer` in your authorization server metadata (`/.well-known/oauth-authorization-server` or `/.well-known/openid-configuration`).
2.  When initiating the OAuth flow, Antigravity sends `client_id=https://antigravity.google/oauth/client-metadata.json`, `redirect_uri=https://antigravity.google/oauth-callback`, an `S256` PKCE challenge, and the RFC 8707 `resource` parameter in the authorization and token requests.
3.  Your authorization server can either fetch and validate the JSON document from `https://antigravity.google/oauth/client-metadata.json` dynamically, or pre-allowlist that URL as a public client ID with `https://antigravity.google/oauth-callback` as the redirect URI.

For reference, `https://antigravity.google/oauth/client-metadata.json` serves the following metadata:

```json
{
  "client_id": "https://antigravity.google/oauth/client-metadata.json",
  "client_name": "Google Antigravity",
  "client_uri": "https://antigravity.google",
  "logo_uri": "https://antigravity.google/assets/image/brand/antigravity-icon__full-color.png",
  "redirect_uris": [
    "https://antigravity.google/oauth-callback"
  ],
  "grant_types": [
    "authorization_code",
    "refresh_token"
  ],
  "response_types": [
    "code"
  ],
  "token_endpoint_auth_method": "none"
}
```

#### Manual client credentials

If the server supports neither CIMD nor dynamic client registration, you can provide your client credentials manually:

```json
{
  "mcpServers": {
    "oauth-server": {
      "serverUrl": "https://api.example.com/mcp/",
      "oauth": {
        "clientId": "your-client-id",
        "clientSecret": "your-client-secret"
      }
    }
  }
}
```

If you provide client credentials manually or register a pre-registered OAuth client, ensure the matching redirect URI is registered in your OAuth provider (register both if your MCP server is also used with [Remote Agents](/docs/remote-agents)):

```text
# Antigravity App, Antigravity CLI, and Antigravity IDE
https://antigravity.google/oauth-callback

# Antigravity Remote Agents (antigravity.google.com)
https://antigravity.google.com/oauth/callback
```

#### Authenticate a server

To connect to an OAuth-enabled server:

1.  In the Antigravity App, click **Customizations** in the sidebar, and then click **Installed**.
    
2.  Under **MCP Servers**, click **Authenticate** next to the server.
    
    ![The MCP Servers section of the Customizations page with the bookmarks-docs server, a red status dot, an Authenticate button, and an Unauthorized error](/assets/image/docs/tools/mcp-oauth-authenticate.png)
    
3.  Complete authentication in your browser and copy the authorization code.
    
    ![Copy authorization code](/assets/image/docs/tools/mcp-oauth-copy-code.png)
    
4.  Paste the code into the **Enter authorization code** field and click **Submit**.
    
    ![The bookmarks-docs server in the MCP Servers section with an Enter authorization code field and Submit and Cancel buttons](/assets/image/docs/tools/mcp-oauth-paste-code.png)
    

Once authenticated, the server reconnects automatically. In **Antigravity CLI**, run `/mcp`, select the server marked `[Auth Needed]`, press Enter, and choose **Authenticate** to launch the browser flow and paste the authorization code directly in your terminal.

![The bookmarks-docs server in the MCP Servers section with a green status dot, a Sign out button, and 2 tools enabled](/assets/image/docs/tools/mcp-oauth-authenticated.png)

Access tokens are stored in `~/.gemini/antigravity/mcp_oauth_tokens.json`. Expired tokens are refreshed automatically, and invalid tokens are removed.

### Custom headers

For remote servers that require custom HTTP headers (such as API keys or bearer tokens), add them to the `headers` object. For example:

```json
{
  "mcpServers": {
    "my-remote-server": {
      "serverUrl": "https://api.example.com/mcp/",
      "headers": {
        "Authorization": "Bearer YOUR_API_TOKEN"
      }
    }
  }
}
```

## MCP permissions and access control

Access to Model Context Protocol tools and resources is governed by Antigravity’s [permissions system](/docs/permissions). By default, unconfigured MCP tools run in **Ask** mode, requiring your approval before execution. You can allow specific tools or entire servers in your policy configuration:

*   **`mcp(server/tool)`**: Matches a specific tool on a specific server.
*   **`mcp(server/*)`**: Matches all tools on a specified server.
*   **`mcp(*)`**: Global wildcard matching any MCP tool across all connected servers.

## Supported MCP servers

Browse and install pre-configured MCP integrations across databases, developer tools, CI/CD, design, security, cloud, and productivity services in the [Antigravity Marketplace](/docs/marketplace/#browse-marketplace-plugins) or from the built-in MCP Store in Antigravity IDE:

[Open Marketplace in Antigravity](antigravity://customizations/marketplaces "Open Customizations > Marketplace in the Antigravity App")[Browse all Marketplace plugins](/docs/marketplace/#browse-marketplace-plugins)

### Example: search Google developer docs

The [Google Developer Knowledge MCP server](https://developers.google.com/knowledge/mcp) lets Antigravity search and read official, up-to-date Google developer documentation, including Android, Firebase, Google Cloud, Google Maps Platform, and the Antigravity docs on this site, so the agent can check the current API before it writes code rather than relying only on its training data. It exposes three tools: `search_documents`, `get_documents`, and `answer_query`.

Open the **Google Developer Knowledge** plugin directly in the Antigravity App, install it from the MCP Store as described in [Getting started by surface](#getting-started-by-surface), or run its CLI install command below. It connects with your Google credentials, so no API key is needed. For a shared workspace config, follow the [Antigravity steps](https://developers.google.com/knowledge/mcp?tab=google-antigravity#configure-ide) in the Developer Knowledge documentation.

[Open in Antigravity](antigravity://customizations/marketplaces/antigravity-plugins-official/plugins/google-developer-knowledge "Open Google Developer Knowledge in the Antigravity App")

Once connected, you can ask the agent to ground its work in the docs. For example:

```prompt
Look up the current Antigravity hooks documentation and add a PreToolUse hook that blocks shell commands which modify files outside this workspace.
```

Tip

Pair the server with the [`retrieving-developer-knowledge`](https://developers.google.com/knowledge/mcp#agent-skill) agent skill, which tells the agent which tool to pick and how to fall back to the [Developer Knowledge API](https://developers.google.com/knowledge/api) if the MCP server isn’t available.

## Next steps

*   [How AI agents work](/docs/learn/how-agents-work): See how MCP tool calls fit into the agent loop alongside built-in tools and swarms.
*   [MCP Apps](/docs/mcp-apps): Attach interactive HTML views to MCP tools in the Antigravity App.
*   [Build with Google](/docs/build-with-google): Enable curated Google ecosystem bundles that combine skills and MCP servers.
