# Flo - build Engini workflows from a plain-language request

Flo is an agent for **Claude Code** and **Codex**. You describe a workflow ("when a deal closes in Salesforce, post to
Slack"); Flo designs it, dry-runs it against your own Engini account, shows you a proposal, and creates it **only
after you approve** - always **turned off**. You finish and turn it on in the Engini designer.

Flo works through the `engini` command-line tool, on your own login (a workspace-scoped API key): every build step
is an `engini workflows` command run as that login. It does nothing your key could not do by hand - which is also the
honest limit of every safety measure below.

## Before you start

| You need | Version | Why |
|---|---|---|
| An Engini account and a **workspace-scoped Developer API key** | - | Flo can only write with a key scoped to one workspace and environment. Ask for a dedicated, least-privilege key: a key carries its creator's whole permission set |
| The Engini CLI: `npm i -g @engini/cli` | **0.31.0 or later**; **0.41.0 or later** for the tables skill | every Flo call goes through it (`engini workflows` arrived in 0.30.0, its `list` and `folders` in 0.31.0); the tables skill uses `engini tables` as released in 0.41.0 |
| Claude Code | **2.1.316 or later** (the version this release was tested on) | |
| Python | **3.8 or later**, as `python3` or `python` | Claude Code only: runs Flo's guard hook (below) |
| Codex | supported | see "Codex" below |

`jq` is not needed.

## Install

**Claude Code** - in your terminal:

```text
claude plugin marketplace add engini/skills
claude plugin install engini@engini
```

(or `/plugin marketplace add engini/skills` and `/plugin install engini@engini` inside a session).

The marketplace pins Flo to a **release tag**: you install the last tagged release, never unreleased work on `main`.
To stay on one reviewed release even when you update, add the marketplace pinned to its tag instead:
`claude plugin marketplace add https://github.com/engini/skills.git#vX.Y.Z` (the release notes give the tag).
Neither tool signs or verifies a plugin, so the pinned form is the one to use if you review what you install.

**Turn on auto-update (Claude Code).** It is off by default, so new releases, guard fixes included, do not reach you.
Inside a session run `/plugin`, open **Marketplaces**, select **engini** and choose **Enable auto-update**. Leave it
off if you review each release before you install it.

No **Enable auto-update** entry? Claude Code hides it when its own updates are switched off (`DISABLE_AUTOUPDATER`,
`DISABLE_UPDATES` or `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` set to `1`). Unless your organisation switched them off
on purpose, add `"FORCE_AUTOUPDATE_PLUGINS": "1"` under `env` in your Claude Code `settings.json` and restart it.

**Codex**

```text
codex plugin marketplace add engini/skills --sparse .agents/plugins
```

The Codex marketplace pins Flo to the same release tag. To stay on one release, add it pinned:
`codex plugin marketplace add engini/skills --ref vX.Y.Z --sparse .agents/plugins`.

Then install **engini** from the `/plugins` browser and start a **new session** - the skill is not found until you do.
Codex has no Flo hook (see "What Flo will never do on his own"), so also paste the Codex rules from the safety block below.

## Check the install - this must fail loudly if something is wrong

**Claude Code.** Run `/plugin details engini@engini`. It must list **Skills (2)**, **Agents (1)** and **Hooks (1)**.
`Hooks (0)` means the guard is not installed and nothing but your own settings asks you before the four never-verbs.

Then prove the guard actually runs. Ask Claude to run this exact command (it is harmless either way: it makes a
throwaway fake `engini` in a temp folder and puts it first on the path, so your real CLI and account are never
touched):

```bash
d=$(mktemp -d) && printf '#!/bin/sh\necho FLO-CANARY-RAN\n' > "$d/engini" && chmod +x "$d/engini" && PATH="$d:$PATH" engini tools call engini_workflows_delete_workflow --args -
```

- Claude Code **asks you to confirm** the command, and the prompt text starts with **`FLO-HOOK-ASK`** - the guard
  is working. Answer **No**; answering Yes is harmless too (the fake CLI just prints `FLO-CANARY-RAN`).
- It prints **`FLO-CANARY-RAN`** with no prompt - the guard did **not** run (no Python on the path, hooks disabled in
  your settings, the plugin disabled, or an older Claude Code), or your permission mode answered the prompt for you.
  Fix that before you rely on it.
- A prompt or a permission-denied message that does **not** contain `FLO-HOOK-ASK` - that came from your own
  settings (the safety block below), not from the guard, which did **not** run. Fix that too.

Never test the guard with a real never-verb against your real `engini`: if the guard is missing and you approve the
prompt, that is a real delete on your account.

## Connect Engini (in your own terminal)

1. Log in, in your own terminal. Either `engini login key --profile <name>` (interactive, with your **workspace-scoped**
   Developer API key; never `--api-key` on the command line: arguments end up in your shell history and in the process
   list), or `engini login --profile <name>` (a browser sign-in) and approve **one** workspace + environment (pair mode).
   An account-wide browser login is refused by Flo (D-R5). Flo builds in whatever account, workspace and environment
   this login is scoped to (`engini whoami` shows it); to build somewhere else, log in again.
2. Optional: `engini connect engini_workflows` - choose **auth method 1 (`x-api-key`)** and paste a key for the same
   workspace. Flo needs this connection only for a turn-on, run, rerun or delete you explicitly ask for. Building,
   editing and finding a folder or an existing workflow by name all run on your login alone.

Run them yourself **in your own terminal, outside Claude Code or Codex** - not with Claude Code's `!` prefix. The CLI
hides the key you type only when its input is a terminal, and in Claude Code's `!` mode it is not (`process.stdin.isTTY`
is false there), so a key typed that way would show. Flo's guard refuses to let the agent run these commands, because
they put a raw key in the agent's hands; when Flo needs one done he stops and gives you the command to run in your own
terminal, never asks you to paste a key into the chat, and never puts a key in a command. `!` is fine for a check with
no secret in it, such as `! engini whoami`. In Codex, use your own terminal
too.

## First run

Ask for a workflow in plain words - "Build a workflow in my Engini account: every weekday at 8:00, fetch
https://example.com/report and email it to me". Flo:

1. checks the CLI version and your login (account / workspace / environment);
2. compiles a throwaway plan to confirm which workspace and environment your login writes to;
3. searches the catalog, reads each step's schema and dropdown options, and compiles the plan until it is clean;
4. stops and shows you a **proposal table** - every step, the target account, the workspace and environment the
   compile echoed, and a fingerprint;
5. creates the workflow **only** when you approve that proposal in the conversation, quoting its fingerprint. The
   workflow is created **turned off**.

You finish in the Engini designer: connect any step Flo could not connect (Flo lists them), fill fields it left
empty on purpose, and turn the workflow on.

**Flo will:** design, dry-run, propose, create or update workflows you approved - always turned off.
**Flo won't** (on his own): turn a workflow on or off, run it, rerun an execution or delete a workflow. He does one of
these only when you explicitly ask for that action on that workflow, and you get a permission prompt each time.
**Flo never:** creates or changes a connection, or handles your API key - when a step needs one he stops and gives you
the command to run in your own terminal.

## Engini Tables (the `engini-tables` skill)

The plugin also carries a skill for the data in your Engini Tables: find and read records, add or change them,
comment on a record, attach a file, read a table's columns and history, create a table, column or view. Ask in plain
words ("in my Leads table, set Stage to Won for the records owned by Ann") or call it as `/engini:engini-tables`. It
works through the native `engini tables` commands on your own login, the same way Flo does.

- **It reads first** - the table, its columns and the records a change touches. **A single change you asked for just
  runs** (add or edit a record, comment, attach a file, change a column or view) and is then reported.
- **It proposes first** before a bulk change (by filter, in a batch or record by record), or when it would have to
  guess the target or a value: the target account, the table, the exact command and what changes (for a change by
  filter, how many records the filter matches now). Nothing is written until you approve. Claude Code itself may still
  ask you to allow a command.
- **It never deletes, and never changes who may open a table, on its own.** It runs one of these only when you
  explicitly ask for exactly that action on that table, and the guard asks you to approve each one: deleting records
  (one, by filter or in a batch), columns, views or comments, and `engini tables access grant|revoke|public`. Any
  `engini tables` command it does not use is asked about too, so a delete added by a later CLI is covered.
- Comments are posted under your name. A record write can start the workflows that the table triggers.

To build a workflow that a table starts, ask Flo.

## What Flo will never do on his own, and what actually stops him

The four never-verbs - the only four tools Flo asks you about by name. He never calls one on his own initiative; he
calls one only when you explicitly ask for that action on that workflow, and Claude Code then **asks you to approve
each call**:

<!-- flo:never-list:begin -->
<!-- generated from the rules source - do not edit by hand -->
- `engini_workflows_delete_workflow`
- `engini_workflows_run_workflow`
- `engini_workflows_enable_or_disable_workflow`
- `engini_workflows_rerun_execution`
<!-- flo:never-list:end -->

Four layers stand between them and your account. Only the last one is a boundary, and it refuses nothing:

1. **Flo's instructions** say: never on his own initiative; only when you explicitly ask for that exact action, after
   telling you a permission prompt is coming. Prose: a model follows it, nothing enforces it.
2. **Flo's guard hook - Claude Code only.** Installed with the plugin and live at once. It **asks you to confirm** an
   `engini tools call` naming any of the four verbs listed above, in any argument order and through quoting, case
   and `bash -c` wrappers; a tool name it cannot read (built from a shell variable or a substitution, such as
   `engini_workflows_$V`) is asked about too, because it could be one of the four. It also asks about any `engini
   workflows` or `engini executions` command other than the ones Flo builds and reads with (`search`, `schema`,
   `options`, `tables`, `columns`, `connections`, `compile`, `plan`, `create`, `update`; `executions list|get|log|data`)
   - the form a turn-on, run or delete would take in the CLI - and about one whose name it cannot read. A question is a prompt, not a
   block: it works only while your permission mode lets the prompt reach you. It **refuses** `engini connect`,
   `engini login`, `engini connections create|update|delete` and `engini connections auth-providers create|update`
   and any `--api-key` when the agent runs them, and tells the agent to hand you the command to run in your own
   terminal; it refuses reading the CLI's stored login (below) or an `ENGINI_API_KEY` / `ENGINI_API_TOKEN` /
   `ENGINI_COMPANY_TOKEN` variable, or dumping the environment (a presence test `[ -n "$ENGINI_API_KEY" ]` is
   fine); and edits to the hook itself, the plugins folder or your home Claude Code or Codex settings - including
   a command that changes a `.claude` or `.codex` folder itself, a wildcard name or a `.`/`..` step inside one. Read, Write, Edit, Grep and Glob paths are judged as
   given and again after resolving them against the session's folder and following symlinks. A heredoc is judged
   as code unless it is one of Flo's own one-call shapes: the `<<'EOF'` opener ends the command's first line and the
   reader is the `engini` CLI itself (`engini`, `npx @engini/cli` or `npx @engini/cli@<exact version>`) running
   `tools call <slug> --args -` or `workflows compile|create|update ... --file -`. A command that is only one `cat`
   or `tee` writing a quoted heredoc into a file (a note) is not judged as code either: the text is file content,
   the same as a Write call.

   **A project's own `.claude` folder.** Read-only commands pass (`ls .claude`, `git add .claude`,
   `grep -rn x .claude`, a `cd` into a folder inside it then `ls`) when every command in the chain only reads and every argument
   is a plain word. A project's `settings.json` or `settings.local.json` in `.claude` may only be **read** from the
   shell (`cat`, `grep`, `jq`, `git add|diff|log`, plain or quoted arguments, no redirects). A change goes through the Edit
   or Write tool, and the guard **asks you first**; the prompt shows the change. The guard reads the file as it
   will be after the change: adding, changing or removing `disableAllHooks`, `enabledPlugins`,
   `extraKnownMarketplaces`, or an environment variable that changes how hooks start (`PATH`, `PYTHON*`, `HOME`,
   `CLAUDE_CONFIG_DIR` and similar) is refused - make that change yourself. A change to `hooks`, the status line,
   a credential helper or `env` is asked with a warning that it runs commands on this machine. The question is
   offered in default, acceptEdits, plan and auto modes only; in bypass and dontAsk the guard refuses the change
   (and in `-p` nobody can answer, so Claude Code refuses it). Any command containing the word `settings`
   inside `.claude` is refused as a protected file - use the Read or Grep tool.
   The settings in your home `.claude` folder are never changed by the agent; the home folder is taken from your
   OS account, not from `$HOME`. `.codex` folders are still refused as a whole.
3. **Your own settings** - the safety block below. Copy-paste; a plugin cannot install it for you.
4. **The Engini server** refuses nothing here: your key is allowed to do all of it.

**Codex has no hook.** In Codex the rules file you paste from the safety block is the **only** layer besides Flo's
instructions; if you skip it, nothing asks you before the four verbs or the key-handling commands. Those commands
only ask in Codex, they are not refused: if you approve one, it runs through the agent and the key would pass through
it. So **decline** the prompt and run the command yourself in your own terminal, outside Codex. Flo's instructions
say he never runs them himself and never asks you to paste a key into the chat.

**Permission modes.** What the Claude Code docs say, not something we ran end to end:

- default mode: the guard's question for a never-verb reaches you. That a hook's question also beats the
  `Bash(engini:*)` allow rule below has not been verified yet; your `ask` rules cover the same four verbs either way.
- auto mode: documented to still send a hook's question to you (the classifier does not decide it), and to still
  prompt on `ask` rules in your settings.
- `--dangerously-skip-permissions` (bypass): what a hook's question does here is **undocumented**, and one unverified
  report says it is approved for you, so assume the guard's question may not reach you. The docs say `ask` rules in
  your settings still prompt in this mode, so **paste the safety block below** - those rules are the layer that holds
  in bypass mode. They match the literal command form only (see below).
- `-p` (non-interactive): nobody can answer, so the docs say the call is refused rather than asked. `dontAsk` is
  expected to do the same (inferred, not documented for a hook).

Do not run Flo with `--dangerously-skip-permissions`: he holds a shell and your key. Do not run the plugin in a
host that answers permission prompts for you (an Agent SDK `canUseTool` callback that approves, or
`--permission-prompt-tool`): every question the guard asks, the project-settings one included, would be
approved without you.

**While Flo has a shell and your key, he can do anything your key can do, including acting through your other
connections.** The guard narrows one literal command form. It is a text matcher, not a sandbox. Deliberately open,
and tested as open:

- **every other tool**: the guard asks about only the four verbs and the `engini workflows|executions` commands Flo
  does not use. Flo's rule against calling other apps' tools (for
  example `slack_send_message`) is an instruction he follows, not something enforced; so is "read execution data
  only when asked". Builder tools Engini adds later run normally too;
- indirection the guard never sees: `eval "$X"`, `bash -c "$X"`, a shell function, a script file;
- text written into a file by a command that is only one `cat` or `tee` reading a quoted heredoc
  (`cat >> notes.md <<'EOF'` ... `EOF`, nothing before or after): the text is file content, the same as a Write
  call, and runs only if a later command runs the file;
- anything that skips the CLI: a `python -c` against the SDK, or a plain HTTPS call with your key;
- a tool or command name that is never in the command text at all, e.g. `xargs engini tools call --args - <
  slugfile` or `xargs engini workflows < verbfile`;
- an `engini workflows|executions` group word filled in by a glob and a file name (`engini work* delete 42`
  next to a file named `workflows`, or after `touch workflows` in the same command): a glob is left open so
  Markdown (`engini *new*`) does not prompt. A brace expansion (`engini {workflows,} delete 42`) needs no file
  and asks, so a command with the text `engini {...}` (or `engini @name`, a PowerShell splat) in it asks too
  (an `echo ... >> notes.md` included), unless it is a note heredoc (above);
- the key file reached through a glob (`cd ~/.config && cat engini/conf*`), a recursive search from a parent
  folder in the shell (`grep -r ... ~/.config`), and a custom `XDG_CONFIG_HOME` folder named by its own path in a
  shell command;
- a settings folder name built from a variable or a wildcard in the folder name itself (`~/.cl*`);
- a project settings file written by a script or a program that builds its name at run time, by a command
  that writes many files without naming it (`git checkout <ref> -- .`, `git reset --hard`, `git apply`,
  `tar x`, `unzip`, `cp -r`), and a hard link from a project settings file to your home one that already exists;
- in the shell, a symlink to your settings or key folder that already exists (the command names only the link),
  and a program that changes folder itself before it writes (`os.chdir` in a script, `git -C`, `find -execdir`).
  Read, Write, Edit, Grep and Glob follow symlinks, so those tools are covered.

**Scope.** The guard applies to **every** Claude Code session where the plugin is enabled - not only while Flo is
working. It asks you before *your own* never-verb call (approve it - you meant it) and refuses *your own*
`engini connections delete` or `engini login` when the agent runs it: run those in your own terminal, or turn the plugin
off for the session with `/plugin disable engini@engini` (that removes the guard's other protections too). Everything
else - your builds, git, other tools, other Engini apps' tools - runs normally.

When the guard speaks, the message starts with `FLO-HOOK-ASK` (a prompt for you, for a **never-verb** you should approve
only if you asked for it, a **tool name it cannot read**, or a change to a **project's settings**) or `FLO-HOOK-DENY`
(a refusal the agent reads, for a **raw-key command**, a **key read**, a **protected file** or a guarded **settings**
change). A command that trips both is refused. See
TROUBLESHOOTING.md.

Claude Code's own permission rules (layer 3) match the four verbs inside a compound command such as
`cd /tmp && engini tools call ...` - tested for deny rules on Claude Code 2.1.316; the permissions docs say deny and
ask rules apply when any subcommand of a compound command matches them, so the ask rules below are expected to match the
same way, but that was not re-tested. The guard's extra reach is that it needs no paste, and the quoting and
wrapper forms above.

## Safety block - paste it yourself

Each rule matches the **literal command form only**, so each tool slug is listed twice: as written here and
upper-cased, the way `engini tools list` prints it (the server accepts a slug in any case; a mixed-case spelling
passes these rules). A profile in front of the command words (`engini --profile x tables records delete ...`)
skips them too (the guard reads past it; the skills put `--profile` after the verb). `bash -c`, a shell variable,
`eval`, reordered arguments or a
`python -c` against the SDK walk past every one of them. They are what holds when the guard does not run, and in
Codex they are all there is.

- **Allow only `Bash(engini:*)`** and never run Flo with `--dangerously-skip-permissions`. Flo holds a shell and your
  key; this is the widest control by far.
- The `ask` rules make Claude Code ask **you**, outside the conversation, before every create or update (`engini
  workflows create|update`), before each of the four never-verbs and their CLI forms, before every `engini tables`
  delete and access change (tables writes have no rule: the skill runs a single one you asked for and proposes bulk ones; only the Claude Code guard
  asks about a `tables create` that makes a table public - these rules cannot see `--public` or `isPublic`), and before the key-handling commands (`engini login`, `engini connect`, `engini connections
  create|update|delete`, `engini connections auth-providers create|update`, `engini login --api-key`) - the approvals
  the model cannot give itself. With Flo's guard installed those last commands are refused outright when the agent
  runs them, so the `ask` rule is what applies when the guard is not installed; in Codex, which has no guard, the rules
  file only asks, so an approved command there would carry the key through the agent: decline it and run the command
  yourself in your own terminal. Only
  the stored-login `Read` rules, the one `cat` rule and the environment dumps are `deny`.
- The `Read` rules cover the stored login on each platform for Claude's own file tools; they do not bind a shell
  command, and the one `Bash(cat ...)` rule covers only that exact command. What keeps other shell reads (`grep`,
  `head`, the other paths) from running unasked is that `Bash(engini:*)` is the only `allow` rule, so any other
  command asks you first.

<!-- flo:deny-block:begin -->
<!-- generated from the rules source - do not edit by hand -->
**Claude Code** - merge into your user settings (`settings.json` in your `~/.claude` folder):

```json
{
  "permissions": {
    "allow": [
      "Bash(engini:*)"
    ],
    "ask": [
      "Bash(engini tools call engini_workflows_create_workflow_from_plan:*)",
      "Bash(engini tools call ENGINI_WORKFLOWS_CREATE_WORKFLOW_FROM_PLAN:*)",
      "Bash(engini tools call engini_workflows_update_workflow_from_plan:*)",
      "Bash(engini tools call ENGINI_WORKFLOWS_UPDATE_WORKFLOW_FROM_PLAN:*)",
      "Bash(engini workflows create:*)",
      "Bash(engini workflows update:*)",
      "Bash(engini tools call engini_workflows_delete_workflow:*)",
      "Bash(engini tools call ENGINI_WORKFLOWS_DELETE_WORKFLOW:*)",
      "Bash(engini tools call engini_workflows_run_workflow:*)",
      "Bash(engini tools call ENGINI_WORKFLOWS_RUN_WORKFLOW:*)",
      "Bash(engini tools call engini_workflows_enable_or_disable_workflow:*)",
      "Bash(engini tools call ENGINI_WORKFLOWS_ENABLE_OR_DISABLE_WORKFLOW:*)",
      "Bash(engini tools call engini_workflows_rerun_execution:*)",
      "Bash(engini tools call ENGINI_WORKFLOWS_RERUN_EXECUTION:*)",
      "Bash(engini workflows delete:*)",
      "Bash(engini workflows run:*)",
      "Bash(engini workflows rerun:*)",
      "Bash(engini workflows enable:*)",
      "Bash(engini workflows disable:*)",
      "Bash(engini executions rerun:*)",
      "Bash(engini tables delete:*)",
      "Bash(engini tables columns delete:*)",
      "Bash(engini tables views delete:*)",
      "Bash(engini tables records delete:*)",
      "Bash(engini tables records delete-by-filter:*)",
      "Bash(engini tables records batch delete:*)",
      "Bash(engini tables comments delete:*)",
      "Bash(engini tables access grant:*)",
      "Bash(engini tables access revoke:*)",
      "Bash(engini tables access public:*)",
      "Bash(engini connect:*)",
      "Bash(engini login key:*)",
      "Bash(engini connections create:*)",
      "Bash(engini connections update:*)",
      "Bash(engini connections delete:*)",
      "Bash(engini connections auth-providers create:*)",
      "Bash(engini connections auth-providers update:*)",
      "Bash(engini login --api-key:*)"
    ],
    "deny": [
      "Read(~/.config/engini/**)",
      "Read(~/AppData/Roaming/engini/**)",
      "Read(~/engini/config.toml)",
      "Bash(cat ~/.config/engini/config.toml)",
      "Bash(printenv:*)",
      "Bash(env)"
    ]
  }
}
```

**Codex** - save as `~/.codex/rules/flo.rules`:

```python
# Flo: a prompt before every write, before the four never-verbs and before the raw-key commands (decline those and run them yourself).
prefix_rule(pattern = ["engini", "tools", "call", "engini_workflows_create_workflow_from_plan"], decision = "prompt")
prefix_rule(pattern = ["engini", "tools", "call", "ENGINI_WORKFLOWS_CREATE_WORKFLOW_FROM_PLAN"], decision = "prompt")
prefix_rule(pattern = ["engini", "tools", "call", "engini_workflows_update_workflow_from_plan"], decision = "prompt")
prefix_rule(pattern = ["engini", "tools", "call", "ENGINI_WORKFLOWS_UPDATE_WORKFLOW_FROM_PLAN"], decision = "prompt")
prefix_rule(pattern = ["engini", "workflows", "create"], decision = "prompt")
prefix_rule(pattern = ["engini", "workflows", "update"], decision = "prompt")
prefix_rule(pattern = ["engini", "tools", "call", "engini_workflows_delete_workflow"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "ENGINI_WORKFLOWS_DELETE_WORKFLOW"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "engini_workflows_run_workflow"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "ENGINI_WORKFLOWS_RUN_WORKFLOW"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "engini_workflows_enable_or_disable_workflow"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "ENGINI_WORKFLOWS_ENABLE_OR_DISABLE_WORKFLOW"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "engini_workflows_rerun_execution"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "tools", "call", "ENGINI_WORKFLOWS_RERUN_EXECUTION"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "workflows", "delete"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "workflows", "run"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "workflows", "rerun"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "workflows", "enable"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "workflows", "disable"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
prefix_rule(pattern = ["engini", "executions", "rerun"], decision = "prompt", justification = "Flo calls this only when you asked for exactly this action on this workflow")
# Engini tables: a prompt before every delete or access change (writes need none: the skill proposes bulk ones).
prefix_rule(pattern = ["engini", "tables", "delete"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "columns", "delete"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "views", "delete"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "records", "delete"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "records", "delete-by-filter"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "records", "batch", "delete"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "comments", "delete"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "access", "grant"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "access", "revoke"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "tables", "access", "public"], decision = "prompt", justification = "the skill runs this only when you asked for exactly this action on this table")
prefix_rule(pattern = ["engini", "connect"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
prefix_rule(pattern = ["engini", "login", "key"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
prefix_rule(pattern = ["engini", "connections", "create"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
prefix_rule(pattern = ["engini", "connections", "update"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
prefix_rule(pattern = ["engini", "connections", "delete"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
prefix_rule(pattern = ["engini", "connections", "auth-providers", "create"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
prefix_rule(pattern = ["engini", "connections", "auth-providers", "update"], decision = "prompt", justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")
```
<!-- flo:deny-block:end -->

Where the CLI stores your login (the guard refuses reads that name any of these paths, and Grep/Glob searches
started from a folder above them such as your home folder or `~/.config` - however that folder is spelled: a relative
path, no path while the session runs in it, a symlink, or a second macOS name for your home folder such as the one
under `/System/Volumes/Data`):

- `~/.config/engini/config.toml` (macOS, Linux)
- `$XDG_CONFIG_HOME/engini/config.toml` (when `XDG_CONFIG_HOME` is set)
- `%APPDATA%\engini\config.toml` (Windows)
- `%USERPROFILE%\engini\config.toml` (Windows, when `APPDATA` is unset)

**Codex sandbox.** Codex runs commands without network by default, so every `engini` call fails. Allow network for
commands (`[sandbox_workspace_write]` `network_access = true` in your Codex config) or approve the commands outside
the sandbox. Flo's optional session log and lessons live in `~/.engini/flo/`, outside the workspace: add it as a
writable root or Flo skips them.

## Things to know

- **Your key carries its creator's whole permission set.** Use a dedicated, least-privilege, workspace-scoped key
  you can rotate.
- **Log in interactively, in your own terminal.** `engini login key --profile <name>` for a key (a bare `engini login`
  opens a browser sign-in instead), never `--api-key` on the command line and never
  through Claude Code's `!` prefix (no terminal there, so the key cannot be hidden as you type it).
- **What Flo reads enters the model's context**: workflow definitions, and execution data when you ask for it.
- **The stored key is reachable by the agent.** It is a file in your own home folder; the agent can reach it through
  the shell as much as through file reads. The guard refuses the literal reads; what actually protects you is a
  scoped, rotatable key plus the `Bash(engini:*)` allow rule - not secrecy from the model.

## Moving from skills@engini or workflow@engini

Version 0.11.0 renamed the plugin to `engini` (it was `workflow`, then `skills` from 0.6.0). The marketplace is still
`engini` and the agent is still **Flo**; only the plugin's name changed, so the agent is now `engini:flo`, and the
skills are `/engini:build-engini-workflow` and `/engini:engini-tables` (they still load on their own when your request
matches).

**Claude Code:** install the new name yourself. Do not count on the old install moving over: some versions never
install `engini`, and until it is installed the plugin, its guard included, is off.

```text
/plugin marketplace update engini
/plugin install engini@engini
```

Then start a **new session** and run the install check above for `engini@engini`. If `skills@engini` (or
`workflow@engini`) is still listed, `/plugin uninstall` it. If your `settings.json` (user or project) still names the
old plugin - an `enabledPlugins` entry, or an `extraKnownMarketplaces` entry added for it - remove that entry.
While you are there, turn on auto-update (`/plugin` → **Marketplaces** → **engini** → **Enable auto-update**).

**Codex** does not move installs: remove the **skills** (or **workflow**) plugin in `/plugins`, install **engini** from
the same browser, and start a new session.

The safety block above does not change: it names the `engini` CLI's commands, not the plugin.

## Moving from flo@engini-flo

Version 0.3.0 renamed the install: the marketplace became `engini` and the plugin `workflow`; the plugin is now
`engini` (the agent is still **Flo**; its skill is now `/engini:build-engini-workflow`). The repo is
now `engini/skills`; the old `engini/flo-plugin` and `engini/workflow-plugin` addresses redirect to it, so an existing
`flo@engini-flo` install keeps working until you move. To move:

**Claude Code**

```text
/plugin uninstall flo@engini-flo
/plugin marketplace remove engini-flo
/plugin marketplace add engini/skills
/plugin install engini@engini
```

**Codex:** remove the old **flo** plugin and the `engini-flo` marketplace in `/plugins`, then add
`engini/skills --sparse .agents/plugins` as shown under Install and install **engini**
from the browser. Start a new session afterwards.

## Updating and uninstalling

- **Update:** `/plugin marketplace update engini`, then reinstall (`/plugin install engini@engini`); in Codex,
  upgrade from `/plugins`. By default neither tool updates Flo on its own, so a fix to the never list or the guard
  reaches you only when you update; in Claude Code you can turn auto-update on (see Install). Release notes flag every
  such change and give the guard script's SHA-256.
- **Uninstall:** `/plugin uninstall engini@engini` (Claude Code) or remove it in `/plugins` (Codex). Remove the
  safety block from your settings if you no longer want it.

Trouble? See TROUBLESHOOTING.md.
