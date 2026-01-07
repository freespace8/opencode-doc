# Permissions

Control which actions require approval to run.

OpenCode uses the `permission` config to decide whether a given action should run automatically, prompt you, or be blocked.

As of `v1.1.1`, the legacy `tools` boolean config is deprecated and has been merged into `permission`. The old `tools` config is still supported for backwards compatibility.

---

## [Actions](#actions)

Each permission rule resolves to one of:

* `"allow"` â run without approval
* `"ask"` â prompt for approval
* `"deny"` â block the action

---

## [Configuration](#configuration)

You can set permissions globally (with `*`), and override specific tools.

opencode.json

```json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "*": "ask",
    "bash": "allow",
    "edit": "deny"
  }
}
```

You can also set all permissions at once:

opencode.json

```json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": "allow"
}
```

---

## [Granular Rules (Object Syntax)](#granular-rules-object-syntax)

For most permissions, you can use an object to apply different actions based on the tool input.

opencode.json

```json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "bash": {
      "*": "ask",
      "git *": "allow",
      "npm *": "allow",
      "rm *": "deny"
    },
    "edit": {
      "*": "deny",
      "packages/web/src/content/docs/*.mdx": "allow"
    }
  }
}
```

Rules are evaluated by pattern match, with the **last matching rule winning**. A common pattern is to put the catch-all `"*"` rule first, and more specific rules after it.

### [Wildcards](#wildcards)

Permission patterns use simple wildcard matching:

* `*` matches zero or more of any character
* `?` matches exactly one character
* All other characters match literally

---

## [Available Permissions](#available-permissions)

OpenCode permissions are keyed by tool name, plus a couple of safety guards:

* `read` â reading a file (matches the file path)
* `edit` â all file modifications (covers `edit`, `write`, `patch`, `multiedit`)
* `glob` â file globbing (matches the glob pattern)
* `grep` â content search (matches the regex pattern)
* `list` â listing files in a directory (matches the directory path)
* `bash` â running shell commands (matches parsed commands like `git status --porcelain`)
* `task` â launching subagents (matches the subagent type)
* `skill` â loading a skill (matches the skill name)
* `lsp` â running LSP queries (currently non-granular)
* `todoread`, `todowrite` â reading/updating the todo list
* `webfetch` â fetching a URL (matches the URL)
* `websearch`, `codesearch` â web/code search (matches the query)
* `external_directory` â triggered when a tool touches paths outside the project working directory
* `doom_loop` â triggered when the same tool call repeats 3 times with identical input

---

## [Defaults](#defaults)

If you donât specify anything, OpenCode starts from permissive defaults:

* Most permissions default to `"allow"`.
* `doom_loop` and `external_directory` default to `"ask"`.
* `read` is `"allow"`, but `.env` files are denied by default:

opencode.json

```json
{
  "permission": {
    "read": {
      "*": "allow",
      "*.env": "deny",
      "*.env.*": "deny",
      "*.env.example": "allow"
    }
  }
}
```

---

## [What âAskâ Does](#what-ask-does)

When OpenCode prompts for approval, the UI offers three outcomes:

* `once` â approve just this request
* `always` â approve future requests matching the suggested patterns (for the rest of the current OpenCode session)
* `reject` â deny the request

The set of patterns that `always` would approve is provided by the tool (for example, bash approvals typically whitelist a safe command prefix like `git status*`).

---

## [Agents](#agents)

You can override permissions per agent. Agent permissions are merged with the global config, and agent rules take precedence. [Learn more](agents.md#permissions) about agent permissions.

opencode.json

```json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "bash": {
      "*": "ask",
      "git status": "allow"
    }
  },
  "agent": {
    "build": {
      "permission": {
        "bash": {
          "*": "ask",
          "git status": "allow",
          "git push": "allow"
        }
      }
    }
  }
}
```

You can also configure agent permissions in Markdown:

~/.config/opencode/agent/review.md

```
---

description: Code review without edits

mode: subagent

permission:

edit: deny

bash: ask

webfetch: deny

---

Only analyze code and suggest changes.
```
