"""Run regressions in isolated test databases; sample evaluation separately."""
from pathlib import Path
import subprocess
import sys
import shutil
commands=[
    ["unittest","twiggy_catalog.test_catalog","twiggy_search.test_api","twiggy_auth.test_auth","twiggy_orders.test_orders","-q"],
    ["twiggy_mcp.check"],["twiggy_genie","--check"],["twiggy_web.check"],["step10.check"],["step11.check"],
    ["evals.security"],["evals.combined"],["evals.run"]]
root=Path(__file__).resolve().parent
for command in commands:
    subprocess.run([sys.executable,"-m",*command],cwd=root,check=True)
if shutil.which("node"):
    for command in (["node","--check","step11/ui.js"],["node","step12/check_ui.cjs"]):
        subprocess.run(command,cwd=root,check=True)
print("FINAL_CHECKS_COMPLETE (see evals/results.json for sample scores)")
