# Tài liệu phát triển

README gốc là đặc tả Contract v1.0. Khung repo đã có:

- Bốn thư mục phương pháp với CMake riêng và src/main.cpp.
- CMake gốc để build cả bốn executable.
- Script sinh/kiểm tra dataset chung; hai script khởi tạo cho correctness và benchmark chung.
- Thư mục datasets và results với quy tắc bỏ qua dữ liệu sinh ra trong Git.

## Trạng thái hiện tại

`multi_stage` đã triển khai phát hiện file trùng, OpenMP, CLI/JSON và có bộ
kiểm thử/công cụ thực nghiệm riêng. Xem [hướng dẫn multi_stage](../methods/multi_stage/note.md).

Ba phương pháp còn lại chỉ hỗ trợ --help; lời gọi khác báo chưa triển khai
trên stderr và trả exit code 1. `tools/generate_dataset.py` đã hoàn chỉnh,
sinh và kiểm tra bộ dữ liệu dùng chung tại `datasets/common/`. Xem
[hướng dẫn dataset](../datasets/README.md). Hai script tools/test_correctness.py
và tools/benchmark.py vẫn là khung. Benchmark riêng của multi_stage nằm trong
methods/multi_stage/tools/experiment.py và dùng chức năng dataset chung.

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

