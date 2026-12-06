# Review trước Pull Request — phần Tuấn

Ngày review: 13/11/2026. Nhánh: `feat/tuan-chunk-based`. Base local: `f54142f`.
Đã đọc tracked diff và toàn bộ source, test, công cụ, tài liệu mới của phương pháp.
Chỉ review, sửa và chuẩn bị; chưa chạy `git add`, commit, push hoặc tạo PR.

## Kết luận

Sẵn sàng tạo PR cho phạm vi **Linux/POSIX, Windows qua WSL** sau khi người dùng
chọn commit. Không còn phát hiện P0/P1 hoặc P2 chưa sửa trong phạm vi đã kiểm tra.
Kết luận này dựa trên review mã và các kiểm thử bên dưới, không phải bằng chứng
toán học hay chứng nhận không có data race.

## Phát hiện và xử lý

P2: lỗi ảnh hưởng tính đúng hoặc kiểm chứng trong điều kiện cụ thể.
P3: cải thiện phòng vệ/khả năng chẩn đoán, không chặn đường chạy Linux 64-bit đã thử.

| ID | Mức độ | Phát hiện | Sửa và xác minh |
|---|---|---|---|
| R1 | P2 | `scanner.cpp` chấp nhận tên POSIX có byte không hợp lệ UTF-8; `output.cpp` ghi nguyên byte nên có thể trả exit 0 với JSON không đọc được bằng UTF-8. | Kiểm tra UTF-8 trước khi nhận file. Báo stderr ASCII và exit 1; giữ nguyên output cũ. Tái hiện thất bại trước sửa với 6 dạng byte lỗi, sau sửa đều qua; tên tiếng Việt/emoji hợp lệ vẫn qua. |
| R2 | P2 | Test ranh giới chunk giả định runtime luôn cấp đủ worker. Với `OMP_THREAD_LIMIT=2`, 12 subcase báo sai dù duplicate groups đúng. | Test kiểm tra worker trong miền hợp lệ, giữ trường `threads` bằng số yêu cầu. Thêm test yêu cầu 8 nhưng runtime giới hạn 2; chạy lại toàn CTest với giới hạn 2, pass. |
| R3 | P2 | `tools/report.py` viết cứng số test, quy mô dataset, số chunk, worker và cấu hình tốt nhất; liên kết Markdown trỏ tới raw results bị Git bỏ qua sẽ không dùng được trên GitHub. | Đọc số test từ log, cấu hình từ metadata/manifest và worker/byte từ raw CSV; tính cấu hình tốt nhất từ median. Kiểm tra thiếu/trùng cấu hình; chấp nhận RSS không đo được. Chuyển đường dẫn raw thành chỉ dẫn cục bộ, giữ bảng tổng hợp trong Markdown. Đã sinh lại báo cáo sau sửa và audit 352 JSON. |
| R4 | P3 | Chuyển chunk count sang `size_t` trước cấp phát chưa có guard riêng cho nền tảng có `size_t` hẹp. | Kiểm tra `vector<Digest>::max_size()` trước cast/cấp phát, bên cạnh giới hạn vòng lặp `int64`. Đã build/test Linux 64-bit; chưa build 32-bit. |
| R5 | P3 | CMake tìm OpenMP/OpenSSL trước khi báo không hỗ trợ Windows native; thiếu dependency có thể che mất chỉ dẫn WSL. | Đưa kiểm tra POSIX lên trước dependency discovery; đặt CXX_EXTENSIONS OFF cho executable. Đã thử CMake native Windows: thất bại có chủ đích với đúng thông báo WSL/POSIX. |

Không phát hiện lỗi trong công thức fingerprint hoặc phân lớp duplicate bằng byte.

## Thuật toán, OpenMP và bộ nhớ

- Chỉ hash các nhóm cùng kích thước có từ hai đường dẫn; hardlink vẫn là từng
  đường dẫn riêng, symlink không được duyệt. File rỗng có 0 chunk.
- Fingerprint dùng domain `PDFD:chunk_based:v1` (19 byte, không NUL), ba số
  `uint64` big-endian và digest nhị phân 32 byte/chunk theo thứ tự chỉ số.
  Không diễn giải đây là SHA-256 nguyên file hoặc BLAKE3.
- `hashes` được cấp trước; iteration `i` chỉ ghi `hashes[i]`. Buffer và EVP context
  riêng từng worker. Descriptor chỉ đọc dùng `pread`, không chia sẻ seek position.
- Mỗi worker chỉ sửa `failures[tid]`; exception bị bắt trong parallel region,
  rethrow sau barrier. Map nhóm và metrics được sửa tuần tự. Không thấy luồng nào
  đồng thời sửa cùng phần tử; không có `push_back` chung/critical quanh đọc-hash.
- Fingerprint chỉ tổng hợp sau khi worker hoàn tất. Byte verification tách
  các lớp nội dung trong cùng bucket nên hash collision không tạo false positive
  hoặc làm mất lớp trùng khác; core test đã ép collision để kiểm tra.
- Bộ nhớ tăng theo danh sách file, mảng digest của một file và buffer 64 KiB/worker;
  không nạp toàn bộ file lớn. Chunk size cực nhỏ vẫn có thể cần mảng digest lớn;
  giới hạn/cấp phát lỗi được báo, không công bố kết quả thành công.
- Đọc thiếu, lỗi quyền đọc cả singleton, thay đổi snapshot/inventory và lỗi ghi
  đều dẫn đến exit khác 0. Output ghi qua file tạm rồi rename.

## CLI và JSON Contract v1.0

Đã đối chiếu với README gốc: `dedup_chunk`, ba tham số bắt buộc và `--help`,
tham số `--chunk-size` bổ sung, exit code, `schema_version`, `method`, `threads`,
`duplicate_groups`, `errors` đều đúng quy định. Metrics nằm trong đối tượng riêng.
Paths tương đối với input, separator `/`; files và groups có thứ tự ổn định;
nhóm có ít nhất hai file, không trùng đường dẫn giữa các nhóm.

Lỗi có thể chỉ báo qua stderr theo contract. Khi lỗi trước khi ghi, output cũ
còn nguyên; caller phải kiểm tra exit code. Dataset và thư mục output cần ổn định
trong lúc chạy. Kiểm tra stat/rescan không cung cấp filesystem snapshot nguyên tử.

## Build và dependency

Đã build C++17 bằng GCC 13.3, CMake 3.28.3, OpenMP 4.5/libgomp và OpenSSL Crypto
3.0.13 trên Ubuntu WSL2. `chunk_core` chỉ liên kết OpenMP và OpenSSL, không dùng
mã/executable của các phương pháp khác. `tools/benchmark.py` chỉ dùng công cụ
dataset chung và validator của Tuấn; không phụ thuộc thuật toán `multi_stage`.

Build sạch từ `cmake -S methods/chunk_based` đã qua, không cần cache build cũ.
CMake gốc build được riêng target `dedup_chunk`. Không sửa CMake gốc hoặc code
của Trí/Tường/Tùng. Python >= 3.9 chỉ cần cho test/công cụ; nếu không tìm được
Python, CMake vẫn có core test và executable, nhưng thiếu Python contract test.

## Các kiểm thử thực sự đã chạy sau sửa

Kết quả thô cục bộ tại `results/chunk_based/review_20261113/`, được Git bỏ qua.

| Kiểm tra | Kết quả | Log/bằng chứng |
|---|---|---|
| Release CTest | 2/2 pass | `ctest-release.log` |
| Python correctness + fingerprint probe + common | 12/12 pass, không skip; 11 dataset × 1/2/4/8 luồng | `correctness.log` |
| UBSan Debug CTest | 2/2 pass, halt_on_error=1 | `ctest-ubsan.log` |
| CTest với OMP_THREAD_LIMIT=2 | 2/2 pass | `ctest-thread-limit.log` |
| Configure/build độc lập từ build-review-clean mới | Thành công, không warning compiler | `configure-clean.log`, `build-clean.log` |
| CTest của build sạch | 2/2 pass | `ctest-clean.log` |
| CMake gốc target dedup_chunk và --help | Thành công | `build-integration.log`, `integration-help.log` |
| CMake Windows native | Từ chối đúng với thông báo dùng WSL/POSIX | Kiểm tra trực tiếp PowerShell, exit khác 0 được kỳ vọng |
| Benchmark bản sau sửa | 308 lượt đo + 44 warm-up; tất cả đúng | `benchmark/`, `benchmark.log` |
| Report audit | 352 JSON khớp ground truth, median/speedup/efficiency tính lại khớp CSV; executable SHA-256 khớp | `tools/report.py` chạy thành công |
| Git whitespace, scope, ignore, staging | Pass | `git diff --check`, status, check-ignore; staging rỗng |

CTest Python thông thường skip bài dataset chung vì không có `--common`; bài đó
đã được chạy riêng trong lệnh correctness với manifest đầy đủ. Không cộng hai
cách chạy thành số lượng test độc lập lớn hơn thực tế.

UBSan không kiểm tra data race; chưa chạy ThreadSanitizer/Archer. Chưa kiểm thử
macOS, POSIX 32-bit hoặc Windows native executable. Các giới hạn này đã được ghi
trong tài liệu, không bị trình bày như test đã thành công.

## Tài liệu và benchmark

README khớp cách đọc `pread`, buffer, phân worker, encoding fingerprint, CLI,
lỗi UTF-8, runtime thread limit và các lệnh thực thi. `benchmark_report.md` được
tạo lại từ bản sau sửa review, có hash executable và số liệu thực tế mới;
không gán số liệu cũ cho binary mới. Dataset nhỏ không có nhiều chunk không
được diễn giải thành bằng chứng scaling OpenMP.

Số đo là warm-cache trên WSL2 với file D2 8 MiB, gồm startup và ghi JSON trên
ổ E. Dao động giữa các lần benchmark không đủ để kết luận regression hay cải thiện.
Xem [báo cáo thực nghiệm](benchmark_report.md) và [hướng dẫn](README.md).

## Git scope và file nên commit

Tại thời điểm kết thúc review: chỉ có hai tracked file thay đổi là
`methods/chunk_based/CMakeLists.txt`, `methods/chunk_based/src/main.cpp`; các file
mới còn lại đều thuộc `methods/chunk_based/`. Không có staged diff.

Danh sách **21 file** đề xuất, mọi đường dẫn dưới đây tương đối với
`methods/chunk_based/`:

```text
CMakeLists.txt
README.md
REVIEW.md
benchmark_report.md
src/chunk.hpp
src/chunk_hash.cpp
src/cli.cpp
src/digest.hpp
src/file_io.cpp
src/fingerprint.cpp
src/main.cpp
src/output.cpp
src/pipeline.cpp
src/scanner.cpp
src/verify.cpp
tests/core_test.cpp
tests/fingerprint_probe.cpp
tests/test_correctness.py
tools/benchmark.py
tools/report.py
tools/validate.py
```

Không đề xuất commit build/binary, dataset, CSV, log, JSON từng lượt hoặc cache.
Đã dùng `git check-ignore -v` xác minh `build/`, `build-*/`, `datasets/common`,
`results/chunk_based`, `__pycache__` và `.pyc` được cấu hình hiện có loại trừ.
Không đổi `.gitignore` gốc; không có binary/CSV/log trong danh sách tracked file
hoặc danh sách untracked không bị ignore. Bảng số liệu và lệnh tái lập trong
Markdown đủ để review mà không đưa toàn bộ dữ liệu sinh ra lên GitHub.

Việc stage/commit/push/tạo PR vẫn chờ chỉ dẫn riêng của người dùng.
