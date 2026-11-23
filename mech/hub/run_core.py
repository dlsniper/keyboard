import os, sys
repo = "/Users/florin/projects/personal/keyboard"
os.chdir(repo); sys.path.insert(0, repo + "/mech/hub"); sys.modules.pop("hub_geom", None)
f = repo + "/mech/hub/build_core.py"
exec(compile(open(f).read(), f, "exec"), {"__name__": "core_run", "__file__": f})
