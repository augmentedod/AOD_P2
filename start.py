# start.py — launcher for AOD
import runpy, os, sys

ROOT = os.path.dirname(__file__)
APP = os.path.join(ROOT, "app", "main.py")

if not os.path.exists(APP):
    print("❌ app/main.py NOT FOUND")
    print("Current directory:", ROOT)
    print("Directory contents:", os.listdir(ROOT))
    sys.exit(1)

print("🚀 Launching AOD Mission Engine...")
runpy.run_path(APP, run_name="__main__")
