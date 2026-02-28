import sys

builtins = ['exit', 'echo', 'type']

def main():
    while True:
        sys.stdout.write("$ ")
        command = input()
        if command.split()[0] == "type":
            for builtin in builtins:
                if builtin in command:
                    print(f'{command} is a shell builtin')
                else:
                    print(f'{command} not found')
        if command == "exit":
            break
        if command.split()[0] == "echo":
            print(command[len("echo "):])
        else:
            print(f'{command}: command not found')


if __name__ == "__main__":
    main()
