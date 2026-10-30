# Tài liệu phát triển

README gốc là đặc tả Contract v1.0. Khung repo đã có:

- Bốn thư mục phương pháp với CMake riêng và src/main.cpp.
- CMake gốc để build cả bốn executable.
- Ba script Python khởi tạo cho dataset, correctness và benchmark.
- Thư mục datasets và results với quy tắc bỏ qua dữ liệu sinh ra trong Git.

## Trạng thái hiện tại

Các main.cpp chỉ hỗ trợ --help; lời gọi khác báo chưa triển khai trên stderr
và trả exit code 1. Chúng chưa quét dữ liệu, chưa phát hiện file trùng và chưa
ghi JSON. Các script Python chỉ hỗ trợ --help; lời gọi khác báo chưa triển khai
và trả exit code 2. Không sử dụng khung này để đo hiệu năng thuật toán.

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

Hoàn thiện các script trong tools trước khi dùng để xác nhận correctness
hoặc công bố benchmark. Báo cáo cần lưu thông số dataset, máy đo, compiler,
cấu hình build, số luồng và quy trình warm-cache.

