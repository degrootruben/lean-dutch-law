#!/usr/bin/env python3
"""Record a finished build's measurements in results/build.json, for the README.

  python3 -I tools/build_stats.py logs/build-full.log

Reads the `/usr/bin/time -v` block that tools/build.sh appends to the lake output.
"""
import json, os, platform, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "logs", "build-full.log")).read()


def field(name):
    m = re.search(r"^\s*" + re.escape(name) + r":\s*(.+)$", log, re.M)
    if not m:
        sys.exit(f"no '{name}' in the log: was the build run through tools/build.sh with /usr/bin/time?")
    return m.group(1).strip()


wall = [float(x) for x in field("Elapsed (wall clock) time (h:mm:ss or m:ss)").split(":")]
secs = wall[0] * 3600 + wall[1] * 60 + wall[2] if len(wall) == 3 else wall[0] * 60 + wall[1]
built = len(re.findall(r"Built NlLaw\.", log))
mem_kb = 0
try:
    mem_kb = int(re.search(r"MemTotal:\s+(\d+)", open("/proc/meminfo").read()).group(1))
except OSError:
    pass
stats = {
    "exit_status": int(field("Exit status")),
    "wall_clock_seconds": round(secs),
    "wall_clock": f"{int(secs // 3600)} h {int(secs % 3600 // 60)} min",
    "peak_rss_per_process_mb": round(int(field("Maximum resident set size (kbytes)")) / 1024),
    "modules_built": built,
    "lean_num_threads": int(os.environ.get("LEAN_NUM_THREADS", "2")),
    "machine": f"{os.cpu_count()} vCPU, {round(mem_kb / 1024 / 1024)} GB RAM, {platform.system()}",
    "lean_toolchain": open(os.path.join(ROOT, "lean-toolchain")).read().strip(),
}
json.dump(stats, open(os.path.join(ROOT, "results", "build.json"), "w"), indent=2)
print(json.dumps(stats, indent=1))
