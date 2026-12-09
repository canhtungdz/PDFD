> Báo cáo này ghi số liệu của phiên bản trước cải tiến. Xem [báo cáo cải tiến](optimization_report.md) và [hướng dẫn thực nghiệm](optimization_experiments.md) cho thay đổi ngày 2026-12-09.
> Kết quả trên bộ dữ liệu thực R1 được lưu riêng trong
> [bảng median R1 Linux Kernel](../results/comparison/r1_linux_kernel_median.md).

# Báo cáo hoàn thiện bốn phương pháp PDFD

Báo cáo kiểm chứng cả bốn executable theo Contract v1.0 của phiên bản trên nhánh `feat/complete-four-methods`.

## Lưu ý khi tích hợp vào main

Bản tích hợp dùng full hashing từ `feat/complete-four-methods` theo lựa chọn của người dùng. Mã thuật toán cả bốn phương pháp khớp nhánh này. Các số đo Linux bên dưới là kết quả đã ghi trên nhánh đó; lần tích hợp hiện tại kiểm chứng build/correctness trên macOS, không chạy lại benchmark. Xem [kiểm chứng tích hợp](merge_validation.md).

## Công việc đã thực hiện

- `byte_compare`: thay scaffold bằng so sánh byte theo nhóm kích thước; OpenMP dynamic scheduling trên các nhóm, không dùng hash.
- `full_hash`: thay scaffold bằng SHA-256 toàn file qua EVP; OpenMP theo file, xác minh byte sau nhóm (size,digest).
- `multi_stage`: giữ thuật toán lọc đầu 64 KiB → cuối 64 KiB → SHA-256 toàn file → xác minh; kiểm chứng lại cùng các phương pháp khác.
- `chunk_based`: giữ hash chunk 1 MiB, OpenMP bên trong file và fingerprint theo thứ tự; kiểm chứng lại cùng nhóm.
- Hoàn thiện correctness/benchmark chung; thêm `validate_all.py`, `report_all.py`; bật CTest ở CMake gốc và cập nhật tài liệu.
- Hai phương pháp mới có module CLI, scanner, Reader POSIX, verify, JSON và pipeline riêng; hạ tầng được sao chép cục bộ từ phần đã review, không liên kết thuật toán giữa phương pháp.

## Tính đúng, dữ liệu và OpenMP

Quét regular file gồm file ẩn/rỗng, bỏ symlink và FIFO, giữ từng đường dẫn hardlink. Nhóm theo size; các phương pháp hash luôn xác minh byte. Collision bucket được phân thành nhiều lớp nội dung để tránh false positive và bỏ sót lớp trùng khác. Đường dẫn tương đối dùng `/`, files/groups sắp xếp ổn định, không lặp đường dẫn.
Mỗi tác vụ có buffer/context hoặc nhóm dữ liệu riêng; kết quả và exception cấp trước theo chỉ số, gom sau barrier. Không push_back vào vector chung trong parallel region. Không thấy data race qua review; UBSan không phải race detector.
Nguồn chỉ được đọc. Lỗi đọc/EOF/permission, tên UTF-8 sai, thay đổi snapshot/inventory và lỗi ghi trả exit khác 0. Output ngoài input, ghi qua file tạm rồi rename. Dataset phải bất biến; stat/rescan không thay thế filesystem snapshot nguyên tử.

## Kiểm thử thực tế

- CTest Release toàn repository: **8/8 pass**.
- Correctness chung: **9/9 nhóm test pass**, không skip khi có --common; 11 dataset × 4 phương pháp × 4 số luồng = **176 cấu hình ground truth**. Đây là cấu hình/subtest, không phải 176 hàm unittest.
- Nội dung test: ranh giới chunk, cùng size khác byte ở giữa, size khác, rỗng/singleton, Unicode/emoji/ký tự JSON, symlink/hardlink/FIFO, CLI sai, output alias, quyền đọc, UTF-8 lỗi, runtime giới hạn worker và thứ tự ổn định qua lặp lại.
- CTest với OMP_THREAD_LIMIT=2: **8/8 pass**.
- CTest Debug UBSan halt_on_error=1: **8/8 pass**.
- Build độc lập và CTest riêng của cả bốn phương pháp: **2/2 mỗi phương pháp**. Core test kiểm collision giả lập, EOF và snapshot/inventory thay đổi.
- Build tích hợp tạo đủ dedup_byte, dedup_full, dedup_multi, dedup_chunk. Test riêng cũ của multi_stage/chunk_based vẫn chạy trong CTest.

## Benchmark chung

Kết thúc UTC: `2026-12-09T05:39:02.218171+00:00`. Platform: `Linux-6.6.114.1-microsoft-standard-WSL2-x86_64-with-glibc2.39`; 18 CPU logic.
Compiler: `c++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`; OpenSSL: `OpenSSL 3.0.13 30 Jan 2024 (Library: OpenSSL 3.0.13 30 Jan 2024)`.
Seed `20261030`, cấu hình dataset `{'small_files': 1000, 'large_mib': 8}`. Release -O3 -DNDEBUG, OpenMP. Input ext4 WSL; executable/output ổ E Windows, chưa xác minh model ổ đĩa.
**1232 lượt đo và 176 warm-up** (4 phương pháp × 11 dataset × 4 mức luồng × 7 lượt). Tất cả JSON khớp ground truth. Chạy tuần tự, warm-cache, median wall-clock toàn subprocess gồm startup và hoàn tất JSON.
Speedup=T(1)/T(p), efficiency=speedup/p*100%; baseline riêng cho từng phương pháp. Không lấy tỷ số thời gian giữa hai thuật toán làm OpenMP speedup.

| Phương pháp | Dataset | 1 luồng ms | 2 luồng ms | 4 luồng ms | 8 luồng ms |
|---|---|---:|---:|---:|---:|
| byte_compare | d1_small | 1915.647 | 1930.673 | 1964.728 | 1895.196 |
| byte_compare | d2_large | 58.843 | 59.811 | 57.549 | 59.011 |
| byte_compare | d3_mixed | 51.885 | 53.295 | 61.473 | 66.309 |
| byte_compare | d4_ratio_0 | 152.539 | 153.699 | 152.664 | 152.441 |
| byte_compare | d4_ratio_20 | 123.073 | 121.903 | 120.962 | 121.331 |
| byte_compare | d4_ratio_50 | 102.733 | 102.638 | 103.218 | 104.014 |
| byte_compare | d4_ratio_80 | 74.597 | 71.356 | 72.431 | 67.381 |
| byte_compare | d5_equal_size | 64.036 | 64.030 | 65.079 | 64.550 |
| byte_compare | d6_same_ends | 47.666 | 46.808 | 47.753 | 50.086 |
| byte_compare | d7_edges | 49.347 | 51.333 | 51.372 | 53.332 |
| byte_compare | d8_links | 49.670 | 51.100 | 49.607 | 48.884 |
| full_hash | d1_small | 66.091 | 65.491 | 65.574 | 74.284 |
| full_hash | d2_large | 99.914 | 79.487 | 73.500 | 76.391 |
| full_hash | d3_mixed | 57.078 | 57.729 | 57.130 | 67.196 |
| full_hash | d4_ratio_0 | 54.139 | 55.267 | 58.734 | 66.529 |
| full_hash | d4_ratio_20 | 53.964 | 57.247 | 57.664 | 63.742 |
| full_hash | d4_ratio_50 | 54.997 | 55.963 | 58.516 | 67.131 |
| full_hash | d4_ratio_80 | 57.225 | 56.054 | 59.355 | 67.435 |
| full_hash | d5_equal_size | 58.154 | 58.649 | 58.716 | 65.158 |
| full_hash | d6_same_ends | 55.436 | 54.161 | 56.605 | 63.506 |
| full_hash | d7_edges | 51.478 | 53.230 | 56.954 | 59.952 |
| full_hash | d8_links | 50.602 | 52.625 | 54.951 | 59.822 |
| multi_stage | d1_small | 89.551 | 70.456 | 70.460 | 80.579 |
| multi_stage | d2_large | 103.963 | 86.806 | 85.209 | 92.089 |
| multi_stage | d3_mixed | 67.369 | 71.257 | 70.142 | 79.825 |
| multi_stage | d4_ratio_0 | 66.587 | 71.437 | 72.893 | 96.726 |
| multi_stage | d4_ratio_20 | 83.176 | 81.920 | 83.837 | 97.763 |
| multi_stage | d4_ratio_50 | 72.029 | 83.805 | 83.207 | 90.217 |
| multi_stage | d4_ratio_80 | 70.537 | 71.531 | 69.530 | 80.262 |
| multi_stage | d5_equal_size | 79.807 | 67.772 | 69.117 | 78.247 |
| multi_stage | d6_same_ends | 67.065 | 67.479 | 67.393 | 80.344 |
| multi_stage | d7_edges | 64.527 | 66.259 | 66.715 | 76.845 |
| multi_stage | d8_links | 63.919 | 64.631 | 66.946 | 85.703 |
| chunk_based | d1_small | 73.493 | 70.354 | 69.662 | 69.101 |
| chunk_based | d2_large | 99.146 | 75.298 | 70.608 | 75.233 |
| chunk_based | d3_mixed | 54.652 | 55.535 | 55.542 | 58.540 |
| chunk_based | d4_ratio_0 | 55.414 | 53.638 | 54.814 | 54.502 |
| chunk_based | d4_ratio_20 | 55.516 | 56.336 | 55.105 | 54.639 |
| chunk_based | d4_ratio_50 | 53.400 | 53.642 | 53.799 | 54.353 |
| chunk_based | d4_ratio_80 | 55.912 | 53.853 | 54.243 | 54.361 |
| chunk_based | d5_equal_size | 57.399 | 55.244 | 56.626 | 56.046 |
| chunk_based | d6_same_ends | 53.655 | 53.659 | 53.940 | 54.603 |
| chunk_based | d7_edges | 51.960 | 51.133 | 51.081 | 51.782 |
| chunk_based | d8_links | 50.403 | 52.538 | 51.534 | 51.480 |

### D2: worker thực tế và speedup ở 4 luồng

| Phương pháp | Worker thực tế tối đa | Speedup 4 | Efficiency 4 |
|---|---:|---:|---:|
| byte_compare | 1 | 1.022 | 25.56% |
| full_hash | 4 | 1.359 | 33.98% |
| multi_stage | 4 | 1.220 | 30.50% |
| chunk_based | 4 | 1.404 | 35.10% |

## Phân tích và giới hạn

Byte comparison dừng khi khác sớm, nhưng nhóm cùng size lớn có thể cần O(n²S) và chỉ một worker hữu ích. Full hashing đọc toàn bộ B byte ứng viên, có lợi khi nhiều file đủ lớn; verification hiện tuần tự. Multi-stage có thể tiết kiệm byte đọc khi lọc sớm, nhưng có thêm lượt đọc; chung đầu/cuối vẫn phải đọc giữa ở bước full hash. Chunk-based phù hợp ít file lớn có nhiều chunk; file <=1 MiB không có song song trong file.
Thời gian ngắn chịu ảnh hưởng startup, ghi JSON qua Windows và cache. Median không đủ chứng minh sự hơn kém ở workload khác. Xem min/max/stdev và metrics từng stage trong raw.csv; không cộng các median stage thành median total.
Byte/full dùng buffer cố định 64 KiB (verification hai buffer); bộ nhớ tăng theo danh sách file, worker và kết quả. Chunk cần thêm 32 byte/digest/chunk; multi-stage có thiết kế buffer riêng. Oracle Python dùng nội dung byte làm ground truth và có thể dùng nhiều RAM với dataset lớn, không phải thuật toán production.
Chưa benchmark cold-cache/file GiB/HDD, chưa kiểm thử macOS/32-bit, chưa có Windows native; dùng Linux/Ubuntu WSL. Chưa chạy ThreadSanitizer/Archer. RSS của byte/full/chunk lấy trước serialize, multi-stage chưa có cùng trường RSS; không so sánh các trường metrics khác định nghĩa như cùng một đại lượng.

## Bằng chứng và tái lập

Kết quả cục bộ: `results/comparison/validation_20261209_01` gồm log, manifest, completed.json; benchmark gồm metadata.json, raw.csv, summary.csv và JSON từng lượt. Các file này bị Git bỏ qua; bảng tổng hợp trong Markdown giữ lại cho review.

```bash
cmake -S . -B build-all -DCMAKE_BUILD_TYPE=Release
cmake --build build-all -j 4
ctest --test-dir build-all --output-on-failure
python3 tools/validate_all.py --output results/comparison/validation_new --ubsan --benchmark --repeats 7
python3 tools/report_all.py --result results/comparison/validation_new --output docs/completion_report.md
```

Output phải mới. Nếu có dataset chung ổn định, thêm --common datasets/common; nếu chưa có sẽ sinh tạm bằng script chung trong cùng phiên Linux và dọn sau khi xong.

## File thay đổi

CMakeLists.txt gốc; README.md; docs/README.md và báo cáo này. Trong methods/byte_compare và methods/full_hash: CMakeLists.txt, README.md, src/main.cpp và các module src/*.cpp/*.hpp, tests/core_test.cpp. Tools: test_correctness.py, benchmark.py, validate_all.py, report_all.py. Không sửa thuật toán multi_stage/chunk_based, không đổi schema v1.0, không stage build/binary/dataset/cache/raw benchmark.
