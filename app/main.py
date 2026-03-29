import os
import readline
import subprocess
import sys

builtins = {"exit", "echo", "type", "pwd", "cd", "history"}

# Tracks the history index up to which we've already saved,
# so history -a and exit-append only write new entries.
_history_last_saved = 0


def completer(text, state):
    """Tab completion: commands for the first word, filenames for arguments."""
    begidx = readline.get_begidx()

    if begidx == 0:
        # Command completion: builtins + PATH executables
        raw_matches = set(b for b in builtins if b.startswith(text))
        for directory in os.environ.get("PATH", "").split(os.pathsep):
            if os.path.isdir(directory):
                try:
                    for name in os.listdir(directory):
                        if name.startswith(text):
                            candidate = os.path.join(directory, name)
                            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                                raw_matches.add(name)
                except OSError:
                    pass
        sorted_names = sorted(list(raw_matches))
        if len(sorted_names) == 1:
            matches = [sorted_names[0] + " "]
        else:
            matches = sorted_names
    else:
        # Filename completion
        raw_names = []
        if '/' in text:
            dir_path, prefix = text.rsplit('/', 1)
            search_dir = dir_path if dir_path else '/'
            prepend = dir_path + '/'
        else:
            search_dir = '.'
            prefix = text
            prepend = ''

        try:
            for name in os.listdir(search_dir):
                if name.startswith(prefix):
                    raw_names.append(name)
        except OSError:
            pass

        raw_names.sort()
        matches = []
        for name in raw_names:
            full_path = os.path.join(search_dir, name)
            is_dir = os.path.isdir(full_path)
            
            if len(raw_names) == 1:
                if is_dir:
                    matches.append(prepend + name + "/")
                else:
                    matches.append(prepend + name + " ")
            else:
                if is_dir:
                    matches.append(prepend + name + "/")
                else:
                    matches.append(prepend + name)

    matches.sort()
    if state < len(matches):
        return matches[state]
    return None


readline.set_completer(completer)
readline.parse_and_bind("tab: complete")
# Only split on spaces so filenames with special chars aren't broken up
readline.set_completer_delims(" ")
# Prevent readline from appending its own trailing space (completer adds it)
if hasattr(readline, "set_completion_display_matches_hook"):
    pass  # GNU readline — append_character handled via trailing space in matches


def tokenize(line):
    """Parse a shell command line into tokens, handling single quotes,
    double quotes, backslash escaping, redirection operators, and pipes."""
    tokens = []
    current = []
    i = 0

    while i < len(line):
        ch = line[i]

        if ch == '\\':
            if i + 1 < len(line):
                current.append(line[i + 1])
                i += 2
            else:
                current.append(ch)
                i += 1

        elif ch == "'":
            i += 1
            while i < len(line) and line[i] != "'":
                current.append(line[i])
                i += 1
            i += 1

        elif ch == '"':
            i += 1
            while i < len(line) and line[i] != '"':
                if line[i] == '\\' and i + 1 < len(line) and line[i + 1] in ('\\', '$', '"', '\n'):
                    current.append(line[i + 1])
                    i += 2
                else:
                    current.append(line[i])
                    i += 1
            i += 1

        elif ch == '>':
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

        elif ch == '|':
            if current:
                tokens.append(''.join(current))
                current = []
            tokens.append('|')
            i += 1

        elif ch in (' ', '\t'):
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


def split_on_pipes(tokens):
    """Split token list on '|' tokens into pipeline segments."""
    segments = []
    current = []
    for token in tokens:
        if token == '|':
            segments.append(current)
            current = []
        else:
            current.append(token)
    if current:
        segments.append(current)
    return segments


def extract_redirects(tokens):
    """Extract stdout and stderr redirection from tokens."""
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
            stdout_target = tokens[i + 1]
            stdout_mode = 'a' if '>>' in tokens[i] else 'w'
            i += 2
        elif tokens[i] in stderr_ops and i + 1 < len(tokens):
            stderr_target = tokens[i + 1]
            stderr_mode = 'a' if '>>' in tokens[i] else 'w'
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


def _write_history_to_file(path, start, end):
    """Write history entries [start, end] to file in write mode."""
    with open(path, 'w') as f:
        for i in range(start, end + 1):
            f.write(readline.get_history_item(i) + '\n')


def _append_history_to_file(path, start, end):
    """Append history entries [start, end] to file."""
    with open(path, 'a') as f:
        for i in range(start, end + 1):
            f.write(readline.get_history_item(i) + '\n')


def run_builtin(tokens, out, err):
    """Execute a builtin command, writing output to out and errors to err.
    Returns True if 'exit' was requested."""
    global _history_last_saved
    cmd = tokens[0]

    if cmd == "exit":
        return True

    elif cmd == "echo":
        out.write(" ".join(tokens[1:]) + "\n")

    elif cmd == "pwd":
        out.write(os.getcwd() + "\n")

    elif cmd == "cd":
        if len(tokens) >= 2:
            target = tokens[1]
            if target == "~":
                target = os.environ.get("HOME", "")
            if os.path.isdir(target):
                os.chdir(target)
            else:
                err.write(f"cd: {target}: No such file or directory\n")

    elif cmd == "type":
        if len(tokens) >= 2:
            command_name = tokens[1]
            if command_name in builtins:
                out.write(f"{command_name} is a shell builtin\n")
            else:
                executable = find_executable(command_name)
                if executable is not None:
                    out.write(f"{command_name} is {executable}\n")
                else:
                    err.write(f"{command_name}: not found\n")

    elif cmd == "history":
        if len(tokens) >= 3 and tokens[1] == "-r":
            # Read history from file and append to current history
            path = tokens[2]
            try:
                with open(path) as f:
                    for line in f:
                        line = line.rstrip('\n')
                        if line:
                            readline.add_history(line)
            except FileNotFoundError:
                err.write(f"history: {path}: No such file or directory\n")

        elif len(tokens) >= 3 and tokens[1] == "-w":
            # Write all in-memory history to file (overwrite)
            path = tokens[2]
            total = readline.get_current_history_length()
            _write_history_to_file(path, 1, total)

        elif len(tokens) >= 3 and tokens[1] == "-a":
            # Append only new entries (since last save) to file
            path = tokens[2]
            total = readline.get_current_history_length()
            if _history_last_saved < total:
                _append_history_to_file(path, _history_last_saved + 1, total)
            _history_last_saved = total

        else:
            # Display history (optionally limited to last n entries)
            total = readline.get_current_history_length()
            if len(tokens) >= 2:
                try:
                    n = int(tokens[1])
                except ValueError:
                    n = total
            else:
                n = total

            start = max(1, total - n + 1)
            for i in range(start, total + 1):
                out.write(f"    {i}  {readline.get_history_item(i)}\n")

    out.flush()
    err.flush()
    return False


def execute_single(tokens):
    """Execute a single command (no pipeline) in the current process."""
    tokens, stdout_target, stdout_mode, stderr_target, stderr_mode = extract_redirects(tokens)
    if not tokens:
        return False

    stdout_file = None
    stderr_file = None
    if stdout_target:
        stdout_file = open(stdout_target, stdout_mode)
    if stderr_target:
        stderr_file = open(stderr_target, stderr_mode)

    out = stdout_file or sys.stdout
    err = stderr_file or sys.stderr

    try:
        if tokens[0] in builtins:
            return run_builtin(tokens, out, err)
        else:
            executable = find_executable(tokens[0])
            if executable is None:
                print(f"{tokens[0]}: command not found")
                return False
            subprocess.run(tokens, executable=executable,
                           stdout=stdout_file, stderr=stderr_file, check=False)
    finally:
        if stdout_file:
            stdout_file.close()
        if stderr_file:
            stderr_file.close()
    return False


def execute_pipeline(segments):
    """Execute a multi-stage pipeline using fork/exec and os.pipe()."""
    num = len(segments)

    # Create pipes: pipes[i] connects segment i's stdout to segment i+1's stdin
    pipes = []
    for _ in range(num - 1):
        pipes.append(os.pipe())  # (read_fd, write_fd)

    pids = []
    for i, seg_tokens in enumerate(segments):
        seg_tokens, stdout_target, stdout_mode, stderr_target, stderr_mode = extract_redirects(seg_tokens)
        if not seg_tokens:
            continue

        pid = os.fork()
        if pid == 0:
            # ── Child process ──

            # Wire stdin from previous pipe
            if i > 0:
                os.dup2(pipes[i - 1][0], 0)

            # Wire stdout: to file redirect, or to next pipe, or leave as-is
            if stdout_target:
                flags = os.O_WRONLY | os.O_CREAT | (os.O_APPEND if stdout_mode == 'a' else os.O_TRUNC)
                fd = os.open(stdout_target, flags, 0o644)
                os.dup2(fd, 1)
                os.close(fd)
            elif i < num - 1:
                os.dup2(pipes[i][1], 1)

            # Wire stderr to file redirect if specified
            if stderr_target:
                flags = os.O_WRONLY | os.O_CREAT | (os.O_APPEND if stderr_mode == 'a' else os.O_TRUNC)
                fd = os.open(stderr_target, flags, 0o644)
                os.dup2(fd, 2)
                os.close(fd)

            # Close all pipe fds in child
            for r, w in pipes:
                os.close(r)
                os.close(w)

            # Execute command
            if seg_tokens[0] in builtins:
                out = os.fdopen(1, 'w', closefd=False)
                err = os.fdopen(2, 'w', closefd=False)
                run_builtin(seg_tokens, out, err)
                os._exit(0)
            else:
                executable = find_executable(seg_tokens[0])
                if executable is None:
                    os.write(2, f"{seg_tokens[0]}: command not found\n".encode())
                    os._exit(127)
                os.execv(executable, seg_tokens)
        else:
            pids.append(pid)

    # Parent: close all pipe fds
    for r, w in pipes:
        os.close(r)
        os.close(w)

    # Wait for all children
    for pid in pids:
        os.waitpid(pid, 0)


def main():
    global _history_last_saved

    # Load history from HISTFILE on startup
    histfile = os.environ.get("HISTFILE")
    if histfile and os.path.isfile(histfile):
        readline.read_history_file(histfile)
    _history_last_saved = readline.get_current_history_length()

    while True:
        command = input("$ ")
        raw_tokens = tokenize(command)

        if not raw_tokens:
            continue

        segments = split_on_pipes(raw_tokens)

        if len(segments) == 1:
            should_exit = execute_single(segments[0])
            if should_exit:
                break
        else:
            execute_pipeline(segments)

    # On exit, append new history entries to HISTFILE
    if histfile:
        total = readline.get_current_history_length()
        if _history_last_saved < total:
            _append_history_to_file(histfile, _history_last_saved + 1, total)


if __name__ == "__main__":
    main()
