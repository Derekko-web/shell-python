import sys

builtins = ['exit', 'echo', 'type']

def main():
    while True:
        sys.stdout.write("$ ")
        command = input()
        if command.split()[0] == "type":
            if command.split()[1] in builtins:
                print(f'{command.split()[1]} is a shell builtin')
            else:
                print(f'{command.split()[1]}: not found')
        elif command == "exit":
            break
        elif command.split()[0] == "echo":
            print(command[len("echo "):])
        else:
            print(f'{command}: command not found')


if __name__ == "__main__":
    main()
