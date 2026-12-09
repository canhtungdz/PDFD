# Kiểm chứng tích hợp bốn phương pháp — 09/12/2026

Merge `feat/complete-four-methods` (`0d78f76`) vào `main` sau PR #2 (`e18aec1`).

- Theo lựa chọn của người dùng, Full hashing dùng đúng toàn bộ thư mục `methods/full_hash/` từ four-methods: POSIX Reader, buffer 64 KiB, OpenMP dynamic theo file.
- Mã nguồn thuật toán cả bốn phương pháp khớp nhánh four-methods. Multi-stage giống hệt bản trên main trước merge.
- Tài liệu và số đo cũ của Tường (PR #2) được giữ và đánh dấu lịch sử; hướng dẫn hiện hành nằm trong `methods/full_hash/README.md`.
- Bổ sung byte comparison, correctness/benchmark chung và CTest từ thư mục gốc.
- Trên macOS, bỏ qua test tạo tên file UTF-8 không hợp lệ vì filesystem từ chối ngay khi tạo; các test này vẫn chạy trên Linux.
- Report runner không viết cứng số test đã pass.

## Kết quả thực chạy

Môi trường macOS arm64, GCC 15.2.0, OpenMP 4.5, OpenSSL 3.6.3, CMake Release.

- Build sạch toàn repository: thành công, tạo đủ bốn executable.
- CTest từ gốc: **8/8 pass**. Các Python suite có skip theo nền tảng/dataset; con số 8 là số target CTest, không phải số hàm unittest.
- Shared correctness với dataset chung hiện có: **9 nhóm test, OK, 1 skip** (tên UTF-8 lỗi trên macOS).
- Ground truth: **11 dataset × 4 phương pháp × 4 số luồng (1/2/4/8) = 176 cấu hình**, tất cả khớp manifest và byte oracle.
- Python compile check cho report/correctness runner và `git diff --check`: pass.

Không chạy lại benchmark toàn bộ hoặc sanitizer trong lần merge này. Số đo trong
`completion_report.md` thuộc nhánh four-methods, trong môi trường Linux/WSL đã ghi;
không phải số đo mới trên máy macOS hiện tại.

Các thay đổi benchmark Linux chưa commit trong checkout của người dùng được giữ ngoài merge.
