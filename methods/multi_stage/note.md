# Hướng dẫn build và chạy Multi-Stage Hashing

Thành viên phụ trách: **Tùng**. Executable: `dedup_multi`.
Chạy tất cả lệnh bên dưới từ **thư mục gốc repo `PDFD`**.

Cập nhật 2026-12-09: có `--sample-size <bytes>` (mặc định 65536). Giá trị khác
mặc định dùng tên stage `first_sample`/`last_sample`, ghi kích thước mẫu thực
tế trong JSON. Digest được tái sử dụng chỉ khi vùng đọc chính xác là toàn bộ
file và đã băm ở stage trước; vùng chồng lấn một phần vẫn được băm riêng.
`bytes_read` chỉ cộng byte thực sự đọc. Context/buffer tái sử dụng theo worker;
stage hash dưới 1 MiB byte cần đọc chạy tuần tự. Helper giới hạn worker theo
số nhiệm vụ. Byte verification, snapshot và rescan vẫn giữ nguyên.
Xem [hướng dẫn thực nghiệm trước/sau](../../docs/optimization_experiments.md).

## 1. Build trên macOS hiện tại

Máy hiện dùng GCC 15, CMake, OpenMP và OpenSSL của Homebrew:

```bash
cmake -S methods/multi_stage -B build/multi_stage \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_COMPILER=/opt/homebrew/opt/gcc/bin/g++-15 \
  -DOPENSSL_ROOT_DIR=/opt/homebrew/opt/openssl@3
cmake --build build/multi_stage -j
```

Trên Linux, sau khi cài compiler C++17, CMake, OpenMP và OpenSSL development
headers theo README gốc:

```bash
cmake -S methods/multi_stage -B build/multi_stage -DCMAKE_BUILD_TYPE=Release
cmake --build build/multi_stage -j
```

Không sao chép thư mục build giữa các máy hoặc hệ điều hành.
Sau khi sửa mã nguồn, chỉ cần chạy lại `cmake --build build/multi_stage -j`.
Chạy lại configure khi thay đổi cấu hình hoặc thư viện.

## 2. Chạy chương trình

Xem hướng dẫn:

```bash
./build/multi_stage/dedup_multi --help
```

Ví dụ chạy một hoặc bốn luồng với dataset đã tồn tại:

```bash
./build/multi_stage/dedup_multi \
  --input ./datasets/common/d6_same_ends \
  --threads 1 \
  --output ./results/multi_stage/manual/d6_threads_1.json

./build/multi_stage/dedup_multi \
  --input ./datasets/common/d6_same_ends \
  --threads 4 \
  --output ./results/multi_stage/manual/d6_threads_4.json
```

Chương trình tự tạo thư mục cha của output. Đặt output **bên ngoài thư mục
input**. Đường dẫn tương đối được tính từ thư mục terminal đang đứng.
Đổi tên output khi muốn giữ kết quả của các lần chạy trước.

Exit code `0` nghĩa là đã hoàn tất và ghi JSON. Exit code `1` nghĩa là có lỗi;
chi tiết được ghi trên stderr. Có thể kiểm tra bằng `echo $?` ngay sau lệnh.
Khi lỗi, chương trình không xuất kết quả một phần; output cũ, nếu có, được giữ lại.

## 3. Dataset chung của cả bốn phương pháp

Công cụ sinh dataset chung và script benchmark chỉ dùng thư viện chuẩn,
cần Python **3.9 trở lên**, không cần pip install thêm.

```bash
python3 tools/generate_dataset.py \
  --root datasets/common \
  --seed 20261030
```

Cả bốn phương pháp dùng cùng bộ dữ liệu trong `datasets/common/`.
Lệnh tạo 11 dataset nhỏ bao phủ D1–D8: D4 gồm bốn tỷ lệ 0%, 20%, 50%, 80%.
Mặc định D1 có 1.000 file × 4 KiB; D2 có 8 file × 8 MiB.
Tham số `--small-files` và `--large-mib` cho phép tăng quy mô.
Tỷ lệ trùng được tính bằng số bản sao dư / tổng số đường dẫn.

`manifest.json` lưu seed, cấu hình, nhóm trùng chuẩn và SHA-256 từng file.
Nó nằm ngoài từng dataset được quét. Ground truth được lập bằng so sánh
nội dung byte trong Python, độc lập với thuật toán C++.

Thư mục `--root` phải chưa tồn tại để tránh ghi đè dữ liệu. Nếu đã sinh,
sử dụng lại dataset hoặc chọn một tên thư mục mới. Bộ dataset hiện tại đã được
chuyển nguyên vẹn từ datasets/multi_stage sang datasets/common.

Kiểm tra bộ dữ liệu hiện có mà không sửa file:

```bash
python3 tools/generate_dataset.py --root datasets/common --verify
```

Lệnh cũ `python3 methods/multi_stage/tools/experiment.py generate ...` vẫn
được hỗ trợ và gọi cùng chức năng sinh dữ liệu chung, không còn bản sao riêng.

## 4. Kiểm thử correctness

```bash
ctest --test-dir build/multi_stage --output-on-failure
```

CTest chạy hai bộ:

- `multi_stage_core`: kiểm tra bucket chứa nội dung khác nhau như trường hợp
  va chạm hash và phát hiện file bị thay đổi/xóa sau khi quét.
- `multi_stage_contract`: 22 test CLI/JSON, file rỗng/nhỏ/lớn, ngưỡng 64 KiB,
  cùng đầu/cuối nhưng khác giữa, Unicode, ký tự cần escape JSON,
  symlink/hardlink, file đặc biệt, lỗi quyền truy cập và bảo vệ file nguồn.
  Đối chiếu với ground truth byte và lặp lại ở 1, 2, 4, 8 luồng.

Có thể chạy trực tiếp bộ Python:

```bash
python3 methods/multi_stage/tests/test_correctness.py \
  --exe build/multi_stage/dedup_multi
```

Nếu chạy bằng root, hai test quyền truy cập được đánh dấu skip vì root có thể
vượt qua quyền file. CMake chỉ đăng ký bộ Python khi tìm thấy Python >= 3.9.
Dùng `-DBUILD_TESTING=OFF` khi chỉ muốn build executable.

## 5. Benchmark

Chạy sau khi correctness đã qua, không chạy test hoặc chương trình benchmark
khác đồng thời trên máy:

```bash
python3 methods/multi_stage/tools/experiment.py benchmark \
  --exe build/multi_stage/dedup_multi \
  --root datasets/common \
  --output results/multi_stage/experiment_01 \
  --threads 1 2 4 8 \
  --repeats 7 \
  --storage-note "Ghi model và loại SSD/HDD của máy đo tại đây"
```

Thư mục output phải chưa tồn tại. Mỗi cấu hình được chạy **lần lượt**,
khởi động một lần rồi đo 7 lần bằng wall-clock bên ngoài process.
Mỗi JSON được đối chiếu ground truth trước khi chấp nhận số đo.
Script yêu cầu build Release, tối thiểu 5 lần đo và baseline 1 luồng.
Có thể giới hạn dataset bằng `--datasets d1_small d2_large d6_same_ends`.

Kết quả gồm:

- `raw.csv`: thời gian từng lần đo, lượng byte đọc và thời gian các giai đoạn.
- `summary.csv`: median/min/max/độ lệch chuẩn, speedup và efficiency.
- `metadata.json`: hệ điều hành, compiler, cấu hình build, số CPU logic,
  seed, tham số dataset, biến môi trường OpenMP và checksum executable.
- Các thư mục dataset: JSON của từng cấu hình và từng lần chạy, gồm warm-up.

Nếu executable thuộc build gốc toàn repo, truyền thêm `--build-dir` trỏ tới
thư mục chứa CMakeCache.txt của build đó.
Các dataset và output thực nghiệm được bỏ qua bởi Git theo quy tắc repo.

## 6. Đọc JSON và metrics

Các trường bắt buộc tuân thủ Contract v1.0: `schema_version`, `method`,
`threads`, `duplicate_groups`, `errors`. Mỗi nhóm chứa `size_bytes` và danh
sách `files` tương đối, đã sắp xếp. Chỉ nhóm có ít nhất hai đường dẫn mới xuất hiện.

`threads_actual` là số luồng lớn nhất quan sát trong các vùng song song;
`threads` vẫn giữ số luồng yêu cầu. Với input rỗng không cần tạo vùng song song,
`threads_actual` bằng 1.

`metrics.stages` gồm `size`, `first_64k`, `last_64k`, `full_sha256`,
`verify_bytes`. Mỗi giai đoạn lưu số file đầu vào/còn lại, số nhóm ứng viên,
`bytes_read` và thời gian bằng ms. `bytes_read` đếm byte nội dung đọc thành công,
bao gồm đọc lại ở các giai đoạn và cả hai file trong bước xác minh.
Đây là lượng đọc logic của chương trình, không phải số byte vật lý từ ổ đĩa.

`scan_ms` gồm quét metadata và mở kiểm tra khả năng đọc tất cả file thường;
`validation_ms` là lần quét lại metadata cuối cùng.
`processing_ms` đo nội bộ trước serialize/ghi JSON; dùng thời gian ngoài process
trong CSV khi so sánh hiệu năng toàn chương trình.

Thiết kế, cách chia việc và giới hạn được ghi tại [design.md](design.md).
Số đo thử trên máy hiện tại được ghi tại [benchmark_report.md](benchmark_report.md).
