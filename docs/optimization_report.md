# Báo cáo cải tiến bốn phương pháp — 2026-12-09

> Dùng [báo cáo thực nghiệm R1 Linux Kernel](r1_improved_benchmark.md) làm
> nguồn số liệu chính cho báo cáo tổng kết và slide. Các bảng bên dưới
> được giữ làm tư liệu thực nghiệm lịch sử.

> Sau các phép đo trong báo cáo, CLI được bổ sung `--output -` và
> `tools/run_terminal.py` để xem thời gian mà không lưu kết quả. Số liệu bên
> dưới thuộc bản trước bổ sung stdout; không diễn giải là phép đo mới cho
> chế độ terminal. Dataset đầu vào vẫn cần tồn tại sẵn.
> [Báo cáo median R1](../results/comparison/r1_linux_kernel_median.md) ghi riêng
> kết quả chế độ terminal với một lượt làm nóng và bảy lượt đo mỗi cấu hình.

## Phạm vi

Baseline: commit `0d78f76bdb17f3b0d92563e32633cdd4a74a4397` được xuất bằng
`git archive`, build Release riêng trong thư mục kết quả. Các phép đo bên
dưới được chạy từ bản cải tiến trên working tree tại thời điểm thực nghiệm.
Thay đổi trong cả bốn method được thực hiện theo yêu cầu áp dụng cải tiến
cho cả bốn phương pháp; không thay thế hay merge phiên bản trên `main`.

## Những thay đổi đã thực hiện

1. **Byte Compare:** buffer dùng lại; khi thiếu bucket để chia việc, một team
   phục vụ bucket lớn từ 64 file. Các worker đọc lớp đại diện, một `single`
   cập nhật lớp sau barrier. Descriptor của file đang xét được dùng chung
   với `pread`. Atomic chọn đại diện khớp có chỉ số nhỏ nhất; không thêm hash.
2. **Full Hash:** file lớn được cấp việc trước; cấp việc theo lô cho file nhỏ;
   buffer/context riêng mỗi worker, reset giữa các file. Byte verification
   song song theo các nhóm độc lập, kết quả/counter/exception riêng theo nhóm.
3. **Multi-stage:** worker được giới hạn theo số nhiệm vụ; mỗi stage tính lại
   lượng byte cần đọc và chạy tuần tự nếu dưới 1 MiB. Context/buffer dùng lại
   theo worker. Digest toàn file được tái sử dụng cho vùng hoàn toàn giống
   ở stage sau; không tái sử dụng với vùng chỉ chồng lấn một phần. Có thêm
   `--sample-size`, mặc định 65536; metrics ghi đúng kích thước và byte đọc.
4. **Chunk-based:** một team xử lý toàn danh sách ứng viên; các file vẫn lần
   lượt, chunk trong file chạy song song. Buffer/context và dung lượng mảng
   chunk được tái sử dụng. Tổng hợp digest đúng chỉ số sau barrier. Xác minh
   song song giữa nhóm độc lập. Worker hash và verification được báo riêng.
   Thêm executable thực nghiệm riêng `dedup_chunk_hybrid`: file có tối đa một
   chunk được hash song song theo file, file lớn theo chunk; không lồng team.
   Fingerprint và byte verification giữ nguyên, JSON thêm `variant: hybrid`.
5. **Chung:** ngưỡng tổng dung lượng ứng viên 1 MiB giúp tránh nhiều worker
   ở các công việc nhỏ trong Full Hash, Byte Compare và verification Full/Chunk.
   Đây là heuristic cố định, không phải kết luận cấu hình tối ưu mọi workload.
6. **Thực nghiệm:** thêm `experiment_optimizations.py`,
   `plot_optimizations.py` và hướng dẫn chạy. Bản trước/sau/các cấu hình được
   đo xen kẽ với thứ tự xáo trộn có seed, kiểm tra ground truth ở mọi lượt.
   `.gitignore` chặn cả thư mục `baseline-source`, vì bản xuất có các quy tắc
   ignore con có thể làm lộ README/.gitkeep vào danh sách untracked.

Executable Chunk-based chính giữ song song theo chunk để bảo toàn đối tượng
so sánh. Hybrid là scenario riêng, không gộp vào scaling của bản chính. Việc
đổi chunk size và kích thước mẫu cũng được thực nghiệm như các cấu hình riêng.

## Tính đúng đắn và quản lý tài nguyên

- Fingerprint giữ nguyên domain, BE64 metadata và thứ tự digest chunk.
  SHA-256 vẫn dùng OpenSSL EVP; Full Hash vẫn băm toàn bộ file.
- Hash equality chỉ tạo ứng viên. Byte verification vẫn tách đầy đủ các lớp
  nội dung kể cả khi cố ý đưa file khác nội dung vào cùng bucket.
- Không thay đổi trường bắt buộc JSON Contract v1.0. `threads` là số yêu cầu,
  không được ghi thành số worker tự chọn. Chunk có thêm
  `verify_threads_actual`; `threads_actual_max` giữ nghĩa worker hash.
- Snapshot, kiểm tra đọc, output safety và rescan dataset vẫn giữ. Digest
  cache tồn tại trong một lần detect; không tái sử dụng qua các lần chạy.
  Dataset vẫn phải bất biến; stat/rescan không tạo snapshot nguyên tử.
- Worker ghi ô digest/counter/exception riêng; class/map cập nhật sau barrier
  hoặc trong `single`. Exception trong team được bắt và rethrow sau region.
  Không có exception được phép vượt ra khỏi structured block OpenMP.
- Reader RAII đóng descriptor; buffer/context riêng mỗi worker; chunk chỉ
  giữ mảng digest của một file tại một thời điểm, không nạp toàn bộ nội dung
  file vào RAM. Các mảng phụ và cache có kích thước tuyến tính theo số file.
- Đã rà soát quyền sở hữu và barrier bằng đọc mã và kiểm thử lặp/giới hạn
  worker. Chưa chạy ThreadSanitizer; UBSan không chứng minh không có data race.

## Kiểm thử đã chạy

Bằng chứng của bốn method chính: `results/comparison/optimization_20261209/validation-final/`.
Sau khi thêm hybrid, kiểm tra lại tại `validation-hybrid/`; phần kiểm tra CMake
và test độc lập của bản cuối nằm trong `validation-final-all/`, log tổng hợp
`final-checks.log`.

| Kiểm tra | Kết quả |
|---|---|
| Build tích hợp Release + CTest, gồm hybrid | 9/9 đạt |
| Correctness chung | 10 nhóm test đạt, không skip; bao gồm 176 cấu hình ground truth trên 11 dataset |
| OpenMP thread limit 2 + CTest, gồm hybrid | 9/9 đạt |
| Build độc lập Byte Compare | 2/2 đạt |
| Build độc lập Full Hash | 2/2 đạt |
| Build độc lập Multi-stage | 2/2 đạt |
| Build độc lập Chunk-based, gồm hybrid | 3/3 đạt |
| Debug + UBSan, halt_on_error=1, gồm hybrid | 9/9 đạt |
| CTest bản gốc dùng làm baseline | 8/8 đạt |
| Script: archive output trong dataset | Bị từ chối, input được giữ nguyên |
| Script: output đã tồn tại | Bị từ chối, không ghi đè |
| Hybrid contract chung với manifest | 10 nhóm test đạt, không skip |
| Hybrid: 11 dataset × 3 chunk size × 4 số luồng | 132/132 cấu hình đạt |

Ca mới kiểm tra bucket lớn, nhiều lớp nội dung, verification nhiều nhóm,
byte counters, lỗi snapshot từ worker, lặp kết quả, các runtime thread limit
1/2/8 và các kích thước mẫu hợp lệ/không hợp lệ. Các test cũ tiếp tục kiểm tra
fingerprint với Python, chunk boundaries, lỗi quyền đọc, Unicode, symlink,
hardlink, FIFO, output safety và thay đổi inventory.

Hybrid có CTest riêng dùng bộ test và probe nằm trong chính thư mục phương
pháp; không thêm phụ thuộc runtime/build vào method khác. `test_hybrid.py`
kiểm tra ground truth đầy đủ và ba chunk size, bằng chứng ở `hybrid-correctness/`.

### Kiểm chứng sau khi tích hợp main vào nhánh PR #3

Commit `bd7a023` giải quyết xung đột ở README. Trên Ubuntu WSL, build
Release đạt **9/9** CTest, correctness đạt **11/11** nhóm test với 11
dataset trên ext4 và CTest với giới hạn OpenMP 2 đạt **9/9**. Bốn build độc
lập đều đạt CTest, lần lượt **2/2, 2/2, 2/2, 3/3**; lượt Debug với UBSan
đạt **9/9**. Nhật ký cục bộ nằm tại
`results/comparison/pr3_merge_ext4_20261209/`. Lần kiểm chứng này chỉ
kiểm tra build và tính đúng đắn.

## Thực nghiệm trước/sau và quét tham số

Bằng chứng: `results/comparison/optimization_20261209/measurements/`.
Lệnh tái lập và cách đọc CSV: [hướng dẫn thực nghiệm](optimization_experiments.md).

Lượt đầy đủ: 11 dataset × 4 số luồng (1/2/4/8), baseline và bản cải tiến
cho cả bốn method; thêm ba kích thước chunk (256 KiB/1 MiB/4 MiB) và ba kích
thước mẫu (4/16/64 KiB). Tổng 616 cấu hình, mỗi cấu hình 1 warmup + 7 lượt
đo: **4.312 mẫu đo + 616 warmup**. Mọi lượt khớp ground truth.

Lượt đối chứng `native-measurements`: cùng SHA-256 binary của cả hai phiên
bản, cùng seed và inventory/ground truth được tái tạo; chọn D1, D2 và D6.
Executable/input/output đều trên ext4 Linux, sau đo mới lưu kết quả về E.
Tổng **1.176 mẫu đo + 168 warmup** cho 168 cấu hình, mọi lượt đều đúng.
Không build lại binary nên vị trí lưu trữ là biến thay đổi có chủ đích.

Lượt đầy đủ mới nhất `native-hybrid-measurements`: cả 11 dataset trên ext4,
thêm scenario hybrid, tổng **4.620 mẫu đo + 660 warmup** cho 660 cấu hình.
Mọi lượt khớp ground truth. Các executable chính có cùng SHA-256 với hai
lượt trước; hybrid được ghi SHA-256 riêng. Tổng ba lượt: **10.108 mẫu đo và
1.444 warmup**. Các kết quả cũ được giữ nguyên, không ghi đè.

Đã tính lại median/min/max/stdev từ raw CSV cho mọi cấu hình, kiểm tra số JSON
và mẫu đo, SHA-256 executable và toàn bộ nguồn C++/header so với working tree.
Hai lượt dùng cùng binary. Xem `audit.json` ở thư mục cha của các lượt đo.
Script thực nghiệm đúng lúc chạy được lưu thành `experiment_script.py`;
nguồn script hiện tại có thêm kiểm tra an toàn archive output ngoài dataset.

Hai bản dùng cùng dataset sinh trong filesystem Linux tạm của Ubuntu WSL.
Executable/output ở ổ Windows E qua `/mnt/e`; metadata ghi filesystem thực tế,
CPU, compiler, OpenSSL, biến OpenMP, CMake cache và SHA-256 executable. Đây là
warm-cache benchmark, thời gian toàn subprocess, gồm startup và ghi output.
Không áp CPU affinity và chưa xác minh model ổ đĩa. Không suy từ số liệu này
ra hiệu năng cold-cache, máy khác hoặc dữ liệu production.

### Executable/output trên Windows E, input trên Linux

| Method | Dataset | Threads | Before (ms) | After (ms) | Before / after | After T1 / Tp |
|---|---|---:|---:|---:|---:|---:|
| byte_compare | d1_small | 4 | 1955.355 | 344.684 | 5.673 | 3.919 |
| byte_compare | d2_large | 4 | 64.220 | 65.425 | 0.982 | 0.849 |
| byte_compare | d3_mixed | 4 | 54.930 | 55.572 | 0.988 | 0.874 |
| byte_compare | d4_ratio_0 | 4 | 157.179 | 113.047 | 1.390 | 1.012 |
| byte_compare | d4_ratio_20 | 4 | 131.244 | 101.813 | 1.289 | 0.953 |
| byte_compare | d4_ratio_50 | 4 | 107.689 | 89.559 | 1.202 | 0.993 |
| byte_compare | d4_ratio_80 | 4 | 80.760 | 71.702 | 1.126 | 1.002 |
| byte_compare | d5_equal_size | 4 | 99.137 | 92.455 | 1.072 | 0.827 |
| byte_compare | d6_same_ends | 4 | 38.492 | 39.104 | 0.984 | 1.126 |
| byte_compare | d7_edges | 4 | 65.946 | 58.766 | 1.122 | 1.955 |
| byte_compare | d8_links | 4 | 44.521 | 43.333 | 1.027 | 1.166 |
| full_hash | d1_small | 4 | 70.894 | 68.593 | 1.034 | 0.969 |
| full_hash | d2_large | 4 | 75.017 | 72.758 | 1.031 | 1.362 |
| full_hash | d3_mixed | 4 | 56.355 | 59.148 | 0.953 | 0.985 |
| full_hash | d4_ratio_0 | 4 | 57.497 | 49.837 | 1.154 | 1.057 |
| full_hash | d4_ratio_20 | 4 | 59.156 | 53.820 | 1.099 | 0.977 |
| full_hash | d4_ratio_50 | 4 | 61.080 | 55.997 | 1.091 | 1.162 |
| full_hash | d4_ratio_80 | 4 | 65.626 | 57.422 | 1.143 | 0.977 |
| full_hash | d5_equal_size | 4 | 60.311 | 59.929 | 1.006 | 0.992 |
| full_hash | d6_same_ends | 4 | 57.880 | 57.190 | 1.012 | 0.921 |
| full_hash | d7_edges | 4 | 60.338 | 55.616 | 1.085 | 0.862 |
| full_hash | d8_links | 4 | 57.598 | 56.989 | 1.011 | 1.043 |
| multi_stage | d1_small | 4 | 78.336 | 79.815 | 0.981 | 0.974 |
| multi_stage | d2_large | 4 | 82.812 | 79.841 | 1.037 | 1.398 |
| multi_stage | d3_mixed | 4 | 67.586 | 65.235 | 1.036 | 0.855 |
| multi_stage | d4_ratio_0 | 4 | 72.230 | 72.938 | 0.990 | 0.904 |
| multi_stage | d4_ratio_20 | 4 | 80.039 | 78.893 | 1.015 | 0.839 |
| multi_stage | d4_ratio_50 | 4 | 74.232 | 73.873 | 1.005 | 0.896 |
| multi_stage | d4_ratio_80 | 4 | 68.649 | 65.284 | 1.052 | 1.163 |
| multi_stage | d5_equal_size | 4 | 74.800 | 79.794 | 0.937 | 0.831 |
| multi_stage | d6_same_ends | 4 | 75.212 | 63.547 | 1.184 | 1.148 |
| multi_stage | d7_edges | 4 | 77.941 | 87.585 | 0.890 | 0.706 |
| multi_stage | d8_links | 4 | 64.764 | 62.383 | 1.038 | 0.967 |
| chunk_based | d1_small | 4 | 64.935 | 67.930 | 0.956 | 0.925 |
| chunk_based | d2_large | 4 | 73.678 | 74.895 | 0.984 | 1.362 |
| chunk_based | d3_mixed | 4 | 53.365 | 57.969 | 0.921 | 0.919 |
| chunk_based | d4_ratio_0 | 4 | 52.883 | 49.254 | 1.074 | 0.974 |
| chunk_based | d4_ratio_20 | 4 | 49.570 | 51.115 | 0.970 | 1.007 |
| chunk_based | d4_ratio_50 | 4 | 53.228 | 55.053 | 0.967 | 0.944 |
| chunk_based | d4_ratio_80 | 4 | 63.333 | 58.077 | 1.091 | 0.859 |
| chunk_based | d5_equal_size | 4 | 63.966 | 61.329 | 1.043 | 1.085 |
| chunk_based | d6_same_ends | 4 | 54.120 | 54.942 | 0.985 | 0.926 |
| chunk_based | d7_edges | 4 | 50.270 | 51.244 | 0.981 | 0.891 |
| chunk_based | d8_links | 4 | 51.218 | 49.082 | 1.044 | 1.130 |

### Executable, input và output trên Linux ext4 — lượt đầy đủ mới nhất

`native-hybrid-measurements`: cả 11 dataset; bảng dưới là các executable chính.

| Method | Dataset | Threads | Before (ms) | After (ms) | Before / after | After T1 / Tp |
|---|---|---:|---:|---:|---:|---:|
| byte_compare | d1_small | 4 | 1967.754 | 297.931 | 6.605 | 3.963 |
| byte_compare | d2_large | 4 | 10.568 | 11.014 | 0.960 | 1.029 |
| byte_compare | d3_mixed | 4 | 2.750 | 3.034 | 0.906 | 1.058 |
| byte_compare | d4_ratio_0 | 4 | 104.837 | 65.257 | 1.607 | 0.969 |
| byte_compare | d4_ratio_20 | 4 | 72.372 | 44.689 | 1.619 | 1.052 |
| byte_compare | d4_ratio_50 | 4 | 61.300 | 34.242 | 1.790 | 0.926 |
| byte_compare | d4_ratio_80 | 4 | 22.881 | 14.624 | 1.565 | 1.104 |
| byte_compare | d5_equal_size | 4 | 20.503 | 8.436 | 2.430 | 2.259 |
| byte_compare | d6_same_ends | 4 | 2.600 | 2.404 | 1.081 | 1.240 |
| byte_compare | d7_edges | 4 | 2.449 | 1.493 | 1.640 | 1.076 |
| byte_compare | d8_links | 4 | 1.482 | 1.742 | 0.850 | 0.831 |
| full_hash | d1_small | 4 | 18.044 | 17.607 | 1.025 | 1.108 |
| full_hash | d2_large | 4 | 24.950 | 21.186 | 1.178 | 2.558 |
| full_hash | d3_mixed | 4 | 8.749 | 8.610 | 1.016 | 1.217 |
| full_hash | d4_ratio_0 | 4 | 7.663 | 5.245 | 1.461 | 1.107 |
| full_hash | d4_ratio_20 | 4 | 7.622 | 5.219 | 1.460 | 1.042 |
| full_hash | d4_ratio_50 | 4 | 8.267 | 6.299 | 1.312 | 0.850 |
| full_hash | d4_ratio_80 | 4 | 9.796 | 6.270 | 1.562 | 1.030 |
| full_hash | d5_equal_size | 4 | 7.983 | 8.072 | 0.989 | 1.136 |
| full_hash | d6_same_ends | 4 | 5.870 | 6.254 | 0.939 | 0.752 |
| full_hash | d7_edges | 4 | 5.815 | 2.866 | 2.029 | 0.950 |
| full_hash | d8_links | 4 | 4.836 | 2.889 | 1.674 | 0.910 |
| multi_stage | d1_small | 4 | 16.577 | 14.518 | 1.142 | 1.329 |
| multi_stage | d2_large | 4 | 17.748 | 16.379 | 1.084 | 3.266 |
| multi_stage | d3_mixed | 4 | 5.928 | 6.219 | 0.953 | 0.723 |
| multi_stage | d4_ratio_0 | 4 | 6.992 | 4.997 | 1.399 | 0.950 |
| multi_stage | d4_ratio_20 | 4 | 6.927 | 5.451 | 1.271 | 0.928 |
| multi_stage | d4_ratio_50 | 4 | 8.079 | 5.606 | 1.441 | 0.950 |
| multi_stage | d4_ratio_80 | 4 | 7.054 | 5.454 | 1.293 | 1.059 |
| multi_stage | d5_equal_size | 4 | 5.810 | 6.049 | 0.961 | 0.988 |
| multi_stage | d6_same_ends | 4 | 6.411 | 5.365 | 1.195 | 1.072 |
| multi_stage | d7_edges | 4 | 5.428 | 3.372 | 1.609 | 0.766 |
| multi_stage | d8_links | 4 | 5.588 | 3.221 | 1.735 | 1.071 |
| chunk_based | d1_small | 4 | 21.433 | 19.850 | 1.080 | 1.013 |
| chunk_based | d2_large | 4 | 25.922 | 20.436 | 1.268 | 2.798 |
| chunk_based | d3_mixed | 4 | 10.923 | 11.270 | 0.969 | 1.022 |
| chunk_based | d4_ratio_0 | 4 | 6.196 | 5.711 | 1.085 | 1.218 |
| chunk_based | d4_ratio_20 | 4 | 6.998 | 6.141 | 1.140 | 1.090 |
| chunk_based | d4_ratio_50 | 4 | 7.452 | 6.752 | 1.104 | 0.980 |
| chunk_based | d4_ratio_80 | 4 | 7.080 | 6.532 | 1.084 | 1.077 |
| chunk_based | d5_equal_size | 4 | 9.560 | 8.589 | 1.113 | 0.993 |
| chunk_based | d6_same_ends | 4 | 4.493 | 5.003 | 0.898 | 0.899 |
| chunk_based | d7_edges | 4 | 2.603 | 2.685 | 0.969 | 1.085 |
| chunk_based | d8_links | 4 | 3.230 | 3.580 | 0.902 | 0.976 |

### Hybrid so với Chunk-based chính — cùng lượt đo mới nhất

| Dataset | Threads | Default (ms) | Hybrid (ms) | Default / hybrid |
|---|---:|---:|---:|
| d1_small | 1 | 20.113 | 19.379 | 1.038 |
| d1_small | 2 | 18.499 | 17.259 | 1.072 |
| d1_small | 4 | 19.850 | 20.805 | 0.954 |
| d1_small | 8 | 25.200 | 24.631 | 1.023 |
| d2_large | 1 | 57.184 | 58.442 | 0.978 |
| d2_large | 2 | 32.647 | 32.567 | 1.002 |
| d2_large | 4 | 20.436 | 22.854 | 0.894 |
| d2_large | 8 | 20.859 | 21.226 | 0.983 |

`Trước / sau` so cùng số luồng. `T1 / Tp` dùng bản cải tiến ở cả tử và mẫu.
Trong bảng hybrid, `Default / hybrid > 1` nghĩa là hybrid nhanh hơn bản chính.
Chênh lệch nhỏ có thể là nhiễu; min/max/stdev của từng cấu hình có trong
`summary.csv`, từng lượt và stage metrics trong `raw.csv`. Không cộng các
median stage thành một median toàn chương trình.

### Đánh giá

- **Byte Compare:** D1 ở 4 luồng giảm từ 1.955,355 xuống 344,684 ms trong
  điều kiện E, nhanh hơn 5,67 lần so với bản cũ ở cùng số luồng. Trên ext4,
  ở lượt đầy đủ mới nhất giảm từ 1.967,754 xuống 297,931 ms, nhanh hơn 6,60 lần. Bản cũ chỉ dùng một
  worker cho bucket này; bản mới chia được việc bên trong bucket.
- **Full Hash:** trên ext4/D2/4 luồng, giảm từ 24,950 xuống 21,186 ms,
  khoảng 15,09%. D1 giảm khoảng 2,42%. Bản mới không nhanh hơn ở mọi
  cấu hình; chi phí scan/khởi động và lượng việc thực tế vẫn có ảnh hưởng.
- **Multi-stage:** trên ext4/D2/4 luồng giảm khoảng 7,71%; trên D6 giảm
  khoảng 16,32%. Cache vùng toàn file giúp tránh đọc lại file nhỏ ở các stage
  sau, nhưng không bảo đảm toàn chương trình nhanh hơn trên mọi dataset.
- **Chunk-based:** trên ext4/D2/4 luồng giảm từ 25,922 xuống 20,436 ms,
  khoảng 21,16%. D1 cải thiện khoảng 7,38% ở 4 luồng và có cấu hình chậm hơn;
  file nhỏ vẫn chỉ có một chunk, chưa có song song theo file.
- Trên ext4, D2/4 luồng của **Byte Compare** chậm hơn khoảng 4,22%
  (10,568 → 11,014 ms). Bucket chỉ có 8 file nên chưa vượt ngưỡng 64 file
  của nhánh so sánh song song bên trong; vẫn dùng một worker hữu ích.
- Trong lượt đầy đủ với executable/output trên E, median bản mới nhỏ hơn
  bản cũ ở 32/44 cấu hình Byte Compare, 35/44 Full Hash, 28/44 Multi-stage,
  22/44 Chunk-based. Đây là đếm dấu chênh lệch median, không phải số cải thiện
  có ý nghĩa thống kê. Có cấu hình median chậm hơn đáng kể, ví dụ Byte/D7/1
  khoảng 25,68% và Multi/D3/8 khoảng 13,51%; chưa xác định nguyên nhân bằng
  profiling. Không loại bỏ các cấu hình này khỏi CSV/báo cáo.
- Trên ext4, Byte/D1 có `T1/T4` khoảng 3,96 ở lượt cuối và 4,27 ở đối chứng
  ban đầu. Không diễn giải thành hiệu suất OpenMP thuần: nhánh nhiều worker còn dùng lại descriptor file
  hiện tại trong suốt vòng so sánh, trong khi nhánh một worker vẫn dùng hàm
  so sánh cặp. Tỷ số này gộp chi phí triển khai, I/O và nhiễu phép đo.
- **Hybrid:** D1/2 luồng giảm từ 18,499 ms của bản chính xuống 17,259 ms,
  khoảng 6,70%. D1/4 luồng lại tăng từ 19,850 lên 20,805 ms, khoảng 4,81%;
  D2/4 luồng tăng từ 20,436 lên 22,854 ms, khoảng 11,83%. Vì chưa thắng ổn
  định, hybrid được giữ như biến thể riêng, không thay thế mặc định. Những
  chênh lệch nhỏ vẫn cần đo lại và profiling trước khi kết luận nguyên nhân.
- Quét tham số cho thấy chunk 4 MiB có ít nhiệm vụ hơn trên D2 nên tăng luồng
  sớm hết việc; 256 KiB/1 MiB chia được nhiều việc hơn. Kích thước mẫu tốt
  phụ thuộc dữ liệu. Không đổi mặc định chỉ dựa vào một dataset/một lần đo;
  nên chạy lại với seed khác và dữ liệu thực của người dùng.

Đối chứng ext4 cho thấy vị trí executable/output ảnh hưởng lớn đến thời gian
toàn process trên máy này. Đây là kết quả của hai lượt riêng với cùng binary
và inventory, không phải phép đo riêng chi phí filesystem hay bằng chứng
ổ đĩa vật lý là nút thắt. Bảng trước/sau trong mỗi điều kiện mới là phép so
sánh trực tiếp về thay đổi mã nguồn.

### Những vấn đề được phát hiện và sửa trong quá trình

- Sau khi song song hóa verification, worker xác minh có thể vượt số chunk
  tối đa. Gộp số này vào metric worker hash làm sai nghĩa cũ và khiến hai ca
  contract thất bại. Đã tách `verify_threads_actual`; toàn bộ test sau đó đạt.
- `.gitignore` con trong baseline xuất bằng archive làm xuất hiện một số
  README/.gitkeep sinh tự động trong danh sách untracked. Đã ignore chính
  thư mục `baseline-source`, kiểm tra lại không còn file kết quả bị lộ.
- Khi hỗ trợ output Linux tạm rồi archive về đường dẫn yêu cầu, cần kiểm tra
  cả đường dẫn archive nằm ngoài input. Đã thêm guard và kiểm thử với file
  sentinel để xác nhận không sửa dataset hay ghi đè output cũ.

Biểu đồ mới nhất đã sinh PNG/SVG và kiểm tra hình ảnh:
[trước/sau và hybrid trên ext4](../results/comparison/optimization_20261209/native-hybrid-charts/before_after.png),
[quét tham số trên ext4](../results/comparison/optimization_20261209/native-hybrid-charts/parameter_sweep.png).
Bộ biểu đồ tương ứng cho điều kiện E nằm trong `charts/` cùng thư mục thực nghiệm.

## Kết quả R1 Linux Kernel

Bộ R1 chứa **63.125 file thường** từ hai cây mã nguồn Linux 2.6.33 và
2.6.33.1, tổng cộng **739.261.939 byte**. Lượt do người dùng cung cấp gồm
16 cấu hình của bốn phương pháp chính với 1, 2, 4 và 8 luồng.

- **Multi-stage** có median thấp nhất tại 8 luồng, **0,817639 giây**, nhanh
  gấp **2,64 lần** so với chính nó ở 1 luồng.
- **Byte Compare** có median thấp nhất ở 1, 2 và 4 luồng. Tăng từ 4 lên
  8 luồng chỉ giảm khoảng **17 ms** trong lượt đo này.
- **Full Hash** giảm từ **1,897081** xuống **1,016491 giây**. **Chunk-based**
  giảm từ **1,859828** xuống **1,634443 giây**. File lớn nhất của R1 dưới
  chunk mặc định 1 MiB nên bước băm trong từng file chỉ có một chunk để xử lý.

Xem [bảng 16 median](../results/comparison/r1_linux_kernel_median.md).
Nhãn `ok` xác nhận lệnh thành công và JSON hợp lệ. Số đo R1 này chưa đối
chiếu các nhóm trùng với ground truth của gói và chưa có số baseline R1
trong bảng để kết luận mức cải thiện trước/sau.

## Tự thực nghiệm

Mở Ubuntu từ PowerShell bằng `wsl -d Ubuntu`, rồi làm theo
[hướng dẫn từng bước](optimization_experiments.md). Script mặc định không
ghi đè output cũ; dùng một thư mục mới cho mỗi lần chạy. Tất cả nguồn xuất,
build, dataset và số đo thô được giữ ngoài danh sách file cần commit.
Không có cam kết thời gian giảm đơn điệu khi tăng số luồng.
