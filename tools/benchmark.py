"""Sequential warm-cache benchmark for all four methods, with correctness gates."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import time
from generate_dataset import oracle
from test_correctness import parse_exe, validate

def write_json(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def csv_write(path,rows):
    with path.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)

def benchmark(args):
    if args.repeats<5 or 1 not in args.threads or min(args.threads)<1:
        raise ValueError("Require >=5 repeats and positive threads including 1")
    root=args.root.resolve(strict=True); output=args.output.resolve()
    if output==root or root in output.parents: raise ValueError("Output must be outside dataset")
    cache=(args.build_dir/"CMakeCache.txt").read_text()
    if "CMAKE_BUILD_TYPE:STRING=Release" not in cache: raise ValueError("Require Release CMake build")
    manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    names=args.datasets or sorted(manifest["datasets"])
    if len(names)!=len(set(names)) or any(n not in manifest["datasets"] or Path(n).name!=n for n in names):
        raise ValueError("Invalid dataset selection")
    def check():
        for name in names:
            groups, inventory=oracle(root/name); ref=manifest["datasets"][name]
            if groups!=ref["duplicate_groups"] or inventory!=ref["inventory"]: raise ValueError("Dataset changed: "+name)
    check()
    output.mkdir(parents=True,exist_ok=False)
    executables=dict(args.exe)
    metadata={"started_utc":datetime.now(timezone.utc).isoformat(),"platform":platform.platform(),
              "cpu_count":os.cpu_count(),"cpu":subprocess.check_output(["lscpu"],text=True),
              "filesystem":subprocess.check_output(["df","-T",str(root)],text=True),
              "compiler":subprocess.check_output(["c++","--version"],text=True),
              "openssl":subprocess.check_output(["openssl","version"],text=True),
              "build_cache":cache,"storage_note":args.storage_note,
              "seed":manifest["seed"],"generator":manifest["generator"],"datasets":names,
              "threads":sorted(set(args.threads)),"repeats":args.repeats,"warmups":1,
              "policy":"warm-cache; sequential methods/configurations; perf_counter around full subprocess",
              "environment":{k:v for k,v in os.environ.items() if k.startswith(("OMP_","GOMP_","KMP_"))},
              "executables":{m:{"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for m,p in executables.items()}}
    write_json(output/"metadata.json",metadata); write_json(output/"manifest.json",manifest)
    raw=[]; summaries=[]
    for method,exe in executables.items():
        for name in names:
            baseline=None
            for count in metadata["threads"]:
                directory=output/method/name; directory.mkdir(parents=True,exist_ok=True)
                samples=[]
                for run in range(args.repeats+1):
                    target=directory/f"threads_{count}_{run:02}.json"
                    started=time.perf_counter()
                    result=subprocess.run([str(exe),"--input",str(root/name),"--threads",str(count),"--output",str(target)],capture_output=True,text=True,timeout=300)
                    seconds=time.perf_counter()-started
                    if result.returncode: raise RuntimeError(result.stderr)
                    data=json.loads(target.read_text(encoding="utf-8")); validate(data,method,count,manifest["datasets"][name]["duplicate_groups"])
                    if run:
                        samples.append(seconds)
                        raw.append({"method":method,"dataset":name,"threads":count,"run":run,"seconds":seconds,
                                    "correct":True,"metrics":json.dumps(data.get("metrics",{}),sort_keys=True)})
                median=statistics.median(samples)
                if count==1: baseline=median
                summaries.append({"method":method,"dataset":name,"threads":count,"repeats":args.repeats,
                                  "median_seconds":median,"min_seconds":min(samples),"max_seconds":max(samples),
                                  "stdev_seconds":statistics.stdev(samples),"speedup":baseline/median,
                                  "efficiency_percent":baseline/median/count*100,"correct":True})
                csv_write(output/"raw.csv",raw)
                print(f"{method}/{name}/{count}: {median:.6f}s correct",flush=True)
    check()
    metadata["finished_utc"]=datetime.now(timezone.utc).isoformat()
    write_json(output/"metadata.json",metadata); csv_write(output/"summary.csv",summaries)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exe",type=parse_exe,action="append",required=True)
    p.add_argument("--root",type=Path,required=True); p.add_argument("--output",type=Path,required=True)
    p.add_argument("--build-dir",type=Path,required=True)
    p.add_argument("--threads",type=int,nargs="+",default=[1,2,4,8]); p.add_argument("--repeats",type=int,default=7)
    p.add_argument("--datasets",nargs="+"); p.add_argument("--storage-note",default="Drive model unverified")
    try: benchmark(p.parse_args())
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError) as e: p.exit(1,str(e)+"\n")
