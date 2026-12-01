import json
import os
from pathlib import Path
import re
import subprocess
import sys

CONFIG = json.loads("{\"source\":\"807039df5c4a4d746551dd7336cff5ec792fad52\",\"tree\":\"9f5ba6f41da2f36fb3723227ac18e89fcb4feb13\",\"baseline\":\"f19fa515ea9d9d688348885828980452a193d883\",\"prefix\":[\"python\"],\"production\":[\"cleanlab/regression/learn.py\"],\"changed\":[\"cleanlab/regression/learn.py\",\"tests/test_regression_model_kwargs.py\"],\"focused\":[\"tests/test_regression_model_kwargs.py\",\"tests/test_regression.py\"],\"regression\":\"tests/test_regression_model_kwargs.py\",\"selector\":\"sample_weight_rows\",\"expected_failed\":9,\"expected_passed\":0,\"broad\":null}")
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["GITHUB_ACTIONS_CI"] = "true"
failures = []


def execute(label, args, expected=0):
    print("\\n=== " + label + " ===", flush=True)
    print("COMMAND " + json.dumps(args), flush=True)
    result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, flush=True)
    print("EXIT " + str(result.returncode), flush=True)
    if result.returncode != expected:
        failures.append(label + ": exit " + str(result.returncode))
    return result


def source_check(label):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"], text=True)
    print("SOURCE " + label + " " + head + " " + tree + " dirty=" + repr(dirty), flush=True)
    if head != CONFIG["source"] or tree != CONFIG["tree"] or dirty:
        raise RuntimeError("source changed at " + label)


source_check("start")
execute("versions", CONFIG["prefix"] + ["-c", "import sys,numpy,pandas,sklearn; print(sys.version); print(numpy.__version__, pandas.__version__, sklearn.__version__)"])
execute("black", CONFIG["prefix"] + ["-m", "black", "--check", "--diff"] + CONFIG["changed"])
if not CONFIG["broad"] is None:
    execute("isort", CONFIG["prefix"] + ["-m", "isort", "-p", "mlxtend", "--check", "--diff", "--line-length", "88", "--multi-line", "3", "--py", "39", "--profile", "black"] + CONFIG["changed"])
execute("flake8", CONFIG["prefix"] + ["-m", "flake8"] + CONFIG["changed"])
execute("whitespace", ["git", "diff", "--check", CONFIG["baseline"], CONFIG["source"]])
source_check("before-baseline-control")
saved = {p: Path(p).read_bytes() for p in CONFIG["production"]}
try:
    for p in CONFIG["production"]:
        Path(p).write_bytes(subprocess.check_output(["git", "show", CONFIG["baseline"] + ":" + p]))
    result = execute(
        "baseline production with new regression tests",
        CONFIG["prefix"] + ["-m", "pytest", "-q", CONFIG["regression"], "-k", CONFIG["selector"]],
        expected=1,
    )
    expected = str(CONFIG["expected_failed"]) + " failed"
    if not re.search(r"(?<![0-9])" + re.escape(expected) + r"(?![0-9])", result.stdout):
        failures.append("baseline did not reproduce exactly " + expected)
    if CONFIG["expected_passed"] and (str(CONFIG["expected_passed"]) + " passed") not in result.stdout:
        failures.append("baseline control pass count mismatch")
finally:
    for p, data in saved.items():
        Path(p).write_bytes(data)
source_check("restored")
execute("fixed focused regression suite", CONFIG["prefix"] + ["-m", "pytest", "-q"] + CONFIG["focused"])
source_check("after-focused")
if CONFIG["broad"] is not None:
    execute("full repository unit tests", CONFIG["prefix"] + ["-m", "pytest", "-q"] + CONFIG["broad"])
source_check("complete")
if failures:
    raise SystemExit("VALIDATION_FAILED " + json.dumps(failures))
print("VALIDATION_COMPLETE " + CONFIG["source"] + " " + CONFIG["tree"], flush=True)
