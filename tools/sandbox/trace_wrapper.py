# Dijalankan di dalam Sandbox: uji stack dengan traceback penuh (tanpa mengubah repo).
import sys, traceback
repo = sys.argv[1]
sys.path.insert(0, repo + r"\tools")
import handover_stack as hs
orig = hs.re_safe_code
def traced(value):
    traceback.print_exc()
    return orig(value)
hs.re_safe_code = traced
sys.argv = ["handover_stack.py", "--self-test", "--local-only", "--port-offset", "11000",
            "--repo-root", repo, "--work-root", r"C:\GLD\dbg", "--no-browser"]
hs.main()
