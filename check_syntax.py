import ast, os, sys

base = "E:/prometheus-v9/src/prometheus_v9"
for f in sorted(os.listdir(base)):
    if f.endswith(".py"):
        fp = os.path.join(base, f)
        try:
            ast.parse(open(fp, encoding="utf-8").read())
            print(f"src/{f} OK")
        except SyntaxError as e:
            print(f"src/{f} FAIL: line {e.lineno}: {e.msg}")

tbase = "E:/prometheus-v9/tests"
for f in sorted(os.listdir(tbase)):
    if f.startswith("test_") and f.endswith(".py"):
        fp = os.path.join(tbase, f)
        try:
            ast.parse(open(fp, encoding="utf-8").read())
            print(f"tests/{f} OK")
        except SyntaxError as e:
            print(f"tests/{f} FAIL: line {e.lineno}: {e.msg}")
