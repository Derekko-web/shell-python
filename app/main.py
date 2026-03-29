import os
import readline
import subprocess
import sys

builtins = {"exit", "echo", "type", "pwd", "cd"}


def completer(text, state):
    """Tab completion for builtin commands and executables on PATH."""
    matches = [b + " " for b in sorted(builtins) if b.startswith(text)]

    # Also search executables on PATH
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if os.path.isdir(directory):
            for name in os.listdir(directory):
                if name.startswith(text):
                    candidate = os.path.join(directory, name)
                    if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                        entry = name + " "
                        if entry not in matches:
                            matches.append(entry)

    matches.sort()
    if state < len(matches):
        return matches[state]
    return None


readline.set_completer(completer)
readline.parse_and_bind("tab: complete")


def tokenize(line):
    """Parse a shell command line into tokens, handling single quotes,
    double quotes, backslash escaping, and redirection operators."""
    tokens = []
    current = []
    i = 0

    while i < len(line):
        ch = line[i]

        if ch == '\\':
            # Backslash outside quotes: next char is literal
            if i + 1 < len(line):
                current.append(line[i + 1])
                i += 2
            else:
                current.append(ch)
                i += 1

        elif ch == "'":
            # Single quote: everything until closing quote is literal
            i += 1
            while i < len(line) and line[i] != "'":
                current.append(line[i])
                i += 1
            i += 1  # skip closing quote

        elif ch == '"':
            # Double quote: literal except backslash before \, $, ", newline
            i += 1
            while i < len(line) and line[i] != '"':
                if line[i] == '\\' and i + 1 < len(line) and line[i + 1] in ('\\', '$', '"', '\n'):
                    current.append(line[i + 1])
                    i += 2
                else:
                    current.append(line[i])
                    i += 1
            i += 1  # skip closing quote

        elif ch == '>':
            # Redirect operator — check for fd prefix "1" or "2"
            prefix = ""
            if current and ''.join(current) in ("1", "2"):
                prefix = ''.join(current)
                current = []
            elif current:
                tokens.append(''.join(current))
                current = []

            if i + 1 < len(line) and line[i + 1] == '>':
                tokens.append(prefix + ">>")
                i += 2
            else:
                tokens.append(prefix + ">")
                i += 1

        elif ch in (' ', '\t'):
            # Whitespace outside quotes: delimiter
            if current:
                tokens.append(''.join(current))
                current = []
            i += 1

        else:
            current.append(ch)
            i += 1

    if current:
        tokens.append(''.join(current))

    return tokens


def extract_redirects(tokens):
    """Extract stdout and stderr redirection from tokens.
    Returns (cmd_tokens, stdout_target, stdout_mode, stderr_target, stderr_mode)."""
    stdout_ops = {'>', '>>', '1>', '1>>'}
    stderr_ops = {'2>', '2>>'}
    cmd_tokens = []
    stdout_target = None
    stdout_mode = 'w'
    stderr_target = None
    stderr_mode = 'w'

    i = 0
    while i < len(tokens):
        if tokens[i] in stdout_ops and i + 1 < len(tokens):
            op = tokens[i]
            stdout_target = tokens[i + 1]
            stdout_mode = 'a' if '>>' in op else 'w'
            i += 2
        elif tokens[i] in stderr_ops and i + 1 < len(tokens):
            op = tokens[i]
            stderr_target = tokens[i + 1]
            stderr_mode = 'a' if '>>' in op else 'w'
            i += 2
        else:
            cmd_tokens.append(tokens[i])
            i += 1

    return cmd_tokens, stdout_target, stdout_mode, stderr_target, stderr_mode


def find_executable(command_name):
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = os.path.join(directory or os.curdir, command_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    return None


def run_external_command(tokens, stdout_file, stderr_file):
    executable = find_executable(tokens[0])
    if executable is None:
        print(f"{tokens[0]}: command not found")
        return

    subprocess.run(tokens, executable=executable, stdout=stdout_file,
                   stderr=stderr_file, check=False)


def main():
    while True:
        command = input("$ ")
        tokens = tokenize(command)

        if not tokens:
            continue

        # Extract any output/error redirection
        tokens, stdout_target, stdout_mode, stderr_target, stderr_mode = extract_redirects(tokens)

        if not tokens:
            continue

        stdout_file = None
        stderr_file = None
        if stdout_target:
            stdout_file = open(stdout_target, stdout_mode)
        if stderr_target:
            stderr_file = open(stderr_target, stderr_mode)

        out = stdout_file or sys.stdout
        err = stderr_file or sys.stderr

        try:
            if tokens[0] == "type":
                if len(tokens) < 2:
                    continue

                command_name = tokens[1]
                if command_name in builtins:
                    print(f"{command_name} is a shell builtin", file=out)
                    continue

                executable = find_executable(command_name)
                if executable is not None:
                    print(f"{command_name} is {executable}", file=out)
                else:
                    print(f"{command_name}: not found", file=err)
            elif tokens[0] == "exit":
                break
            elif tokens[0] == "echo":
                print(" ".join(tokens[1:]), file=out)
            elif tokens[0] == "pwd":
                print(os.getcwd(), file=out)
            elif tokens[0] == "cd":
                if len(tokens) < 2:
                    continue
                target = tokens[1]
                if target == "~":
                    target = os.environ.get("HOME", "")
                if os.path.isdir(target):
                    os.chdir(target)
                else:
                    print(f"cd: {target}: No such file or directory", file=err)
            else:
                run_external_command(tokens, stdout_file, stderr_file)
        finally:
            if stdout_file:
                stdout_file.close()
            if stderr_file:
                stderr_file.close()


if __name__ == "__main__":
    main()
