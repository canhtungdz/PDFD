# Parallel Full-File Hashing

Lọc kích thước, tính SHA-256 nguyên file qua OpenSSL EVP, nhóm theo (size,digest), rồi xác minh byte. Khi có collision, tách đầy đủ các lớp nội dung.

## OpenMP và bộ nhớ

File lớn được cấp việc trước, OpenMP dynamic scheduling theo file. Khi mọi
file ứng viên không quá 64 KiB, mỗi lượt cấp việc gom 8 file. Descriptor riêng
từng file; buffer 64 KiB và EVP context riêng mỗi worker, được reset và tái sử
dụng giữa các file. Tổng dung lượng ứng viên dưới 1 MiB hash tuần tự.
Hash ghi vào mảng cấp trước, gom nhóm sau barrier. Xác minh byte song song
giữa các nhóm độc lập khi có ít nhất hai nhóm và đủ 1 MiB ứng viên. Bộ đếm,
kết quả và exception riêng theo nhóm, tổng hợp sau barrier.

Hash đọc B byte ứng viên: O(B), phần tính toán lý tưởng O(B/P). Xác minh collision xấu nhất O(n²S). RAM O(F + P*64 KiB), cộng buffer xác minh/đường dẫn/kết quả.

Cùng một hàm chạy 1/N luồng. Mảng kết quả, metrics và exception được cấp trước;
worker chỉ ghi chỉ số riêng. Exception bắt trong parallel region, rethrow sau
barrier. Không stream seek chung, không push_back chung. Bộ đếm byte là byte
logic thực sự được đọc, không phải dung lượng vật lý hay lưu lượng ổ đĩa.

## CLI và file

Quét regular file gồm ẩn/rỗng; bỏ symlink và FIFO, giữ từng đường dẫn hardlink.
Kiểm tra mở đọc cả singleton, snapshot trước/sau đọc và rescan inventory.
Lỗi đọc/ghi/CLI/dataset đổi trả exit khác 0. Nguồn chỉ được đọc. Tên file cần
UTF-8 hợp lệ. Output nằm ngoài input, không là symlink/hardlink; ghi qua file
 tạm rồi rename. Lỗi trước ghi giữ output cũ: caller phải kiểm tra exit code.

JSON Contract v1.0, method `full_hash`, paths tương đối với input, dấu `/`,
files và groups sắp xếp ổn định, errors=[] khi thành công. Metrics bổ sung
thời gian scan/hash/verify/validation, byte logic và worker thực tế.

## Build và kiểm thử

Linux/POSIX; Windows dùng Ubuntu WSL. C++17, CMake >=3.16, OpenMP, OpenSSL Crypto.

```bash
cmake -S methods/full_hash -B build/full_hash -DCMAKE_BUILD_TYPE=Release
cmake --build build/full_hash -j 4
build/full_hash/dedup_full --input /path/input --threads 4 --output /path/outside-input/result.json
ctest --test-dir build/full_hash --output-on-failure
```

Không cần executable hay thư viện của phương pháp khác. Hạ tầng CLI, filesystem,
JSON có bản cục bộ từ chunk_based đã review, đổi namespace và bỏ CLI/metrics
chunk; không tái sử dụng thuật toán chunk hashing. Python >=3.9 cho contract
test chung trong repository. Core C++ test kiểm tra collision giả lập, EOF,
snapshot cũ, thêm/xóa và thay file bằng symlink.

Xem `tools/validate_all.py`, [báo cáo chung](../../docs/completion_report.md)
và [hướng dẫn thực nghiệm trước/sau](../../docs/optimization_experiments.md).
Dataset phải bất biến; stat/rescan không tạo filesystem snapshot nguyên tử.
Chưa kiểm thử macOS/32-bit, chưa có Windows native. RSS lấy trước serialize,
không phải phép đo peak toàn process từ bên ngoài. I/O và overhead có thể làm
nhiều worker chậm hơn; không bảo đảm speedup tuyến tính.
