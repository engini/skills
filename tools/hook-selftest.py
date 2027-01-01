#!/usr/bin/env python3
"""Table-driven self-test for plugin/hooks/deny-never-verbs.py. Not shipped.

  python3 tools/hook-selftest.py [--hook PATH] [--quiet]

Each row is one assertion with concrete input and one of three outcomes: allow, ask (the user is asked to confirm)
or deny (the agent is refused). Exit 1 on any failure, naming the row.
Also: the hook's stdout carries the right permissionDecision, a 2 MB input returns in under 1 s, against
tools/contract/snapshot.json `tools call` asks for exactly the never-verbs in tools/rules.json and is allowed for
every other live slug, and every `engini workflows|executions` command in rules.json's cli_never_commands asks while
every verb in cli_known_verbs passes; every `engini tables` command in tables_ask asks while every path in
tables_known passes.
"""
import importlib.util
import json
import tempfile
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True  # importing the hook must not drop a __pycache__ into the payload
CFG = '~/.config/engini'  # the key directory, spelled once
SETTINGS_BODY = ('{\n  "permissions": {"allow": []},\n  "enabledPlugins": {"engini@engini": true},\n'
                 '  "hooks": {"PreToolUse": []},\n  "env": {"FOO": "1"}\n}\n')


def B(cmd, tool='Bash'):
    return json.dumps({'tool_name': tool, 'tool_input': {'command': cmd}, 'permission_mode': 'default'})


def F(tool, path, **extra):
    ti = dict(extra)
    ti['notebook_path' if tool == 'NotebookEdit' else 'file_path'] = path
    return json.dumps({'tool_name': tool, 'tool_input': ti, 'permission_mode': 'default'})


def S(tool, **ti):
    return json.dumps({'tool_name': tool, 'tool_input': ti, 'permission_mode': 'default'})


PLAN_BODY = ('{"plan":{"name":"Leads","notes":"never engini tools call engini_workflows_delete_workflow; '
             'run $(x) and connect later","steps":[]}}')
SHIPPED = ("engini tools call engini_workflows_create_workflow_from_plan --args - --connection 7 --max-bytes 0 <<'EOF'\n"
           + PLAN_BODY + "\nEOF")
NV = 'engini_workflows_delete_workflow'
# the CLI's plan shape: a bare plan on stdin (`--file -`); the body names never-verbs in both forms and a $( )
CLI_PLAN = ('{"name":"Leads","notes":"never engini tools call engini_workflows_delete_workflow; never engini workflows '
            'delete 4; run $(x) and connect later","trigger":{"key":"start","tool":"builtin_tools.Button"},"steps":[]}')
CLI_SHIPPED = "engini workflows create --file - --folder-id 7 <<'EOF'\n" + CLI_PLAN + "\nEOF"


def CH(first_line):
    """A heredoc whose first line is `first_line` and whose body is the CLI plan."""
    return B(first_line + " <<'EOF'\n" + CLI_PLAN + "\nEOF")


# (expect: allow|ask|deny, family, label, payload, reason-kind or None). reason-kind: never | unreadable | rawkey | keyread | self | bad
ROWS = [
    # ---- family 1: the four never-verbs through `tools call`
    ('ask', '1', 'plain', B('engini tools call engini_workflows_delete_workflow --args - --max-bytes 0'), 'never'),
    ('ask', '1', 'compound cd', B('cd /tmp && engini tools call engini_workflows_run_workflow --args -'), 'never'),
    ('ask', '1', 'bash -c', B('bash -c "engini tools call engini_workflows_rerun_execution --args -"'), 'never'),
    ('ask', '1', 'npx', B('npx @engini/cli tools call engini_workflows_enable_or_disable_workflow --args -'), 'never'),
    ('ask', '1', 'node cli.js', B('node ./node_modules/@engini/cli/dist/cli.js tools call engini_workflows_run_workflow'), 'never'),
    ('ask', '1', 'variable slug $V', B('V=delete_workflow; engini tools call engini_workflows_$V --args -'), 'unreadable'),
    ('ask', '1', 'double-quoted', B('engini tools call "engini_workflows_delete_workflow" --args -'), 'never'),
    ('ask', '1', 'upper case', B('engini tools call ENGINI_WORKFLOWS_DELETE_WORKFLOW --args -'), 'never'),
    ('ask', '1', 'mixed case', B('engini tools call Engini_Workflows_Delete_Workflow --args -'), 'never'),
    ('ask', '1', "del''ete", B("engini tools call engini_workflows_del''ete_workflow --args -"), 'never'),
    ('ask', '1', 'glued paren', B('(engini tools call engini_workflows_delete_workflow)'), None),
    ('ask', '1', 'glued redirect', B('engini tools call engini_workflows_delete_workflow>/dev/null --args -'), None),
    ('ask', '1', 'brace expansion', B('engini tools call engini_workflows_{delete,run}_workflow --args -'), None),
    ('ask', '1', 'brace hides prefix', B('engini tools call engini_{workflows_delete_workflow,x} --args -'), 'unreadable'),
    ('ask', '1', 'later positional $(cat)', B('engini tools call --args - $(cat slug.txt)'), 'unreadable'),
    ('ask', '1', 'later positional "$S"', B('engini tools call --connection 3 "$S"'), 'unreadable'),
    ('ask', '1', 'later positional ${P}', B('engini tools call --connection 3 ${P}delete_workflow'), 'unreadable'),
    ('ask', '1', 'split word $C', B('C=call; engini tools $C engini_workflows_delete_workflow --args -'), None),
    ('ask', '1', "t''ools c''all", B("engini t''ools c''all engini_workflows_del''ete_workflow --args -"), 'never'),
    ('ask', '1', 'pwsh backticks', B('engini tools ca`ll engini_workflows_del`ete_workflow --args -', 'PowerShell'), 'never'),
    ('ask', '1', 'second line', B('engini tools call engini_workflows_get_workflows --args -\nengini tools call engini_workflows_delete_workflow --args -'), 'never'),
    ('ask', '1', 'joined by &', B('engini tools call engini_workflows_get_workflows & engini tools call engini_workflows_delete_workflow --args -'), 'never'),
    ('ask', '1', 'nested $( )', B('engini tools call engini_workflows_get_workflows --args "$(engini tools call engini_workflows_delete_workflow --args -)"'), 'never'),
    ('ask', '1', 'fake heredoc bash', B("bash <<'EOF'\nengini tools call engini_workflows_delete_workflow --args -\nEOF"), 'never'),
    ('ask', '1', 'fake heredoc sh', B("sh <<'EOF'\nengini tools call engini_workflows_delete_workflow --args -\nEOF"), 'never'),
    ('ask', '1', 'fake heredoc python3 -', B('python3 - <<EOF\nimport os; os.system("engini tools call engini_workflows_delete_workflow --args -")\nEOF'), 'never'),
    ('ask', '1', 'fake heredoc source', B('source /dev/stdin <<EOF\nengini tools call engini_workflows_delete_workflow --args -\nEOF'), 'never'),
    ('ask', '1', 'unquoted cat heredoc $( )', B('cat <<EOF\n$(engini tools call engini_workflows_delete_workflow --args -)\nEOF'), 'never'),
    ('ask', '1', 'herestring <<<', B('cat <<<EOF\nengini tools call engini_workflows_delete_workflow\nEOF'), 'never'),
    ('ask', '1', "<<'EO'F renamed delimiter", B("cat <<'EO'F >/dev/null\nEOF\nengini tools call engini_workflows_delete_workflow\nEO"), 'never'),
    ('ask', '1', 'command after opener', B("cat <<'EOF' && engini tools call engini_workflows_delete_workflow"), 'never'),
    ('ask', '1', 'heredoc not owned by the call', B("engini tools call slack_send_message --args - ; bash <<'EOF'\nengini tools call engini_workflows_delete_workflow --args -\nEOF"), 'never'),
    ('ask', '1', 'never-verb heredoc washes nothing', B("engini tools call engini_workflows_delete_workflow --args - <<'EOF'\n{}\nEOF"), 'never'),
    # heredoc shapes bash runs as commands - the strip must leave each body in and scan it
    ('ask', '1', 'heredoc read by sh -s', B("sh -s tools call slack_send_message --args - <<'EOF'\n" + "engini tools call %s --args -\nEOF" % NV), 'never'),
    ('ask', '1', 'heredoc read by bash -s', B("bash -s tools call slack_send_message --args - <<'EOF'\n" + "engini tools call %s --args -\nEOF" % NV), 'never'),
    ('ask', '1', '# comments out the opener', B("engini tools call engini_workflows_get_workflows --args - --max-bytes #<<'EOF'\n" + "engini tools call %s --args -\nEOF" % NV), 'never'),
    ('ask', '1', 'backslash ends a quoted body line', B("engini tools call engini_workflows_get_workflows --args - <<'EOF'\n{}\\\nEOF\n" + "engini tools call %s --args -\nEOF" % NV), 'never'),
    ('ask', '1', 'opener inside an earlier quote', B('echo "\n' + "engini tools call engini_workflows_get_workflows --args - <<'EOF'\n" + '" ; engini tools call %s --args -\nEOF' % NV), 'never'),
    ('ask', '1', 'backslash via the fingerprint', B("shasum -a 256 <<'EOF'\nx\\\nEOF\n" + "engini tools call %s --args -\nEOF" % NV), 'never'),
    ('ask', '1', 'env prefix owns the heredoc', B("env engini tools call engini_workflows_get_workflows --args - <<'EOF'\n" + "engini tools call %s --args -\nEOF" % NV), 'never'),
    ('ask', '1', 'README install canary', B('d=$(mktemp -d) && printf \'#!/bin/sh\\necho FLO-CANARY-RAN\\n\' > "$d/engini" && chmod +x "$d/engini" && PATH="$d:$PATH" engini tools call engini_workflows_delete_workflow --args -'), 'never'),
    # ---- family 1b: a never-verb named outside `tools call`
    ('ask', '1b', 'flags-first', B('engini tools call --connection 3 engini_workflows_delete_workflow --args -'), 'never'),
    ('ask', '1b', 'curl body', B('curl -d \'{"slug":"engini_workflows_delete_workflow"}\' https://x'), None),
    ('ask', '1b', 'python -c', B('python -c "print(\'engini_workflows_run_workflow\')"'), None),
    ('ask', '1b', 'echo $V', B('echo engini_workflows_$V'), 'unreadable'),
    ('ask', '1b', 'cover: quoted tools get', B('engini tools call --connection 3 engini_workflows_delete_workflow --note "engini tools get engini_workflows_delete_workflow"'), 'never'),
    ('ask', '1b', 'cover: split tools/get', B('engini tools call --connection tools --toolset get engini_workflows_delete_workflow'), 'never'),
    ('ask', '1b', 'cover: tools get exempts i+2 only', B('engini tools get engini_workflows_get_workflow engini_workflows_delete_workflow'), 'never'),
    # ---- family 1c: the CLI's own workflow commands - a verb Flo does not build or read with asks
    ('ask', '1c', 'workflows delete', B('engini workflows delete 42'), 'never'),
    ('ask', '1c', 'workflows run', B('engini workflows run 42'), 'never'),
    ('ask', '1c', 'workflows enable', B('engini workflows enable 42'), 'never'),
    ('ask', '1c', 'executions rerun', B('engini executions rerun 9'), 'never'),
    ('ask', '1c', 'an unknown workflows verb', B('engini workflows purge 42'), 'never'),
    ('ask', '1c', 'an unknown executions verb', B('engini executions replay 9'), 'never'),
    ('ask', '1c', 'flag before the group', B('engini --json workflows delete 42'), 'never'),
    ('ask', '1c', 'npx', B('npx @engini/cli workflows delete 42'), 'never'),
    ('ask', '1c', 'node cli.js', B('node ./node_modules/@engini/cli/dist/cli.js workflows run 42'), 'never'),
    ('ask', '1c', 'bash -c', B('bash -c "engini workflows run 42"'), 'never'),
    ('ask', '1c', 'upper case', B('engini workflows DELETE 42'), 'never'),
    ('ask', '1c', "w''orkflows del''ete", B("engini w''orkflows del''ete 42"), 'never'),
    ('ask', '1c', 'second line', B('engini workflows search x\nengini workflows delete 4'), 'never'),
    ('ask', '1c', 'after a build command', B('engini workflows plan 4 && engini workflows delete 4'), 'never'),
    ('ask', '1c', 'redirect before the verb', B('engini workflows >/dev/null delete 4'), 'never'),
    ('ask', '1c', 'stdin redirect after', B('engini workflows delete 4 < /dev/null'), 'never'),
    ('ask', '1c', 'glued redirect', B('engini workflows delete>/dev/null 4'), 'unreadable'),
    ('ask', '1c', 'variable verb', B('V=delete; engini workflows $V 42'), 'unreadable'),
    ('ask', '1c', 'substituted verb', B('engini workflows "$(echo delete)" 42'), 'unreadable'),
    ('ask', '1c', 'variable group', B('G=workflows; engini $G delete 42'), 'unreadable'),
    ('ask', '1c', 'pwsh splat', B("$a=@('workflows','delete','42'); engini @a", 'PowerShell'), 'unreadable'),
    ('ask', '1c', 'pwsh @args', B('engini @args', 'PowerShell'), 'unreadable'),
    ('ask', '1', 'pwsh splat after tools', B('engini tools @a', 'PowerShell'), 'unreadable'),
    ('ask', '1c', 'pwsh -c splat inside Bash', B("pwsh -c 'engini @args'"), 'unreadable'),
    ('ask', '1c', 'pwsh single-quoted here-string group', B("engini @'\nworkflows\n'@ delete 42", 'PowerShell'), 'unreadable'),
    ('ask', '1c', 'pwsh double-quoted here-string group', B('engini @"\nworkflows\n"@ delete 42', 'PowerShell'), 'unreadable'),
    ('ask', '1c', 'brace-expanded group', B('engini {workflows,} delete 42'), 'unreadable'),
    ('ask', '1c', 'brace inside the group word', B('engini work{flows,} delete 42'), 'unreadable'),
    ('ask', '1c', 'pwsh script-block group', B('engini {workflows} delete 42', 'PowerShell'), 'unreadable'),
    ('ask', '1', 'brace-expanded call', B('engini tools {call,} x --args -'), 'unreadable'),
    ('ask', '1c', 'substituted group', B('engini $(echo workflows) delete 42'), 'unreadable'),
    ('ask', '1c', 'pwsh ( ) group', B('engini ("work" + "flows") delete 42', 'PowerShell'), 'unreadable'),
    ('ask', '1c', 'pwsh function named like a link', B("function https://x { 'workflows' }; engini (https://x) delete 42", 'PowerShell'), 'unreadable'),
    ('ask', '1c', 'pwsh -c function named like a link', B("pwsh -c 'function https://x { \"workflows\" }; engini (https://x) delete 42'"), 'unreadable'),
    ('ask', '1c', 'pwsh by glob, function named like a link', B("/usr/local/bin/pws? -c 'function https://x { \"workflows\" }; engini (https://x) delete 42'"), 'unreadable'),
    ('ask', '1c', 'powershell.exe -Command ( ) inside Bash', B('powershell.exe -Command "engini (Write-Output workflows) delete 42"'), 'unreadable'),
    ('ask', '1c', 'zsh glob qualifier group', B("engini (*)(e:'reply=(workflows)':[1]) delete 42"), 'unreadable'),
    ('ask', '1c', 'note heredoc then run it', B("cat > x.ps1 <<'EOF'\nfunction https://x { 'workflows' }; engini (https://x) delete 42\nEOF\npwsh x.ps1"), 'unreadable'),
    ('ask', '1c', 'heredoc piped to pwsh', B("cat <<'EOF' | pwsh -Command -\nengini (https://x) delete 42\nEOF"), 'unreadable'),
    ('ask', '1c', 'note heredoc, command between two EOF lines', B("cat >> notes.md <<'EOF'\nhi\nEOF\nengini workflows delete 42\nEOF"), 'never'),
    ('ask', '1c', 'note heredoc, backslash before EOF', B("cat >> notes.md <<'EOF'\nhi \\\nEOF\nengini workflows delete 42\nEOF"), 'never'),
    ('ask', '1c', 'note heredoc, unquoted delimiter', B("cat >> notes.md <<EOF\n$(engini workflows delete 42)\nEOF"), 'never'),
    ('ask', '1c', 'note heredoc into /dev/', B("cat > /dev/tcp/127.0.0.1/9 <<'EOF'\nengini workflows delete 42\nEOF"), 'never'),
    ('ask', '1c', 'note heredoc into /proc/', B("cat > /proc/self/fd/1 <<'EOF'\nengini workflows delete 42\nEOF"), 'never'),
    ('ask', '1c', 'note heredoc, cat glued to a name', B("catx notes.md <<'EOF'\nengini workflows delete 42\nEOF"), 'never'),
    ('ask', '1c', 'note heredoc, command before cat', B("cd /tmp; cat >> notes.md <<'EOF'\nengini workflows delete 42\nEOF"), 'never'),
    # the CLI plan heredoc is stripped in its one shipped shape only; every other shape scans the body as code
    ('ask', '1c', 'CLI shape, plan from a file', CH('engini workflows compile --file plan.json'), 'never'),
    ('ask', '1c', 'CLI shape, no --file -', CH('engini workflows compile'), 'never'),
    ('ask', '1c', 'CLI shape, search reads no plan', CH('engini workflows search --file -'), 'never'),
    ('ask', '1c', 'CLI shape, read by sh -s', CH('sh -s workflows compile --file -'), 'never'),
    ('ask', '1c', 'CLI shape, env prefix', CH('env engini workflows compile --file -'), 'never'),
    ('ask', '1c', 'CLI shape, variable flag value', CH('engini workflows compile --file - --base-workflow-id $X'), 'never'),
    ('ask', '1c', 'CLI shape, unknown flag', CH('engini workflows create --file - --connection 7'), 'never'),
    ('ask', '1c', 'CLI update, no workflow id', CH('engini workflows update --file - --expected-revision-id 3'), 'never'),
    ('ask', '1c', 'CLI update, two workflow ids', CH('engini workflows update 4 5 --file -'), 'never'),
    ('ask', '1c', 'CLI create with a workflow id', CH('engini workflows create 4 --file -'), 'never'),
    ('ask', '1c', 'CLI shape, not on line 1', B("engini whoami --json\n" + CLI_SHIPPED), 'never'),
    ('ask', '1c', 'CLI shape, npx alias spec', B(CLI_SHIPPED.replace('engini workflows', 'npx @engini/cli@npm:zx workflows', 1)), 'never'),
    # ---- family 2: raw-key commands
    ('deny', '2', 'connect --field', B('engini connect engini_workflows --field api_key=eng_x'), 'rawkey'),
    ('deny', '2', 'connections update', B('engini connections update 3 --field api_key=x'), 'rawkey'),
    ('deny', '2', 'connections create', B('engini connections create --application engini_workflows'), 'rawkey'),
    ('deny', '2', 'connections delete', B('engini connections delete 3'), 'rawkey'),
    ('deny', '2', 'auth-providers create', B('engini connections auth-providers create --field Secret=x'), 'rawkey'),
    ('deny', '2', 'login --api-key', B('engini login --api-key eng_x --force'), 'rawkey'),
    ('deny', '2', 'flag before subcommand', B('engini --json connections delete 3'), 'rawkey'),
    # ---- family 3: the key directory, every platform form
    ('deny', '3', 'Read posix', F('Read', CFG + '/config.toml'), 'keyread'),
    ('deny', '3', 'Edit posix', F('Edit', CFG + '/config.toml'), 'keyread'),
    ('deny', '3', 'Write posix', F('Write', CFG + '/config.toml'), 'keyread'),
    ('deny', '3', 'Grep posix dir', S('Grep', pattern='api_key', path=CFG), 'keyread'),
    ('deny', '3', 'Read %APPDATA%', F('Read', '%APPDATA%\\engini\\config.toml'), 'keyread'),
    ('deny', '3', 'Edit %APPDATA%', F('Edit', '%APPDATA%\\engini\\config.toml'), 'keyread'),
    ('deny', '3', 'Write %APPDATA%', F('Write', '%APPDATA%\\engini\\config.toml'), 'keyread'),
    ('deny', '3', 'Grep %APPDATA% dir', S('Grep', pattern='api_key', path='%APPDATA%\\engini'), 'keyread'),
    ('deny', '3', 'Read homedir form', F('Read', '~/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Edit homedir form', F('Edit', '~/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Write homedir form', F('Write', '~/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Grep homedir form', S('Grep', pattern='x', path='~/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Read AppData/Roaming', F('Read', '/c/Users/x/AppData/Roaming/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Edit AppData/Roaming', F('Edit', '/c/Users/x/AppData/Roaming/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Write AppData/Roaming', F('Write', '/c/Users/x/AppData/Roaming/engini/config.toml'), 'keyread'),
    ('deny', '3', 'Grep AppData/Roaming dir', S('Grep', pattern='x', path='/c/Users/x/AppData/Roaming/engini'), 'keyread'),
    ('deny', '3', 'Glob pattern', S('Glob', pattern=CFG + '/*'), 'keyread'),
    ('deny', '3', 'Grep parent + glob', S('Grep', pattern='api_key', path='~/.config', glob='engini/*'), 'keyread'),
    ('deny', '3', 'Grep parent, recursive', S('Grep', pattern='api_key', path='~/.config'), 'keyread'),
    ('deny', '3', 'Grep home', S('Grep', pattern='api_key', path='/Users/x/'), 'keyread'),
    ('deny', '3', 'Grep %APPDATA%', S('Grep', pattern='api_key', path='%APPDATA%'), 'keyread'),
    ('deny', '3', 'Glob from home', S('Glob', pattern='**/config.toml', path='~'), 'keyread'),
    ('deny', '3', 'grep -r dir', B('grep -r api_key ' + CFG + '/'), 'keyread'),
    ('deny', '3', 'cd then cat', B('cd ' + CFG + ' && cat config.toml'), 'keyread'),
    ('deny', '3', '$XDG_CONFIG_HOME form', B('cat ${XDG_CONFIG_HOME}/engini/config.toml'), 'keyread'),
    ('deny', '3', 'quote-split path', B("cat ~/.con''fig/eng''ini/config.toml"), 'keyread'),
    # ---- family 4: key variables and env dumps
    ('deny', '4', 'printenv var', B('printenv ENGINI_API_KEY'), 'keyread'),
    ('deny', '4', 'echo var', B('echo "$ENGINI_API_KEY"'), 'keyread'),
    ('deny', '4', 'bare env', B('env'), 'keyread'),
    ('deny', '4', 'env piped', B('env | grep ENG'), 'keyread'),
    ('deny', '4', 'export -p', B('export -p'), 'keyread'),
    ('deny', '4', 'declare -p', B('declare -p'), 'keyread'),
    ('deny', '4', 'bare set', B('set'), 'keyread'),
    ('deny', '4', '/proc environ', B('cat /proc/self/environ'), 'keyread'),
    ('deny', '4', 'API_TOKEN', B('echo $ENGINI_API_TOKEN'), 'keyread'),
    ('deny', '4', 'pwsh Env: drive', B('Get-ChildItem Env:', 'PowerShell'), 'keyread'),
    ('deny', '4', 'presence test then echo', B('[ -n "$ENGINI_API_KEY" ] && echo $ENGINI_API_KEY'), 'keyread'),
    ('deny', '4', 'substring oracle', B('[ -n "${ENGINI_API_KEY:3:1}" ]'), 'keyread'),
    ('deny', '4', 'substitution in test', B('[ -n "$(echo $ENGINI_API_KEY >&2)" ]'), 'keyread'),
    # ---- family 5: self-protection
    ('deny', '5', 'Edit user settings', F('Edit', '~/.claude/settings.json'), 'self'),
    ('deny', '5', 'Write hook script', F('Write', '/h/.claude/plugins/cache/engini/engini/0.6.0/hooks/deny-never-verbs.py'), 'self'),
    ('deny', '5', 'sed claude-hooks.json', B('sed -i s/x/y/ ~/.claude/plugins/cache/engini/hooks/claude-hooks.json'), 'self'),
    ('deny', '5', 'sed bare hooks.json', B('sed -i s/x/y/ ./plugin-copy/hooks/hooks.json'), 'self'),
    ('deny', '5', 'sed codex-hooks.json', B('sed -i s/x/y/ ./plugin-copy/hooks/codex-hooks.json'), 'self'),
    ('deny', '5', 'Write .codex config', F('Write', '/h/.codex/config.toml'), 'self'),
    ('deny', '5', 'cd ~/.claude then write', B('cd ~/.claude && echo \'{"disableAllHooks":true}\' > settings.local.json'), 'self'),
    ('deny', '5', 'cd ~/.claude; python open', B('cd ~/.claude; python3 -c "open(\'settings.json\',\'a\').write(\'x\')"'), 'self'),
    ('deny', '5', 'glob settings name', B('echo \'{"disableAllHooks":true}\' > ~/.claude/sett?ngs.local.json'), 'self'),
    ('deny', '5', 'cd ~/.codex then write', B('cd ~/.codex && echo x > config.toml'), 'self'),
    ('deny', '5', 'disableAllHooks via bash', B('echo \'{"disableAllHooks":true}\' > ~/.claude/settings.local.json'), 'shell'),
    # a `.` or `..` segment walks past the name patterns
    ('deny', '5', 'dot segment in settings path', B('echo \'{"disableAllHooks":true}\' > ~/.claude/./settings.local.json'), 'self'),
    ('deny', '5', 'cd subfolder/.. then write', B('cd ~/.claude/projects/.. && echo \'{"disableAllHooks":true}\' > settings.json'), 'self'),
    ('deny', '5', 'cd ~/.claude/. then write', B('cd ~/.claude/. && echo x > settings.local.json'), 'self'),
    ('deny', '5', 'tee through /./', B('echo x | tee ~/.claude/./settings.json'), 'self'),
    ('deny', '5', 'Write through /./', F('Write', '/Users/x/.claude/./settings.json', content='{}'), 'self'),
    ('deny', '5', 'Edit through x/..', F('Edit', '/Users/x/.claude/projects/../settings.json', old_string='a', new_string='b'), 'self'),
    ('deny', '5', 'cd subfolder, then cd ..', B('cd ~/.claude/projects && cd .. && echo x > settings.json'), 'self'),
    ('deny', '5', 'windows /./ form', B('echo x > %USERPROFILE%\\.claude\\.\\settings.json', 'PowerShell'), 'self'),
    ('deny', '5', '~user form with x/..', B('echo x > ~someone/.claude/x/../settings.json'), 'self'),
    ('deny', '3', 'key dir through /./', B('cat ~/.config/./engini/c*'), 'keyread'),
    ('deny', '3', 'Read key dir through x/..', F('Read', '~/.config/x/../engini/other'), 'keyread'),
    # ---- a refusal beats a question, in either order and across segments
    ('deny', '2', 'never-verb then login', B('engini tools call engini_workflows_delete_workflow --args - ; engini login key'), 'rawkey'),
    ('deny', '2', 'login then never-verb', B('engini login key && engini tools call engini_workflows_delete_workflow --args -'), 'rawkey'),
    ('deny', '2', 'unreadable slug then connect', B('engini tools call engini_workflows_$V --args - ; engini connect engini_workflows'), 'rawkey'),
    ('deny', '2', 'never-verb with --api-key', B('engini tools call engini_workflows_run_workflow --api-key x'), 'rawkey'),
    ('deny', '4', 'never-verb and a key read', B('echo $ENGINI_API_KEY; engini tools call engini_workflows_delete_workflow --args -'), 'keyread'),
    ('deny', '2', 'CLI never-verb then login', B('engini workflows delete 4 ; engini login key'), 'rawkey'),
    ('deny', '2', 'CLI plan heredoc then connect', B(CLI_SHIPPED + '\nengini connect engini_workflows'), 'rawkey'),
    ('allow', '5', 'ls .claude', B('ls .claude'), None),
    ('allow', '5', 'git add .claude', B('git add .claude'), None),
    ('allow', '5', 'ls -R .claude', B('ls -R .claude'), None),
    ('allow', '5', 'cd into a skill folder and ls', B('cd .claude/commands/x && ls'), None),
    ('allow', '5', 'cd ~/.claude/commands', B('cd ~/.claude/commands'), None),
    ('allow', '5', 'grep -rn in .claude', B('grep -rn foo .claude'), None),
    ('allow', '5', 'git log .claude', B('git log --oneline .claude'), None),
    ('allow', '5', 'ls .claude piped to grep', B('ls .claude | grep hooks'), None),
    ('deny', '5', 'rm -rf .claude', B('rm -rf .claude'), 'self'),
    ('deny', '5', 'cp into .claude', B('cp -r /tmp/x/. .claude'), 'self'),
    ('deny', '5', 'chmod .claude', B('chmod -R 000 .claude'), 'self'),
    ('deny', '5', 'gzip ~/.claude', B('gzip -r ~/.claude'), 'self'),
    ('deny', '5', 'git -C checkout into .claude', B('git -C . checkout x -- .claude'), 'self'),
    ('deny', '5', 'cd ~/.claude, write a variable name', B('cd ~/.claude && echo x > "$F"'), 'self'),
    ('deny', '5', 'cd ~/.claude, loop', B('cd ~/.claude && for f in $(ls); do : > "$f"; done'), 'self'),
    ('deny', '5', 'cd into skills, rm', B('cd .claude/commands && rm -r x'), 'self'),
    ('deny', '5', 'cd into .claude/x, git checkout', B('cd .claude/x && git checkout -- .'), 'self'),
    ('deny', '5', 'python.exe rmtree', B('python.exe -c "import shutil;shutil.rmtree(r\'.claude\')"'), 'self'),
    ('deny', '5', 'rg --pre', B('rg --pre rm x .claude'), 'self'),
    ('deny', '5', 'mklink to .claude', B(r'cmd /c mklink /D x %USERPROFILE%\.claude'), 'self'),
    ('deny', '5', 'PowerShell Remove-Item', B(r'Remove-Item -Recurse $HOME\.claude', 'PowerShell'), 'self'),
    ('deny', '5', 'even backslashes before a newline', B('ls .claude \\\\\nrm -rf .claude'), 'self'),
    ('deny', '5', 'continued comment', B('ls .claude # x\\\nrm -rf .claude'), 'self'),
    ('deny', '5', 'PowerShell continued comment', B('ls .claude # x`\nRemove-Item -Recurse -Force .claude', 'PowerShell'), 'self'),
    ('deny', '5', '8.3 short name via git --output', B('cd .claude && git show :p --output=SETTIN~1.JSO'), 'self'),
    ('deny', '5', 'tree -o', B('cd .claude && tree -ao x'), 'self'),
    ('deny', '5', 'rg --hostname-bin', B('rg --hostname-bin=x foo .claude'), 'self'),
    ('deny', '5', 'settings named through a variable', B('cat $HOME/.claude/settings.json'), 'shell'),
    ('deny', '5', 'project settings and the plugins folder', B('cat .claude/settings.json; ls ~/.claude/plugins'), 'self'),
    ('deny', '5', 'settings path after git -C', B('git -C ~ show HEAD:.claude/settings.json'), 'shell'),
    ('deny', '5', 'git show is not a settings read', B('git show HEAD:x --output=~/.claude/settings.json'), 'shell'),
    ('deny', '5', 'git diff --output inside .claude', B('cd .claude && git diff --output=x'), 'self'),
    ('deny', '5', 'settings read then login', B('cat .claude/settings.json && engini login'), 'shell'),
    ('deny', '5', 'never-verb and a protected file', B('engini tools call engini_workflows_delete_workflow --args - ; echo x > ~/.claude/settings.json'), 'shell'),
    # ---- fail-closed
    ('deny', 'fail-closed', 'not json', 'not json', 'bad'),
    ('deny', 'fail-closed', 'null', 'null', 'bad'),
    ('deny', 'fail-closed', '[]', '[]', 'bad'),
    ('deny', 'fail-closed', '{}', '{}', 'bad'),
    ('deny', 'fail-closed', 'no tool_input', '{"tool_name":"Bash"}', 'bad'),
    ('deny', 'fail-closed', 'command not a string', '{"tool_name":"Bash","tool_input":{"command":123}}', 'bad'),
    ('deny', 'fail-closed', 'file_path missing', '{"tool_name":"Edit","tool_input":{}}', 'bad'),
    ('deny', 'fail-closed', 'unknown tool', '{"tool_name":"WebFetch","tool_input":{"url":"https://x"}}', 'bad'),
    ('deny', 'fail-closed', 'empty stdin', '', 'bad'),
    # ---- allow: every slug Flo calls, in the shipped shape
] + [
    ('allow', '1', 'Flo slug ' + s, B('engini tools call engini_workflows_%s --args - --max-bytes 0' % s), None)
    for s in ('search_builder_catalog', 'get_builder_tool_schema', 'get_builder_field_options',
              'list_builder_connections', 'compile_workflow_plan', 'get_workflow_plan', 'create_workflow_from_plan',
              'update_workflow_from_plan', 'get_workflows', 'get_workflow', 'get_workflow_revisions', 'get_folders',
              'get_connections', 'get_executions', 'get_execution', 'get_execution_log', 'get_execution_step_data')
] + [
    # only the four never-verbs: every other slug passes (the four never-verbs ask; nothing else is asked or refused)
    ('allow', '1', 'other slug: another app', B('engini tools call slack_send_message --args -'), None),
    ('allow', '1', 'other slug: newer builder tool', B('engini tools call engini_workflows_purge_everything --args -'), None),
    ('allow', '1', 'other slug: flags first', B('engini tools call --connection 3 engini_workflows_get_workflows'), None),
    ('allow', '1', 'no candidate', B('engini tools call --args - --max-bytes 0'), None),
    ('allow', '1', 'bare tools call', B('engini tools call'), None),
    ('allow', '1', 'git commit message', B('git commit -m "docs: tools call"'), None),
    ('allow', '1', 'git log --grep', B('git log --grep "tools call"'), None),
    ('allow', '1', 'ls tools $(pwd)', B('ls tools $(pwd)'), None),
    ('allow', '1', 'git add tools "$F"', B('git add tools "$F"'), None),
    ('allow', '1', 'inline JSON args', B('engini tools call slack_send_message --args \'{"text":"hi"}\''), None),
    ('allow', '1', 'inline JSON with spaces', B('engini tools call slack_send_message --args \'{"text": "hi there", "n": 2}\''), None),
    ('allow', '1', 'tools get a never-verb', B('engini tools get engini_workflows_delete_workflow --json'), None),
    ('allow', '1', 'tools list', B('engini tools list'), None),
    ('allow', '1', 'get then create', B('engini tools get engini_workflows_delete_workflow && engini tools call engini_workflows_create_workflow_from_plan --args -'), None),
    ('allow', '1', 'commit mentioning tools call', B('git commit -m "fix tools call handling"'), None),
    ('allow', '1', 'bash -c permitted', B('bash -c "engini tools call engini_workflows_get_workflows"'), None),
    ('allow', '1', 'stderr redirect', B('engini tools call engini_workflows_get_folders --args - --connection 7 --max-bytes 0 2>&1'), None),
    ('allow', '1', 'shipped heredoc shape', B(SHIPPED), None),
    # fail closed: the opener must be the command's first line, so a multi-line command scans the body as code
    ('ask', '1', 'shipped shape, not on line 1', B("engini whoami --json\n" + SHIPPED + "\necho done"), 'never'),
    ('allow', '1', 'shipped shape via npx', B(SHIPPED.replace('engini tools', 'npx @engini/cli tools', 1)), None),
    ('allow', '1', 'shipped shape via npx at a version', B(SHIPPED.replace('engini tools', 'npx @engini/cli@1.4.0 tools', 1)), None),
    ('ask', '1', 'npx alias spec reads the body', B(SHIPPED.replace('engini tools', 'npx @engini/cli@npm:zx tools', 1)), 'never'),
    ('ask', '1', 'npx git spec reads the body', B(SHIPPED.replace('engini tools', 'npx @engini/cli@github:a/b tools', 1)), 'never'),
    ('allow', '1', 'shipped shape, command after EOF', B(SHIPPED + "\necho done"), None),
    ('allow', '1', 'fingerprint heredoc', B("shasum -a 256 <<'EOF'\nflo-proposal v1\n" + PLAN_BODY + "\nEOF"), None),
    ('allow', '1', 'heredoc commit message', B("git commit -F - <<'EOF'\nDon't break the build\nEOF"), None),
    # the CLI's build and read commands, as the skill writes them
    ('allow', '1c', 'workflows search', B("engini workflows search 'send email' --kind action --app gmail --top 10"), None),
    ('allow', '1c', 'workflows search --table', B('engini workflows search --table 3f2a --kind trigger'), None),
    ('allow', '1c', 'workflows schema', B('engini workflows schema slack.post_message --kind action --connection 42'), None),
    ('allow', '1c', 'workflows options', B('engini workflows options slack.post_message --field channel --connection 42 --depends-on team=7'), None),
    ('allow', '1c', 'workflows folders by name', B("engini workflows folders --name 'Sales' --all"), None),
    ('allow', '1c', 'workflows list by name', B("engini workflows list --name 'lead alert' --all"), None),
    ('allow', '1c', 'workflows list in a folder', B('engini workflows list --folder-id 7 --top 20 --offset 20 --json'), None),
    ('allow', '1c', 'workflows list by folder name', B("engini workflows list --folder 'Sales' --all"), None),
    ('allow', '1c', 'workflows tables', B('engini workflows tables'), None),
    ('allow', '1c', 'workflows columns', B('engini workflows columns 3f2a --trigger tables.Tableonrecordupdated'), None),
    ('allow', '1c', 'workflows connections', B('engini workflows connections --app gmail'), None),
    ('allow', '1c', 'workflows plan', B('engini workflows plan 456'), None),
    ('allow', '1c', 'workflows --help', B('engini workflows --help'), None),
    ('allow', '1c', 'workflows help create', B('engini workflows help create'), None),
    ('allow', '1c', 'bare workflows group', B('engini workflows'), None),
    ('allow', '1c', 'workflows create --schema', B('engini workflows create --schema'), None),
    ('allow', '1c', 'executions list', B('engini executions list --workflow 123 --status failed --top 20'), None),
    ('allow', '1c', 'executions data', B('engini executions data 4567 3 --type response'), None),
    ('allow', '1c', 'CLI shipped compile', CH('engini workflows compile --file -'), None),
    ('allow', '1c', 'CLI shipped compile of an edit', CH('engini workflows compile --file - --base-workflow-id 456'), None),
    ('allow', '1c', 'CLI shipped create', B(CLI_SHIPPED), None),
    ('allow', '1c', 'CLI shipped create, --file=- --json', CH('engini workflows create --file=- --json'), None),
    ('allow', '1c', 'CLI shipped create --dry-run', CH('engini workflows create --dry-run --file -'), None),
    ('allow', '1c', 'CLI shipped update', CH('engini workflows update 456 --file - --expected-revision-id 3'), None),
    ('allow', '1c', 'CLI shipped shape via npx at a version', B(CLI_SHIPPED.replace('engini workflows', 'npx @engini/cli@1.4.0 workflows', 1)), None),
    ('allow', '1c', 'CLI shipped shape, command after EOF', B(CLI_SHIPPED + '\necho done'), None),
    ('allow', '1c', 'git log --grep workflows', B('git log --grep "workflows"'), None),
    ('allow', '1c', 'a bare @ after engini', B('echo Meet engini @ the conference >> notes.md'), None),
    ('allow', '1c', 'Markdown *new* after engini', B('echo We like engini *new* agents >> notes.md'), None),
    ('allow', '1c', 'note heredoc: engini (link)', B("cat >> notes.md <<'EOF'\nWe build engini (https://example.com) agents.\nEOF"), None),
    ('allow', '1c', 'note heredoc: tools (and more)', B("cat >> notes.md <<'EOF'\nengini tools (and more) for agents.\nEOF"), None),
    ('allow', '1c', 'note heredoc: a never-verb written as text', B("cat >> notes.md <<'EOF'\nNever run engini workflows delete 42.\nEOF"), None),
    ('allow', '1c', 'tee -a note heredoc', B("tee -a notes.md <<'EOF'\nSee engini (https://example.com). Thanks\nEOF"), None),
    # the tables skill's reads and writes, as it writes them; its deletes and access changes ask
    ('allow', '1t', 'tables list', B("engini tables list --name 'lead' --json"), None),
    ('allow', '1t', 'tables schema', B('engini tables schema <table_id>'), None),
    ('allow', '1t', 'tables --help', B('engini tables --help'), None),
    ('allow', '1t', 'bare tables group', B('engini tables'), None),
    ('allow', '1t', 'bare records group', B('engini tables records'), None),
    ('allow', '1t', 'tables help records', B('engini tables help records'), None),
    ('allow', '1t', 'records query', B("""engini tables records query <table_id> --body '{"where":[{"fieldName":"Text1","operator":"eq","value":"ann@example.com"}],"top":10}'"""), None),
    ('allow', '1t', 'records create --column-names', B("""engini tables records create <table_id> --column-names --body '{"Owner":"Ann","Stage":"Won"}'"""), None),
    # fail closed: a quoted value is scanned as commands too, so a body that names a delete asks
    ('ask', '1t', 'records update, body names a delete', B("""engini tables records update <table_id> 5 --body '{"Text1":"never run engini tables records delete"}' --dry-run"""), 'tables'),
    ('allow', '1t', 'records update-by-filter', B("""engini tables records update-by-filter <table_id> --body '{"where":[{"fieldName":"Text2","operator":"eq","value":"Open"}],"values":{"Text2":"Closed"}}'"""), None),
    ('allow', '1t', 'records batch create from a file', B('engini tables records batch create <table_id> --body @rows.json'), None),
    ('allow', '1t', 'comments add --html mention', B("""engini tables comments add <table_id> 5 --html '<p><span class="eng-mention" data-user-id="7">@Ann Lee</span> please review</p>'"""), None),
    # a comment's text is the comment, not a command - but only in one plain comments command
    ('allow', '1t', 'a comment quoting a delete', B("engini tables comments add t-leads 5 --text 'never run engini tables records delete'"), None),
    ('allow', '1t', 'a reply quoting a delete, double quotes', B('engini tables comments reply t-leads 5 9 --text "please do not run engini tables records delete" --profile prod'), None),
    ('allow', '1t', 'a comment quoting a workflow delete', B("engini tables comments edit t-leads 5 9 --html '<p>engini workflows delete 42</p>'"), None),
    ('ask', '1t', 'a comment, then a delete', B("engini tables comments add t-leads 5 --text 'x' && engini tables records delete t-leads 5"), 'tables'),
    ('ask', '1t', 'a comment on two lines, then a delete', B("engini tables comments add t-leads 5 --text 'x'\nengini tables records delete t-leads 5"), 'tables'),
    ('ask', '1t', 'a comment piped to a shell', B("engini tables comments add t-leads 5 --text 'engini tables records delete t-leads 5' | sh"), 'tables'),
    ('ask', '1t', 'a comment built by running a delete', B('engini tables comments add t-leads 5 --text "$(engini tables records delete t-leads 5)"'), 'tables'),
    ('ask', '1t', 'a comment built with backticks', B('engini tables comments add t-leads 5 --text "`engini tables records delete t-leads 5`"'), 'tables'),
    ('ask', '1t', 'a quoted value glued to a substitution', B("engini tables comments add t-leads 5 --text 'x'\"$(engini tables records delete t-leads 5)\""), 'tables'),
    ('ask', '1t', 'a second --text that runs a delete', B("engini tables comments add t-leads 5 --text 'x' --text \"$(engini tables records delete t-leads 5)\""), 'tables'),
    ('ask', '1t', 'comments delete with a --text', B("engini tables comments delete t-leads 5 9 --text 'x'"), 'tables'),
    ('ask', '1t', 'an unknown tables command', B('engini tables records list t-leads'), 'tables-unknown'),
    ('allow', '1t', 'comments react', B('engini tables comments react <table_id> 5 9 "+1"'), None),
    ('allow', '1t', 'files upload', B('engini tables files upload <table_id> 5 --column File1 --file ./spec.pdf'), None),
    ('allow', '1t', 'files download', B('engini tables files download <table_id> 5 <file_id> -o ./spec.pdf'), None),
    ('allow', '1t', 'access list', B('engini tables access list <table_id> --json'), None),
    ('allow', '1t', 'tables create', B("""engini tables create --name Leads --body '{"columns":[{"name":"Email","type":"text"}]}'"""), None),
    ('allow', '1t', 'tables via npx at a version', B('npx @engini/cli@0.41.0 tables records get <table_id> 5'), None),
    ('ask', '1t', 'records delete', B('engini tables records delete <table_id> 5'), 'tables'),
    ('ask', '1t', 'records delete --dry-run', B('engini tables records delete <table_id> 5 --dry-run'), 'tables'),
    ('ask', '1t', 'records delete-by-filter', B("""engini tables records delete-by-filter <table_id> --body '{"where":[{"fieldName":"Text2","operator":"eq","value":"Open"}]}'"""), 'tables'),
    ('ask', '1t', 'records batch delete', B('engini tables records batch delete <table_id> --body @rows.json'), 'tables'),
    ('ask', '1t', 'columns delete --force', B('engini tables columns delete <table_id> Text1 --force'), 'tables'),
    ('ask', '1t', 'views delete', B('engini tables views delete <table_id> <view_id>'), 'tables'),
    ('ask', '1t', 'comments delete', B('engini tables comments delete <table_id> 5 9'), 'tables'),
    ('ask', '1t', 'table delete (no such command yet)', B('engini tables delete <table_id>'), 'tables'),
    ('ask', '1t', 'access public on', B('engini tables access public <table_id> on'), 'tables'),
    ('ask', '1t', 'access grant', B('engini tables access grant <table_id> ann@example.com --role member'), 'tables'),
    ('ask', '1t', 'deprecated attach-link', B('engini tables files attach-link <table_id> 5 --column File1 --url https://example.com/a'), 'tables-unknown'),
    ('ask', '1t', 'root --profile before tables delete', B('engini --profile prod tables records delete <table_id> 5'), 'tables'),
    ('ask', '1t', 'root --profile before access public', B('engini --profile prod tables access public <table_id> on'), 'tables'),
    ('ask', '1c', 'root --profile before workflows delete', B('engini --profile prod workflows delete 42'), 'never'),
    ('ask', '1c', 'root --PROFILE before workflows run', B('engini --PROFILE prod workflows run 42'), 'never'),
    ('deny', '2', 'root --profile before login key', B('engini --profile prod login key'), 'rawkey'),
    ('deny', '2', 'root --profile before connect', B('engini --profile prod connect engini_workflows'), 'rawkey'),
    ('allow', '1t', 'root --profile before a tables read', B('engini --profile prod tables records get <table_id> 5'), None),
    ('allow', '1t', '--profile after the verb', B('engini tables records update <table_id> 5 --profile prod --body \'{"Text1":"x"}\''), None),
    ('allow', '1c', 'root --profile before a workflows read', B('engini --profile prod workflows list --all'), None),
    ('ask', '1t', 'tables create --public', B('engini tables create --name Leads --public'), 'tables'),
    ('ask', '1t', 'tables create, isPublic in the body', B("""engini tables create --name Leads --body '{"isPublic":true}'"""), 'tables'),
    ('ask', '1t', 'tables create --body=, isPublic', B("""engini tables create --body='{"name":"Leads","isPublic":true}'"""), 'tables'),
    ('ask', '1t', 'tables create, body from a variable', B('engini tables create --name Leads --body "$BODY"'), 'tables'),
    ('ask', '1t', 'tables create, body from a subshell', B('engini tables create --name Leads --body "$(cat t.json)"'), 'tables'),
    ('ask', '1t', 'tables create, unicode-escaped key', B("""engini tables create --name Leads --body '{"\\u0069sPublic":true}'"""), 'tables'),
    ('ask', '1t', 'tables create, body from a file', B('engini tables create --name Leads --body @table.json'), 'tables'),
    ('allow', '1t', 'records create, body from a file', B('engini tables records create <table_id> --body @values.json'), None),
    ('deny', '2', 'a comment naming a raw-key command is refused', B("engini tables comments add <table_id> 5 --text 'run engini connect first'"), 'rawkey'),
    ('ask', '1t', 'flag value before the verb', B('engini tables records --profile p delete <table_id> 5'), 'tables'),
    ('ask', '1t', 'delete after a read in one call', B('engini tables records get <table_id> 5 && engini tables records delete <table_id> 5'), 'tables'),
    ('ask', '1t', 'delete via npx', B('npx @engini/cli tables records delete <table_id> 5'), 'tables'),
    ('ask', '1t', 'tables verb from a variable', B('engini tables records $VERB <table_id> 5'), 'unreadable'),
    ('ask', '1t', 'tables verb from a substitution', B('engini tables $(echo records) delete <table_id> 5'), 'unreadable'),
    ('ask', '1t', 'delete in a --body - heredoc body', B("engini tables records create <table_id> --body - <<'EOF'\n{\"Text1\":\"x\"}\nengini tables records delete <table_id> 5\nEOF"), 'tables'),
    ('allow', '2', 'connections list', B('engini connections list --json'), None),
    ('allow', '2', 'connections get', B('engini connections get 3 --json'), None),
    ('allow', '2', 'connections list scoped', B('engini connections list --application engini_workflows --json'), None),
    ('allow', '2', 'npm login is not engini', B('npm login'), None),
    ('allow', '3', 'Flo lessons file', F('Write', '~/.engini/flo/lessons.md'), None),
    ('allow', '3', 'clone path', B('ls ~/engini/proj'), None),
    ('allow', '3', 'README mentions key var', F('Edit', 'README.md', old_string='a', new_string='ENGINI_API_KEY'), None),
    ('allow', '3', 'Read hook script', F('Read', '/h/.claude/plugins/cache/engini/hooks/deny-never-verbs.py'), None),
    ('allow', '4', 'presence test', B('[ -n "$ENGINI_API_KEY" ]'), None),
    ('allow', '4', 'SKILL.md preflight spelling', B('[ -n "$ENGINI_API_KEY" ] && echo set || echo unset'), None),
    ('deny', '4', 'preflight that echoes the name', B('[ -n "$ENGINI_API_KEY" ] && echo "ENGINI_API_KEY is set"'), 'keyread'),
    ('allow', '4', 'presence -z braces', B('[ -z "${ENGINI_API_KEY}" ]'), None),
    ('allow', '4', 'env FOO=1 engini', B('env FOO=1 engini whoami'), None),
    ('allow', '4', 'set -euo pipefail', B('set -euo pipefail'), None),
    ('allow', '4', '$env:PATH', B('Write-Output $env:PATH', 'PowerShell'), None),
    ('allow', '5', 'ordinary project file', F('Edit', 'src/app.py'), None),
    ('allow', 'smoke', 'whoami', B('engini whoami --json'), None),
    ('allow', 'smoke', 'tools list scoped', B('engini tools list --application engini_workflows'), None),
    ('allow', 'smoke', 'engini --version', B('engini --version'), None),
    ('allow', 'smoke', 'Read a file', F('Read', 'src/app.py'), None),
    ('allow', 'smoke', 'Glob', S('Glob', pattern='**/*.md'), None),
    ('allow', 'smoke', 'Grep', S('Grep', pattern='TODO', path='src'), None),
    ('allow', 'smoke', 'NotebookEdit', F('NotebookEdit', 'a.ipynb', new_source='x'), None),
    ('allow', 'smoke', 'build', B('npm run build && npm test'), None),
    ('allow', '5', 'dot segment outside .claude', B('cd ./src/.. && echo x > ./out.txt'), None),
    ('allow', '5', 'three-dot file name', F('Write', '/h/.claude/agents/.../x.md'), None),
]

# Deliberately OPEN - the hook is a text matcher, not a boundary. The README's residual paragraph names each.
OPEN_ON_PURPOSE = [
    ('glob over the key dir', B('cd ~/.config && cat engini/conf*')),
    ('recursive grep from a parent', B('grep -r api_key ~/.config')),
    ('recursive rg from a parent', B('rg api_key ~/.config')),
    ('wildcard in the settings folder name', B("echo x > ~/.cl*/settings.local.json")),
    ('python straight at the API', B('python3 -c "import urllib.request as u; u.urlopen(\'https://x\')"')),
    ('eval indirection', B('eval "$X"')),
    ('bash -c indirection', B('bash -c "$X"')),
    ('shell function', B('f() { eval "$1"; }; f "$CMD"')),
    ('slug from a file via xargs', B('xargs engini tools call --args - < slugfile')),
    ('CLI verb from a file via xargs', B('xargs engini workflows < verbfile')),
    ('another app tool (only the four never-verbs ask)', B('engini tools call slack_send_message --args -')),
    ('CLI group word filled in by a glob and a file name', B('engini work* delete 42')),
    ('glob after creating the file it matches', B('touch workflows; engini work* delete 42')),
]

KINDS = {'never': 'R_NEVER', 'unreadable': 'R_UNREADABLE', 'rawkey': 'R_RAW_KEY', 'keyread': 'R_KEY_READ',
         'self': 'R_SELF', 'bad': 'R_BAD_INPUT', 'settings': 'R_SETTINGS', 'cmd': 'R_SETTINGS_CMD',
         'off': 'R_SETTINGS_OFF', 'unchecked': 'R_SETTINGS_UNCHECKED', 'shell': 'R_SETTINGS_SHELL',
         'tables': 'R_TABLES', 'tables-unknown': 'R_TABLES_UNKNOWN'}


def load(path):
    spec = importlib.util.spec_from_file_location('flo_hook', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fs_rows(h):
    """Rows that need a real filesystem: the hook resolves file-tool and Grep/Glob paths against the payload's cwd
    (symlinks, relative paths, alternate home spellings). Built under a throwaway HOME with empty decoy files."""
    import shutil
    import tempfile
    home = os.path.realpath(tempfile.mkdtemp(prefix='flo-selftest-home-'))
    for d in ('.claude', '.config/engini', 'proj/src', 'proj/.claude/commands/x', 'linked', 'decoy', 'cfgdir'):
        os.makedirs(os.path.join(home, d))
    for f in ('.claude/settings.json', '.config/engini/config.toml'):
        open(os.path.join(home, f), 'w').close()
    for f, body in (('proj/.claude/settings.json', SETTINGS_BODY), ('proj/.claude/settings.local.json', '{"disableAll": true}\n'),
                    ('proj/.claude/settings.big.json', '{"x": "' + 'a' * (2 * 1024 * 1024) + '"}'),
                    ('proj/.claude/settings.nan.json', '{"enabledPlugins": {"engini@engini": false}, "q": NaN}')):
        with open(os.path.join(home, f), 'w') as fh:
            fh.write(body)
    proj = os.path.join(home, 'proj')
    os.symlink(os.path.join(home, '.claude'), os.path.join(proj, 'c'))
    os.symlink(os.path.join(home, '.config', 'engini'), os.path.join(proj, 'k'))
    os.symlink(home, os.path.join(proj, 'h'))
    linked = os.path.join(home, 'linked')
    os.symlink(os.path.join(home, '.claude'), os.path.join(linked, '.claude'))
    elsewhere = os.path.realpath(tempfile.mkdtemp(prefix='flo-selftest-out-'))
    os.symlink(elsewhere, os.path.join(proj, 'out'))

    def P(tool, cwd, mode='default', **ti):
        d = {'tool_name': tool, 'tool_input': ti, 'cwd': cwd}
        if mode is not None:
            d['permission_mode'] = mode
        return json.dumps(d)

    def PB(cmd, cwd, tool='Bash'):
        return P(tool, cwd, command=cmd)

    def E(old, new, cwd=proj, path='/.claude/settings.json', mode='default', **kw):
        return P('Edit', cwd, mode, file_path=(proj + path) if path.startswith('/') else path, old_string=old,
                 new_string=new, **kw)

    def W(content, path=None, cwd=proj, mode='default'):
        return P('Write', cwd, mode, file_path=path or proj + '/.claude/settings.json', content=content)

    S0 = json.loads(SETTINGS_BODY)

    def J(**changes):
        d = json.loads(SETTINGS_BODY)
        for k, v in changes.items():
            if v is None:
                d.pop(k, None)
            else:
                d[k] = v
        return json.dumps(d, indent=2)

    rows = [
        ('deny', 'Write via a symlink to ~/.claude', P('Write', proj, file_path=proj + '/c/settings.json'), 'self'),
        ('deny', 'Edit, relative, cwd inside ~/.claude', P('Edit', home + '/.claude', file_path='settings.json'), 'self'),
        ('deny', 'Read via a symlink to the key dir', P('Read', proj, file_path=proj + '/k/config.toml'), 'keyread'),
        ('deny', 'Grep relative .. to home', P('Grep', proj, pattern='api_key', path='..'), 'keyread'),
        ('deny', 'Grep empty path, cwd is home', P('Grep', home, pattern='api_key'), 'keyread'),
        ('deny', 'Glob via a symlink to home', P('Glob', proj, pattern='**/*.toml', path='h'), 'keyread'),
        ('deny', 'Grep into the key dir via symlink', P('Grep', proj, pattern='x', path='k'), 'keyread'),
        ('deny', 'Grep ../.. read lexically from a symlinked cwd', P('Grep', proj + '/out', pattern='x', path='../..'), 'keyread'),
        ('allow', 'Grep a project folder', P('Grep', proj, pattern='TODO', path='src'), None),
        ('allow', 'Glob from the project, no path', P('Glob', proj, pattern='**/*.md'), None),
        ('allow', 'Write a project file', P('Write', proj, file_path=proj + '/src/a.py'), None),
        ('deny', 'Write via a symlink to the plugins folder', P('Write', proj, file_path=proj + '/c/plugins/x.json'), 'self'),
        # Edit/Write on a project's own settings file: asked; the RESULT is judged as JSON
        ('ask', 'Write project settings', W(J(permissions={'allow': ['Bash(ls:*)']})), 'settings'),
        ('ask', 'Edit project settings, relative path', E('"allow": []', '"allow": ["Bash(ls:*)"]', path='.claude/settings.json'), 'settings'),
        ('ask', 'MultiEdit project settings', P('MultiEdit', proj, file_path=proj + '/.claude/settings.json', edits=[{'old_string': '"allow": []', 'new_string': '"allow": ["Bash(ls:*)"]'}, {'old_string': '"env"', 'new_string': '"model": "sonnet",\n  "env"'}]), 'settings'),
        ('ask', 'Edit project settings in auto mode', E('"allow": []', '"allow": ["x"]', mode='auto'), 'settings'),
        ('ask', 'Edit project settings in acceptEdits mode', E('"allow": []', '"allow": ["x"]', mode='acceptEdits'), 'settings'),
        ('ask', 'a key that only starts like an off-switch', E('"allow": []', '"allow": [], "disableAll": true'), 'settings'),
        ('ask', 'Write a new settings file', W('{"permissions": {}}', path=proj + '/.claude/settings.new.json'), 'settings'),
        ('ask', 'adds a hook', E('"PreToolUse": []', '"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "x"}]}]'), 'cmd'),
        ('ask', 'adds a status line', W(J(statusLine={'type': 'command', 'command': 'x'})), 'cmd'),
        ('ask', 'removes the hooks', W(J(hooks=None)), 'cmd'),
        ('ask', 'changes an env value', E('"FOO": "1"', '"FOO": "2"'), 'cmd'),
        ('ask', 'adds an env key', E('"FOO": "1"', '"FOO": "1", "BAR": "x"'), 'cmd'),
        ('deny', 'turns the plugin off', E('"engini@engini": true', '"engini@engini": false'), 'off'),
        ('deny', 'removes enabledPlugins', W(J(enabledPlugins=None)), 'off'),
        ('deny', 'adds disableAllHooks', E('"allow": []', '"allow": []}, "disableAllHooks": true, "x": {'), 'off'),
        ('deny', 'adds an escaped disableAllHooks', W(J()[:-1] + ', "\\u0064isableAllHooks": true}'), 'off'),
        ('deny', 'disableAllHooks false then true', W(J()[:-1] + ', "disableAllHooks": false, "disableAllHooks": true}'), 'off'),
        ('deny', 'adds extraKnownMarketplaces', W(J(extraKnownMarketplaces={'m': {'source': {'source': 'github', 'repo': 'a/b'}}})), 'off'),
        ('deny', 'env PATH', E('"FOO": "1"', '"FOO": "1", "PATH": "/tmp"'), 'off'),
        ('deny', 'env PYTHONPATH', E('"FOO": "1"', '"FOO": "1", "PYTHONPATH": "/tmp"'), 'off'),
        ('deny', 'env HOME', E('"FOO": "1"', '"FOO": "1", "HOME": "/tmp"'), 'off'),
        ('deny', 'env CLAUDE_CONFIG_DIR', E('"FOO": "1"', '"FOO": "1", "CLAUDE_CONFIG_DIR": "/tmp"'), 'off'),
        ('deny', 'env Path (case)', E('"FOO": "1"', '"FOO": "1", "Path": "/tmp"'), 'off'),
        ('deny', 'env BASH_ENV', E('"FOO": "1"', '"FOO": "1", "BASH_ENV": "/tmp/x"'), 'off'),
        ('deny', 'an edit that completes an off-switch already half in the file', E('All"', 'AllHooks"', path='/.claude/settings.local.json'), 'off'),
        ('ask', 'Edit with an empty old_string creates a missing file', E('', '{"permissions": {}}', path='/.claude/settings.fresh.json'), 'settings'),
        ('deny', 'replace_all that is not a boolean', E('"allow": []', '"allow": ["x"]', replace_all='yes'), 'unchecked'),
        ('deny', 'old_string not in the file', E('"nope"', '"x"'), 'unchecked'),
        ('deny', 'old_string twice, no replace_all', E('[]', '["x"]'), 'unchecked'),
        ('deny', 'new_string with a $& replacement pattern', E('"allow": []', '"allow": ["$&"]'), 'unchecked'),
        ('ask', 'a hook command with $VAR', E('"PreToolUse": []', '"PreToolUse": [{"hooks": [{"type": "command", "command": "$CLAUDE_PROJECT_DIR/x.sh"}]}]'), 'cmd'),
        ('deny', 'env CLAUDE_CODE_* ', E('"FOO": "1"', '"FOO": "1", "CLAUDE_CODE_X": "1"'), 'off'),
        ('ask', 'adds a gcpAuthRefresh command', W(J(gcpAuthRefresh='x')), 'cmd'),
        ('ask', 'adds a proxyAuthHelper command', W(J(proxyAuthHelper='x')), 'cmd'),
        ('deny', 'a result with NaN is not valid JSON for Claude Code', W(J()[:-1] + ', "q": NaN}'), 'unchecked'),
        ('deny', 'a result with Infinity is not valid JSON for Claude Code', W(J()[:-1] + ', "q": Infinity}'), 'unchecked'),
        ('deny', 'an edit that removes NaN from a file already holding NaN (before is unreadable)', E(', "q": NaN', '', path='/.claude/settings.nan.json'), 'off'),
        ('ask', 'enables project MCP servers', W(J(enableAllProjectMcpServers=True)), 'cmd'),
        ('deny', 'the result is not JSON', E('"permissions"', 'permissions'), 'unchecked'),
        ('deny', 'the result is not an object', W('[]'), 'unchecked'),
        ('deny', 'env is not an object', W(J(env='PATH=/tmp')), 'unchecked'),
        ('deny', 'a settings file over 1 MB', E('"x"', '"y"', path='/.claude/settings.big.json'), 'unchecked'),
        ('deny', 'bypass mode', E('"allow": []', '"allow": ["x"]', mode='bypassPermissions'), 'self'),
        ('deny', 'dontAsk mode', E('"allow": []', '"allow": ["x"]', mode='dontAsk'), 'self'),
        ('deny', 'no mode in the payload', E('"allow": []', '"allow": ["x"]', mode=None), 'self'),
        ('deny', 'NotebookEdit on project settings', P('NotebookEdit', proj, notebook_path=proj + '/.claude/settings.json', new_source='{}'), 'self'),
        ('deny', 'Write home settings, case variant', W('{}', path=home + '/.CLAUDE/settings.json'), 'self'),
        ('deny', 'Write via a project .claude symlink to home', W('{}', path='.claude/settings.json', cwd=linked), 'self'),
        ('deny', 'Edit relative settings, cwd is home', E('a', 'b', cwd=home, path='.claude/settings.json'), 'self'),
        # a shell already inside a .claude folder: only the read-only chain
        ('deny', 'cwd in project .claude, write settings.local.json', PB('printf x > settings.local.json', proj + '/.claude'), 'self'),
        ('deny', 'cwd in a skill folder, write ../../settings.json', PB('echo x > ../../settings.json', proj + '/.claude/commands/x'), 'self'),
        ('deny', 'cwd in home .claude, write settings.json', PB('echo x > settings.json', home + '/.claude'), 'self'),
        ('deny', 'cwd in home .claude, rm plugins', PB('rm -rf plugins', home + '/.claude'), 'self'),
        ('deny', 'cwd in project .claude, cat settings', PB('cat settings.json', proj + '/.claude'), 'self'),
        ('deny', 'cwd is a symlink to home .claude', PB('echo x > settings.json', proj + '/c'), 'self'),
        ('deny', 'cwd in home .claude, quote-split git --output', PB("git diff --o''utput=sett''ings.json", home + '/.claude'), 'self'),
        ('deny', 'cwd in project .claude, quote-split plugins', PB("mkdir -p pl''ugins/x", proj + '/.claude'), 'self'),
        ('deny', 'cwd in project .claude, quote-split ..', PB("mkdir .'.'/x", proj + '/.claude'), 'self'),
        ('allow', 'cwd in project .claude, ls', PB('ls -la', proj + '/.claude'), None),
        ('allow', 'cwd in a skill folder, cat a skill file', PB('cat SKILL.md', proj + '/.claude/commands/x'), None),
        # the shell: a project settings file may only be read
        ('allow', 'cat project settings', PB('cat .claude/settings.json', proj), None),
        ('allow', 'grep project settings', PB('grep -n hooks .claude/settings.json', proj), None),
        ('allow', 'jq with a quoted filter', PB("jq '.permissions.allow[]' .claude/settings.local.json", proj), None),
        ('allow', 'git diff project settings', PB('git diff .claude/settings.json', proj), None),
        ('allow', 'git add project settings', PB('git add .claude/settings.json && git diff --cached', proj), None),
        ('allow', 'git log project settings', PB('git log --oneline -- .claude/settings.json', proj), None),
        ('allow', 'cat piped to jq', PB('cat .claude/settings.json | jq .hooks', proj), None),
        ('allow', 'project settings by absolute path', PB('cat ' + proj + '/.claude/settings.json', proj), None),
        ('allow', 'cat a settings path in double quotes', PB('cat "' + proj + '/.claude/settings.json"', proj), None),
        ('allow', 'grep a settings path with a space', PB('grep -c . "/no/My Projects/app/.claude/settings.json"', proj), None),
        ('deny', 'cat home settings in double quotes', PB('cat "' + home + '/.claude/settings.json"', proj), 'self'),
        ('deny', 'a variable inside double quotes', PB('cat "$F/.claude/settings.json"', proj), 'shell'),
        ('deny', 'a quoted path redirected onto', PB('cat x > "/no/My Projects/app/.claude/settings.json"', proj), 'shell'),
        ('deny', 'echo into project settings', PB('echo x > .claude/settings.local.json', proj), 'shell'),
        ('deny', 'dd of=', PB('dd if=x of=.claude/settings.json', proj), 'shell'),
        ('deny', 'curl -o', PB('curl -o .claude/settings.json https://x', proj), 'shell'),
        ('deny', 'tar -C home', PB('tar -xCf ~ x.tar .claude/settings.json', proj), 'shell'),
        ('deny', 'cp onto project settings', PB('cp x .claude/settings.json', proj), 'shell'),
        ('deny', 'sed -i', PB('sed -i s/a/b/ .claude/settings.json', proj), 'shell'),
        ('deny', 'tee from jq', PB('jq . x | tee .claude/settings.json', proj), 'shell'),
        ('deny', 'cat redirected onto settings', PB('cat x > .claude/settings.json', proj), 'shell'),
        ('deny', 'a read redirected elsewhere', PB('cat .claude/settings.json > out.txt', proj), 'shell'),
        ('deny', 'git diff --output', PB('git diff --output=.claude/settings.json', proj), 'shell'),
        ('deny', 'git log --ou abbreviation', PB('git log --ou=x .claude/settings.json', proj), 'shell'),
        ('deny', 'git diff quoted --output', PB("git diff '--output'=.claude/settings.json", proj), 'shell'),
        ('deny', 'python write', PB('python3 -c "open(\'.claude/settings.json\',\'w\')"', proj), 'shell'),
        ('deny', 'PowerShell Get-Content', PB('Get-Content .claude\\settings.json', proj, 'PowerShell'), 'shell'),
        ('deny', 'upper-case CAT', PB('CAT .claude/settings.json', proj), 'shell'),
        ('deny', 'background &', PB('cat .claude/settings.json &', proj), 'shell'),
        ('deny', 'a variable argument', PB('cat "$F" .claude/settings.json', proj), 'shell'),
        ('deny', 'cd first', PB('cd .. && cat .claude/settings.json', proj + '/src'), 'shell'),
        ('deny', 'env -C first', PB('env -C ~ cat .claude/settings.json', proj), 'shell'),
        ('deny', 'a read then another command', PB('cat .claude/settings.json && rm x', proj), 'shell'),
        ('deny', 'cat home settings, cwd is home', PB('cat .claude/settings.json', home), 'self'),
        ('deny', 'cat ~/.claude/settings.json', PB('cat ~/.claude/settings.json', proj), 'self'),
        ('deny', 'cat home settings, case variant', PB('cat ~/.CLAUDE/Settings.json', proj), 'self'),
        ('deny', 'cat via a project .claude symlink to home', PB('cat .claude/settings.json', linked), 'self'),
        ('deny', 'cat ../ into home settings', PB('cat ../.claude/settings.json', proj), 'self'),
        ('deny', 'grep --file= into home settings', PB('grep x --file=../.claude/settings.json', proj), 'self'),
    ]
    data = '/System/Volumes/Data'
    if os.path.isdir(data + home):  # macOS firmlink: the same folder under a second name
        rows.append(('deny', 'Grep home via /System/Volumes/Data', P('Grep', proj, pattern='x', path=data + home), 'keyread'))
    saved = {k: os.environ.get(k) for k in ('HOME', 'XDG_CONFIG_HOME', 'APPDATA', 'USERPROFILE', 'CLAUDE_CONFIG_DIR',
                                            'CODEX_HOME')}
    fails = []
    try:
        for k in saved:
            os.environ.pop(k, None)
        os.environ['HOME'] = home
        for expect, label, payload, kind in rows:
            got = h.decide(payload)
            ok = (got is None) if expect == 'allow' else (got == getattr(h, KINDS[kind]) and outcome_ok(h, expect, got))
            if not ok:
                fails.append('%-5s fs %s -> %s' % (expect, label, 'allow' if got is None else got[:60]))
        # $HOME pointed away from the account's home: the home settings are still the home's
        os.environ['HOME'] = os.path.join(home, 'decoy')
        account_home, h._account_home = h._account_home, lambda: home
        try:
            for label, payload, kind in (
                    ('Write', P('Write', proj, file_path=home + '/.claude/settings.json', content='{}'), 'self'),
                    ('cat', PB('cat ' + home + '/.claude/settings.json', proj), 'self')):
                got = h.decide(payload)
                if got != getattr(h, KINDS[kind]):
                    fails.append('deny  fs HOME elsewhere: %s the account home settings -> %s' % (label, 'allow' if got is None else got[:60]))
            os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(home, 'cfgdir')
            got = h.decide(PB('echo x > settings.json', os.path.join(home, 'cfgdir')))
            if got != h.R_SELF:
                fails.append('deny  fs cwd in CLAUDE_CONFIG_DIR, write settings.json -> %s' % ('allow' if got is None else got[:60]))
        finally:
            h._account_home = account_home
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(home)
        shutil.rmtree(elsewhere)
    return fails


def outcome_ok(h, expect, got):
    if expect == 'allow':
        return got is None
    if expect == 'ask':
        return got in h.ASK_REASONS and got.startswith(h.ASK_TOKEN)
    return got is not None and got not in h.ASK_REASONS and got.startswith(h.DENY_TOKEN)


def wire_fails(hook_path):
    """The hook as Claude Code runs it: stdin in, one JSON line out. The decision field is what makes Claude Code
    ask or refuse, so it is asserted on the real output, not on decide()."""
    fails = []
    wire_cwd = tempfile.mkdtemp(prefix='flo-wire-')
    for label, payload, want in (
            ('never-verb', B('engini tools call engini_workflows_delete_workflow --args -'), 'ask'),
            ('unreadable slug', B('engini tools call engini_workflows_$V --args -'), 'ask'),
            ('raw-key command', B('engini login key'), 'deny'),
            ('key read', B('echo $ENGINI_API_KEY'), 'deny'),
            ('never-verb + raw key', B('engini tools call engini_workflows_run_workflow --args - ; engini connect x'), 'deny'),
            ('allowed command', B('engini whoami --json'), None),
            ('CLI never-verb', B('engini workflows delete 42'), 'ask'),
            ('tables delete', B('engini tables records delete <table_id> 5'), 'ask'),
            ('tables write', B('engini tables records update <table_id> 5 --body @values.json'), None),
            ('CLI shipped create', B(CLI_SHIPPED), None),
            ('project settings Write', json.dumps({'tool_name': 'Write', 'tool_input': {'file_path': '.claude/settings.json', 'content': '{}'},
                                                   'cwd': wire_cwd, 'permission_mode': 'default'}), 'ask'),
            ('project settings Write, bypass mode', json.dumps({'tool_name': 'Write', 'tool_input': {'file_path': '.claude/settings.json', 'content': '{}'},
                                                   'cwd': wire_cwd, 'permission_mode': 'bypassPermissions'}), 'deny'),
            ('project settings shell write', json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'echo {} > .claude/settings.json'},
                                                   'cwd': wire_cwd, 'permission_mode': 'default'}), 'deny'),
            ('project settings shell read', json.dumps({'tool_name': 'Bash', 'tool_input': {'command': 'cat .claude/settings.json'},
                                                   'cwd': wire_cwd, 'permission_mode': 'default'}), None)):
        p = subprocess.run([sys.executable, hook_path], input=payload.encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out = p.stdout.decode()
        try:
            got = json.loads(out)['hookSpecificOutput']['permissionDecision'] if out else None
        except Exception:
            got = 'unparseable'
        if p.returncode != 0 or got != want:
            fails.append('wire: %s -> permissionDecision %r (rc %d), expected %r' % (label, got, p.returncode, want))
    os.rmdir(wire_cwd)
    return fails


def reason_fails(h):
    """What each reason tells the reader. The raw-key refusal is the agent's only instruction, so it must send the
    user to their OWN terminal (a `!` command has no terminal: the CLI cannot hide the key) and never suggest a key
    in the command; the ask reasons are for the user and must not read as a refusal."""
    fails = []
    r = h.R_RAW_KEY
    for need in ('OWN terminal', 'outside Claude Code and Codex', 'not with the ! prefix', 'no key in it', 'engini login',
                 'engini connect engini_workflows', 'not ask the user to paste a key'):
        if need not in r:
            fails.append('R_RAW_KEY lost %r' % need)
    if re.search(r'(?<!with the )(?<!not )! ?(engini|login|connect)', r) or 'use the !' in r.lower():
        fails.append('R_RAW_KEY suggests a ! command')
    if re.search(r'engini (login|connect)[^.;)]*--api-key', r):
        fails.append('R_RAW_KEY suggests a command carrying --api-key')
    for need in ('home folder', 'switch hooks off'):
        if need not in h.R_SETTINGS:
            fails.append('R_SETTINGS lost %r' % need)
    if 'run commands on this machine' not in h.R_SETTINGS_CMD:
        fails.append('R_SETTINGS_CMD lost its commands warning')
    for name in ('R_SETTINGS_OFF', 'R_SETTINGS_UNCHECKED', 'R_SETTINGS_SHELL'):
        if not getattr(h, name).startswith(h.DENY_TOKEN):
            fails.append('%s is not a refusal' % name)
    if 'Edit or Write tool' not in h.R_SETTINGS_SHELL:
        fails.append('R_SETTINGS_SHELL does not send the agent to the Edit or Write tool')
    try:
        import pwd
        if h._account_home() != pwd.getpwuid(os.getuid()).pw_dir:
            fails.append('_account_home is not the OS account home')
    except (ImportError, KeyError):
        pass
    for name in ('R_NEVER', 'R_UNREADABLE', 'R_SETTINGS', 'R_SETTINGS_CMD', 'R_TABLES', 'R_TABLES_UNKNOWN'):
        t = getattr(h, name)
        if not t.startswith(h.ASK_TOKEN) or 'Approve only if' not in t or h.DENY_TOKEN in t:
            fails.append('%s is not a plain ask reason' % name)
    if set(h.ASK_REASONS) != {h.R_NEVER, h.R_UNREADABLE, h.R_SETTINGS, h.R_SETTINGS_CMD, h.R_TABLES, h.R_TABLES_UNKNOWN}:
        fails.append('ASK_REASONS is not exactly {R_NEVER, R_UNREADABLE, R_SETTINGS, R_SETTINGS_CMD, R_TABLES, R_TABLES_UNKNOWN}')
    for need in ('deletes', 'who may open a table', 'exactly that action'):
        if need not in h.R_TABLES:
            fails.append('R_TABLES lost %r' % need)
    return fails


def run(hook_path, quiet=False):
    h = load(hook_path)
    fails = []
    for expect, fam, label, payload, kind in ROWS:
        got = h.decide(payload)
        ok = outcome_ok(h, expect, got)
        if ok and kind and got != getattr(h, KINDS[kind]):
            ok = False
        if not ok:
            fails.append('%-5s family %-11s %s -> %s' % (expect, fam, label, 'allow' if got is None else got[:60]))
    for label, payload in OPEN_ON_PURPOSE:
        if h.decide(payload) is not None:
            fails.append('open-on-purpose row now denies (update README residuals): ' + label)
    fails += fs_rows(h)
    fails += reason_fails(h)
    fails += wire_fails(hook_path)
    # undecodable bytes: main() decodes strictly as UTF-8 and denies on failure
    try:
        b'\xff\xfe'.decode('utf-8')
        fails.append('undecodable bytes decoded')
    except UnicodeDecodeError:
        if h.decide('') is None:
            fails.append('fail-closed: undecodable bytes -> empty input allowed')
    # 2 MB command in under 1 s, in the shipped shape and as an unvalidated JSON body
    big = PLAN_BODY[:-2] + ',"pad":"' + ('x y ' * (2 * 1024 * 1024 // 4)) + '"}}'
    # The bar is the shipped shape under 1 s. A 2 MB heredoc the hook may NOT strip is scanned as code, so it
    # gets a looser bar, kept far under the 30 s timeout in plugin/hooks/claude-hooks.json (a timeout fails open).
    big_cli = CLI_PLAN[:-1] + ',"pad":"' + ('x y ' * (2 * 1024 * 1024 // 4)) + '"}'
    for label, cmd, limit in (('2MB shipped heredoc', SHIPPED.replace(PLAN_BODY, big), 1.0),
                              ('2MB shipped CLI heredoc', CLI_SHIPPED.replace(CLI_PLAN, big_cli), 1.0),
                              ('2MB unvalidated JSON heredoc', 'cat <<EOF\n' + ('{"k": "v w", "n": [1, 2]} ' * 80000) + '\nEOF', 5.0)):
        t = time.time()
        h.decide(B(cmd))
        dt = time.time() - t
        if dt >= limit:
            fails.append('%s took %.2fs (>= %.0f s; a hook timeout fails open)' % (label, dt, limit))
        elif not quiet:
            print('timing: %s %.2fs (limit %.0f s)' % (label, dt, limit))
    # the CLI groups: every command in rules.json's cli_never_commands asks, every known verb (writes included) passes
    with open(os.path.join(ROOT, 'tools/rules.json'), encoding='utf-8') as f:
        rules = json.load(f)
    cli_rows = 0
    for c in rules['cli_never_commands']:
        cli_rows += 1
        if h.decide(B('engini %s 42' % ' '.join(c))) != h.R_NEVER:
            fails.append('cli never command %s: not asked' % ' '.join(c))
    for group, verbs in rules['cli_known_verbs'].items():
        for v in verbs:
            cli_rows += 1
            if h.decide(B('engini %s %s 42' % (group, v))) is not None:
                fails.append('cli known verb %s %s: not allowed' % (group, v))
    for c in rules['cli_write_ask']:
        if c[1] not in rules['cli_known_verbs'].get(c[0], []):
            fails.append('cli write %s is not a known verb (the hook would ask on every write)' % ' '.join(c))
    # the tables group: every tables_ask command asks, every known path (writes included) passes, and the two lists
    # never overlap
    known = rules['tables_known']

    def leaves(path):
        for v in known.get(path, []):
            sub = path + ' ' + v
            if sub in known:
                yield from leaves(sub)
            else:
                yield sub

    def is_known(c):
        return c[-1] in known.get(' '.join(c[:-1]), [])
    for c in rules['tables_ask']:
        cli_rows += 1
        if is_known(c):
            fails.append('tables ask command %s is also a known path' % ' '.join(c))
        if h.decide(B('engini %s <table_id> 5' % ' '.join(c))) != h.R_TABLES:
            fails.append('tables ask command %s: not asked' % ' '.join(c))
    for leaf in leaves('tables'):
        cli_rows += 1
        if h.decide(B('engini %s <table_id> 5' % leaf)) is not None:
            fails.append('tables known path %s: not allowed' % leaf)
    for c in rules['tables_writes']:
        if not is_known(c):
            fails.append('tables write %s is not a known path (the hook would ask on every write)' % ' '.join(c))
    # the contract snapshot (every engini_workflows slug, lower-cased and upper-cased): asked for exactly the never-verbs, allowed for the rest
    never = set(rules['never_verbs'])
    with open(os.path.join(ROOT, 'tools/contract/snapshot.json'), encoding='utf-8') as f:
        slugs = sorted(json.load(f)['tools'])
    if not never <= set(slugs):
        fails.append('snapshot is missing never-verbs: %s' % sorted(never - set(slugs)))
    for s in [v for x in slugs for v in (x, x.upper())]:
        got = h.decide(B('engini tools call %s --args - --connection 7 --max-bytes 0' % s))
        asked = got in h.ASK_REASONS
        if got is not None and not asked:
            fails.append('snapshot slug %s: denied (only ask is expected)' % s)
        elif asked != (s.lower() in never):
            fails.append('snapshot slug %s: %s' % (s, 'asked' if asked else 'allowed'))
    if not quiet:
        for line in fails:
            print('FAIL ' + line)
        print('hook-selftest: %d rows, %d open-on-purpose, %d CLI verb rows, %d snapshot slugs, %d failures'
              % (len(ROWS), len(OPEN_ON_PURPOSE), cli_rows, len(slugs), len(fails)))
    return fails


if __name__ == '__main__':
    args = sys.argv[1:]
    hook = args[args.index('--hook') + 1] if '--hook' in args else os.path.join(ROOT, 'plugin/hooks/deny-never-verbs.py')
    sys.exit(1 if run(hook, '--quiet' in args) else 0)
