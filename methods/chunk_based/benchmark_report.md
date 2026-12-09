# Bàn giao và thực nghiệm — Parallel Chunk-Based Hashing (Tuấn)

> Báo cáo lịch sử của phiên bản tháng 11/2026. Cải tiến mã nguồn và số đo
> ngày 2026-12-09 được ghi riêng trong [báo cáo cải tiến](../../docs/optimization_report.md).

Lần kiểm chứng hoàn tất lúc **20:17:42 13/11/2026 (UTC+7)**, trên nhánh `feat/tuan-chunk-based`.
Phần của Tuấn đã có mã nguồn, build độc lập/tích hợp, correctness, benchmark và tài liệu.
Chưa stage, commit hoặc push. Phạm vi thay đổi nằm trong `methods/chunk_based/` và `results/chunk_based/`.

## Mã nguồn và tài liệu bàn giao

- Sửa `CMakeLists.txt`, `src/main.cpp` trong thư mục phương pháp.
- Tạo `src/chunk.hpp`, `src/digest.hpp`, `src/cli.cpp`, `src/scanner.cpp`, `src/file_io.cpp`,
  `src/chunk_hash.cpp`, `src/fingerprint.cpp`, `src/verify.cpp`, `src/pipeline.cpp`, `src/output.cpp`.
- Tạo `tests/core_test.cpp`, `tests/fingerprint_probe.cpp`, `tests/test_correctness.py`.
- Tạo `tools/benchmark.py`, `tools/validate.py`, `tools/report.py`, `README.md`, `REVIEW.md` và báo cáo này.

Pipeline: quét regular file → nhóm kích thước → SHA-256 chunk bằng OpenMP trong từng file
→ fingerprint theo thứ tự chunk → phân nhóm → xác minh byte → kiểm tra lại dataset → JSON v1.0.
Chunk mặc định 1 MiB; buffer 64 KiB/worker; đọc offset bằng `pread`; EVP context riêng từng worker.
Xem [thiết kế, độ phức tạp và cách build/chạy](README.md).

## Bằng chứng correctness

- Log và manifest có trên máy tại `results/chunk_based/review_20261113/`; `validation.json` ghi các lệnh exit 0.
  Kết quả thô bị Git bỏ qua; bảng số liệu trong tài liệu này được giữ để review trên GitHub.
- Release CTest: **2/2 pass** (core C++ và Python contract; phần common của CTest được chạy riêng bên dưới).
- Python với `--common` và probe: **12 test pass**, không skip; 11 dataset chung được đối chiếu ở 1/2/4/8 luồng.
- UBSan Debug CTest: **2/2 pass**, `UBSAN_OPTIONS=halt_on_error=1`. UBSan không chứng minh không có data race.
- CMake gốc build thành công target `dedup_chunk`; executable tích hợp đã chạy `--help`.
- Bộ test gồm ranh giới chunk, rỗng/ẩn/Unicode/lồng nhau, khác byte ở giữa, hardlink/symlink/FIFO,
  lặp kết quả 1/2/4/8 luồng và ba chunk size; fingerprint đối chiếu Python `hashlib` độc lập.
- Core test ép collision để kiểm tra phân lớp bằng byte, EOF, stale snapshot, thêm/xóa/thay file bằng symlink.
- Kiểm tra CLI/lỗi quyền đọc cả singleton/lỗi output; regression test cho RSS và correctness dưới `python -O`.

## Cấu hình đo

- CPU: Intel(R) Core(TM) Ultra 5 125H; 18 CPU logic; `Linux-6.6.114.1-microsoft-standard-WSL2-x86_64-with-glibc2.39`.
- Compiler: `c++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`; `OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024)`.
- Release `-O3 -DNDEBUG`, OpenMP `-fopenmp`, chunk size 1048576 byte.
- Storage: `WSL2-ext4-input_Windows-E-executable-and-results_drive-model-unverified`. Chưa xác minh model/type ổ vật lý.
- Dataset: seed `20261030`, D1 1000 file, D2 8 MiB/file; manifest được giữ cùng kết quả.
- 11 dataset × 4 cấu hình × 7 lần = **308 lượt đo**, cộng **44 warm-up**; mọi JSON đều khớp ground truth.
- Dùng median wall-clock quanh toàn subprocess, bao gồm startup và ghi xong JSON. Warm-cache, không ép cold-cache/CPU affinity.
- Công thức: `Speedup(p)=T(1)/T(p)`; `Efficiency(p)=Speedup(p)/p*100%`.

Dữ liệu cục bộ: `results/chunk_based/review_20261113/benchmark/` chứa `summary.csv`, `raw.csv`, `metadata.json`, `manifest.json`.
Không cần commit CSV/log/JSON từng lượt; dùng lệnh cuối tài liệu để tái lập.
SHA-256 executable đã đo: `52e10e3d53b6e75ae63d9735378ea97f2e2aecf4a98d885f25d257caf35aafda`.

## Median toàn chương trình (ms)

| Dataset | File | 1 luồng | 2 luồng | 4 luồng | 8 luồng |
|---|---:|---:|---:|---:|---:|
| d1_small | 1000 | 67.188 | 71.065 | 59.087 | 64.047 |
| d2_large | 8 | 97.066 | 95.873 | 80.151 | 83.098 |
| d3_mixed | 64 | 66.237 | 59.528 | 50.478 | 49.635 |
| d4_ratio_0 | 200 | 42.346 | 42.439 | 43.405 | 45.055 |
| d4_ratio_20 | 200 | 44.231 | 43.543 | 43.334 | 44.535 |
| d4_ratio_50 | 200 | 42.894 | 42.986 | 45.168 | 47.506 |
| d4_ratio_80 | 200 | 50.459 | 46.582 | 43.297 | 44.336 |
| d5_equal_size | 64 | 46.799 | 45.534 | 45.717 | 44.109 |
| d6_same_ends | 14 | 42.100 | 41.967 | 42.307 | 43.955 |
| d7_edges | 8 | 49.257 | 53.918 | 47.044 | 39.806 |
| d8_links | 3 | 40.415 | 45.500 | 40.043 | 40.667 |

## D2: file 8 MiB — phân tích song song trong file

| Luồng | Total median (ms) | Min–max (ms) | Speedup | Efficiency | Hash median (ms) | Verify median (ms) | RSS trước output (KiB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 97.066 | 89.916–110.894 | 1.000× | 100.00% | 41.999 | 8.504 | 7956–8088 |
| 2 | 95.873 | 73.821–157.988 | 1.012× | 50.62% | 22.582 | 8.132 | 8100–8228 |
| 4 | 80.151 | 76.685–86.450 | 1.211× | 30.28% | 14.482 | 7.918 | 8308–8396 |
| 8 | 83.098 | 77.975–92.257 | 1.168× | 14.60% | 13.109 | 7.437 | 8572–8708 |

D2: 64 chunk, 67108864 byte hash, 67108864 byte xác minh.
Worker thực tế lớn nhất từng lượt theo số luồng yêu cầu: `{1: [1], 2: [2], 4: [4], 8: [8]}`.
Cấu hình total median tốt nhất lần đo này: 4 luồng.

Total gồm startup, ghi JSON, quét file và xác minh tuần tự nên không nhất thiết giảm tương ứng thời gian hash.
Median từng stage tính riêng, không cộng trực tiếp thành median total.

Dataset có `threads_actual_max=1` không có song song trong file. Chênh lệch theo `--threads` ở đó
không đủ để kết luận tăng tốc do OpenMP; cần xét dao động hệ thống/cache/I/O.

## Giới hạn và dữ liệu cũ

- RSS Linux lấy `VmHWM` ngay trước serialize, chưa gồm đỉnh có thể xuất hiện khi serialize/ghi output.
  Thư mục benchmark ngày 12/11 dùng phép đo `getrusage` cũ, có thể gồm RSS trước exec của Python parent; không dùng số RAM cũ để kết luận.
- Dataset phải bất biến. Snapshot và rescan phát hiện nhiều thay đổi thường gặp, không cung cấp filesystem snapshot nguyên tử.
- Bản hiện tại cần Linux/POSIX; Windows chạy qua WSL. macOS chưa được kiểm thử; chưa có executable Windows native.
- Số liệu warm-cache trong môi trường ghi ở metadata; chưa đại diện cho file hàng GiB, cold-cache hay HDD.
- Xác minh byte tuần tự, OpenMP overhead, băng thông I/O và phần việc tuần tự giới hạn speedup; chưa đối chiếu hiệu năng bốn thuật toán trên cùng máy.
- Công cụ chung correctness/benchmark vẫn là scaffold; dùng công cụ riêng của Tuấn, không thay đổi contract/code thành viên khác.
- Dataset tạm được dọn sau validation. Manifest, JSON, CSV và log được giữ; build/results bị Git bỏ qua theo cấu hình hiện hữu.

## Chạy lại

Từ gốc repo trong Ubuntu WSL:

```bash
python3 methods/chunk_based/tools/validate.py \
  --output results/chunk_based/validation_new --ubsan --benchmark --repeats 7
python3 methods/chunk_based/tools/report.py \
  --result results/chunk_based/validation_new \
  --output methods/chunk_based/benchmark_report.md
```

Chọn thư mục output mới. Nếu có dataset chung ổn định, thêm `--common datasets/common` vào lệnh validation.
