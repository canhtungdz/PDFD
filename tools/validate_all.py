"""Reproduce build, tests, sanitizer and benchmarks in one Linux/WSL session."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REPO=Path(__file__).resolve().parents[1]
METHODS={"byte_compare":"dedup_byte","full_hash":"dedup_full","multi_stage":"dedup_multi","chunk_based":"dedup_chunk"}

def validate(args,common):
    out=args.output.resolve()
    if out==common.resolve() or common.resolve() in out.parents:
        raise ValueError("Output must be outside dataset")
    out.mkdir(parents=True,exist_ok=False)
    def run(name,command,env=None):
        print(name,flush=True)
        proc=subprocess.run(list(map(str,command)),cwd=REPO,text=True,capture_output=True,timeout=1800,env=env)
        (out/(name+".log")).write_text(proc.stdout+proc.stderr,encoding="utf-8")
        print(proc.stdout+proc.stderr,flush=True)
        if proc.returncode: raise RuntimeError(name+" failed")
    if not (common/"manifest.json").exists():
        run("generate",[sys.executable,"tools/generate_dataset.py","--root",common,"--seed","20261030"])
    run("verify",[sys.executable,"tools/generate_dataset.py","--root",common,"--verify"])
    shutil.copyfile(common/"manifest.json",out/"manifest.json")
    build=REPO/"build-all"
    run("configure",["cmake","-S",".","-B",build,"-DCMAKE_BUILD_TYPE=Release"])
    run("build",["cmake","--build",build,"-j","4"])
    run("ctest",["ctest","--test-dir",build,"--output-on-failure"])
    exes=[]
    for method,exe in METHODS.items(): exes += ["--exe",f"{method}={build/'methods'/method/exe}"]
    run("correctness",[sys.executable,"tools/test_correctness.py",*exes,"--common",common])
    run("thread-limit",["ctest","--test-dir",build,"--output-on-failure"],{**os.environ,"OMP_THREAD_LIMIT":"2"})
    for method in METHODS:
        standalone=REPO/f"build-standalone-{method}"
        run("standalone-configure-"+method,["cmake","-S",REPO/"methods"/method,"-B",standalone,"-DCMAKE_BUILD_TYPE=Release"])
        run("standalone-build-"+method,["cmake","--build",standalone,"-j","4"])
        run("standalone-test-"+method,["ctest","--test-dir",standalone,"--output-on-failure"])
    if args.ubsan:
        san=REPO/"build-all-ubsan"
        run("san-configure",["cmake","-S",".","-B",san,"-DCMAKE_BUILD_TYPE=Debug","-DCMAKE_CXX_FLAGS=-fsanitize=undefined"])
        run("san-build",["cmake","--build",san,"-j","4"])
        run("san-test",["ctest","--test-dir",san,"--output-on-failure"],{**os.environ,"UBSAN_OPTIONS":"halt_on_error=1"})
    if args.benchmark:
        run("benchmark",[sys.executable,"tools/benchmark.py",*exes,"--root",common,"--output",out/"benchmark","--build-dir",build,"--repeats",str(args.repeats),"--storage-note","WSL2 ext4 temporary input; Windows E executable/output; drive model unverified"])
    (out/"completed.json").write_text(json.dumps({"status":"passed","methods":list(METHODS),"benchmark":args.benchmark,"ubsan":args.ubsan})+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--output",type=Path,required=True)
    p.add_argument("--common",type=Path); p.add_argument("--ubsan",action="store_true"); p.add_argument("--benchmark",action="store_true")
    p.add_argument("--repeats",type=int,default=7); args=p.parse_args()
    try:
        if args.benchmark and args.repeats<5: raise ValueError("Require at least 5 repeats")
        common=args.common or REPO/"datasets/common"
        if args.common and not (common/"manifest.json").is_file(): raise ValueError("Missing common manifest")
        if (common/"manifest.json").is_file(): validate(args,common.resolve())
        else:
            with tempfile.TemporaryDirectory(prefix="pdfd-all-") as folder: validate(args,Path(folder)/"common")
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e: p.exit(1,str(e)+"\n")
