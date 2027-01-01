# Engini skills

Engini's agent plugins for **Claude Code** and **Codex**. Today it holds one plugin, **engini**:

- **Flo**, an agent that builds Engini workflows from a plain-language request ("when a deal closes in Salesforce,
  post to Slack"). Flo designs the workflow, dry-runs it against your own Engini account, shows you a proposal, and
  creates it **only after you approve** - always **turned off**.
- **engini-tables**, a skill for the data in your Engini Tables: read and query records, add or change them, comment,
  attach files. It reads first, runs a single change you asked for and reports it, proposes before bulk changes, and
  deletes or changes access only when you ask for exactly that.

**Read [plugin/README.md](plugin/README.md) before you install**: what you need (an Engini workspace-scoped API key,
the `engini` CLI), how to check the install, the safety settings to paste, and what Flo will never do on its own.

## Install

**Claude Code**

```text
claude plugin marketplace add engini/skills
claude plugin install engini@engini
```

Then turn on auto-update, which is off by default: in a session run `/plugin`, open **Marketplaces**, select **engini**
and choose **Enable auto-update**.

**Codex**

```text
codex plugin marketplace add engini/skills --sparse .agents/plugins
```

Then install **engini** from the `/plugins` browser and start a new session.

## Releases

You always install a **tagged release**, never unreleased work on `main`: both marketplace manifests pin the plugin to
a release tag and its commit id, and only a release moves the pin. To stay on one release even when you update, add the marketplace at
its tag: `claude plugin marketplace add https://github.com/engini/skills.git#vX.Y.Z`, or
`codex plugin marketplace add engini/skills --ref vX.Y.Z --sparse .agents/plugins`. See
[Releases](https://github.com/engini/skills/releases) for the notes and the guard script's SHA-256.

This repo was `engini/workflow-plugin`; the old address redirects here.

## Contributing

This repo is the source of truth for Flo - the plugin, its gates, evals and release workflow. See
[CONTRIBUTING.md](CONTRIBUTING.md). Trouble with an install: [plugin/TROUBLESHOOTING.md](plugin/TROUBLESHOOTING.md).

Licensed under the [MIT License](LICENSE).
