import os
import subprocess
import sys

builtins = {"exit", "echo", "type", "pwd", "cd"}


def find_executable(command_name):
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        candidate = os.path.join(directory or os.curdir, command_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    return None


def run_external_command(tokens):
    executable = find_executable(tokens[0])
    if executable is None:
        print(f"{' '.join(tokens)}: command not found")
        return

    subprocess.run(tokens, executable=executable, check=False)


def main():
    while True:
        sys.stdout.write("$ ")
        sys.stdout.flush()
        command = input()
        tokens = command.split()

        if not tokens:
            continue

        if tokens[0] == "type":
            if len(tokens) < 2:
                continue

            command_name = tokens[1]
            if command_name in builtins:
                print(f"{command_name} is a shell builtin")
                continue

            executable = find_executable(command_name)
            if executable is not None:
                print(f"{command_name} is {executable}")
            else:
                print(f"{command_name}: not found")
        elif tokens[0] == "exit":
            break
        elif tokens[0] == "echo":
            if command == "echo":
                print()
            else:
                print(command[len("echo "):])
        elif tokens[0] == "pwd":
            print(os.getcwd())
        elif tokens[0] == "cd":
            if len(tokens) < 2:
                continue
            target = tokens[1]
            if os.path.isdir(target):
                os.chdir(target)
            else:
                print(f"cd: {target}: No such file or directory")
        else:
            run_external_command(tokens)


if __name__ == "__main__":
    main()
