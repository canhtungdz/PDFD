# Parallel Chunk-Based Hashing — Tuấn

`dedup_chunk` phát hiện file trùng **toàn bộ nội dung byte**, dùng C++17,
OpenMP và SHA-256 qua OpenSSL EVP. CLI/JSON theo Contract v1.0 của README gốc.
Mã nguồn độc lập với ba phương pháp còn lại, không gọi executable của thành viên khác.

## Khảo sát trước triển khai

Checkout ban đầu ở commit `f54142f`: `chunk_based` chỉ có CMake và `main.cpp`
trả lỗi chưa triển khai. `multi_stage` đã có module, test và công cụ thực nghiệm;
chỉ tham khảo cách tổ chức. `tools/generate_dataset.py` đã sinh/kiểm tra được
11 dataset D1–D8. `tools/test_correctness.py` và `tools/benchmark.py` chỉ là khung.
`datasets/common/` chưa tồn tại trên bản clone này, dù tài liệu dataset có đề cập
dataset ở máy của người phát triển trước.

Môi trường đã kiểm tra: Windows có MinGW GCC 14.2 và CMake 3.31.5 nhưng chưa tìm
thấy OpenSSL development tương ứng. Ubuntu WSL2 ban đầu thiếu C++ compiler,
CMake và OpenSSL headers. Sau khi được người dùng cho phép, đã cài
`build-essential cmake libssl-dev` cùng các dependency thông thường trong WSL.
Không chỉnh sửa contract, công cụ chung hoặc mã nguồn các thành viên khác.

## Build và chạy

Môi trường triển khai chính là **Linux/POSIX**. Trên Windows dùng Ubuntu WSL;
đây là executable Linux, không phải `.exe` chạy trực tiếp bằng PowerShell.
CMake >= 3.16, C++17, OpenMP, OpenSSL Crypto; Python >= 3.9 để chạy test/benchmark.
macOS có nhánh xử lý timestamp/RSS nhưng chưa được kiểm thử.

Mở Ubuntu từ PowerShell:

```powershell
wsl -d Ubuntu
```

Trong Ubuntu, từ gốc repository:

```bash
cd /mnt/e/HUS/subject/Code/TTSS/PDFD
cmake -S methods/chunk_based -B methods/chunk_based/build -DCMAKE_BUILD_TYPE=Release
cmake --build methods/chunk_based/build -j 4
methods/chunk_based/build/dedup_chunk --help
methods/chunk_based/build/dedup_chunk \
  --input /path/to/input \
  --threads 4 --output results/chunk_based/example.json
```

Thay đường dẫn input bằng thư mục dữ liệu thực tế. `--input`, `--threads`,
`--output` bắt buộc; `--chunk-size <bytes>` tùy chọn, mặc định `1048576`.
`--threads` nguyên dương trong miền `int`; chunk size nguyên dương trong miền
`uint64`. Không chấp nhận tham số lặp, thiếu giá trị hoặc tên không biết.
File rỗng có 0 chunk; file có một phần dư sẽ có chunk cuối ngắn hơn.

Output phải **nằm ngoài cây input**, không được là symlink hoặc file có hardlink
khác. Điều này ngăn output ghi đè nguồn và ngăn lần chạy sau quét kết quả cũ.
Tự tạo thư mục cha, ghi file tạm riêng rồi rename để tránh JSON dở dang.
Lỗi được báo trên stderr, exit 1; không phát hành JSON thành công cho dữ liệu
chưa xử lý đầy đủ. Nếu output cũ đã tồn tại, lỗi trước khi ghi giữ nguyên file
cũ: luôn kiểm tra exit code, không coi file cũ là kết quả lượt chạy thất bại.
Tên/đường dẫn file cần là UTF-8 hợp lệ để biểu diễn đúng trong JSON. POSIX có
thể chứa tên là byte tùy ý; gặp tên không hợp lệ UTF-8, chương trình báo lỗi,
exit khác 0 và giữ output cũ, không tự thay byte hay bỏ qua file đó.

## Cấu trúc và pipeline

| File | Trách nhiệm |
|---|---|
| `src/chunk.hpp` | Kiểu dữ liệu, giao diện module |
| `src/cli.cpp`, `src/main.cpp` | CLI, kiểm tra output, điều phối và báo lỗi |
| `src/scanner.cpp` | Quét đệ quy, thứ tự đường dẫn, kiểm tra lại dataset |
| `src/file_io.cpp` | RAII descriptor, `pread`, kiểm tra snapshot |
| `src/digest.hpp` | EVP SHA-256, quản lý context và kiểm tra mã trả về |
| `src/chunk_hash.cpp` | Chia chunk và OpenMP trong từng file |
| `src/fingerprint.cpp` | Ghép digest và metadata theo thứ tự cố định |
| `src/verify.cpp` | So sánh byte, tách các lớp nội dung khi có collision |
| `src/pipeline.cpp` | Nhóm kích thước → fingerprint → xác minh |
| `src/output.cpp` | JSON Contract v1.0, metrics và ghi output |
| `tests/` | C++ core test, probe fingerprint, Python correctness |
| `tools/benchmark.py` | Đo wall-clock, kiểm tra manifest, CSV/metadata |

1. Duyệt đệ quy regular file, gồm file ẩn/rỗng; bỏ symlink file/thư mục/hỏng.
   Hardlink được giữ như các đường dẫn riêng. Bỏ các loại khác như FIFO.
2. Lưu kích thước, inode/device, mode, mtime/ctime; thử mở đọc cả file có
   kích thước duy nhất. Không dùng tùy chọn âm thầm bỏ qua lỗi quyền duyệt.
3. Nhóm kích thước. Chỉ nhóm có >= 2 đường dẫn mới cần hash.
4. Lần lượt xử lý file; **bên trong mỗi file**, OpenMP hash các chunk độc lập.
5. Nhóm theo fingerprint trong từng nhóm kích thước.
6. Với mỗi nhóm ứng viên, so từng file với đại diện các lớp nội dung đã có.
   Chỉ thêm vào lớp khi toàn bộ byte giống nhau. Nếu khác mọi đại diện, tạo
   lớp mới. Giữ các lớp có >= 2 file: collision không gây kết luận sai và
   cũng không làm mất nhóm trùng khác trong cùng bucket.
7. Quét và so snapshot lần cuối để phát hiện thêm/xóa/đổi file. Xuất đường dẫn
   tương đối, dấu `/`, file và nhóm được sắp xếp; không lặp đường dẫn.

## Fingerprint chính xác

Với kích thước file `S`, chunk size `K > 0`:

```text
C = S / K + (S % K != 0)
chunk_i = bytes[i*K : min((i+1)*K, S)]
h_i = SHA256(chunk_i)
F = SHA256("PDFD:chunk_based:v1" || BE64(S) || BE64(K) || BE64(C)
           || h_0 || h_1 || ... || h_(C-1))
```

Domain separator là **19 byte ASCII** của `PDFD:chunk_based:v1`,
không kèm NUL; mã dùng `sizeof(domain)-1`. Mỗi số nguyên được
mã hóa unsigned 64-bit big-endian (8 byte). Mỗi `h_i` là **32 byte nhị phân**,
không phải chuỗi hex. Với file rỗng, chỉ hash domain và ba số `0, K, 0`.
Thay chunk size sẽ thay fingerprint nhưng không thay các nhóm file trùng.

Đây là fingerprint phân cấp của phương pháp chunk-based, **không phải SHA-256
của nguyên file và không phải BLAKE3**. Test dùng Python `hashlib` +
`struct.pack('>QQQ', ...)` làm đối chứng độc lập cho byte encoding và thứ tự.

## OpenMP và bộ nhớ

Xem thêm [hướng dẫn thực nghiệm trước/sau](../../docs/optimization_experiments.md)
và [báo cáo cải tiến](../../docs/optimization_report.md).

Build còn tạo `dedup_chunk_hybrid`, biến thể thực nghiệm có CLI giống
`dedup_chunk`. File tối đa một chunk được hash song song theo file, file lớn
song song theo chunk; không lồng hai team. Fingerprint và nhóm duplicate
giống bản chính, JSON thêm `variant: hybrid`. Biến thể được đo riêng qua
`tools/experiment_optimizations.py --hybrid-exe <đường_dẫn_executable>`.

`parallel` + `for schedule(static)` phân các chỉ số chunk. `static` phù hợp
vì mọi chunk trừ chunk cuối có cùng kích thước. Một team phục vụ toàn bộ danh
sách file ứng viên, buffer/context được dùng lại giữa các file. Số worker là
`min(threads_requested, max(1, max_chunk_count))` trên danh sách ứng viên.
File vẫn xử lý lần lượt; file nhỏ không tạo thêm công việc hash cho nhiều luồng.
Danh sách rỗng không mở parallel region; file rỗng có 0 chunk.
Hai phiên bản 1/N luồng dùng cùng một hàm và công thức fingerprint.
Runtime có thể cấp ít worker hơn (ví dụ `OMP_THREAD_LIMIT=2`); trường `threads`
vẫn ghi số yêu cầu, còn `metrics.threads_actual_max` ghi mức tối đa thực tế
ở bước hash. `metrics.verify_threads_actual` ghi worker xác minh riêng.
Xác minh song song giữa các nhóm độc lập khi có ít nhất hai nhóm và đủ 1 MiB ứng viên.
Correctness test kiểm tra kết quả và giới hạn hợp lệ, không giả định runtime
luôn cấp đủ worker.

| Dữ liệu | Sở hữu và đồng bộ |
|---|---|
| Buffer 64 KiB, EVP context, offset, remaining | Riêng từng luồng |
| Descriptor file | Chia sẻ chỉ đọc; `pread` không thay vị trí đọc chung |
| `hashes` | Cấp phát đủ `C` phần tử trước; iteration `i` chỉ ghi `hashes[i]` |
| `errors` | Worker ghi ô riêng; `single` có thể ghi ô 0 sau barrier khi setup/aggregation lỗi |
| Map nhóm, kết quả, metrics | Cập nhật ngoài region hoặc bởi `single` sau barrier |
| Số luồng thực tế | Ghi bởi `single`, đọc sau barrier |

Không `push_back` chung trong parallel region, không khóa `critical` quanh
đọc/hash. Các exception trong worker được bắt và chuyển về luồng gọi sau
barrier; không cho exception vượt khỏi structured block OpenMP.
Sau barrier, tổng hợp `h_0` đến `h_(C-1)` tuần tự nên lịch hoàn thành không
ảnh hưởng fingerprint. Buffer là 64 KiB ngay cả khi chọn chunk rất lớn;
một chunk có thể cần nhiều `pread`/`EVP_DigestUpdate`.

Ký hiệu `F` là số file, `B` là tổng byte được hash sau lọc kích thước,
`Cmax` là số chunk lớn nhất của một file, `P` là số worker thực tế:

- Quét/sắp xếp/nhóm khoảng `O(F log F)`, ngoài chi phí syscall và độ dài tên.
- Hash đọc `B` byte; phần tính toán lý tưởng khoảng `O(B/P)` khi đủ chunk,
  nhưng bị giới hạn bởi I/O. Tổng hợp fingerprint tốn `O(tổng số chunk)`.
- Xác minh byte tốn lượng dữ liệu thực sự so sánh. Với một lớp trùng `n` file
  kích thước `S`, so `n-1` lần, đọc `2(n-1)S` byte. Trường hợp collision xấu
  nhất có thể cần `O(n²S)` để phân lớp đúng.
- Bộ nhớ khoảng `O(tổng độ dài đường dẫn + F + 32*Cmax + P*64 KiB)` cộng
  EVP/OpenMP, map và JSON. Không nạp nguyên file vào RAM. Chunk size quá nhỏ
  vẫn làm mảng digest lớn: chương trình báo lỗi nếu cấp phát thất bại.

## Kiểm thử

Từ Ubuntu WSL, có thể chạy toàn bộ quy trình bằng **một lệnh**:

```bash
python3 methods/chunk_based/tools/validate.py \
  --output results/chunk_based/validation_new --ubsan --benchmark --repeats 7
```

Thư mục output phải chưa tồn tại. Script ưu tiên `datasets/common/manifest.json`
nếu có; có thể chỉ định dataset có sẵn bằng `--common /path/to/common`.
Nếu chưa có, script tạo dataset tạm bằng công cụ chung và giữ phiên Linux
sống đến khi mọi test/benchmark kết thúc. Dữ liệu tạm được dọn sau đó;
manifest và log được giữ trong output. Không tự cài phần mềm.
Bỏ `--benchmark` hoặc `--ubsan` nếu chỉ cần correctness và build tích hợp.

Chạy từng bước trong cùng phiên Ubuntu với dataset đã tồn tại:

```bash
ctest --test-dir methods/chunk_based/build --output-on-failure
python3 methods/chunk_based/tests/test_correctness.py \
  --exe methods/chunk_based/build/dedup_chunk \
  --probe methods/chunk_based/build/chunk_fingerprint_probe \
  --common /tmp/pdfd-chunk-common
```

Nếu `datasets/common/manifest.json` đã có, ưu tiên dùng `--common datasets/common`.
Nếu chưa có, chạy **script chung** với root mới; không ghi đè dataset hiện hữu:

```bash
python3 tools/generate_dataset.py --root /tmp/pdfd-chunk-common --seed 20261030
python3 tools/generate_dataset.py --root /tmp/pdfd-chunk-common --verify
```

Root `/tmp` là dữ liệu tạm Linux, có thể bị xóa sau khởi động. Dùng đường dẫn
Linux ổn định khác nếu cần giữ lâu dài. Seed và quy mô được lưu trong manifest.
Trong môi trường công cụ của phiên này, dữ liệu `/tmp` còn có thể mất giữa
hai lần gọi WSL riêng biệt; dùng `tools/validate.py` để chạy xuyên suốt.
Trong phiên triển khai này đã kiểm tra ổ E còn khoảng 124 GiB trước khi sinh
bộ mặc định khoảng 100 MiB. Dữ liệu trên filesystem Linux hỗ trợ đầy đủ
symlink và tên đặc biệt của D7; không làm thay đổi thư mục dataset chung.

Test bao phủ: trùng/khác tên, cùng kích thước khác byte ở giữa, khác kích thước,
rỗng, nhỏ hơn/bằng/lớn hơn chunk, nhiều chunk, Unicode/ẩn/lồng/ký tự escape,
symlink/hardlink/FIFO, 1/2/4/8 luồng, lặp hai lần, ba chunk size, CLI sai,
lỗi quyền đọc cả singleton, lỗi output, collision giả lập, EOF thiếu byte,
snapshot cũ và thêm/xóa/thay symlink. Test quyền chạy dưới user thường, không
chạy root. CTest không có `--common` sẽ ghi rõ skip test dataset chung; chạy
lệnh Python với `--common` để kiểm đủ. Kết quả thực tế xem `benchmark_report.md`.
Hai regression test bổ sung kiểm tra RSS không tính bộ nhớ Python parent và
kiểm tra correctness vẫn được bật dưới `python -O`.
Các test sau review bao phủ sáu dạng byte UTF-8 không hợp lệ, tên emoji UTF-8
hợp lệ và OpenMP bị giới hạn số worker. Xem [kết quả review](REVIEW.md).

## Benchmark

```bash
python3 methods/chunk_based/tools/benchmark.py \
  --exe methods/chunk_based/build/dedup_chunk \
  --root /tmp/pdfd-chunk-common \
  --output results/chunk_based/benchmark_new \
  --threads 1 2 4 8 --repeats 7
```

Output phải là thư mục mới. Có thể thêm `--datasets d1_small d2_large` hoặc
`--chunk-size 262144`. Script dùng manifest/oracle chung, xác minh checksum
trước/sau đo và đối chiếu nhóm ở **mọi lượt**, kể cả warm-up. Không phụ thuộc
vào thuật toán `multi_stage`; correctness/benchmark chung vẫn được giữ nguyên.

Mỗi cấu hình chạy 1 warm-up rồi >= 5 lần đo tuần tự; median dùng cho
`Speedup(p)=T(1)/T(p)`, `Efficiency(p)=Speedup(p)/p*100%`.
Wall-clock đo bằng `perf_counter` quanh toàn subprocess, gồm startup và ghi
xong JSON. CSV raw chứa stage time, tổng chunk, byte hash/verify và RSS.
`peak_rss_kib_before_output` lấy Linux `/proc/self/status: VmHWM` ngay trước
serialize (KiB, `null` nếu không có); macOS dùng `getrusage`. Chỉ số Linux
được kiểm tra bằng test có Python parent giữ thêm 64 MiB RAM để tránh tính
nhầm RSS của chương trình gọi. Đây chưa phải peak toàn process đo từ bên ngoài.
Byte logic không tính metadata, cache hay
lưu lượng vật lý ổ đĩa. Thời gian các stage không cộng thành total vì còn
grouping, serialize, startup và ghi output.

## Hạn chế và hướng thực nghiệm

Ít file lớn có đủ chunk là tình huống phù hợp. File nhỏ chỉ có 1 chunk nên
không có song song bên trong file; scan, syscall và khởi tạo EVP có thể chiếm
đa số thời gian. Xác minh byte song song giữa các nhóm khi đủ việc. Disk bandwidth, cache và OpenMP
overhead có thể làm nhiều luồng chậm hơn; không bảo đảm speedup tuyến tính.

Dataset phải bất biến. Snapshot inode/device/size/mode/mtime/ctime và rescan
phát hiện nhiều thay đổi thông thường, nhưng không cung cấp filesystem snapshot
nguyên tử hoặc chống tác nhân cố tình sửa rồi che dấu metadata. Không bảo đảm
nhất quán tuyệt đối nếu có writer chạy đồng thời. Thư mục output cũng cần
ổn định. Chương trình không sửa byte nguồn; hệ điều hành có thể cập nhật atime
khi đọc. Không diễn giải số đường dẫn hardlink thành dung lượng có thể giải phóng.

Các số đo WSL2 chỉ là thực nghiệm trên máy này. Khi so sánh bốn thành viên,
cần cùng máy, filesystem, dataset, Release, cache policy, phiên bản thư viện
và tránh tiến trình cạnh tranh. Xem CSV/metadata và độ phân tán, không chỉ median.

Danh sách file bàn giao và kết quả kiểm chứng cuối nằm trong
[báo cáo thực nghiệm](benchmark_report.md). Các file sinh dưới `results/` và
build được `.gitignore` của nhóm bỏ qua; chúng vẫn có trên máy, chưa được
stage/commit/push.
