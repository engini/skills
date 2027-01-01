#!/usr/bin/env python3
"""Emit every generated copy of the Flo rules from tools/rules.json.

  python3 tools/generate.py           rewrite the generated blocks in place
  python3 tools/generate.py --check   exit 1 and name each stale file (CI)

Generated blocks: the hook's constant block, the SKILL.md never-verb block, the engini-tables SKILL.md ask block, and the
plugin README never list and settings block.
"""
import json
import os

import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = 'plugin/hooks/deny-never-verbs.py'
SKILL = 'plugin/skills/build-engini-workflow/SKILL.md'
TABLES_SKILL = 'plugin/skills/engini-tables/SKILL.md'
README = 'plugin/README.md'


def load_rules(root=ROOT):
    with open(os.path.join(root, 'tools/rules.json'), encoding='utf-8') as f:
        return json.load(f)


def hook_block(r):
    lines = [
        'DENY_TOKEN = %r' % r['deny_token'],
        'ASK_TOKEN = %r' % r['ask_token'],
        'NEVER_VERBS = frozenset(%r)' % sorted(r['never_verbs']),
        'CALL_VALUE_FLAGS = frozenset(%r)' % sorted(r['call_value_flags']),
        'CLI_KNOWN = {%s}' % ', '.join('%r: frozenset(%r)' % (g, sorted(v)) for g, v in sorted(r['cli_known_verbs'].items())),
        'TABLES_KNOWN = {%s}' % ', '.join('%r: frozenset(%r)' % (p, sorted(v)) for p, v in sorted(r['tables_known'].items())),
        'CLI_ROOT_VALUE_FLAGS = frozenset(%r)' % sorted(r['cli_root_value_flags']),
        'CLI_STDIN_VERBS = frozenset(%r)' % sorted(r['cli_stdin_verbs']),
        'CLI_STDIN_VALUE_FLAGS = frozenset(%r)' % sorted(r['cli_stdin_value_flags']),
        'CLI_STDIN_BOOL_FLAGS = frozenset(%r)' % sorted(r['cli_stdin_bool_flags']),
        'RAW_KEY_COMMANDS = %r' % (tuple(sorted(tuple(c) for c in r['raw_key_commands'])),),
        'RAW_KEY_FLAGS = %r' % (tuple(r['raw_key_flags']),),
        'KEY_ENV = %r' % ('(?:' + '|'.join(r['key_env_vars']) + ')'),
        'KEY_PATH = %r' % (tuple(r['key_path_patterns']),),
        'SELF_PROTECT = %r' % (tuple(r['self_protect_patterns']),),
        'CLAUDE_FOLDER_READ = %r' % r['claude_folder_read'],
        'SETTINGS_PATH = %r' % r['settings_path_pattern'],
        'SETTINGS_SHELL_READ = %r' % r['settings_shell_read'],
        'SETTINGS_REFUSE_KEYS = %r' % (tuple(r['settings_refuse_keys']),),
        'SETTINGS_REFUSE_ENV = %r' % r['settings_refuse_env'],
        'SETTINGS_COMMAND_KEYS = %r' % (tuple(r['settings_command_keys']),),
        'ASK_MODES = frozenset(%r)' % sorted(r['settings_ask_modes']),
    ]
    return '\n'.join(lines) + '\n'


def skill_block(r):
    return ('<!-- generated from the rules source - do not edit by hand -->\n```text\n'
            + '\n'.join(r['never_verbs']) + '\n```\n')


def both_cases(slugs):
    """Each slug as rules.json spells it and upper-cased, as the server now lists it. The server resolves a slug in any
    case, but the settings and Codex rules match the command text literally."""
    return [v for s in slugs for v in (s, s.upper())]


def tables_skill_block(r):
    return ('<!-- generated from the rules source - do not edit by hand -->\n```text\n'
            + '\n'.join('engini ' + ' '.join(c) for c in r['tables_ask']) + '\n```\n')


def readme_block(r):
    calls = (['Bash(engini tools call %s:*)' % s for s in both_cases(r['never_verbs'])]
             + ['Bash(engini %s:*)' % ' '.join(c) for c in r['cli_never_commands']])
    writes = (['Bash(engini tools call %s:*)' % s for s in both_cases(r['write_verbs_ask'])]
              + ['Bash(engini %s:*)' % ' '.join(c) for c in r['cli_write_ask']])
    calls += ['Bash(engini %s:*)' % ' '.join(c) for c in r['tables_ask']]
    raw = ['Bash(engini %s:*)' % ' '.join(c) for c in r['raw_key_commands']] + ['Bash(engini login --api-key:*)']
    # ask, not deny: the user is asked every time. (With the hook installed it still refuses the raw-key commands
    # when the agent runs them, and tells the agent to hand them to the user.)
    ask = writes + calls + raw
    deny = [
        'Read(~/.config/engini/**)',
        'Read(~/AppData/Roaming/engini/**)',
        'Read(~/engini/config.toml)',
        'Bash(cat ~/.config/engini/config.toml)',
        'Bash(printenv:*)',
        'Bash(env)',
    ]
    settings = {'permissions': {'allow': ['Bash(engini:*)'], 'ask': ask, 'deny': deny}}
    rules = ['# Flo: a prompt before every write, before the four never-verbs and before the raw-key commands (decline those and run them yourself).']
    for s in both_cases(r['write_verbs_ask']):
        rules.append('prefix_rule(pattern = ["engini", "tools", "call", "%s"], decision = "prompt")' % s)
    for c in r['cli_write_ask']:
        rules.append('prefix_rule(pattern = %s, decision = "prompt")' % json.dumps(['engini'] + list(c)))
    for s in both_cases(r['never_verbs']):
        rules.append('prefix_rule(pattern = ["engini", "tools", "call", "%s"], decision = "prompt", '
                     'justification = "Flo calls this only when you asked for exactly this action on this workflow")' % s)
    for c in r['cli_never_commands']:
        rules.append('prefix_rule(pattern = %s, decision = "prompt", '
                     'justification = "Flo calls this only when you asked for exactly this action on this workflow")'
                     % json.dumps(['engini'] + list(c)))
    rules.append('# Engini tables: a prompt before every delete or access change (writes need none: the skill proposes bulk ones).')
    for c in r['tables_ask']:
        rules.append('prefix_rule(pattern = %s, decision = "prompt", '
                     'justification = "the skill runs this only when you asked for exactly this action on this table")'
                     % json.dumps(['engini'] + list(c)))
    for c in r['raw_key_commands']:
        rules.append('prefix_rule(pattern = %s, decision = "prompt", '
                     'justification = "takes or stores a raw API key - decline this, run it in your own terminal outside Codex, never paste the key into the chat")'
                     % json.dumps(['engini'] + list(c)))
    return ('<!-- generated from the rules source - do not edit by hand -->\n'
            '**Claude Code** - merge into your user settings (`settings.json` in your `~/.claude` folder):\n\n'
            '```json\n' + json.dumps(settings, indent=2) + '\n```\n\n'
            '**Codex** - save as `~/.codex/rules/flo.rules`:\n\n'
            '```python\n' + '\n'.join(rules) + '\n```\n')


def readme_list(r):
    return '<!-- generated from the rules source - do not edit by hand -->\n' + ''.join('- `%s`\n' % v for v in r['never_verbs'])


TARGETS = [
    (HOOK, '# BEGIN GENERATED from tools/rules.json by tools/generate.py - do not edit by hand\n',
     '# END GENERATED\n', hook_block),
    (SKILL, '<!-- flo:never-verbs:begin -->\n', '<!-- flo:never-verbs:end -->\n', skill_block),
    (TABLES_SKILL, '<!-- tables:ask:begin -->\n', '<!-- tables:ask:end -->\n', tables_skill_block),
    (README, '<!-- flo:deny-block:begin -->\n', '<!-- flo:deny-block:end -->\n', readme_block),
    (README, '<!-- flo:never-list:begin -->\n', '<!-- flo:never-list:end -->\n', readme_list),
]


def render(root=ROOT):
    """{path: (current text, expected text)}"""
    r = load_rules(root)
    out = {}
    for path, begin, end, fn in TARGETS:
        if path not in out:
            with open(os.path.join(root, path), encoding='utf-8') as f:
                text = f.read()
            out[path] = (text, text)
        cur, want = out[path]
        if want.count(begin) != 1 or want.count(end) != 1:
            raise SystemExit('%s: expected exactly one %r and one %r marker' % (path, begin.strip(), end.strip()))
        head, rest = want.split(begin)
        _, tail = rest.split(end)
        out[path] = (cur, head + begin + fn(r) + end + tail)
    return out


def main(argv):
    root = argv[argv.index('--root') + 1] if '--root' in argv else ROOT
    stale = []
    for path, (cur, want) in render(root).items():
        if cur != want:
            stale.append(path)
            if '--check' not in argv:
                with open(os.path.join(root, path), 'w', encoding='utf-8') as f:
                    f.write(want)
    if '--check' in argv and stale:
        print('generate: stale generated blocks (run python3 tools/generate.py): ' + ', '.join(stale))
        return 1
    print('generate: %s' % ('rewrote ' + ', '.join(stale) if stale and '--check' not in argv else 'all generated blocks current'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
