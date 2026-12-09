# Kết quả thực nghiệm

Số đo median do người dùng cung cấp cho bộ dữ liệu R1 được lưu trong
[báo cáo R1 Linux Kernel](comparison/r1_linux_kernel_median.md).

Mỗi thành viên quản lý JSON của từng lần chạy, CSV tổng hợp và biểu đồ benchmark
trong thư mục phương pháp của mình:

| Thành viên | Thư mục kết quả |
|---|---|
| Trí | `byte_compare/` |
| Tường | `full_hash/` |
| Tùng | `multi_stage/` |
| Tuấn | `chunk_based/` |

Trong mỗi phương pháp, nên chia tiếp theo dataset và ghi số luồng, lần chạy
vào tên JSON để tránh ghi đè kết quả. Ví dụ:

```text
results/multi_stage/
└── d1_small/
    ├── threads_1_run_01.json
    ├── threads_4_run_01.json
    ├── threads_4_run_02.json
    └── benchmark.csv
```

Truyền đường dẫn cụ thể qua `--output`; chương trình không tự động chọn
thư mục theo thành viên. Các thư mục dataset con được tạo khi triển khai
chức năng ghi output hoặc do người chạy tạo trước.

Các kết quả sinh ra được bỏ qua bởi Git; `.gitkeep` giữ lại cấu trúc thư mục.
Chỉ thêm kết quả cần báo cáo một cách có chủ đích sau khi kiểm tra tính đúng đắn
(dùng `git add -f <đường_dẫn>` cho file đang bị bỏ qua).

Tuân thủ Contract v1.0 và quy trình benchmark tại mục 3 và 6 của README gốc.
Đặt kết quả bên ngoài dataset đầu vào để không làm thay đổi dữ liệu được quét.
Đã có số đo thử của multi_stage; xem [báo cáo](../methods/multi_stage/benchmark_report.md).
Cả bốn phương pháp dùng cùng input trong datasets/common/<dataset>/, rồi ghi
kết quả vào thư mục phương pháp tương ứng bên trên.

