# Số đo thử Multi-Stage Hashing

> Số đo lịch sử trên macOS. Cải tiến mã nguồn và thực nghiệm WSL ngày
> 2026-12-09 được ghi trong [báo cáo cải tiến](../../docs/optimization_report.md).

Đây là kết quả thực đo trên máy phát triển, dùng dataset nhỏ để xác nhận toàn bộ
quy trình chạy và phân tích sơ bộ. Chưa phải bảng benchmark chính thức trên Linux.

## Môi trường và quy trình

- Bắt đầu: `2026-10-30T10:56:55.617196+00:00`.
- Hệ điều hành/kiến trúc: `macOS-15.8.2-arm64-arm-64bit`; 8 CPU logic.
- Compiler: Homebrew GCC 15.2.0; CMake 4.4.5; build Release (`-O3 -DNDEBUG`).
- OpenMP được CMake phát hiện ở mức 4.5; OpenSSL Crypto 3.6.3.
- Checksum SHA-256 executable: `4c94dbdb5617af66cd41bad98f35e36b6d895c5cbf404f1129d3c424334404a2`.
- Seed: `20261030`; 11 dataset bao phủ D1–D8, tổng 1.961 đường dẫn file thường, 96.337.989 byte logic.
- Các cấu hình 1/2/4/8 luồng chạy lần lượt. Mỗi cấu hình có 1 lượt warm-up và 7 lượt đo.
- 44 cấu hình, 308 lượt đo và 44 warm-up đều khớp ground truth; dữ liệu được kiểm tra trước/sau benchmark.
- Thời gian ngoài process gồm khởi chạy, quét, xử lý và ghi xong JSON. Dùng median để tính speedup/efficiency.
- Model/loại ổ đĩa, model CPU và RAM chưa được đo trong phiên này; cần bổ sung khi làm báo cáo chính thức.

## Kết quả

| Dataset | File | MiB logic | 1 luồng (ms) | 2 luồng (ms) | 4 luồng (ms) | 8 luồng (ms) | Speedup 4 luồng |
|---|---:|---:|---:|---:|---:|---:|---:|
| d1_small | 1000 | 3.906 | 65.493 | 51.727 | 47.513 | 52.983 | 1.378× |
| d2_large | 8 | 64.000 | 55.240 | 38.984 | 32.870 | 38.669 | 1.681× |
| d3_mixed | 64 | 10.031 | 20.683 | 22.624 | 23.126 | 28.427 | 0.894× |
| d4_ratio_0 | 200 | 0.781 | 25.167 | 21.593 | 25.153 | 28.520 | 1.001× |
| d4_ratio_20 | 200 | 0.781 | 26.763 | 26.893 | 26.966 | 33.321 | 0.992× |
| d4_ratio_50 | 200 | 0.781 | 29.321 | 31.307 | 27.949 | 34.589 | 1.049× |
| d4_ratio_80 | 200 | 0.781 | 30.646 | 32.221 | 28.918 | 35.435 | 1.060× |
| d5_equal_size | 64 | 8.000 | 18.992 | 19.515 | 23.797 | 25.820 | 0.798× |
| d6_same_ends | 14 | 2.625 | 18.633 | 20.241 | 20.927 | 27.894 | 0.890× |
| d7_edges | 8 | 0.000 | 16.181 | 17.396 | 20.700 | 24.607 | 0.782× |
| d8_links | 3 | 0.188 | 15.796 | 18.031 | 20.357 | 19.818 | 0.776× |

## Quan sát

- D1 có 1.000 file × 4 KiB, D2 có 8 file × 8 MiB. D4 dùng số bản sao dư / tổng đường dẫn làm tỷ lệ trùng.
- Trên lượt đo này, D1 và D2 có lợi ở 4 luồng; 8 luồng không cải thiện thêm. Đây là quan sát của cấu hình này, không phải kết luận chung cho mọi máy.
- D5 loại được file sau bước đầu; D6 có cùng đầu/cuối nên phải đọc toàn file để loại phần giữa khác nhau.
- Với dataset nhỏ, overhead khởi chạy process, metadata, OpenMP và gom nhóm chiếm tỷ trọng lớn; tăng số luồng có thể làm chậm.
- Xác minh các file trong cùng một bucket vẫn tuần tự, tạo giới hạn khi có nhóm bản sao lớn.

D6 trong lượt 1 luồng có số file còn lại sau từng giai đoạn:

| Giai đoạn | File đầu vào | File còn lại | Byte đọc |
|---|---:|---:|---:|
| size | 14 | 14 | 0 |
| first_64k | 14 | 14 | 917504 |
| last_64k | 14 | 14 | 917504 |
| full_sha256 | 14 | 4 | 2752512 |
| verify_bytes | 4 | 4 | 786432 |

## Tái lập và dữ liệu gốc

Kiểm chứng bổ sung: 22 test Contract và test lõi đều qua với GCC Release;
cũng qua với Apple Clang 17, OpenMP libomp và AddressSanitizer/UndefinedBehaviorSanitizer.
Build tích hợp từ CMake gốc của repo thành công. Chưa chạy thực tế trên Linux.

Xem các lệnh đầy đủ trong [note.md](note.md). Dùng cùng seed và các kích thước
mặc định để tạo lại dataset; thời gian có thể khác giữa các lần chạy.
Dataset dùng trong các số đo trên đã được chuyển nguyên vẹn từ
`datasets/multi_stage/` sang `datasets/common/`. Metadata của lượt đo cũ vẫn
giữ đường dẫn tại thời điểm chạy; nội dung file và manifest không thay đổi.

- [CSV tổng hợp](../../results/multi_stage/local_20261030/summary.csv)
- [CSV từng lượt đo](../../results/multi_stage/local_20261030/raw.csv)
- [Metadata máy/build](../../results/multi_stage/local_20261030/metadata.json)
- [Manifest dataset và ground truth](../../datasets/common/manifest.json)

Các file dữ liệu gốc nằm trong thư mục bị Git bỏ qua. Báo cáo này giữ lại số đo
tổng hợp; nếu chia sẻ dữ liệu gốc với nhóm, cần chọn thêm các file cần thiết.
Thư mục discarded_overlap_20261030 là lượt thử bị loại vì chồng thời gian
với tiến trình correctness; không dùng số đo trong đó.
