import readline
import os

def completer(text, state):
    matches = ["path/file1.txt ", "path/file2.txt "]
    if text.startswith("p"):
        if state < len(matches):
            return matches[state]
    return None

readline.set_completer_delims(" ")
readline.set_completer(completer)
readline.parse_and_bind("tab: complete")
# readline.parse_and_bind("set show-all-if-ambiguous on") 
print("Type 'p' and hit tab:")
input("> ")
