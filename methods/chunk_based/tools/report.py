"""Audit stored benchmark evidence and generate the Vietnamese handoff report."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys

METHOD = Path(__file__).resolve().parents[1]
REPO = METHOD.parents[1]
sys.path.insert(0, str(METHOD / "tests"))
from test_correctness import validate

def report(result, destination):
    validation = json.loads((result / "validation.json").read_text(encoding="utf-8"))
    commands = {item["name"] for item in validation["commands"]}
    required = {"ctest-release", "correctness", "build-integration", "integration-help", "benchmark"}
    if (validation["status"] != "passed" or not required <= commands or
            any(item["exit_code"] != 0 for item in validation["commands"])):
        raise ValueError("Validation did not pass")
    bench = result / "benchmark"
    metadata = json.loads((bench / "metadata.json").read_text(encoding="utf-8"))
    manifest_file = bench / "manifest.json"
    if hashlib.sha256(manifest_file.read_bytes()).hexdigest() != metadata["manifest_sha256"]:
        raise ValueError("Saved manifest checksum mismatch")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    correctness_log = (result / "correctness.log").read_text(encoding="utf-8")
    tested = re.search(r"Ran (\d+) tests?", correctness_log)
    if not tested or not re.search(r"^OK$", correctness_log, re.MULTILINE):
        raise ValueError("Correctness log must show success without skips")
    test_count = int(tested.group(1))
    with (bench / "summary.csv").open(encoding="utf-8", newline="") as stream:
        summary = list(csv.DictReader(stream))
    with (bench / "raw.csv").open(encoding="utf-8", newline="") as stream:
        raw = list(csv.DictReader(stream))
    repeats = metadata["repeats"]
    if repeats < 5 or len(summary) != len(metadata["datasets"]) * len(metadata["threads"]) or len(raw) != len(summary) * repeats:
        raise ValueError("Incomplete or undersampled benchmark")
    baseline = {row["dataset"]: float(row["median_seconds"]) for row in summary if row["threads"] == "1"}
    configs = {(row["dataset"], int(row["threads"])) for row in summary}
    if configs != {(name, p) for name in metadata["datasets"] for p in metadata["threads"]} or len(configs) != len(summary):
        raise ValueError("Missing, repeated or unexpected benchmark configuration")
    for row in summary:
        name, count = row["dataset"], int(row["threads"])
        samples = [r for r in raw if r["dataset"] == name and int(r["threads"]) == count]
        if len(samples) != repeats or sorted(int(r["run"]) for r in samples) != list(range(1, repeats + 1)):
            raise ValueError("Missing/repeated measured run")
        median = statistics.median(float(r["seconds"]) for r in samples)
        speedup = baseline[name] / median
        if (abs(median - float(row["median_seconds"])) > 1e-9 or
                abs(speedup - float(row["speedup"])) > 1e-9 or
                abs(speedup / count * 100 - float(row["efficiency_percent"])) > 1e-9):
            raise ValueError("Summary formulas do not match raw samples")
        for run in range(repeats + 1):
            suffix = "warmup" if run == 0 else f"run_{run:02}"
            saved = json.loads((bench / name / f"threads_{count}_{suffix}.json").read_text(encoding="utf-8"))
            validate(saved, manifest["datasets"][name]["duplicate_groups"], count)
    executable = Path(metadata["executable"])
    # The report can also be regenerated on Windows for a benchmark made in WSL.
    if str(executable).startswith("/mnt/e/") and sys.platform == "win32":
        executable = Path("E:/") / str(executable)[7:]
    if executable.is_file() and hashlib.sha256(executable.read_bytes()).hexdigest() != metadata["executable_sha256"]:
        raise ValueError("Executable changed since benchmark")
    local_result = result.resolve().relative_to(REPO).as_posix()
    local_time = datetime.fromisoformat(metadata["finished_utc"]).astimezone(timezone(timedelta(hours=7)))
    cpu = next((line.split(":", 1)[1].strip() for line in metadata["cpu_info"].splitlines() if line.startswith("Model name:")), "See metadata")
    lines = [
        "# Bàn giao và thực nghiệm — Parallel Chunk-Based Hashing (Tuấn)", "",
        f"Lần kiểm chứng hoàn tất lúc **{local_time:%H:%M:%S %d/%m/%Y} (UTC+7)**, trên nhánh `feat/tuan-chunk-based`.",
        "Phần của Tuấn đã có mã nguồn, build độc lập/tích hợp, correctness, benchmark và tài liệu.",
        "Chưa stage, commit hoặc push. Phạm vi thay đổi nằm trong `methods/chunk_based/` và `results/chunk_based/`.", "",
        "## Mã nguồn và tài liệu bàn giao", "",
        "- Sửa `CMakeLists.txt`, `src/main.cpp` trong thư mục phương pháp.",
        "- Tạo `src/chunk.hpp`, `src/digest.hpp`, `src/cli.cpp`, `src/scanner.cpp`, `src/file_io.cpp`,",
        "  `src/chunk_hash.cpp`, `src/fingerprint.cpp`, `src/verify.cpp`, `src/pipeline.cpp`, `src/output.cpp`.",
        "- Tạo `tests/core_test.cpp`, `tests/fingerprint_probe.cpp`, `tests/test_correctness.py`.",
        "- Tạo `tools/benchmark.py`, `tools/validate.py`, `tools/report.py`, `README.md`, `REVIEW.md` và báo cáo này.", "",
        "Pipeline: quét regular file → nhóm kích thước → SHA-256 chunk bằng OpenMP trong từng file",
        "→ fingerprint theo thứ tự chunk → phân nhóm → xác minh byte → kiểm tra lại dataset → JSON v1.0.",
        "Chunk mặc định 1 MiB; buffer 64 KiB/worker; đọc offset bằng `pread`; EVP context riêng từng worker.",
        "Xem [thiết kế, độ phức tạp và cách build/chạy](README.md).", "",
        "## Bằng chứng correctness", "",
        f"- Log và manifest có trên máy tại `{local_result}/`; `validation.json` ghi các lệnh exit 0.",
        "  Kết quả thô bị Git bỏ qua; bảng số liệu trong tài liệu này được giữ để review trên GitHub.",
        "- Release CTest: **2/2 pass** (core C++ và Python contract; phần common của CTest được chạy riêng bên dưới).",
        f"- Python với `--common` và probe: **{test_count} test pass**, không skip; {len(manifest['datasets'])} dataset chung được đối chiếu ở 1/2/4/8 luồng.",
        ("- UBSan Debug CTest: **2/2 pass**, `UBSAN_OPTIONS=halt_on_error=1`. UBSan không chứng minh không có data race."
         if "ctest-ubsan" in commands else "- Lần validation này không chạy UBSan."),
        "- CMake gốc build thành công target `dedup_chunk`; executable tích hợp đã chạy `--help`.",
        "- Bộ test gồm ranh giới chunk, rỗng/ẩn/Unicode/lồng nhau, khác byte ở giữa, hardlink/symlink/FIFO,",
        "  lặp kết quả 1/2/4/8 luồng và ba chunk size; fingerprint đối chiếu Python `hashlib` độc lập.",
        "- Core test ép collision để kiểm tra phân lớp bằng byte, EOF, stale snapshot, thêm/xóa/thay file bằng symlink.",
        "- Kiểm tra CLI/lỗi quyền đọc cả singleton/lỗi output; regression test cho RSS và correctness dưới `python -O`.", "",
        "## Cấu hình đo", "",
        f"- CPU: {cpu}; {metadata['cpu_logical_count']} CPU logic; `{metadata['platform']}`.",
        f"- Compiler: `{metadata['compiler'].splitlines()[0]}`; `{metadata['openssl']}`.",
        f"- Release `{metadata['cmake']['CMAKE_CXX_FLAGS_RELEASE']}`, OpenMP `{metadata['cmake']['OpenMP_CXX_FLAGS']}`, chunk size {metadata['chunk_size']} byte.",
        f"- Storage: `{metadata['storage_note']}`. Chưa xác minh model/type ổ vật lý.",
        f"- Dataset: seed `{metadata['seed']}`, D1 {manifest['generator']['small_files']} file, D2 {manifest['generator']['large_mib']} MiB/file; manifest được giữ cùng kết quả.",
        f"- {len(metadata['datasets'])} dataset × {len(metadata['threads'])} cấu hình × {repeats} lần = **{len(raw)} lượt đo**, cộng **{len(summary)} warm-up**; mọi JSON đều khớp ground truth.",
        "- Dùng median wall-clock quanh toàn subprocess, bao gồm startup và ghi xong JSON. Warm-cache, không ép cold-cache/CPU affinity.",
        "- Công thức: `Speedup(p)=T(1)/T(p)`; `Efficiency(p)=Speedup(p)/p*100%`.", "",
        f"Dữ liệu cục bộ: `{local_result}/benchmark/` chứa `summary.csv`, `raw.csv`, `metadata.json`, `manifest.json`.",
        "Không cần commit CSV/log/JSON từng lượt; dùng lệnh cuối tài liệu để tái lập.",
        f"SHA-256 executable đã đo: `{metadata['executable_sha256']}`.", "",
        "## Median toàn chương trình (ms)", "",
        "| Dataset | File | " + " | ".join(f"{p} luồng" for p in metadata["threads"]) + " |",
        "|---|---:|" + "---:|" * len(metadata["threads"]),
    ]
    for name in metadata["datasets"]:
        values = {int(row["threads"]): float(row["median_seconds"]) * 1000 for row in summary if row["dataset"] == name}
        lines.append(f"| {name} | {manifest['datasets'][name]['files']} | " + " | ".join(f"{values[p]:.3f}" for p in metadata["threads"]) + " |")
    lines += ["", f"## D2: file {manifest['generator']['large_mib']} MiB — phân tích song song trong file", "",
              "| Luồng | Total median (ms) | Min–max (ms) | Speedup | Efficiency | Hash median (ms) | Verify median (ms) | RSS trước output (KiB) |",
              "|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in [r for r in summary if r["dataset"] == "d2_large"]:
        samples = [r for r in raw if r["dataset"] == "d2_large" and r["threads"] == row["threads"]]
        rss = [int(r["peak_rss_kib_before_output"]) for r in samples if r["peak_rss_kib_before_output"]]
        rss_text = f"{min(rss)}–{max(rss)}" if rss else "N/A"
        lines.append(f"| {row['threads']} | {float(row['median_seconds'])*1000:.3f} | {float(row['min_seconds'])*1000:.3f}–{float(row['max_seconds'])*1000:.3f} | {float(row['speedup']):.3f}× | {float(row['efficiency_percent']):.2f}% | {statistics.median(float(r['hash_ms']) for r in samples):.3f} | {statistics.median(float(r['verify_ms']) for r in samples):.3f} | {rss_text} |")
    d2 = [r for r in raw if r["dataset"] == "d2_large"]
    if d2:
        first = d2[0]
        best = min((r for r in summary if r["dataset"] == "d2_large"), key=lambda r: float(r["median_seconds"]))
        actual = {p: sorted({int(r['threads_actual_max']) for r in d2 if int(r['threads']) == p}) for p in metadata['threads']}
        lines += ["", f"D2: {first['chunks']} chunk, {first['hash_bytes']} byte hash, {first['verify_bytes']} byte xác minh.",
                  f"Worker thực tế lớn nhất từng lượt theo số luồng yêu cầu: `{actual}`.",
                  f"Cấu hình total median tốt nhất lần đo này: {best['threads']} luồng."]
    lines += ["",
        "Total gồm startup, ghi JSON, quét file và xác minh tuần tự nên không nhất thiết giảm tương ứng thời gian hash.",
        "Median từng stage tính riêng, không cộng trực tiếp thành median total.", "",
        "Dataset có `threads_actual_max=1` không có song song trong file. Chênh lệch theo `--threads` ở đó",
        "không đủ để kết luận tăng tốc do OpenMP; cần xét dao động hệ thống/cache/I/O.", "",
        "## Giới hạn và dữ liệu cũ", "",
        "- RSS Linux lấy `VmHWM` ngay trước serialize, chưa gồm đỉnh có thể xuất hiện khi serialize/ghi output.",
        "  Thư mục benchmark ngày 12/11 dùng phép đo `getrusage` cũ, có thể gồm RSS trước exec của Python parent; không dùng số RAM cũ để kết luận.",
        "- Dataset phải bất biến. Snapshot và rescan phát hiện nhiều thay đổi thường gặp, không cung cấp filesystem snapshot nguyên tử.",
        "- Bản hiện tại cần Linux/POSIX; Windows chạy qua WSL. macOS chưa được kiểm thử; chưa có executable Windows native.",
        "- Số liệu warm-cache trong môi trường ghi ở metadata; chưa đại diện cho file hàng GiB, cold-cache hay HDD.",
        "- Xác minh byte tuần tự, OpenMP overhead, băng thông I/O và phần việc tuần tự giới hạn speedup; chưa đối chiếu hiệu năng bốn thuật toán trên cùng máy.",
        "- Công cụ chung correctness/benchmark vẫn là scaffold; dùng công cụ riêng của Tuấn, không thay đổi contract/code thành viên khác.",
        "- Dataset tạm được dọn sau validation. Manifest, JSON, CSV và log được giữ; build/results bị Git bỏ qua theo cấu hình hiện hữu.", "",
        "## Chạy lại", "", "Từ gốc repo trong Ubuntu WSL:", "", "```bash",
        "python3 methods/chunk_based/tools/validate.py \\",
        "  --output results/chunk_based/validation_new --ubsan --benchmark --repeats 7",
        "python3 methods/chunk_based/tools/report.py \\",
        "  --result results/chunk_based/validation_new \\",
        "  --output methods/chunk_based/benchmark_report.md", "```", "",
        "Chọn thư mục output mới. Nếu có dataset chung ổn định, thêm `--common datasets/common` vào lệnh validation.",
    ]
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Audited {len(raw)} measured runs and {len(summary)} warm-ups; saved {destination}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report(args.result, args.output)
