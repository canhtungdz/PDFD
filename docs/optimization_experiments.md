# Tự thực nghiệm các cải tiến

## Chỉ xem thời gian trên terminal, không lưu kết quả

Các executable hỗ trợ `--output -` để xuất JSON qua stdout. Script bên dưới
nhận JSON trong RAM và chỉ in thời gian, không tạo JSON tạm, CSV hoặc log:

```bash
cd /mnt/e/HUS/subject/Code/TTSS/PDFD
python3 -B tools/run_terminal.py --root datasets/common
```

Lệnh chạy bốn phương pháp chính trên mỗi dataset con với 1/2/4/8 luồng.
Dataset phải tồn tại sẵn; script không sinh hoặc lưu dataset. Nếu dùng thư mục
file riêng, thay `--root datasets/common` bằng `--input /duong/dan/thu_muc`.
Mỗi cấu hình chạy một lượt làm nóng và bảy lượt đo theo mặc định.
Script in đúng một dòng median ngay khi cấu hình đó xong, ví dụ
`byte_compare/d1_small/1: 1.915647s correct`.
`correct` nghĩa là nhóm trùng khớp manifest. Với dữ liệu riêng chưa có
manifest, script in `ok` khi JSON hợp lệ. Dùng `--repeats 1` để chạy thử
một lượt không làm nóng. Nếu bất kỳ lượt nào hết giờ, script in `timeout`
cho cấu hình đó rồi chạy tiếp.

Muốn xem cả JSON trên terminal, gọi executable trực tiếp với `--output -`.
Các chế độ benchmark lưu file trong những phần tiếp theo vẫn hoạt động như cũ.

## Đo trên R1 Linux Kernel

Xem [báo cáo thực nghiệm R1](r1_improved_benchmark.md) để đọc cấu hình máy,
quy trình đo và kết quả đã đối chiếu ground truth của lần chạy được công bố.

R1 gồm cây mã nguồn của Linux 2.6.33 và 2.6.33.1. Gốc đầu vào là thư mục
chứa **cả hai cây đã giải nén**, thường là `$HOME/datasets/R1_Linux_Kernel`
trong Ubuntu WSL. Gói `R1_Linux_Kernel_Package` chứa archive và ground truth.
Giữ hai cây đầu vào trên filesystem Linux để giảm chi phí đọc file nhỏ qua
ổ Windows. Có thể kiểm tra filesystem bằng `findmnt -T "$HOME/datasets/R1_Linux_Kernel"`.

```bash
cd /mnt/e/HUS/subject/Code/TTSS/PDFD
python3 -B tools/run_terminal.py \
  --input "$HOME/datasets/R1_Linux_Kernel" \
  --threads 1 2 4 8 --repeats 7 --timeout 300
```

Lệnh in 16 dòng median của bốn phương pháp chính. Nhãn `ok` xác nhận chương
trình chạy thành công và JSON hợp lệ. Ground truth của gói R1 nằm riêng ở
`ground_truth/R1_Linux_Kernel.json` và lệnh trên chưa đối chiếu với tệp đó.
Xem [16 số đo median đã ghi](../results/comparison/r1_linux_kernel_median.md).

Để giữ duy nhất kết quả của đợt R1 mới nhất, thêm
`--save-latest results/r1/latest.json` vào lệnh trên. Sau khi toàn bộ cấu hình
thành công, script thay file này bằng median và JSON của lượt đo cuối của
từng cấu hình. Danh sách tệp trùng nằm trong
`configurations[].last_measured_result.duplicate_groups`. Nếu đợt chạy lỗi
hoặc hết giờ, file của đợt thành công trước vẫn được giữ.

### Đo lại R1 bằng bản chưa cải tiến

Baseline là commit `0d78f76`. Dùng các executable của bản build Release đã có
tại `results/comparison/optimization_20261209/baseline-build`, hoặc tạo một
bản build riêng theo mục 2 bên dưới. Baseline yêu cầu đường dẫn JSON. Đoạn
lệnh dùng file tạm và giữ cùng số lượt làm nóng, số mẫu, dataset và số luồng:

```bash
cd /mnt/e/HUS/subject/Code/TTSS/PDFD
python3 -B - <<'PY'
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from time import perf_counter

dataset = Path.home() / "datasets/R1_Linux_Kernel"
build = Path("results/comparison/optimization_20261209/baseline-build").resolve()
methods = {
    "byte_compare": "dedup_byte",
    "full_hash": "dedup_full",
    "multi_stage": "dedup_multi",
    "chunk_based": "dedup_chunk",
}
if not dataset.is_dir():
    raise SystemExit(f"Missing dataset: {dataset}")
with tempfile.TemporaryDirectory(prefix="pdfd-r1-baseline-") as folder:
    output = Path(folder) / "result.json"
    for method, name in methods.items():
        exe = build / "methods" / method / name
        for threads in (1, 2, 4, 8):
            samples = []
            for run in range(8):
                start = perf_counter()
                subprocess.run([
                    str(exe), "--input", str(dataset), "--threads", str(threads),
                    "--output", str(output),
                ], check=True, timeout=300)
                elapsed = perf_counter() - start
                data = json.loads(output.read_text(encoding="utf-8"))
                if data["method"] != method or data["threads"] != threads or data["errors"]:
                    raise ValueError(f"Invalid output: {method}/{threads}")
                if run > 0:
                    samples.append(elapsed)
            print(f"{method}/{dataset.name}/{threads}: {median(samples):.6f}s ok", flush=True)
PY
```

Nếu tự build ở vị trí khác, sửa biến `build` trong đoạn Python. Khi đối
chiếu với lượt chạy R1 phía trên, thời gian baseline bao gồm ghi JSON tạm,
còn bản cải tiến xuất JSON qua stdout. Để đo riêng ảnh hưởng của mã tối ưu,
hai bản cần dùng cùng chế độ ghi JSON và cùng vị trí lưu trữ.

Chạy các lệnh Bash dưới đây trong **Ubuntu WSL**. Từ PowerShell mở Ubuntu bằng
`wsl -d Ubuntu`. Không chạy cú pháp Bash trực tiếp trong PowerShell.
Môi trường hiện có C++17, OpenMP, CMake và OpenSSL; hướng dẫn không cài thêm phần mềm.

## 1. Build và kiểm tra tính đúng đắn

```bash
cd /mnt/e/HUS/subject/Code/TTSS/PDFD
cmake -S . -B build-all -DCMAKE_BUILD_TYPE=Release
cmake --build build-all -j 4
ctest --test-dir build-all --output-on-failure

run="results/comparison/selftest_$(date +%Y%m%d_%H%M%S)"
python3 tools/validate_all.py --output "$run" --ubsan
```

Script cuối kiểm tra build tích hợp, correctness chung, giới hạn OpenMP,
build độc lập từng method và UBSan. Xem `completed.json` và các `.log` trong
thư mục `$run`. Chỉ có `status: passed` sau khi mọi bước thành công.
UBSan không thay thế ThreadSanitizer hay chứng minh không có data race.

## 2. So sánh trước và sau trên cùng dataset

Bản gốc được cố định tại commit `0d78f76bdb17f3b0d92563e32633cdd4a74a4397`.
`git archive` xuất bản gốc vào thư mục kết quả; không checkout, reset, stash
hay thay đổi nhánh đang làm việc.

```bash
cd /mnt/e/HUS/subject/Code/TTSS/PDFD
exp="results/comparison/experiment_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$exp/baseline-source"
git archive 0d78f76bdb17f3b0d92563e32633cdd4a74a4397 | tar -x -C "$exp/baseline-source"
cmake -S "$exp/baseline-source" -B "$exp/baseline-build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$exp/baseline-build" -j 4
ctest --test-dir "$exp/baseline-build" --output-on-failure
cmake -S . -B build-all -DCMAKE_BUILD_TYPE=Release
cmake --build build-all -j 4

python3 tools/experiment_optimizations.py \
  --baseline-build "$exp/baseline-build" \
  --build-dir build-all \
  --output "$exp/measurements" \
  --threads 1 2 4 8 --repeats 7 --sweep
```

Mặc định script sinh 11 dataset trong thư mục tạm Linux, sử dụng cùng dữ liệu
cho cả hai phiên bản và mọi cấu hình. Dataset tạm được xóa sau khi script kết
thúc; manifest và toàn bộ JSON kết quả được giữ trong output. Có thể tái tạo
dataset từ seed và tham số generator trong manifest.

Mỗi cấu hình có một warmup; bảy lượt đo tiếp theo được dùng tính median,
min/max và độ lệch chuẩn. Trong mỗi lượt, thứ tự baseline/optimized/các biến
thể được xáo trộn bằng seed cố định. Các tiến trình luôn chạy lần lượt.
Thời gian bao gồm khởi động process, scan, xử lý, kiểm tra dataset và ghi JSON.
Mọi kết quả phải khớp ground truth trước khi được chấp nhận.

Muốn thử nhanh trước, thêm `--datasets d1_small d2_large d6_same_ends`.
Muốn thay đổi lượng dữ liệu, thêm `--small-files 2000 --large-mib 32`.
Các giá trị này là tham số thực nghiệm; máy cần đủ RAM và dung lượng trống.
Không so sánh số đo từ hai dataset khác nhau như một phép đo trước/sau.

## 3. Đọc kết quả

Trong `$exp/measurements`:

| File | Nội dung |
|---|---|
| `comparison.csv` | Baseline và optimized tại cùng method/dataset/số luồng |
| `summary.csv` | Median, min, max, stdev của từng phiên bản và cấu hình sweep |
| `raw.csv` | Từng lượt đo, thứ tự chạy, metrics và tham số |
| `report.md` | Bảng so sánh dễ đọc |
| `metadata.json` | CPU, filesystem, compiler, OpenSSL, môi trường OpenMP, SHA-256 executable |
| `source.patch`, `source_hashes.json` | Diff các file tracked và hash nguồn hiện tại, gồm file mới |
| `manifest.json` | Dataset, seed, cấu hình generator và ground truth |
| `json/` | Kết quả JSON của cả warmup và lượt đo chính |
| `completed.json` | Chỉ xuất hiện sau khi hoàn tất và kiểm tra lại dataset |

`before_over_after = T_trước(p) / T_sau(p)`: lớn hơn 1 là bản sau nhanh hơn.
`optimized_thread_speedup = T_sau(1) / T_sau(p)`: mức tăng tốc do tăng luồng
trên cùng bản sau. Hai đại lượng trả lời hai câu hỏi khác nhau.
`time_reduction_percent` âm nghĩa là bản sau chậm hơn.
Chênh lệch nhỏ nằm trong dao động min/max cần được đo lại; không tự kết luận
có cải thiện có ý nghĩa thống kê từ một median tốt hơn vài phần trăm.

Giữ máy cắm sạc, cùng chế độ điện năng, hạn chế tác vụ nền. Nếu đặt
`OMP_PLACES`, `OMP_PROC_BIND` hay `OMP_THREAD_LIMIT`, giữ giống nhau cho hai bản;
script ghi lại các biến này. Không để benchmark chạy đồng thời với build/test.
Đây là phép đo warm-cache; không dùng kết quả để kết luận hiệu năng cold-cache.

## 4. Thử riêng kích thước chunk và vùng mẫu

`--sweep` chạy thêm:

- Chunk-based: 256 KiB, 1 MiB, 4 MiB.
- Multi-stage: 4 KiB, 16 KiB, 64 KiB.

Các biến thể vẫn được đối chiếu ground truth. Để chạy một cấu hình thủ công
trên dữ liệu của bạn (output phải nằm ngoài thư mục input):

```bash
mkdir -p results/manual
build-all/methods/chunk_based/dedup_chunk \
  --input /home/YOUR_USER/input --threads 4 \
  --chunk-size 262144 --output results/manual/chunk_256k.json

build-all/methods/multi_stage/dedup_multi \
  --input /home/YOUR_USER/input --threads 4 \
  --sample-size 16384 --output results/manual/multi_16k.json
```

Thay `/home/YOUR_USER/input` bằng thư mục thực. Chạy một lần chỉ phù hợp demo;
dùng script thực nghiệm để đo lặp. Đổi chunk size làm thay đổi fingerprint,
nhưng không được làm thay đổi các nhóm duplicate. Multi-stage giữ tên stage
`first_64k`/`last_64k` ở cấu hình mặc định; cấu hình khác dùng
`first_sample`/`last_sample` và ghi `sample_size_bytes` thực tế.

## 5. Tạo biểu đồ

Nếu Python đang dùng đã có Matplotlib:

```bash
python3 tools/plot_optimizations.py \
  --experiment "$exp/measurements" --output "$exp/charts"
```

Nếu Matplotlib chỉ có ở Python Windows, chạy từ PowerShell:

```powershell
cd E:\HUS\subject\Code\TTSS\PDFD
python tools/plot_optimizations.py --experiment results/comparison/TEN_LAN_CHAY/measurements --output results/comparison/TEN_LAN_CHAY/charts
```

Script sinh PNG và SVG: biểu đồ trước/sau cho D1/D2 và sweep trên D2.
Không cài package nếu chưa được cho phép. CSV và báo cáo vẫn dùng được khi
không có Matplotlib.

## 6. Hiểu chính sách tối ưu hiện tại

- **Byte Compare:** ưu tiên song song giữa bucket; khi thiếu bucket, bucket
  từ 64 file được so sánh đại diện bằng một team tồn tại suốt bucket. Chỉ một
  luồng cập nhật lớp nội dung sau barrier. Buffer được tái sử dụng; không thêm hash.
- **Full Hash:** file lớn trước, dynamic scheduling; gom lượt cấp việc 8 file
  khi tất cả ứng viên không quá 64 KiB. Buffer/context riêng mỗi worker và
  dùng lại giữa các file. Xác minh song song giữa các nhóm độc lập.
- **Multi-stage:** giới hạn worker theo số nhiệm vụ; vùng hash có tổng byte
  cần đọc dưới 1 MiB chạy tuần tự. Tái sử dụng digest chỉ khi vùng đọc chính
  là toàn bộ file và đã băm ở stage trước. Cache này không áp dụng cho vùng
  chỉ chồng lấn một phần. Context/buffer được dùng lại theo worker.
- **Chunk-based:** một team phục vụ toàn bộ danh sách file; buffer/context
  riêng mỗi worker, digest chunk được lưu đúng chỉ số rồi mới tạo fingerprint.
  Các file vẫn xử lý lần lượt, song song bên trong file. Xác minh theo nhóm
  độc lập. `threads_actual_max` giữ nghĩa worker hash; `verify_threads_actual`
  ghi worker xác minh riêng, tránh nhầm file một chunk đã được hash bằng nhiều luồng.
- Full Hash, Byte Compare và xác minh Full/Chunk dùng ngưỡng tổng dung lượng
  ứng viên 1 MiB trước khi bật nhiều worker. Đây là heuristic, không phải
  cấu hình tối ưu đã được chứng minh cho mọi máy/dataset.

Phiên bản này giữ bốn executable chính để so sánh. Biến thể riêng
`build-all/methods/chunk_based/dedup_chunk_hybrid` dùng song song theo file
cho file có tối đa một chunk và song song theo chunk cho file lớn. Hai nhóm
worker chạy nối tiếp, không tạo team lồng nhau. Fingerprint và byte verification
giữ nguyên; JSON có thêm `variant: hybrid`. `threads_actual_max` của biến thể
này ghi worker hash, bao gồm cả worker hash theo file.

Đo thêm biến thể bằng cách thêm
`--hybrid-exe build-all/methods/chunk_based/dedup_chunk_hybrid` vào lệnh thực
nghiệm. Kết quả được ghi thành scenario `hybrid`, không thay thế scenario
`optimized` của bản Chunk-based chính. Tham số này dùng được cùng
`--native-storage`. Biểu đồ sẽ có thêm đường Hybrid ở ô Chunk-based.

Byte Compare vẫn có độ phức tạp xấu nhất bậc hai. Không có cam kết tăng luồng
luôn giảm thời gian. Các kiểm tra byte, snapshot và rescan vẫn được giữ.

Để đo ảnh hưởng vị trí executable/output, giữ nguyên binary và dùng:

```bash
python3 tools/experiment_optimizations.py \
  --baseline-build "$exp/baseline-build" --build-dir build-all \
  --output "$exp/native-measurements" --native-storage \
  --datasets d1_small d2_large d6_same_ends --repeats 7 --sweep
```

`--native-storage` chép executable và CMake cache vào thư mục tạm Linux,
đo với output ở đó, rồi chép kết quả về đường dẫn yêu cầu. Binary không
được biên dịch lại; SHA-256 cho phép xác nhận đúng cùng executable.
Metadata giữ đường dẫn tạm lúc đo và `archived_output` nơi lưu sau đo.
Input mặc định cũng ở Linux; nếu truyền `--root`, vị trí input được giữ nguyên.
Thư mục tạm bị xóa sau khi lưu bằng chứng. Phần kết quả dở dang cũng được
giữ nếu có lỗi, nhưng không có `completed.json` thành công.
Sao chép hàng nghìn JSON từ Linux về ổ Windows có thể mất thêm thời gian sau
khi dòng đo cuối đã in ra; bước lưu bằng chứng này nằm ngoài thời gian benchmark.

Vị trí executable/output là một biến thí nghiệm riêng. So trước/sau ở cùng
một điều kiện lưu trữ; không quy toàn bộ chênh lệch filesystem cho thuật toán.

## 7. Kiểm tra riêng biến thể hybrid

```bash
python3 tools/test_hybrid.py \
  --exe build-all/methods/chunk_based/dedup_chunk_hybrid \
  --output "results/comparison/hybrid_check_$(date +%Y%m%d_%H%M%S)"
```

Script chạy contract chung với cả 11 dataset và kiểm tra thêm 132 tổ hợp
dataset/chunk size/số luồng. Dataset sinh trong Linux tạm; JSON và bằng chứng
được lưu lại. Muốn đo biến thể cùng bản gốc và bản chính đã cải tiến:

```bash
python3 tools/experiment_optimizations.py \
  --baseline-build "$exp/baseline-build" --build-dir build-all \
  --hybrid-exe build-all/methods/chunk_based/dedup_chunk_hybrid \
  --output "$exp/hybrid-measurements" --native-storage \
  --repeats 7 --sweep
```

Chỉ so sánh các scenario trong cùng lượt đo. Hybrid thay đổi cách phân việc;
không gộp số liệu của nó vào báo cáo scaling của bản chỉ song song theo chunk.
