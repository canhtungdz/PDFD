# Full-File Hashing — Tường

> Tài liệu lịch sử của bản Tường (PR #2). Phiên bản hiện hành dùng [full hashing từ four-methods](../methods/full_hash/README.md); các lệnh, metrics và số đo bên dưới thuộc bản cũ.

Phần triển khai độc lập của Tường. Executable: **dedup_full**.
Tuân thủ CLI/JSON Contract v1.0 trong README gốc.
Nội dung được đối chiếu với code ngày **25/11/2026**, theo main **f54142f**.
Xem [bảng đối chiếu yêu cầu](full_hash_requirements.md) để biết kiểm tra đã chạy
và [báo cáo benchmark](full_hash_benchmark.md) cho số đo ngày 30/10/2026.

## 1. Build và chạy

Môi trường đã kiểm chứng: Ubuntu 24.04 trong WSL2, GCC 13.3, CMake 3.28,
OpenSSL 3.0.13 và libgomp. Compiler báo OpenMP 4.5; các construct được dùng
đều thuộc phần toolchain này hỗ trợ, không yêu cầu toàn bộ OpenMP 5.2.

Nếu dùng PowerShell trên Windows, chạy wsl -d Ubuntu, sau đó trong Ubuntu:

~~~bash
cd /mnt/d/Project/TTSS
# Chỉ cài dependency nếu chưa có:
sudo apt update
sudo apt install build-essential cmake libssl-dev pkg-config python3

cmake -S methods/full_hash -B build/full_hash \
  -DCMAKE_BUILD_TYPE=Release -DFULL_HASH_BUILD_TESTS=ON
cmake --build build/full_hash -j 4
ctest --test-dir build/full_hash --output-on-failure

# Bộ dữ liệu có sẵn thì chỉ xác minh; chưa có thì sinh đúng một lần.
if [ -e datasets/common ]; then
  python3 tools/generate_dataset.py --root datasets/common --verify
else
  python3 tools/generate_dataset.py --root datasets/common --seed 20261030
fi

./build/full_hash/dedup_full --help
./build/full_hash/dedup_full \
  --input ./datasets/common/d1_small --threads 4 \
  --output ./results/full_hash/d1_small/threads_4_run_01.json
~~~

CMake gốc cũng build được chương trình tại build/all/methods/full_hash/dedup_full
sau khi chạy từ gốc repo:

~~~bash
cmake -S . -B build/all -DCMAKE_BUILD_TYPE=Release
cmake --build build/all -j 4
./build/all/methods/full_hash/dedup_full --help
~~~
Chưa kiểm chứng native Windows/macOS; khả năng build và đường dẫn Unicode
trên các hệ đó cần kiểm tra bằng toolchain thực tế.

Dataset chung được sinh một lần bằng tools/generate_dataset.py, xem mục 8.
Không đưa cả datasets/common vào --input vì manifest phải ở ngoài input.

## 2. CLI và JSON

| Tham số | Quy tắc |
|---|---|
| --input | Bắt buộc; thư mục tồn tại; bất biến trong suốt lượt chạy |
| --threads | Bắt buộc; số nguyên dương trong phạm vi int |
| --output | Bắt buộc; JSON bên ngoài cây input; tự tạo thư mục cha |
| --schedule | Tùy chọn static hoặc dynamic; mặc định dynamic |
| --help | In hướng dẫn và exit 0 |

Tham số lạ, lặp, thiếu giá trị hoặc sai bị từ chối. Exit 0 chỉ khi xử lý
và ghi xong kết quả thành công. Lỗi ghi ra stderr, exit 1; contract cho phép
báo lỗi qua stderr mà không tạo JSON lỗi. File output cũ có thể còn nguyên khi
lượt mới thất bại: luôn kiểm tra exit code trước khi sử dụng JSON.

~~~bash
./build/full_hash/dedup_full --input ./datasets/common/d1_small --threads 4 \
  --schedule static --output ./results/full_hash/d1_small/static_4.json
~~~

Ví dụ rút gọn; `metrics` thực tế có các trường được mô tả bên dưới:

~~~json
{
  "schema_version": "1.0",
  "method": "full_hash",
  "threads": 4,
  "duplicate_groups": [
    {"size_bytes": 3, "files": ["a.bin", "nested/b.bin"]}
  ],
  "errors": [],
  "metrics": {}
}
~~~

Đường dẫn tương đối UTF-8, dùng / cho phân cách thư mục. Sắp xếp các file,
rồi sắp xếp các nhóm theo đường dẫn đầu tiên. Chỉ giữ nhóm >= 2 file.
Metrics có thời gian thay đổi giữa các lượt chạy; chỉ so sánh các nhóm để
kiểm tra kết quả thuật toán giữa các số luồng.

### Ý nghĩa metrics

Các thời gian nội bộ tính bằng **millisecond**, còn raw.csv dùng **second**
cho cột total_s. Đây là wall-clock của mỗi giai đoạn, không phải tổng CPU time
của các thread.

| Trường JSON trong metrics | Nội dung đo/ghi |
|---|---|
| schedule | static hoặc dynamic; dynamic có chunk size 1 |
| threads_actual | Số thread trong team hash; bằng 1 nếu không tạo team |
| buffer_size_bytes | 262144 byte (256 KiB) cho mỗi buffer đọc |
| files_scanned | Số đường dẫn regular file nhận ở lần quét đầu |
| files_hashed | Số file thuộc nhóm kích thước có ít nhất hai file |
| hash_bytes_read | Tổng size ứng viên đã hash thành công; mỗi ứng viên đọc toàn bộ một lần |
| verify_bytes_read | Byte đọc thực tế từ cả hai stream trong các phép so sánh, gồm buffer cuối có thể dừng sớm |
| byte_comparisons | Số lần gọi so sánh một file với đại diện |
| scan_ms | Quét đầu, mở kiểm tra đọc, sắp xếp, kiểm tra output alias và lập nhóm/ứng viên |
| hash_ms | Chuẩn bị vòng lặp và thực hiện hash, gồm OpenMP setup/đồng bộ |
| verify_ms | Gom bucket theo size/digest, so sánh byte, lập và sắp xếp nhóm kết quả |
| stability_ms | Quét lại, mở kiểm tra đọc và đối chiếu path/size/mtime |
| detect_ms | Từ đầu detect đến sau stability; chưa gồm copy snapshot cuối, ghi JSON hoặc toàn bộ startup |

Chỉ dùng total_s đo bởi script ngoài để tính speedup toàn chương trình.
Không cộng các stage rồi coi đó là thời gian đầy đủ của tiến trình; output
checks, serialize/ghi/rename JSON và startup còn ở ngoài hoặc giữa các mốc đo.

## 3. Thuật toán

~~~text
Quét file -> nhóm kích thước -> giữ nhóm >= 2 file
    -> SHA-256 toàn file bằng OpenMP
    -> nhóm (kích thước, digest)
    -> xác minh byte, tạo nhóm tương đương
    -> kiểm tra lại dataset -> ghi JSON
~~~

**Quét:** duyệt regular files đệ quy, giữ file ẩn/rỗng và từng đường dẫn
hardlink; bỏ symlink file/thư mục. Không dùng skip_permission_denied.
Ngay cả file có kích thước duy nhất cũng được thử mở đọc để không âm thầm
bỏ lỗi quyền. Lưu path, size và mtime để kiểm tra ổn định sau này.

**Lọc kích thước:** hai file khác kích thước chắc chắn khác byte. Vì vậy
nhóm chỉ có một file không cần được hash.

**Hash:** mỗi tác vụ mở binary stream, buffer 256 KiB và EVP context riêng:

~~~text
EVP_MD_CTX_new
EVP_DigestInit_ex(... EVP_sha256 ...)
EVP_DigestUpdate(buffer_0)
EVP_DigestUpdate(buffer_1)
...
EVP_DigestFinal_ex
EVP_MD_CTX_free
~~~

Các Update nối tiếp trên cùng context vẫn tạo SHA-256 của toàn bộ chuỗi
byte theo thứ tự. Buffer dùng để đọc tiết kiệm RAM; đây không phải fingerprint
ghép các hash chunk. Digest dài 32 byte, lưu trực tiếp trong mảng.
File rỗng được hash bình thường. Kiểm tra mã trả về OpenSSL, lỗi stream,
tổng byte đọc và metadata trước/sau.

**Xác minh:** bucket có khóa (size, toàn bộ digest). Hash trùng chỉ là ứng viên.
Với từng file, so sánh byte với đại diện của mỗi nhóm tương đương trong bucket.
Nếu giống, thêm vào nhóm; nếu khác mọi đại diện, tạo nhóm mới. Chỉ xuất nhóm >= 2 file.

Ví dụ collision giả lập: a=AAA, b=BBB, c=AAA, d=BBB cùng digest.
Kết quả phải là {a,c}, {b,d}. So sánh tất cả với một đại diện rồi loại các
file khác nó sẽ làm mất nhóm thứ hai. Cách triển khai này giữ được cả hai nhóm.
So sánh byte đọc từng buffer, dừng sớm khi thấy khác.

### Vì sao kết quả đúng?

Giả sử dữ liệu bất biến và tất cả I/O thành công:

1. Hai file giống byte có cùng kích thước, nên luôn cùng qua bước lọc size.
2. SHA-256 xác định theo nội dung, nên hai file đó luôn vào cùng bucket.
3. So sánh byte với đại diện tạo các lớp tương đương trong từng bucket:
   chỉ thêm file khi nội dung thật giống; nếu khác thì thử lớp khác hoặc tạo lớp mới.
4. Vì vậy file trùng không bị bỏ sót, còn file khác byte không bị gom nhầm kể cả
   khi hash collision. Sau đó bỏ lớp một phần tử và sắp xếp chỉ thay cách trình bày.

Bảo đảm trên dựa vào bước xác minh byte và giả định dữ liệu không đổi.
Unit test cưỡng bức collision kiểm tra riêng logic tách lớp, không tạo collision
SHA-256 thật.

## 4. OpenMP và dữ liệu dùng chung

Vùng parallel chỉ nằm ở bước hash. Scan, gom nhóm, verify và ghi JSON
hiện chạy tuần tự.

Đoạn sau rút gọn để giải thích; vòng lặp đầy đủ nằm trong src/full_hash.cpp:

~~~cpp
#pragma omp parallel num_threads(requested) default(none) shared(candidates, errors, actual, count)
{
    #pragma omp single
    actual = omp_get_num_threads();
    #pragma omp for schedule(runtime)
    for (...) {
        // Hash file i, write digest/error slot i only.
    }
}
~~~

| Dữ liệu | Cách sử dụng |
|---|---|
| candidates | Cấp phát xong trước parallel, iteration i ghi digest i |
| errors | Cấp phát sẵn; iteration i chỉ ghi errors[i] |
| Path, size, mtime | Chỉ đọc trong parallel |
| Stream, buffer, EVP context | Biến riêng bên trong mỗi lời gọi hash_file |
| actual | Một thread ghi bằng single, đọc sau parallel |
| Gom nhóm và counters verify | Thực hiện tuần tự |

Không có push_back chung hoặc critical bao quanh đọc/hash. Exception được
bắt trong iteration, lưu exception_ptr rồi ném lại ở thread chính sau parallel.
Implicit barrier ở cuối for/parallel bảo đảm digest đã hoàn tất trước gom nhóm.

omp_set_dynamic(0) yêu cầu không tự giảm team theo dynamic teams, nhưng
OMP_THREAD_LIMIT vẫn có thể giới hạn số thực tế. JSON giữ threads là số
yêu cầu; metrics.threads_actual là số thực tế. Không có ứng viên thì không
tạo team, ghi số thực tế 1.

- static: chia iteration thành các phần liên tiếp trước, overhead thấp nhưng có thể lệch tải.
  Danh sách ứng viên hiện được duyệt theo nhóm kích thước tăng dần, nên các
  phần liên tiếp có thể có tổng byte khác nhau.
- dynamic,1: lần lượt cấp từng file, thường cân tải tốt hơn khi size khác nhau.
- omp_set_schedule + schedule(runtime) cho phép dùng cùng một thân vòng lặp.
- --threads 1 là cùng thuật toán với bản nhiều thread, dùng làm baseline.
- Đơn vị chia việc là file. Một file đơn lẻ không được nhiều thread hash đồng thời.

## 5. An toàn và giới hạn

- Chỉ đọc nội dung nguồn; không xóa, sửa hoặc đổi quyền.
- Từ chối output trong input, symlink output và hardlink output tới nguồn;
  giải symlink ở thư mục cha khi kiểm tra vị trí.
- Ghi temporary file tạo độc quyền bên cạnh output, kiểm tra fwrite/flush/close,
  rồi rename. Lỗi không công bố JSON đang viết dở.
- Linux cho phép thay output thường bằng rename. Windows có thể từ chối thay
  output tồn tại; khi đó báo lỗi và giữ file cũ.
- Filename không phải UTF-8 bị báo lỗi thay vì đổi tên hay xuất JSON hỏng.
- Kiểm tra size/mtime trước/sau đọc và quét lại file set trước khi detect kết thúc.
  Phát hiện được thay đổi thông thường, thêm/xóa file và metadata thay đổi.
- Đây không phải filesystem snapshot. Thay đổi giữ nguyên size/mtime hoặc xảy ra
  sau kiểm tra cuối có thể không phát hiện. Dataset bất biến vẫn là tiền điều kiện;
  không tuyên bố giải quyết mọi TOCTOU.
- Hardlink không tương ứng với nhiều bản sao vật lý có thể giải phóng.
- Scan/verify tuần tự, overhead, cache và băng thông I/O đều có thể giới hạn speedup.

## 6. Độ phức tạp

N là số file; H là số ứng viên hash; B là tổng byte của ứng viên; p số thread;
b là buffer size; V là byte verify và C là số phép so sánh byte đã gọi.
L là tổng độ dài đường dẫn được lưu. Khi ghi O(N log N) dưới đây, coi chi phí
so sánh khóa/path là cố định; đường dẫn dài làm tăng thêm chi phí xử lý chuỗi.

- Duyệt/metadata/open: tỷ lệ N và cấu trúc thư mục, phụ thuộc filesystem.
  Hàm scan còn sắp xếp file theo path nên có thêm O(N log N) phép so sánh.
- Gom nhóm bằng std::map: O(N log N), digest cố định 32 byte.
- Hash: phần xử lý nội dung là O(B), cộng khởi tạo/mở file và buffer mỗi tác vụ;
  với cách cấp phát hiện tại, công việc khởi tạo buffer là O(H*b).
  Khi coi b cố định, tổng là O(B + H), ngoài chi phí filesystem thực tế.
  Chia phần hash cho p chỉ là lý tưởng khi đủ file cân tải và CPU/I/O đáp ứng,
  không phải bảo đảm wall-clock.
- Verify: O(V + C*b), gồm buffer được khởi tạo trong mỗi phép so sánh;
  với b cố định là O(V + C). File rỗng vẫn có chi phí mở/khởi tạo dù V = 0.
  Nhóm k bản sao thường có k−1 phép so sánh với đại diện.
  Nhiều nội dung khác nhau cùng bucket do collision có thể cần O(k²) phép so sánh.
- RAM: O(N + L + p*b), gồm metadata/container/path và JSON output có kích thước
  tỷ lệ các path được xuất; không nạp toàn bộ nội dung file. Verify tuần tự có
  thêm hai buffer O(b). Quét lại giữ thêm snapshot O(N + L) và tăng chi phí metadata.

## 7. Kiểm thử

CTest Release có ba target:

1. full_hash_unit: vector SHA-256 của chuỗi rỗng, abc, một triệu ký tự a;
   collision cưỡng bức và metadata cũ.
2. full_hash_contract: 7 test case Python. Ma trận 32 lượt
   (2 schedule × 4 số thread × 2 lần), oracle byte độc lập, binary NUL,
   đầu/cuối giống nhưng giữa khác, biên buffer, Unicode/escaping,
   hidden/nested, symlink/hardlink, CLI, quyền đọc/ghi, output alias,
   invalid UTF-8 và runtime giới hạn thread.
3. full_hash_shared_experiment: đọc manifest chung, chạy detector và tạo summary;
   kiểm tra dữ liệu bị sửa, output đã tồn tại và build không phải Release bị từ chối.
   Target này chỉ thêm cho build Release vì benchmark yêu cầu Release.

Test quyền chạy bằng user không phải root trên /tmp Linux. Fixture tự thu dọn.
Kiểm tra hash nguồn trước/sau để phát hiện việc chương trình sửa nội dung nguồn.

~~~bash
cmake -S methods/full_hash -B build/full_hash_sanitize \
  -DCMAKE_BUILD_TYPE=Debug -DFULL_HASH_BUILD_TESTS=ON -DFULL_HASH_SANITIZERS=ON
cmake --build build/full_hash_sanitize -j 4
ctest --test-dir build/full_hash_sanitize --output-on-failure
~~~

AddressSanitizer/UndefinedBehaviorSanitizer giúp tìm lỗi bộ nhớ/undefined behavior;
không tự chứng minh loại trừ mọi data race.

## 8. Benchmark trên dataset chung (main f54142f)

Python >= 3.9. Chỉ sinh dữ liệu khi thư mục datasets/common chưa tồn tại:

~~~bash
python3 tools/generate_dataset.py --root datasets/common --seed 20261030
~~~

Nếu đã có, xác minh và giữ nguyên dữ liệu:

~~~bash
python3 tools/generate_dataset.py --root datasets/common --verify
python3 tools/tests/test_generate_dataset.py

python3 methods/full_hash/tools/experiment.py \
  --exe build/full_hash/dedup_full --build-dir build/full_hash \
  --root datasets/common --output results/full_hash/shared_reproduce_01 --runs 7
~~~

Runner mới **không tự sinh dataset riêng**. Nó đọc manifest.json và dùng oracle
byte của công cụ chung để kiểm tra toàn bộ suite trước/sau benchmark. Manifest
và dữ liệu phải giữ nguyên. --root mặc định là datasets/common từ gốc repo;
--dataset-root là tên thay thế cho cùng tham số đọc dataset đã có.

--output phải là thư mục chưa tồn tại và ở ngoài suite. --build-dir trỏ đến
CMake build Release; runner kiểm tra binary được đo khớp binary trong build này,
kể cả khi chép executable sang filesystem Linux. Nếu dùng build CMake gốc,
truyền --build-dir build/all. Single-config CMake Release được hỗ trợ.

Mặc định chọn mọi dataset, threads 1/2/4/8, cả static/dynamic, 7 lượt đo và một
warm-up mỗi cấu hình: **616 lượt đo + 88 warm-up** cho suite 11 dataset.
Có thể chọn --datasets d1_small d2_large, --schedules dynamic hoặc --threads 1 2 4;
luôn phải có baseline 1 thread và --runs >= 5.

Dataset mặc định của main mới: D1 1.000 file × 4 KiB; D2 8 × 8 MiB; D3 hỗn hợp;
D4 200 file × 4 KiB mỗi tỷ lệ; D5 cùng size khác nội dung; D6 cùng đầu/cuối;
D7/D8 cho edge case và links. D4 có tên d4_ratio_0/20/50/80, D5 là d5_equal_size,
D6 là d6_same_ends. Quy mô chính xác lấy từ manifest, không từ tên thư mục.

| Artifact | Nội dung |
|---|---|
| manifest.json | Bản sao manifest dùng chung đã được kiểm tra |
| environment.json | Máy, filesystem, Release cache, source/binary/manifest SHA-256 |
| dataset/schedule/*.json | Mọi warm-up và lượt đo |
| raw.csv | Thời gian subprocess và metrics, lưu sau từng cấu hình hoàn tất |
| summary.csv | Chỉ ghi sau khi toàn bộ benchmark và kiểm tra cuối đều thành công |
| *.png và *.svg | Runtime, speedup, efficiency và tỷ lệ trùng |

Runner kiểm tra JSON/ground truth và số thread thực tế ở từng lượt.
Sau cùng xác minh dữ liệu/manifest bất biến rồi mới công bố summary.
Không dùng các số đo dở dang nếu runner thất bại.

perf_counter quanh subprocess đo startup, scan, hash, verify, stability và ghi
xong output. metrics.detect_ms không gồm ghi JSON. Byte read là byte logic từ
stream, không phải lượng I/O vật lý qua ổ đĩa khi có cache.

~~~text
Speedup(p) = median T(1) / median T(p)
Efficiency(p) = Speedup(p) / p * 100%
~~~

Baseline dùng riêng cho mỗi schedule. Cách vẽ đã được kiểm chứng trên máy này
dùng **Windows Python**, chạy trong PowerShell từ D:\Project\TTSS.
Matplotlib chỉ cần cho script vẽ; dependency được cài trong build/python-deps:

~~~powershell
# Chỉ cài khi thư mục dependency này chưa có.
if (-not (Test-Path -LiteralPath build/python-deps/matplotlib)) {
  python -m pip install --target build/python-deps matplotlib
}
python methods/full_hash/tools/plot_results.py results/full_hash/shared_reproduce_01
~~~

Trên máy hiện tại build/python-deps chứa wheel Windows; dùng Windows Python cho
bước vẽ này. Không dùng các dependency Windows đó trong Python Ubuntu WSL.
Benchmark C++ vẫn chạy trong Ubuntu; bước vẽ chỉ đọc CSV/metadata sau khi đo xong.
Báo cáo hiện hành: [benchmark dataset chung](full_hash_benchmark.md).

Số liệu trước cập nhật main dùng dataset riêng được lưu tại
[báo cáo lịch sử](full_hash_benchmark_legacy.md). Script legacy_experiment.py chỉ
để tái lập các số liệu cũ; không dùng nó làm benchmark chung.

## 9. Lộ trình review cho Tường

1. [include/full_hash.hpp](../methods/full_hash/include/full_hash.hpp): Options, File, Digest, Group và Metrics.
2. [src/main.cpp](../methods/full_hash/src/main.cpp): CLI, gọi detect/write_result và exit code.
3. [src/full_hash.cpp](../methods/full_hash/src/full_hash.cpp), hàm scan: chọn file, bỏ symlink, lưu metadata.
4. hash_file: buffer và vòng đời EVP.
5. detect: lọc size và OpenMP; dữ liệu shared/local và barrier.
6. verify_candidates: đại diện và tách collision.
7. write_result: JSON, output alias và temporary file.
8. Test và benchmark CSV để nối code với kết quả thực tế.

Câu hỏi thuyết trình:

- Vì sao file khác kích thước được loại trước hash?
- Vì sao nhiều Update vẫn tạo SHA-256 toàn file?
- Đơn vị chia việc là file hay block?
- Vì sao ghi candidates[i] an toàn còn push_back chung có thể race?
- Barrier có tác dụng gì trước gom nhóm?
- Vì sao cùng hash vẫn phải xác minh byte?
- Tại sao 8 thread có thể chậm hơn 2/4? Duplicate nhiều ảnh hưởng verify thế nào?
- Logical bytes read có phải lượng đọc vật lý của ổ đĩa không?
- Vì sao dùng T(1) của chính full_hash để tính OpenMP speedup?

## 10. Nguồn tham khảo

- [Henson (2003)](https://www.usenix.org/legacy/events/hotos03/tech/full_papers/henson/henson.pdf)
  và [Black (2006)](https://www.usenix.org/legacy/event/usenix06/tech/full_papers/black/black_html/index.html):
  hai quan điểm về compare-by-hash; contract vẫn yêu cầu byte verification.
  Nhận định về SHA-1 trong bài mang bối cảnh lịch sử.
- [Policroniades & Pratt (2004)](https://www.usenix.org/legacy/publications/library/proceedings/usenix04/tech/general/full_papers/policroniades/policroniades_html/index.html):
  whole-file/fixed-block/content-defined chunking; không dùng số đo cũ cho đồ án này.
- [rdfind](https://github.com/pauldreik/rdfind/blob/main/README.md#algorithm):
  tham khảo lọc size; xử lý rỗng/hardlink theo contract riêng của nhóm.
- [FIPS 180-4, §6.2](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf):
  SHA-256 256 bit, xử lý block theo thứ tự.
- [OpenMP 5.2 parallel](https://www.openmp.org/spec-html/5.2/openmpse57.html),
  [default clause](https://www.openmp.org/spec-html/5.2/openmpsu35.html),
  [OpenMP 5.1 loop/schedule](https://www.openmp.org/spec-html/5.1/openmpsu48.html):
  shared/private, scheduling, implicit barrier. Dùng trang chính thức 5.1 cho
  loop vì trang schedule 5.2 đã trả 404 khi tra cứu.
- [OpenSSL EVP](https://docs.openssl.org/3.5/man3/EVP_DigestInit/):
  streaming API, lifecycle và mã trả về.
