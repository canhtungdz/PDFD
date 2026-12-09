# Tài liệu phát triển

README gốc là đặc tả Contract v1.0. Khung repo đã có:

- Bốn thư mục phương pháp với CMake riêng và src/main.cpp.
- CMake gốc để build cả bốn executable.
- Script sinh/kiểm tra dataset chung, correctness và benchmark cho cả bốn phương pháp.
- Thư mục datasets và results với quy tắc bỏ qua dữ liệu sinh ra trong Git.

## Trạng thái hiện tại

Cả bốn phương pháp đã có thuật toán thực thi độc lập. `tools/test_correctness.py`
và `tools/benchmark.py` kiểm chứng chung theo Contract v1.0. Xem
[báo cáo hoàn thiện](completion_report.md), [kiểm chứng sau merge](merge_validation.md) và README của từng phương pháp.
`tools/validate_all.py` chạy build, correctness, UBSan và benchmark trong cùng
phiên Linux, ưu tiên dataset chung có sẵn hoặc sinh dataset tạm bằng script chung.
Full hashing hiện hành lấy từ `feat/complete-four-methods`, cùng phiên bản với bộ benchmark chung.
Multi-stage và Chunk-based giữ nguyên mã thuật toán giữa hai nhánh.

## Tài liệu Full Hashing

- [Hướng dẫn hiện hành](../methods/full_hash/README.md): cấu trúc module, POSIX Reader, buffer 64 KiB, OpenMP dynamic và kiểm thử chung.
- [Báo cáo four-methods](completion_report.md): số đo trên phiên bản four-methods trong môi trường Linux/WSL đã ghi.
- Các tài liệu `full_hash*.md` và kết quả `results/full_hash/` của PR #2 được giữ để tham khảo lịch sử; mô tả bản cũ của Tường.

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

Tái lập toàn bộ kiểm chứng trong Linux/Ubuntu WSL, từ gốc repo:

```bash
python3 tools/validate_all.py --output results/comparison/validation_new --ubsan --benchmark --repeats 7
```

Output phải là thư mục mới. Xem báo cáo về giới hạn kiểm chứng, cấu hình máy,
dataset và phương pháp đo; không coi benchmark WSL là kết luận cho mọi ổ đĩa.
