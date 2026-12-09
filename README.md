# Parallel Duplicate File Detection Using OpenMP

> **Đồ án môn Tính toán song song** · C++17 · OpenMP · File Systems · Benchmarking  
> **Nhóm:** 4 thành viên · **Trạng thái:** Cả bốn phương pháp đã triển khai; xem báo cáo kiểm chứng chung

## 1. Giới thiệu

Dự án nghiên cứu và triển khai **4 phương pháp phát hiện tệp trùng lặp (duplicate files)** bằng C++ và OpenMP. Mỗi thành viên chịu trách nhiệm **một phương pháp độc lập**, có thể phát triển, biên dịch và kiểm thử mà **không cần chờ mã nguồn** từ thành viên khác.

Cả nhóm cùng tuân thủ một **hợp đồng giao tiếp (CLI + JSON)**, một bộ dữ liệu kiểm thử và một quy trình benchmark. Nhờ đó, kết quả của 4 chương trình có thể được đối chiếu và so sánh công bằng, ngay cả khi cấu trúc mã nguồn bên trong hoàn toàn khác nhau.

### Mục tiêu

1. Phát hiện chính xác các nhóm file có **nội dung giống hệt nhau theo byte**.
2. Nghiên cứu 4 cách tiếp cận khác nhau; với mỗi cách, triển khai chế độ **1 luồng** và **nhiều luồng bằng OpenMP**.
3. Đánh giá hiệu năng theo số luồng, số file, kích thước file, tỷ lệ trùng lặp và đặc tính I/O.
4. Giải thích được **khi nào song song hóa có lợi, khi nào bị giới hạn bởi I/O hoặc overhead**.
5. Tạo kết quả có thể tái lập để phục vụ báo cáo và thuyết trình.

### Phạm vi bài toán

Hai file được xem là **trùng lặp** khi toàn bộ nội dung byte giống nhau, không phân biệt tên, phần mở rộng hoặc thư mục chứa.

- ✅ Phát hiện bản sao của PDF, ảnh, video, tệp nhị phân, tệp rỗng, v.v.
- ✅ Trả về **nhóm đường dẫn trùng lặp**, không tự động xóa hay chỉnh sửa file.
- ❌ **Không** phát hiện ảnh trông giống nhau nhưng khác byte (*near-duplicate images*).
- ❌ **Không** triển khai khử trùng lặp các khối dữ liệu trên ổ đĩa (*block-level deduplication*).

**Quy tắc bắt buộc:** Đối với các phương pháp dùng hash, hash trùng chỉ tạo ra *ứng viên*; cần **xác minh byte-by-byte** trước khi kết luận trùng, vì va chạm hash về mặt lý thuyết vẫn có thể xảy ra.

---

## 2. Phân công 4 thành viên — làm song song, không phụ thuộc nhau

| Thành viên | Phương pháp | Đơn vị song song chính | Phạm vi mã nguồn |
|---|---|---|---|
| **Trí (thành viên 1)** | **Parallel Byte-by-Byte Comparison** | Các nhóm ứng viên / phép so sánh độc lập | `methods/byte_compare/` |
| **Tường (thành viên 2)** | **Parallel Full-File Hashing** | Các file được hash độc lập | `methods/full_hash/` |
| **Tùng (thành viên 3)** | **Parallel Multi-Stage Hashing** | Các file ở từng giai đoạn lọc và hash | `methods/multi_stage/` |
| **Tuấn (thành viên 4)** | **Parallel Chunk-Based Hashing** | Các chunk của cùng một file | `methods/chunk_based/` |

**Không có quan hệ phụ thuộc theo thứ tự 1 → 2 → 3 → 4.** Ví dụ, Tùng tự gọi thư viện hash trong chương trình của mình; **không phải chờ Tường** hoàn thành hàm SHA-256. Tuấn tự xây dựng cách đọc chunk và cách tổng hợp fingerprint; không phụ thuộc vào Tùng.

### 2.1. Trí — Parallel Byte-by-Byte Comparison

**Ý tưởng:** Không sử dụng hash để quyết định nội dung file; so sánh các file trực tiếp từng khối byte.

**Pipeline:**

```text
Quét file → Nhóm theo kích thước → So sánh trực tiếp → Nhóm file trùng
```

**OpenMP:** Ưu tiên xử lý **các nhóm kích thước** độc lập bằng `parallel for`. Bên trong một nhóm, có thể so sánh lần lượt với các file đại diện để tạo các nhóm tương đương, tránh việc nhiều luồng cùng sửa một danh sách kết quả. Nếu có một nhóm cực lớn, có thể nghiên cứu thêm song song hóa các phép so sánh, nhưng phải chứng minh tính đúng đắn của thao tác gom nhóm.

**Nghiên cứu:** So sánh byte có ưu thế khi các file khác nhau rất sớm không? Có bị chậm khi nhiều file giống nhau và phải đọc lại nhiều lần không?

**Đầu ra cần có:** bản 1 luồng, bản OpenMP, báo cáo số phép so sánh và thời gian.

### 2.2. Tường — Parallel Full-File Hashing

**Ý tưởng:** Lọc theo kích thước, tính **SHA-256 toàn bộ file** để phân nhóm ứng viên, sau đó xác minh bằng byte comparison.

**Pipeline:**

```text
Quét file → Nhóm theo kích thước → SHA-256 toàn file → Nhóm hash → Xác minh byte
```

**OpenMP:** Hash các file độc lập bằng `parallel for` (thử `static` và `dynamic`). Mỗi luồng phải có stream, buffer và trạng thái digest riêng; kết quả hash ghi vào vị trí riêng trong mảng được cấp phát trước.

**Nghiên cứu:** Tốc độ tăng thế nào khi tăng số luồng? Với file lớn và SSD/HDD, I/O có trở thành nút thắt không?

**Đầu ra cần có:** bản 1 luồng, bản OpenMP, thời gian hash và tổng thời gian.

**Triển khai hiện tại:** `methods/full_hash/` dùng bản từ `feat/complete-four-methods`: SHA-256 toàn file, xác minh byte, OpenMP dynamic theo file, buffer 64 KiB và Reader POSIX. Xem [hướng dẫn hiện hành](methods/full_hash/README.md). Tài liệu `docs/full_hash*.md` và số đo cũ của Tường được giữ làm lịch sử, không mô tả phiên bản hiện tại.

### 2.3. Tùng — Parallel Multi-Stage Hashing

**Ý tưởng:** Chỉ đọc toàn bộ những file còn khả năng trùng sau các bước lọc rẻ hơn.

**Pipeline:**

```text
Quét file → Nhóm theo kích thước
         → Hash 64 KiB đầu file
         → Hash 64 KiB cuối file
         → SHA-256 toàn bộ file ứng viên
         → Xác minh byte
```

**OpenMP:** Hash nhiều file đồng thời **trong mỗi giai đoạn**. Sau mỗi giai đoạn, gom các file có fingerprint giống nhau và chỉ đưa nhóm có ít nhất 2 file sang giai đoạn sau. Với file ngắn, phải xử lý đoạn đầu/cuối có thể chồng lấp hoặc trùng nhau theo một quy tắc nhất quán.

**Nghiên cứu:** Giảm được bao nhiêu dữ liệu đọc so với full hashing? Thử các dataset có file cùng phần đầu/cuối nhưng khác phần giữa để chứng minh **partial hash không đủ để kết luận trùng**.

**Đầu ra cần có:** bản 1 luồng, bản OpenMP, số file còn lại và thời gian ở từng giai đoạn.

**Triển khai hiện tại:** `methods/multi_stage/` đã có CLI/JSON Contract v1.0, OpenMP, kiểm thử correctness và công cụ benchmark riêng; sử dụng bộ dataset chung của nhóm. Xem [hướng dẫn chạy](methods/multi_stage/note.md), [thiết kế](methods/multi_stage/design.md) và [số đo thử](methods/multi_stage/benchmark_report.md).

### 2.4. Tuấn — Parallel Chunk-Based Hashing

**Ý tưởng:** Thay vì chỉ song song hóa theo file, chia **một file lớn** thành các chunk cố định (đề xuất 1 MiB), tính hash của các chunk đồng thời, rồi tạo fingerprint của cả file theo một quy tắc xác định.

**Pipeline:**

```text
Quét file → Nhóm theo kích thước
         → Chia mỗi file thành các chunk 1 MiB
         → Tính SHA-256 từng chunk bằng OpenMP
         → Tổng hợp fingerprint theo thứ tự chunk
         → Nhóm fingerprint → Xác minh byte
```

**OpenMP:** Sử dụng `parallel for` hoặc `task` trên các chunk. Mỗi tác vụ đọc bằng offset độc lập (ví dụ `pread` trên hệ POSIX) hoặc luồng đọc riêng; **không dùng chung một file stream rồi gọi `seek/read` từ nhiều luồng mà không có bảo vệ**. Kết quả `chunk_hash[i]` được ghi đúng vào chỉ số `i`; việc tổng hợp tiến hành theo **thứ tự chunk gốc**, không theo thứ tự các luồng hoàn thành.

**Quy tắc fingerprint đề xuất:**

```text
chunk_size = 1 MiB
h_i = SHA256(chunk_i)
fingerprint = SHA256(
    domain_separator || file_size || chunk_size || chunk_count ||
    h_0 || h_1 || ... || h_(chunk_count-1)
)
```

Trong đó `domain_separator` là một chuỗi cố định để nhận diện phiên bản thuật toán; các số nguyên phải được mã hóa nhị phân với **độ dài byte và thứ tự byte cố định** (ví dụ `uint64` big-endian). Cùng một nội dung phải luôn cho cùng fingerprint, bất kể số luồng hoặc lịch xử lý.

**Lưu ý rất quan trọng:** Fingerprint này **không phải** SHA-256 của nguyên file, cũng **không phải** BLAKE3. Đây là một sơ đồ hash phân cấp tự thiết kế để làm thực nghiệm; việc nhóm file theo fingerprint vẫn cần **xác minh byte**. Không nên tuyên bố tương đương với BLAKE3 nếu chưa triển khai đúng đặc tả tree hashing của BLAKE3.

**Nghiên cứu:** Với ít file rất lớn, song song hóa *bên trong file* có lợi hơn hash theo file không? Khi nào hiệu quả bị giới hạn bởi băng thông ổ đĩa, overhead chia chunk hoặc bộ nhớ?

**Đầu ra cần có:** bản 1 luồng, bản OpenMP, thử nhiều chunk size (tùy chọn), thời gian đọc/hash/tổng hợp.

---

## 3. Quy chuẩn chung bắt buộc (Contract v1.0)

> **Mọi thành viên phải đọc phần này trước khi viết code.** Không bắt buộc dùng chung class/hàm, chỉ cần tuân thủ cùng hành vi đầu vào–đầu ra.

### 3.1. Ngôn ngữ và công cụ

- **C++17**, **OpenMP**, **CMake**; cấu hình benchmark ở chế độ `Release` (ví dụ `-O3`).
- Người dùng hash có thể sử dụng **OpenSSL EVP API** để tính SHA-256.
- Linux là môi trường benchmark chính được đề xuất. Có thể phát triển trên macOS, nhưng đo benchmark chính thức nên dùng **một máy, một hệ điều hành, một loại cấu hình build**.
- Không dùng một bản executable của thành viên khác như một thành phần bắt buộc lúc chạy.
- Mỗi phương pháp phải chạy được với **1 luồng** và với **N luồng** chỉ bằng cách đổi tham số `--threads`.

### 3.2. Giao diện dòng lệnh (CLI)

Mỗi chương trình cần nhận **cùng 3 tham số bắt buộc**:

```bash
./dedup_<method> --input <directory> --threads <N> --output <result.json>
```

| Tham số | Ý nghĩa | Quy tắc |
|---|---|---|
| `--input` | Thư mục nguồn | Tồn tại, là thư mục, quét đệ quy |
| `--threads` | Số luồng OpenMP | Số nguyên dương (`>= 1`) |
| `--output` | Vị trí ghi JSON kết quả | UTF-8, tạo thư mục cha nếu cần hoặc báo lỗi rõ ràng |
| `--help` | Hướng dẫn sử dụng | Khuyến nghị hỗ trợ |

Ví dụ tên executable **sẽ được tạo sau khi triển khai**:

```bash
./dedup_byte  --input ./datasets/common/d1_small --threads 4 --output ./results/byte_compare/d1_small/threads_4_run_01.json
./dedup_full  --input ./datasets/common/d1_small --threads 4 --output ./results/full_hash/d1_small/threads_4_run_01.json
./dedup_multi --input ./datasets/common/d1_small --threads 4 --output ./results/multi_stage/d1_small/threads_4_run_01.json
./dedup_chunk --input ./datasets/common/d1_small --threads 4 --output ./results/chunk_based/d1_small/threads_4_run_01.json
```

- Exit code `0`: chạy thành công và xử lý đầy đủ file thuộc phạm vi.
- Exit code **khác `0`**: đầu vào không hợp lệ, lỗi đọc file, lỗi ghi output, v.v. Lỗi phải hiển thị rõ trên `stderr` và/hoặc trong trường `errors` của JSON.
- Không in thông tin debug vào file JSON. Thời gian chuẩn dùng cho so sánh sẽ do **script benchmark bên ngoài** đo.

### 3.3. Định dạng JSON thống nhất

Ví dụ `result.json`:

```json
{
  "schema_version": "1.0",
  "method": "multi_stage",
  "threads": 4,
  "duplicate_groups": [
    {
      "size_bytes": 1048576,
      "files": ["backup/a_copy.bin", "data/a.bin"]
    },
    {
      "size_bytes": 0,
      "files": ["empty/1.txt", "empty/2.txt"]
    }
  ],
  "errors": []
}
```

**Yêu cầu:**

1. `method` nhận một trong bốn giá trị: `byte_compare`, `full_hash`, `multi_stage`, `chunk_based`.
2. `threads` ghi lại số luồng được **yêu cầu**; nếu runtime thực tế sử dụng khác, có thể thêm `threads_actual` (không làm thay đổi trường bắt buộc).
3. `files` chứa **đường dẫn tương đối** so với `--input`, dùng `/` làm dấu phân cách, không có tiền tố `./`.
4. Mỗi `duplicate_group` phải có **ít nhất 2 file** và kích thước chính xác `size_bytes`.
5. Sắp xếp danh sách `files` theo thứ tự từ điển; sắp xếp các nhóm theo đường dẫn đầu tiên. Không phụ thuộc vào thứ tự thực thi của luồng.
6. Không được đưa cùng một đường dẫn vào hai nhóm. Các file không có bản trùng không xuất hiện trong `duplicate_groups`.
7. Với lượt chạy hợp lệ, `errors` phải là `[]`. Nếu đọc thiếu file hoặc dữ liệu thay đổi trong lúc quét, không được âm thầm trả về kết quả như thể đã thành công.
8. Có thể thêm một đối tượng `metrics` riêng cho thống kê nội bộ, nhưng test runner chỉ đối chiếu các trường chung ở trên.

### 3.4. Quy tắc xử lý file

- Quét **đệ quy** toàn bộ file thường (*regular files*), gồm cả file ẩn và file rỗng.
- **Bỏ qua symbolic link** và không đi theo symbolic link tới thư mục. Tránh duyệt vòng lặp.
- **Hardlink:** xem mỗi đường dẫn hardlink là một đường dẫn hợp lệ; có thể xuất hiện cùng một nhóm nếu byte giống nhau. Không coi số bản hardlink là dung lượng vật lý có thể giải phóng.
- Hai file có **cùng kích thước nhưng khác byte** không được xem là trùng.
- File rỗng có cùng nội dung; nếu có ít nhất 2 file rỗng, chúng tạo thành một nhóm.
- Dataset benchmark phải **bất biến trong lúc chạy**; không thiết kế kết quả thành công khi nội dung file đang bị thay đổi.
- Nếu không đọc được một file cần kiểm tra, chương trình phải **báo lỗi và exit khác 0** (không được tự ý loại file như một file duy nhất).
- Chỉ **đọc** dữ liệu. Tuyệt đối không tự động xóa, sửa, ghi đè hoặc thay đổi quyền của file nguồn.

### 3.5. Quy tắc an toàn khi dùng OpenMP

- Mỗi tác vụ phải có stream/buffer/trạng thái hash độc lập, hoặc cơ chế truy cập chia sẻ được đồng bộ đúng cách.
- Ưu tiên **cấp phát mảng kết quả trước** rồi ghi `result[i]` theo chỉ số riêng.
- Không đồng thời `push_back` vào một `std::vector` hay cập nhật `std::unordered_map` chung nếu chưa có đồng bộ.
- Không đặt toàn bộ thao tác đọc và hash trong một vùng `critical`: điều đó có thể khiến chương trình gần như tuần tự.
- Không giả định thứ tự hoàn thành của các luồng bằng thứ tự file/chunk.
- Với cả 1 và N luồng, **kết quả JSON sau khi bỏ trường `method`, `threads` phải tương đương về các nhóm duplicate**.

---

## 4. Cấu trúc repository dự kiến

```text
parallel-duplicate-detection/
├── README.md
├── CMakeLists.txt                   # Có thể bổ sung CMake gốc để build tất cả
│
├── methods/
│   ├── byte_compare/               # Trí — độc lập
│   │   ├── CMakeLists.txt
│   │   └── src/
│   ├── full_hash/                  # Tường — độc lập
│   │   ├── CMakeLists.txt
│   │   └── src/
│   ├── multi_stage/                # Tùng — độc lập
│   │   ├── CMakeLists.txt
│   │   └── src/
│   └── chunk_based/                # Tuấn — độc lập
│       ├── CMakeLists.txt
│       └── src/
│
├── tools/
│   ├── generate_dataset.py         # Sinh và kiểm tra dataset chung có seed cố định
│   ├── test_correctness.py         # Dự kiến: kiểm thử JSON và ground truth
│   └── benchmark.py                # Dự kiến: đo thời gian, xuất CSV
├── datasets/                       # Không commit dataset dung lượng lớn
│   └── common/                     # D1–D8 dùng chung cho cả bốn phương pháp
│       └── manifest.json           # Ground truth và thông số, ngoài từng input
├── results/                        # JSON/CSV/biểu đồ benchmark
│   ├── README.md                   # Quy ước lưu kết quả
│   ├── byte_compare/               # Trí
│   ├── full_hash/                  # Tường
│   ├── multi_stage/                # Tùng
│   └── chunk_based/                # Tuấn
└── docs/                           # Thiết kế, báo cáo, thuyết trình
```

> Đây là **cấu trúc mục tiêu**, không phải lời khẳng định tất cả thư mục/file đã được tạo. Các script chung và CMake gốc sẽ được bổ sung trong quá trình triển khai.

Mỗi thành viên quản lý JSON, CSV và biểu đồ trong `results/<phương_pháp_của_mình>/`. Đường dẫn ghi kết quả được truyền qua `--output`, không tự động chọn theo tên thành viên. Xem quy ước chi tiết tại [results/README.md](results/README.md).

**Quy tắc làm việc Git:** Mỗi người quản lý mã nguồn trong `methods/<phương_pháp_của_mình>/` và kết quả trong `results/<phương_pháp_của_mình>/`, làm việc trên nhánh riêng hoặc qua pull request. Thay đổi contract phải được cả nhóm chấp thuận trước, tránh một thành viên tự ý sửa định dạng kết quả khiến benchmark của người khác hỏng.

### Hợp đồng tích hợp

Không bắt buộc hợp nhất 4 thuật toán thành một hàm hoặc một executable. Giai đoạn cuối, nhóm có thể dùng **launcher** hoặc script benchmark gọi 4 executable theo **cùng CLI**. Như vậy tích hợp được mà không phải viết lại các thuật toán đã hoàn thành.

---

## 5. Dataset kiểm thử chung

Mỗi dataset phải có **ground truth**: tập nhóm file trùng chuẩn để test runner so sánh với đầu ra của từng chương trình. Nên sinh dữ liệu có `seed` cố định; không dùng timestamp hay dữ liệu ngẫu nhiên không thể tái lập.

Cả bốn phương pháp dùng **cùng bộ dữ liệu** tại `datasets/common/`, sinh bằng Python >= 3.9:

```bash
# Chỉ sinh một lần vào thư mục chưa tồn tại
python3 tools/generate_dataset.py --root datasets/common --seed 20261030

# Với bộ dữ liệu đã có, kiểm tra lại mà không thay đổi nội dung
python3 tools/generate_dataset.py --root datasets/common --verify
```

Script tạo 11 dataset bao phủ D1–D8; D4 có bốn thư mục cho các tỷ lệ 0%, 20%, 50%, 80%. Mặc định D1 có 1.000 file × 4 KiB, D2 có 8 file × 8 MiB; dùng `--small-files` và `--large-mib` để điều chỉnh quy mô. `manifest.json` lưu seed, thông số, danh sách file/checksum và các nhóm trùng chuẩn, không phụ thuộc phương pháp.

Mỗi lần chạy, truyền **một thư mục con** như `--input datasets/common/d1_small`; manifest nằm ngoài thư mục được quét. Giữ nguyên dataset khi đo; mỗi thành viên lưu output trong `results/<phương_pháp>/`. Xem [hướng dẫn dataset chung](datasets/README.md).

| Mã | Dataset | Mục đích |
|---|---|---|
| **D1** | Nhiều file nhỏ (ví dụ 10.000 × 4 KiB) | Overhead duyệt file, tạo tác vụ và hashing |
| **D2** | Ít file lớn (ví dụ 32 × 100 MiB) | Đánh giá parallelism bên trong file |
| **D3** | Kích thước hỗn hợp | Cân bằng tải và `schedule` |
| **D4** | Tỷ lệ file trùng 0%, 20%, 50%, 80% | Ảnh hưởng của tỷ lệ trùng |
| **D5** | File cùng kích thước nhưng khác nội dung | Khả năng lọc và xác minh |
| **D6** | File cùng 64 KiB đầu/cuối nhưng khác byte ở giữa | Phát hiện lỗi của partial hash |
| **D7** | File rỗng, file 1 byte, thư mục lồng nhau, tên Unicode | Tính đúng đắn ở trường hợp biên |
| **D8** | Symbolic link và hardlink (trên hệ hỗ trợ) | Tuân thủ quy chuẩn quét và nhóm |

Các kích thước trên chỉ là **gợi ý**, có thể giảm để phù hợp dung lượng ổ đĩa/RAM. Thông số thực tế phải được lưu cùng báo cáo benchmark.

### Bộ test bắt buộc

- [ ] Hai file khác tên nhưng giống byte → cùng nhóm.
- [ ] Hai file cùng kích thước nhưng khác byte → không cùng nhóm.
- [ ] Hai file khác kích thước → không cùng nhóm.
- [ ] Hai file cùng phần đầu/cuối nhưng khác phần giữa → không cùng nhóm.
- [ ] Nhiều bản sao trùng nhau → xuất đúng **một nhóm**.
- [ ] Hai hoặc nhiều file rỗng → nhóm đúng.
- [ ] File đơn lẻ → không xuất nhóm.
- [ ] Thư mục lồng nhau, file ẩn, đường dẫn Unicode → đúng.
- [ ] Symbolic link được bỏ qua; hardlink theo quy tắc ở trên.
- [ ] File không đọc được → báo lỗi, không trả về thành công giả.
- [ ] Chạy 1, 2, 4, 8 luồng (khi phần cứng phù hợp) → kết quả nhóm file **giống nhau**.
- [ ] Lặp lại nhiều lần → JSON có **thứ tự ổn định**.

---

## 6. Quy chuẩn benchmark và so sánh công bằng

### 6.1. Cấu hình đo

- Sử dụng **cùng một máy**, cùng phiên bản compiler, cùng build `Release`, cùng dataset và cùng trạng thái hệ thống.
- Thử `--threads 1, 2, 4, 8` (chỉ chọn số luồng phù hợp CPU). Bản 1 luồng phải sử dụng **cùng thuật toán** với bản N luồng.
- Mỗi cấu hình chạy **tối thiểu 5 lần**, ưu tiên 7 lần; báo cáo **median** và độ phân tán nếu có.
- Để benchmark đơn giản, thống nhất **warm-cache**: chạy một lượt khởi động trước khi đo. Nếu thử cold-cache, phải ghi rõ cách kiểm soát cache và tách thành một bảng kết quả khác.
- Không chạy các phép benchmark của 4 người **đồng thời** trên cùng máy: chúng sẽ tranh chấp CPU/ổ đĩa, làm sai lệch kết quả.
- Dữ liệu không được thay đổi giữa các lần chạy. Kiểm tra tính đúng **trước** khi đưa thời gian vào báo cáo.
- Đo **wall-clock time của toàn chương trình** từ lúc bắt đầu quét cho đến khi tạo xong kết quả. Có thể báo cáo thêm thời gian từng giai đoạn.

### 6.2. Các chỉ số cần báo cáo

**Tăng tốc song song (trên cùng một phương pháp):**

$$
S_m(p)=\frac{T_m(1)}{T_m(p)}
$$

**Hiệu suất song song:**

$$
E_m(p)=\frac{S_m(p)}{p}\times100\%
$$

Trong đó `m` là phương pháp và `p` là số luồng.

| Chỉ số | Ý nghĩa |
|---|---|
| **Correctness** | Có khớp ground truth không (điều kiện bắt buộc) |
| **Total runtime (ms/s)** | Thời gian toàn quy trình |
| **Speedup** | Mức tăng tốc so với 1 luồng **của cùng phương pháp** |
| **Parallel efficiency** | Speedup chia số luồng |
| **Peak RSS** | Bộ nhớ RAM cực đại (nếu đo được) |
| **Logical bytes read** | Tổng byte được yêu cầu đọc, nếu triển khai bộ đếm chính xác |
| **Stage runtime** | Thời gian scan/hash/verify (nếu có) |

**Không được** lấy thời gian Trí chạy tuần tự chia cho thời gian Tùng chạy 8 luồng rồi gọi đó là “OpenMP speedup”. Đó là **so sánh tổng thể hai thuật toán**, chịu ảnh hưởng cả thiết kế thuật toán lẫn song song hóa.

### 6.3. Bảng kết quả mẫu (chưa có số đo)

| Method | Threads | Median total time (s) | Speedup | Efficiency | Correct |
|---|---:|---:|---:|---:|---|
| Byte comparison | 1 / 2 / 4 / 8 | TBD | TBD | TBD | TBD |
| Full hashing | 1 / 2 / 4 / 8 | TBD | TBD | TBD | TBD |
| Multi-stage | 1 / 2 / 4 / 8 | TBD | TBD | TBD | TBD |
| Chunk-based | 1 / 2 / 4 / 8 | TBD | TBD | TBD | TBD |

Nên vẽ: (1) thời gian theo số luồng, (2) speedup theo số luồng, (3) efficiency, (4) tốc độ/thời gian theo dataset, (5) lượng byte đọc theo phương pháp. Đường tham chiếu speedup lý tưởng là `S(p) = p`, **không phải** mục tiêu chắc chắn đạt được.

---

## 7. Hướng dẫn build và chạy (sau khi có mã nguồn)

### Linux (Ubuntu/Debian)

Cài các công cụ chung:

```bash
sudo apt update
sudo apt install build-essential cmake libomp-dev libssl-dev python3
```

Lệnh build dự kiến khi mỗi thư mục đã có `CMakeLists.txt`:

```bash
cmake -S methods/byte_compare -B build/byte_compare -DCMAKE_BUILD_TYPE=Release
cmake --build build/byte_compare -j
```

Thay `byte_compare` bằng `full_hash`, `multi_stage` hoặc `chunk_based` khi xây dựng phương pháp tương ứng. Tên và vị trí file executable được quy định bởi CMake của từng phương pháp; cần bảo đảm gọi được bằng tên đã thống nhất ở **mục 3.2** hoặc cung cấp script wrapper phù hợp.

### macOS (Homebrew)

Apple Clang thường cần cấu hình thêm để dùng OpenMP. Có thể sử dụng LLVM của Homebrew:

```bash
brew install llvm libomp openssl@3 cmake
```

Tùy CMake từng phương pháp, chỉ định compiler bằng `CMAKE_CXX_COMPILER` và đường dẫn OpenSSL phù hợp. **Không nên mặc định** phép đo giữa macOS và Linux có thể so sánh trực tiếp.

> **Lưu ý:** README này là đặc tả chung. Các lệnh build/run chỉ hoạt động sau khi thành viên tạo mã nguồn và file CMake tương ứng. Khi merge, mỗi người phải cập nhật phần hướng dẫn chạy của phương pháp mình.

---

## 8. Quy trình làm việc và tiêu chí hoàn thành

### Giai đoạn 1 — Chốt quy chuẩn (cả nhóm)

- [ ] Thống nhất README này là **Contract v1.0**.
- [ ] Chốt tên executable, JSON schema, quy tắc file rỗng/hardlink/symlink và xử lý lỗi.
- [ ] Tạo repository, 4 thư mục phương pháp, nhánh và quyền review.
- [ ] Hoàn thiện một bộ dataset rất nhỏ cùng ground truth để tất cả thành viên test độc lập.

### Giai đoạn 2 — Phát triển song song (từng thành viên)

- [ ] Tự viết toàn bộ thuật toán trong thư mục của mình.
- [ ] Có chế độ `--threads 1` và `--threads N`.
- [ ] Không có data race, không đọc thiếu/ghi dữ liệu nguồn.
- [ ] Chạy qua bộ test correctness chung.
- [ ] Viết tài liệu ngắn giải thích cách chia việc bằng OpenMP, dữ liệu chia sẻ và điểm đồng bộ.
- [ ] Mở pull request; không sửa code người khác nếu chưa thống nhất.

### Giai đoạn 3 — Tích hợp và đo chung

- [ ] Build được cả 4 phương pháp trên máy benchmark.
- [ ] Chạy cùng dataset và thu JSON theo chuẩn.
- [ ] So sánh nhóm duplicate với ground truth.
- [ ] Chạy benchmark **lần lượt** cho mỗi phương pháp.
- [ ] Lưu CSV, thông số máy, compiler, ổ đĩa, số luồng và cách quản lý cache.

### Giai đoạn 4 — Báo cáo và thuyết trình

- [ ] Mỗi người trình bày cơ sở thuật toán, cách áp dụng OpenMP, độ phức tạp và hạn chế.
- [ ] Phân tích tại sao mỗi phương pháp thắng/thua ở từng loại dataset.
- [ ] Phân biệt **tăng tốc do đổi thuật toán** và **tăng tốc do OpenMP**.
- [ ] Nêu các giới hạn: I/O bottleneck, scheduling overhead, cache, dung lượng RAM, hash collision và file thay đổi khi đang quét.

### Definition of Done cho từng thành viên

Một phương pháp chỉ được coi là hoàn thành khi: **(1)** build được độc lập; **(2)** tuân thủ CLI/JSON Contract v1.0; **(3)** vượt test correctness; **(4)** có bản 1 và nhiều luồng; **(5)** có số liệu benchmark tái lập được; **(6)** có giải thích chính xác phần OpenMP và những hạn chế.

---

## 9. Tài liệu tham khảo

1. Val Henson (2003). [An Analysis of Compare-by-hash](https://www.usenix.org/conference/hotos-ix/analysis-compare-hash). *9th Workshop on Hot Topics in Operating Systems (HotOS IX)*, USENIX.
2. Calicrates Policroniades và Ian Pratt (2004). [Alternatives for Detecting Redundancy in Storage Systems Data](https://www.usenix.org/conference/2004-usenix-annual-technical-conference/alternatives-detecting-redundancy-storage-systems). *USENIX Annual Technical Conference (USENIX ATC 04)*.
3. J. Black (2006). [Compare-by-Hash: A Reasoned Analysis](https://www.usenix.org/conference/2006-usenix-annual-technical-conference/compare-hash-reasoned-analysis). *USENIX Annual Technical Conference (USENIX ATC 06)*.
4. Paul Dreik. [Rdfind — Algorithm](https://github.com/pauldreik/rdfind/blob/main/README.md#algorithm). Tài liệu mô tả thuật toán.
5. National Institute of Standards and Technology (2015). [Secure Hash Standard (SHS) — FIPS 180-4](https://csrc.nist.gov/pubs/fips/180-4/upd1/final).
6. OpenMP Architecture Review Board (2021). [OpenMP Application Programming Interface, Version 5.2](https://www.openmp.org/spec-html/5.2/openmp.html).

---

## 10. Nguyên tắc chung của nhóm

> **Độc lập khi phát triển — thống nhất đầu vào/đầu ra — kiểm thử cùng ground truth — benchmark công bằng.**

Mỗi thành viên **không cần chờ người khác** để viết thuật toán. Điều cả nhóm phải thống nhất từ đầu không phải là code, mà là **hợp đồng kỹ thuật**: định nghĩa file trùng, hành vi xử lý lỗi, CLI, JSON output, dataset và phép đo hiệu năng.

Khi cần thay đổi contract, cập nhật phiên bản tài liệu và thống nhất với cả nhóm **trước khi** thay đổi code đang triển khai.

## 11. Tái lập toàn bộ phiên bản hiện tại

Cả bốn executable đã có thuật toán độc lập. Xem [báo cáo hoàn thiện](docs/completion_report.md),
[byte comparison](methods/byte_compare/README.md), [full hashing](methods/full_hash/README.md),
[multi-stage](methods/multi_stage/note.md) và [chunk-based](methods/chunk_based/README.md).
Các checklist/dòng dự kiến phía trên là đặc tả ban đầu; xem báo cáo và log cho
trạng thái thực thi hiện tại.

```bash
cmake -S . -B build-all -DCMAKE_BUILD_TYPE=Release
cmake --build build-all -j 4
ctest --test-dir build-all --output-on-failure
python3 tools/validate_all.py --output results/comparison/validation_new --ubsan --benchmark --repeats 7
```

Chạy trong Linux/Ubuntu WSL. Các script correctness/benchmark chung nhận
`--exe METHOD=/absolute/path/to/executable` lặp lại cho từng phương pháp;
không phụ thuộc cấu trúc nội bộ của executable. Output validation phải mới.

Xem [kiểm chứng tích hợp trước cải tiến](docs/merge_validation.md) để biết
cách các nhánh ban đầu được ghép và phiên bản full hashing được chọn.

## 12. Cải tiến và so sánh trước/sau

Xem [hướng dẫn tự thực nghiệm](docs/optimization_experiments.md) để build bản
mốc mà không đổi nhánh, kiểm thử, đo xen kẽ trước/sau và quét kích thước chunk/
vùng mẫu. [Báo cáo cải tiến](docs/optimization_report.md) ghi kết quả đo thực tế.
Các kết quả trong báo cáo hoàn thiện trước đó thuộc phiên bản trước cải tiến.
