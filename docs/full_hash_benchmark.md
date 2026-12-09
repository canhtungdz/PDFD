# Full-File Hashing — báo cáo theo dataset chung

> Tài liệu lịch sử của bản Tường (PR #2). Phiên bản hiện hành dùng [full hashing từ four-methods](../methods/full_hash/README.md); các lệnh, metrics và số đo bên dưới thuộc bản cũ.

Ngày: **30/10/2026**. Thành viên: **Tường**, nhánh **vantuong**.
Bộ số đo được tạo trên base **f54142f**. Khi chuẩn bị tích hợp ngày 08/12/2026,
nhánh đã cập nhật main **97c4394**; số đo lịch sử không được ghi lại thành số đo mới.

Các số đo dưới đây thuộc ngày 30/10/2026. Kiểm tra lại ngày 25/11/2026 được
lưu riêng trong [bảng đối chiếu yêu cầu](full_hash_requirements.md); không phải
một lượt benchmark mới và không thay đổi số liệu trong bảng này.

## Cập nhật theo main mới

- Giữ nguyên thuật toán SHA-256/OpenMP và CLI/JSON Contract v1.0.
- Runner hiện hành dùng tools/generate_dataset.py và manifest chung, không sinh
  dataset riêng. Mặc định --root là datasets/common.
- Kiểm tra toàn bộ dữ liệu bằng oracle byte chung trước/sau đo; lưu manifest SHA-256.
- Kiểm tra CMake Release và hash executable trước benchmark; từ chối output đã tồn tại.
- Bổ sung test runner/manifest và cập nhật biểu đồ theo tên/quy mô D1–D8 mới.
- Dataset tại datasets/common đã được sinh và xác minh trên máy này.
- Số liệu riêng trước cập nhật main lưu ở [báo cáo lịch sử](full_hash_benchmark_legacy.md),
  dùng legacy_experiment.py để tái lập. Không trộn chúng với bộ chung.

## Kiểm chứng thực tế

| Hạng mục | Kết quả |
|---|---|
| Shared generator | Cả 9 test của tools/tests/test_generate_dataset.py đạt |
| Dataset canonical | Sinh 11 dataset, --verify thành công |
| Release Full Hashing | Cả 3 CTest target đạt |
| Unit | Vector SHA-256, streaming, collision cưỡng bức, metadata cũ |
| Contract | 7 test case; 32 lượt ma trận luồng/schedule và các edge case |
| Shared experiment | 3 test case: output/manifest, dữ liệu hỏng, cấu hình sai/Debug |
| CMake gốc sau cập nhật | Build thành công, gồm full_hash và multi_stage mới |
| Benchmark chung hoàn chỉnh | 616 lượt đo + 88 warm-up, tất cả đúng |
| Kiểm tra sau benchmark | Dữ liệu/manifest bất biến, verify chung thành công |

Thuật toán C++ không đổi từ bản đã kiểm tra AddressSanitizer/UndefinedBehaviorSanitizer
(cả 2 target đã đạt ở lần triển khai trước). Test runner mới chạy trong cấu hình
Release vì nó chủ động từ chối benchmark Debug.

## Môi trường và vị trí dữ liệu

Ubuntu 24.04 / WSL2, GCC 13.3, CMake 3.28.3, OpenSSL 3.0.13.
CPU hiển thị Intel Core i7-12700H, 20 logical CPU trong WSL.
Build Release, seed 20261030, warm-cache, chạy lần lượt.
Mỗi cấu hình: một warm-up rồi 7 lượt đo; báo median, min/max, stdev.

Bộ canonical là datasets/common theo README mới. Lượt đo trực tiếp trên
/mnt/d/Project/TTSS/datasets/common cho D1 1.000 file mất khoảng 18 giây
ở một thread; scan/hash/verify/stability đều chịu chi phí filesystem Windows
gắn vào WSL. Lượt này đã dừng, giữ tại results/full_hash/shared_main_f54142f
để chẩn đoán; **không có summary.csv và không được coi là benchmark đầy đủ**.

Bộ đo hoàn chỉnh dùng cp -a để sao nguyên suite chung sang ext4 Linux trong /tmp,
giữ regular files, hardlink và symlink. Executable và output cũng đặt trên ext4.
Manifest được cmp với bản canonical trước/sau; oracle byte kiểm tra bản sao
trước/sau. Sau khi hoàn tất mới chép artifact về workspace.

Vì vậy đây là **nội dung dataset chung**, không phải dataset tự thiết kế khác.
Đường dẫn/filesystem đo khác canonical; khi cả nhóm so sánh tốc độ, cả bốn
phương pháp vẫn phải dùng cùng môi trường và cách đặt input/executable/output.
Không so tốc độ này trực tiếp với kết quả multi_stage trên máy hoặc ổ khác.

Manifest SHA-256:

e8aca53de7070b0d31507e1c03e2c2f8ce53e4fe3b7d9399bca2d6fe6220da6f

Bộ kết quả: results/full_hash/shared_main_f54142f_native.
environment.json lưu vị trí đo thật, Release cache, source hashes, binary hash,
manifest hash, seed, generator settings, thời điểm bắt đầu/kết thúc và trạng thái
kiểm tra dữ liệu sau đo. Dữ liệu tạm /tmp có thể mất giữa các phiên WSL, nhưng
datasets/common ở workspace và script/manifest vẫn có để tái lập.

## Quy mô thực tế từ manifest chung

| Dataset | Regular paths | Tổng byte logic | Nhóm duplicate |
|---|---:|---:|---:|
| d1_small | 1000 | 4,096,000 | 200 |
| d2_large | 8 | 67,108,864 | 4 |
| d3_mixed | 64 | 10,518,544 | 9 |
| d4_ratio_0 | 200 | 819,200 | 0 |
| d4_ratio_20 | 200 | 819,200 | 40 |
| d4_ratio_50 | 200 | 819,200 | 100 |
| d4_ratio_80 | 200 | 819,200 | 40 |
| d5_equal_size | 64 | 8,388,608 | 0 |
| d6_same_ends | 14 | 2,752,512 | 2 |
| d7_edges | 8 | 53 | 3 |
| d8_links | 3 | 196,608 | 1 |

D4 có tỷ lệ bản sao dư 0/20/50/80%, chia cho tổng regular paths.
D8 giữ mỗi đường dẫn hardlink; tổng byte logic không biểu thị số byte vật lý
có thể giải phóng. Symlink không tính vào regular paths.

## Median toàn chương trình — dynamic

Đơn vị: **millisecond**. Speedup dùng baseline 1 thread của chính schedule dynamic.

| Dataset | 1 thread | 2 threads | 4 threads | 8 threads | Speedup ở 8 |
|---|---:|---:|---:|---:|---:|
| d1_small | 52,471 | 48,728 | 47,222 | 49,326 | 1,064× |
| d2_large | 51,335 | 33,052 | 24,287 | 21,285 | 2,412× |
| d3_mixed | 13,731 | 11,445 | 10,892 | 13,553 | 1,013× |
| d5_equal_size | 9,225 | 7,619 | 7,417 | 9,928 | 0,929× |
| d6_same_ends | 4,938 | 5,276 | 6,096 | 9,117 | 0,542× |

Bảng đủ static/dynamic và mọi dataset, min/max, standard deviation, efficiency
nằm trong [summary.csv](../results/full_hash/shared_main_f54142f_native/summary.csv).

D2 dynamic tăng tốc khoảng 2,412× ở 8 thread, efficiency khoảng 30,1%.
D3 dynamic tốt nhất trong các cấu hình đã đo ở 4 thread (khoảng 1,261×).
D1 có cải thiện nhỏ, khác bộ D1 riêng trước đây vì quy mô/nội dung thay đổi.
Không tuyên bố luôn đạt speedup này hoặc dynamic luôn thắng static.

Scan, verify và kiểm tra ổn định còn tuần tự; overhead OpenMP và tài nguyên
CPU/cache/I/O có thể giới hạn speedup. Đây là diễn giải theo thiết kế và stage
timings, chưa có profiler/hardware counters để quy chính xác từng nguyên nhân.
Các dataset nhỏ nhạy với tải nền; đây vẫn là số đo cục bộ của một phương pháp.

## Artifact

- [Manifest chung đã dùng](../results/full_hash/shared_main_f54142f_native/manifest.json)
- [Environment và provenance](../results/full_hash/shared_main_f54142f_native/environment.json)
- [Raw CSV](../results/full_hash/shared_main_f54142f_native/raw.csv)
- [Summary CSV](../results/full_hash/shared_main_f54142f_native/summary.csv)
- [Runtime](../results/full_hash/shared_main_f54142f_native/runtime.png)
- [Speedup](../results/full_hash/shared_main_f54142f_native/speedup.png)
- [Efficiency](../results/full_hash/shared_main_f54142f_native/efficiency.png)
- [Tỷ lệ trùng](../results/full_hash/shared_main_f54142f_native/duplicate_ratio.png)

Có đủ 704 JSON (616 đo + 88 warm-up), được lưu nguyên bản trong
[per_run_json.zip](../results/full_hash/shared_main_f54142f_native/per_run_json.zip)
để PR dễ review; xem [hướng dẫn giải nén](../results/full_hash/shared_main_f54142f_native/README.md).
Các JSON đã giải nén vẫn được giữ trên máy phát triển. Có kèm biểu đồ SVG.
Dataset và file sinh ra mặc định bị bỏ qua bởi Git. Khi tích hợp, bộ benchmark
chung hoàn chỉnh trong thư mục này được chọn để lưu cùng code; dataset nhị phân
và build/dependency vẫn không được commit. Các bộ lịch sử riêng chỉ lưu bảng,
biểu đồ và metadata cần dẫn nguồn; JSON từng lượt lịch sử còn ở máy.

## Tái lập

Chạy trực tiếp trên canonical suite:

~~~bash
python3 tools/generate_dataset.py --root datasets/common --verify
python3 methods/full_hash/tools/experiment.py \
  --exe build/full_hash/dedup_full --build-dir build/full_hash \
  --root datasets/common --output results/full_hash/shared_reproduce_01 --runs 7
~~~

Để tái lập cấu hình ext4, chạy trong Bash Ubuntu và chọn đường dẫn output mới:

~~~bash
task_bench_dir=$(mktemp -d /tmp/pdfd-full-hash-shared-XXXXXX)
cp -a datasets/common "$task_bench_dir/common"
cp build/full_hash/dedup_full "$task_bench_dir/dedup_full"
cmp datasets/common/manifest.json "$task_bench_dir/common/manifest.json" &&
python3 methods/full_hash/tools/experiment.py \
  --exe "$task_bench_dir/dedup_full" --build-dir build/full_hash \
  --root "$task_bench_dir/common" --output "$task_bench_dir/results" --runs 7 &&
cmp datasets/common/manifest.json "$task_bench_dir/results/manifest.json" &&
cp -a "$task_bench_dir/results" results/full_hash/shared_native_reproduce_01
~~~

Đo và chép kết quả trong cùng phiên shell để giữ artifact trước khi /tmp bị dọn.
Không đổi scale/seed cho riêng một thành viên khi so sánh chung.

Xem [hướng dẫn Full Hashing](full_hash.md) để build, test, review và vẽ biểu đồ.
Chưa đo peak RSS, cold-cache, I/O vật lý hoặc so SSD/HDD; chưa kiểm chứng native
Windows/macOS. Dataset bất biến vẫn là tiền điều kiện vì metadata checking
không thay thế filesystem snapshot.
