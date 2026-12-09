# Parallel Byte-by-Byte Comparison

Nhóm kích thước và so sánh byte trực tiếp, không dùng hash. Mỗi file được so với đại diện các lớp nội dung; khác mọi đại diện thì tạo lớp mới.

## OpenMP và bộ nhớ

OpenMP dynamic scheduling theo nhóm kích thước khi có đủ bucket. Khi số bucket
ít hơn số luồng, bucket từ 64 file được xử lý bằng một team tồn tại suốt bucket:
worker so sánh file hiện tại với các đại diện chỉ đọc; một `single` cập nhật lớp
sau barrier. File hiện tại dùng chung descriptor `pread` chỉ đọc. Atomic chọn
chỉ số đại diện khớp nhỏ nhất; mọi kết quả khớp đều đã so sánh byte đầy đủ.

Tổng dung lượng ứng viên dưới 1 MiB chạy một worker. Buffer so sánh được dùng
lại theo worker. Một bucket lớn có thể dùng nhiều worker, nhưng độ phức tạp
xấu nhất vẫn bậc hai và không bảo đảm tăng luồng luôn nhanh hơn.

Xấu nhất O(n²S) cho n file cùng kích thước S; khác byte sớm thì dừng sớm. RAM O(F + P*128 KiB), cộng đường dẫn/kết quả.

Cùng một hàm chạy 1/N luồng. Mảng kết quả, metrics và exception được cấp trước;
worker chỉ ghi chỉ số riêng. Exception bắt trong parallel region, rethrow sau
barrier. Không stream seek chung; cập nhật lớp nội dung được tuần tự hóa. Bộ đếm byte là byte
logic thực sự được đọc, không phải dung lượng vật lý hay lưu lượng ổ đĩa.

## CLI và file

Quét regular file gồm ẩn/rỗng; bỏ symlink và FIFO, giữ từng đường dẫn hardlink.
Kiểm tra mở đọc cả singleton, snapshot trước/sau đọc và rescan inventory.
Lỗi đọc/ghi/CLI/dataset đổi trả exit khác 0. Nguồn chỉ được đọc. Tên file cần
UTF-8 hợp lệ. Output nằm ngoài input, không là symlink/hardlink; ghi qua file
 tạm rồi rename. Lỗi trước ghi giữ output cũ: caller phải kiểm tra exit code.

JSON Contract v1.0, method `byte_compare`, paths tương đối với input, dấu `/`,
files và groups sắp xếp ổn định, errors=[] khi thành công. Metrics bổ sung
thời gian scan/hash/verify/validation, byte logic và worker thực tế.

## Build và kiểm thử

Linux/POSIX; Windows dùng Ubuntu WSL. C++17, CMake >=3.16, OpenMP.

```bash
cmake -S methods/byte_compare -B build/byte_compare -DCMAKE_BUILD_TYPE=Release
cmake --build build/byte_compare -j 4
build/byte_compare/dedup_byte --input /path/input --threads 4 --output /path/outside-input/result.json
ctest --test-dir build/byte_compare --output-on-failure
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
