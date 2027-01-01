# `engini tables` commands

Every command the engini-tables skill uses, as released in `@engini/cli` 0.41.0. `engini tables <command> --help` and
`--schema` win over this page. Kind: **read** runs freely; **write** runs directly when it is a single one the user asked for,
and after an approved proposal otherwise (SKILL.md rule 2); **ask** runs only when the user asks for exactly that action (rule 3) and the guard asks them to
confirm it. Every write takes `--dry-run`, which prints what would be sent and sends nothing.

Placeholders: `<table_id>` and `<view_id>` are UUIDs from `tables list` / `views list`; `5` stands for a record id
and `9` for a comment id from earlier output; `Text1`, `File1` stand for column keys from `tables schema`.

## Tables

| Command | Kind | What it does |
|---|---|---|
| `engini tables list [--name <text>] [--sort <spec>] [--top <n>] [--folder-id <uuid>]` | read | The tables you can open: `id`, `name`, `folderId`, `isPublic`, `tableUrl`. `--sort` is `name`, `createdAt` or `updatedAt`, `-` prefix for descending; `--top` default 100, cap 500 |
| `engini tables get <table_id>` | read | One table |
| `engini tables schema <table_id>` | read | `{ table, columns }`; each column has its `key`, `name`, `type` and the filter `operators` it accepts |
| `engini tables history <table_id> [--record <id>]` | read | Change history, `{ items, totalSize }`; also `--start-index`, `--page-size`, `--from <iso>`, `--to <iso>`, `--user-ids`, `--actions` |
| `engini tables create --name <text> [--folder-id <uuid>] [--body <table>]` | write | Create a table and print its schema. `--body` is `{name, columns, folderId}`; the flags override it. With `--public` or `isPublic` it makes the table public: that is an access change, **ask** (SKILL.md rule 3); a body from a file or stdin is asked about too |

A column `type` is one of `text`, `longText`, `checkbox`, `date`, `integer`, `number`, `dropdown`, `button`,
`collaborators`, `status`, `labels`, `connectTable`, `lookup`, `url`, `files`, `createdLog`, `updatedLog`
(`createdLog` and `updatedLog` are read-only and refused on create).

```bash
engini tables list --name lead --json
engini tables create --name Leads --body '{"columns":[{"name":"Email","type":"text"}]}'
```

## Columns

| Command | Kind | What it does |
|---|---|---|
| `engini tables columns list <table_id>` | read | The columns (`key`, `name`, `type`, `operators`, ...) |
| `engini tables columns add <table_id> --body <column>` | write | Add a column (`{name, type, ...}`); prints it with its key |
| `engini tables columns update <table_id> <key> --body <fields>` | write | Change a column |
| `engini tables columns delete <table_id> <key> [--force]` | ask | Delete a column; one still in use is refused (409) unless `--force`. Never add `--force` unless the user asked for it |

## Views

| Command | Kind | What it does |
|---|---|---|
| `engini tables views list <table_id> [--name <text>] [--sort <spec>]` | read | The views; `--sort` is `name`, `sortOrder` or `createdAt` |
| `engini tables views get <table_id> <view_id>` | read | One view, with its `viewUrl` |
| `engini tables views create <table_id> --body <view>` | write | Create a view (`{name, ...}`; only `name` is required) |
| `engini tables views update <table_id> <view_id> --body <fields>` | write | Change a view |
| `engini tables views delete <table_id> <view_id>` | ask | Delete a view |

## Records

Every `records` command takes `--column-names` to key values, filters and `fields` by display name instead of
column key; the records returned are keyed the same way.

| Command | Kind | What it does |
|---|---|---|
| `engini tables records get <table_id> 5` | read | One record, with `recordId` and `recordUrl` |
| `engini tables records query <table_id> --body <query>` | read | Records matching a filter (see below) |
| `engini tables records create <table_id> --body <values>` | write | Add one record: `{"Text1": value, ...}` |
| `engini tables records update <table_id> 5 --body <values>` | write | Change one record: only the keys given |
| `engini tables records update-by-filter <table_id> --body <filter>` | write | Set `values` on every record the filter matches. Query the same `where` first and put the count in the proposal |
| `engini tables records batch create <table_id> --body <rows>` | write | Add several: `{"rows": [{"values": {...}}]}`. `--dry-run` on any `batch` prints only the row count |
| `engini tables records batch update <table_id> --body <rows>` | write | Change several: rows are `{"recordId": 5, "values": {...}}` or `{"filters": {"where": [...]}, "values": {...}}`, one kind per call |
| `engini tables records delete <table_id> 5` | ask | Delete one record |
| `engini tables records delete-by-filter <table_id> --body <filter>` | ask | Delete every record the filter matches; prints how many |
| `engini tables records batch delete <table_id> --body <rows>` | ask | Delete several: rows are `{"recordId": 5}` or `{"filters": {"where": [...]}}`, one kind per call |

A filter is `{"where": [{"fieldName", "operator", "value"}], "isAnd", "top", "skip", "orderBy"}`, plus `fields` on
`query` and `values` on `update-by-filter`. `fieldName` is a column key (a display name with `--column-names`).
`operator` is one the column lists in `tables schema`: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `contains`,
`notContains`, `startsWith`, `endsWith`, `notStartsWith`, `notEndsWith`, `empty`, `notEmpty`, `in`, `notIn`. An
operator the column type does not support is refused (400). `update-by-filter` and `delete-by-filter` refuse a filter
with no usable `where`.

`query` returns an array of records with no total count: page with `skip` and `top`, and stop when a page returns
fewer than `top`. With `"top": 1` the result is one bare record object, and no match exits `4`.

```bash
engini tables records query <table_id> --body '{"where":[{"fieldName":"Text1","operator":"eq","value":"ann@example.com"}],"top":10}'
engini tables records create <table_id> --column-names --body '{"Owner":"Ann","Stage":"Won"}'
engini tables records update-by-filter <table_id> --body '{"where":[{"fieldName":"Text2","operator":"eq","value":"Open"}],"values":{"Text2":"Closed"}}'
```

## Comments

| Command | Kind | What it does |
|---|---|---|
| `engini tables comments list <table_id> 5 [--replies all\|none] [--top <n>] [--offset <n>]` | read | Top-level comments, newest first, with their replies (`--top` default 100, cap 500) |
| `engini tables comments get <table_id> 5 9` | read | One comment, with its replies if it is top-level |
| `engini tables comments add <table_id> 5 --text <text>` | write | Add a comment as the user |
| `engini tables comments reply <table_id> 5 9 --text <text>` | write | Reply; a reply to a reply lands on its top-level comment |
| `engini tables comments edit <table_id> 5 9 --text <text>` | write | Edit the user's own comment (403 otherwise) |
| `engini tables comments react <table_id> 5 9 <emoji>` | write | React; one reaction per user, another emoji replaces it |
| `engini tables comments unreact <table_id> 5 9 <emoji>` | write | Remove the user's reaction |
| `engini tables comments delete <table_id> 5 9` | ask | Delete the user's own comment (403 otherwise); a top-level comment takes its replies with it |

`add`, `reply` and `edit` take exactly one of `--text <text>` (plain text, notifies nobody) or `--html <html>`
(sanitized server-side). A mention is `<span class="eng-mention" data-user-id="7">@Ann Lee</span>`, where `7` is
the person's `accountUserId`.

```bash
engini tables comments add <table_id> 5 --text "Called the customer"
engini tables comments add <table_id> 5 --html '<p><span class="eng-mention" data-user-id="7">@Ann Lee</span> please review</p>'
```

## Files

| Command | Kind | What it does |
|---|---|---|
| `engini tables files list <table_id> 5 [--column <key> \| --gallery]` | read | The record's files: `fileId`, `name`, `size`, `downloadUrl`, `recordUrl`, `externalUrl` (a link), `columnKey` (the column's key, `gallery` or `comments`) |
| `engini tables files download <table_id> 5 <file_id> [-o <path>] [--force]` | read | Save an uploaded file to disk; prints `{ fileId, path, bytes }`. A link exits `2` (open it in a browser); an existing path is refused unless `--force`, which needs the user's go |
| `engini tables files upload <table_id> 5 (--column <key> \| --gallery) (--file <path> \| --url <https-url>) [--name <text>]` | write | Put a local file, or any https link (kept as a link), in a file column or the record's Files Gallery |

```bash
engini tables files upload <table_id> 5 --column File1 --file ./spec.pdf
engini tables files upload <table_id> 5 --gallery --url https://example.com/spec.pdf
```

Upload only a file the user named. `files attach-link` is a hidden, deprecated alias of `upload --url`: do not use it.

## Access

Who may open a table. Needs roles and permissions on for the account; with them off every `access` command exits `5`
(`RBAC_DISABLED`). A user is an account-user id or an email.

| Command | Kind | What it does |
|---|---|---|
| `engini tables access list <table_id>` | read | `{ isPublic, entries: [{accountUserId, name, email, role}] }` |
| `engini tables access grant <table_id> <user> --role owner\|member` | ask | Give a user a role; one who already has a role is refused (409) |
| `engini tables access revoke <table_id> <user>` | ask | Remove a user's role; removing the last owner is refused (409) |
| `engini tables access public <table_id> on\|off` | ask | Turn the table's public visibility on or off |

The CLI has no command to change a role: that is `revoke` then `grant`, two asked commands.

## Help

`engini tables --help`, `engini tables <group> --help` and `engini tables help <command>` print usage and are always
allowed.
