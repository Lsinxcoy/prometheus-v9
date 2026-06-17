import ast, os

base = "E:/prometheus-v9/src/prometheus_v9"
errors = []
count = 0

for f in sorted(os.listdir(base)):
    if f.endswith(".py") and f != "__init__.py":
        path = os.path.join(base, f)
        try:
            ast.parse(open(path).read())
            count += 1
        except SyntaxError as e:
            errors.append(f"{f}: {e}")

# Also check subdirectories
for subdir in ["adapters", "agents"]:
    subpath = os.path.join(base, subdir)
    if os.path.isdir(subpath):
        for f in sorted(os.listdir(subpath)):
            if f.endswith(".py") and f != "__init__.py":
                path = os.path.join(subpath, f)
                try:
                    ast.parse(open(path).read())
                    count += 1
                except SyntaxError as e:
                    errors.append(f"{subdir}/{f}: {e}")

print(f"Syntax check: {count} files OK")
if errors:
    for e in errors:
        print(f"ERROR: {e}")

# Count total lines
total_lines = 0
total_files = 0
for root, dirs, files in os.walk(base):
    for f in files:
        if f.endswith(".py"):
            path = os.path.join(root, f)
            lines = len(open(path).readlines())
            total_lines += lines
            total_files += 1

print(f"\nTotal: {total_files} files, {total_lines} lines")
