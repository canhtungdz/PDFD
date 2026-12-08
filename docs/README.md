# Tài liệu phát triển

README gốc là đặc tả Contract v1.0. Khung repo đã có:

- Bốn thư mục phương pháp với CMake riêng và src/main.cpp.
- CMake gốc để build cả bốn executable.
- Script sinh/kiểm tra dataset chung; hai script khởi tạo cho correctness và benchmark chung.
- Thư mục datasets và results với quy tắc bỏ qua dữ liệu sinh ra trong Git.

## Trạng thái hiện tại

`multi_stage` đã triển khai phát hiện file trùng, OpenMP, CLI/JSON và có bộ
kiểm thử/công cụ thực nghiệm riêng. Xem [hướng dẫn multi_stage](../methods/multi_stage/note.md).

`full_hash` đã triển khai SHA-256 toàn file, xác minh byte, OpenMP và CLI/JSON,
có kiểm thử và benchmark riêng trên dataset chung. Xem [hướng dẫn full_hash](full_hash.md)
và [đối chiếu yêu cầu](full_hash_requirements.md).

`chunk_based` đã được merge vào main qua PR #1, dùng POSIX pread và có bộ test
riêng; xem [hướng dẫn chunk_based](../methods/chunk_based/README.md).
`byte_compare` hiện vẫn là khung chỉ hỗ trợ --help.
`tools/generate_dataset.py` đã hoàn chỉnh,
sinh và kiểm tra bộ dữ liệu dùng chung tại `datasets/common/`. Xem
[hướng dẫn dataset](../datasets/README.md). Hai script tools/test_correctness.py
và tools/benchmark.py vẫn là khung. Benchmark riêng của multi_stage nằm trong
methods/multi_stage/tools/experiment.py và dùng chức năng dataset chung.

## Tài liệu Full Hashing: nên đọc file nào?

| File | Dùng để làm gì |
|---|---|
| [full_hash.md](full_hash.md) | Hướng dẫn hiện hành: build/chạy, thuật toán, OpenMP, metrics, test và review code |
| [full_hash_benchmark.md](full_hash_benchmark.md) | Số đo trên dataset chung ngày 30/10/2026, CSV/biểu đồ và điều kiện tái lập |
| [full_hash_requirements.md](full_hash_requirements.md) | Đối chiếu README và bằng chứng kiểm tra lại ngày 25/11/2026 |
| [full_hash_preparation.md](full_hash_preparation.md) | Kế hoạch lịch sử trước triển khai; trạng thái công cụ lúc đó không phải trạng thái hiện tại |
| [full_hash_benchmark_legacy.md](full_hash_benchmark_legacy.md) | Thử nghiệm lịch sử trên dataset riêng; không dùng thay báo cáo dataset chung |

Đọc full_hash.md → full_hash_benchmark.md → full_hash_requirements.md để review.
Code của Tường nằm ở methods/full_hash/; kết quả sinh ra nằm ở results/full_hash/.

## Build

Cần compiler hỗ trợ C++17, CMake >= 3.16 và OpenMP. Ba phương pháp hash cần
OpenSSL Crypto. Hướng dẫn cài công cụ theo hệ điều hành nằm ở mục 7 README gốc.

Build tất cả:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
./build/methods/byte_compare/dedup_byte --help
```

Build từng phương pháp độc lập:

```bash
cmake -S methods/byte_compare -B build/byte_compare -DCMAKE_BUILD_TYPE=Release
cmake --build build/byte_compare -j
./build/byte_compare/dedup_byte --help
```

| Thư mục | Executable |
|---|---|
| methods/byte_compare | dedup_byte |
| methods/full_hash | dedup_full |
| methods/multi_stage | dedup_multi |
| methods/chunk_based | dedup_chunk |

Trên macOS, cấu hình compiler và đường dẫn thư viện theo công cụ đã cài.
Có thể truyền CMAKE_CXX_COMPILER và CMAKE_PREFIX_PATH khi configure;
OpenSSL cũng hỗ trợ biến OPENSSL_ROOT_DIR.

## Công việc tiếp theo

Mỗi thành viên phát triển thuật toán trong thư mục phương pháp của mình,
triển khai CLI/JSON và OpenMP theo mục 3 README gốc. Ghi tài liệu thiết kế
của từng phương pháp tại docs/<method>.md khi có triển khai thực tế.

Hai script correctness/benchmark chung trong tools cần được hoàn thiện trước
khi dùng chúng cho cả nhóm. Hiện full_hash và multi_stage có công cụ riêng;
full_hash đã được kiểm chứng bằng bộ test riêng và dataset chung. Báo cáo cần
lưu thông số dataset, máy đo, compiler, cấu hình build, số luồng và cache policy.

