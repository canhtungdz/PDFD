# Thử nghiệm cũ Full-File Hashing — dataset riêng

> Tài liệu lịch sử của bản Tường (PR #2). Phiên bản hiện hành dùng [full hashing từ four-methods](../methods/full_hash/README.md); các lệnh, metrics và số đo bên dưới thuộc bản cũ.

Lưu để tái lập số đo trước khi cập nhật main f54142f. Không dùng bộ này để so sánh chung bốn phương pháp.
Báo cáo hiện hành: [dataset chung](full_hash_benchmark.md).

Ngày: **30/10/2026**. Thành viên: **Tường**. Nhánh local: **vantuong**.
Đây là ghi nhận lịch sử ngày 30/10/2026; xem báo cáo hiện hành để biết lần tích hợp sau đó.

## Kết quả bàn giao

- C++17, OpenMP, SHA-256 OpenSSL EVP; build độc lập và build qua CMake gốc đều đạt.
- Lọc kích thước, full-file hashing, xác minh byte và JSON Contract v1.0.
- Cùng thuật toán cho 1/2/4/8 thread; chọn static hoặc dynamic bằng CLI.
- Xử lý file rỗng/ẩn/Unicode, giữ từng hardlink, bỏ symlink.
- Báo lỗi CLI/I/O/quyền/metadata; bảo vệ input khi chọn vị trí output.
- Bộ test riêng, thí nghiệm có seed, raw JSON/CSV, biểu đồ và tài liệu review.

Xem [hướng dẫn đầy đủ](full_hash.md) và
[README phương pháp](../methods/full_hash/README.md).

## Kiểm chứng

| Kiểm tra | Kết quả thực tế |
|---|---|
| Release standalone, GCC warnings | Build thành công, không warning được in |
| CMake gốc | Build thành công; executable full_hash chạy --help |
| full_hash_unit | Đạt: empty, abc, 1 triệu a, collision cưỡng bức, metadata cũ |
| full_hash_contract | Đạt cả 7 test case, gồm 32 lượt ma trận schedule/thread/lặp |
| AddressSanitizer + UndefinedBehaviorSanitizer | Cả 2 CTest target đạt |
| Benchmark bộ mixed filesystem | 616 lượt đo + 88 warm-up đều khớp ground truth |
| Benchmark bộ native Linux | 616 lượt đo + 88 warm-up đều khớp ground truth |
| Nội dung nguồn | Hash trước/sau khớp; detector chỉ đọc input |

Hai bộ đã lưu có tổng **1.232 lượt đo và 176 warm-up**.
Số này không tính các lần thử trong quá trình phát triển.
Sanitizer không chứng minh hết data race; thiết kế ghi theo chỉ số riêng và
đồng bộ được mô tả trong tài liệu.

## Môi trường và cách đo

Ubuntu 24.04 / WSL2 kernel 6.6.87.2, GCC 13.3, CMake 3.28.3, OpenSSL 3.0.13.
CPU hiển thị Intel Core i7-12700H, WSL cung cấp 20 logical CPU.
Build Release; Python 3.12.3 đo perf_counter quanh subprocess, gồm khởi động
tiến trình tới khi output đóng xong. Mỗi cấu hình có 1 warm-up rồi 7 lần đo;
dùng median, báo thêm min/max và standard deviation. Chạy tuần tự.

Hai cấu hình được lưu riêng, không trộn median:

1. **local_wsl:** dữ liệu trên ext4 Linux /tmp, executable và output nằm ở
   /mnt/d/Project/TTSS. Cấu hình này bao gồm chi phí truy cập filesystem Windows
   gắn vào WSL, cả kiểm tra output/alias và ghi JSON.
2. **local_wsl_native:** executable, dữ liệu và output đều ở /tmp trên ext4 Linux
   trong lúc đo. Sau toàn bộ thí nghiệm mới chép JSON/CSV về project.
   Đây là bộ dùng cho bảng chính bên dưới.

Cả hai dùng cùng seed và nội dung dataset, cùng hash executable. Không gán
toàn bộ khác biệt thời gian cho tốc độ đọc ổ: vị trí executable/output và các
metadata operation cũng thay đổi. Chưa đo peak RSS, lượng I/O vật lý hoặc loại
ổ đĩa vật lý bên dưới virtual disk WSL. Không suy diễn kết quả này thành so sánh
SSD/HDD hoặc cold-cache.

## Dataset thực tế

Kích thước đã thu nhỏ so với ví dụ README; không gọi đây là benchmark dataset
10.000 file hay 32 × 100 MiB.

| Dataset | File regular | Tổng byte logic | Nội dung |
|---|---:|---:|---|
| D1 | 256 | 1.048.576 | File 4 KiB; 25% bản sao dư |
| D2 | 12 | 100.663.296 | File 8 MiB; 4 nhóm 2 bản và 4 file riêng |
| D3 | 64 | 17.973.248 | Trộn 1 KiB, 8 KiB, 64 KiB, 1 MiB |
| D4 × 4 | 100 mỗi bộ | 6.553.600 mỗi bộ | File 64 KiB; 0/20/50/80% bản sao dư |
| D5 | 64 | 4.194.304 | Cùng size, nội dung riêng biệt |
| D6 | 28 | 5.505.024 | 64 KiB đầu/cuối giống; khác giữa; có 4 bản sao |
| D7 | 9 | 524.300 | Rỗng, 1 byte, NUL, Unicode, file ẩn/lồng nhau |
| D8 | 3 | 48 | Bản sao và hardlink; symlink/cycle bị bỏ |

Byte D8 tính theo đường dẫn, không phải dung lượng vật lý có thể giải phóng.
D7/D8 rất nhỏ, chủ yếu phục vụ kiểm chứng hành vi.

## Kết quả chính: native Linux, dynamic

Thời gian dưới đây là **median toàn chương trình**, đơn vị millisecond.
Speedup/efficiency luôn dùng baseline 1 thread của chính schedule này.

| Dataset | 1 thread | 2 threads | 4 threads | 8 threads | Speedup ở 8 |
|---|---:|---:|---:|---:|---:|
| D1 | 17,700 | 18,620 | 19,378 | 23,291 | 0,760× |
| D2 | 74,013 | 44,409 | 29,336 | 27,279 | 2,713× |
| D3 | 17,897 | 13,968 | 12,310 | 15,075 | 1,187× |
| D5 | 7,326 | 6,763 | 7,108 | 9,946 | 0,737× |
| D6 | 7,726 | 6,701 | 6,886 | 10,521 | 0,734× |

Bộ [summary.csv](../results/full_hash/local_wsl_native/summary.csv) chứa đủ
static/dynamic, D4/D7/D8, độ phân tán và efficiency.

### Diễn giải dựa trên số đo

- D2: dynamic 8 thread đạt 2,713×, efficiency khoảng 33,9%.
  Median hash stage giảm từ 63,46 ms xuống 16,80 ms. Phần còn lại của pipeline
  chạy tuần tự và overhead giúp giải thích vì sao tổng speedup thấp hơn 8×.
- D3: dynamic 4 thread đạt 1,454×; static 4 thread chỉ khoảng 0,906×.
  Danh sách ứng viên gom theo size có thể làm static chia các phần công việc
  lệch nhau; kết quả phù hợp với lợi ích cân bằng tải của dynamic trên bộ này.
- D1: toàn bộ dữ liệu chỉ 1 MiB nhưng có 256 đường dẫn. Thêm thread không có lợi
  trong lần đo này; các công việc nhỏ, metadata và khởi động/scheduling chiếm tỷ lệ lớn.
- D4: dynamic 4 thread có median 8,46 / 11,76 / 15,13 / 19,01 ms khi tỷ lệ bản sao
  tăng 0 / 20 / 50 / 80%. Với nhiều file trùng, xác minh tuần tự phải đọc thêm
  nội dung. Tại 80%, speedup 4 thread chỉ khoảng 1,016×.
- D5/D6: kích thước còn nhỏ nên 8 thread chậm hơn baseline. D6 đồng thời xác nhận
  không kết luận duplicate chỉ từ phần đầu/cuối file.
- Mixed-filesystem D2 dynamic: 244,16 ms ở 1 thread và 194,50 ms ở 8 thread
  (1,255×), khác đáng kể bộ native. Đây là bằng chứng cần thống nhất cả cách
  đặt executable/output khi cả nhóm benchmark.

Những giải thích trên là diễn giải phù hợp với stage timings và thiết kế;
chưa dùng profiler/hardware counters để quy chính xác thời gian cho từng nguyên nhân.
Các dataset có runtime vài millisecond nhạy với scheduler/nhiệt độ/tải nền.
Không tuyên bố dynamic luôn thắng hoặc 8 thread luôn tốt nhất.
Đây là số đo tại máy để review; benchmark chính thức của nhóm vẫn cần cùng máy,
dataset và điều kiện cho cả bốn phương pháp.

## Biểu đồ và artifact

- [Runtime](../results/full_hash/local_wsl_native/runtime.png)
- [Speedup](../results/full_hash/local_wsl_native/speedup.png)
- [Efficiency](../results/full_hash/local_wsl_native/efficiency.png)
- [Ảnh hưởng tỷ lệ trùng](../results/full_hash/local_wsl_native/duplicate_ratio.png)
- [Raw CSV](../results/full_hash/local_wsl_native/raw.csv)
- [Environment](../results/full_hash/local_wsl_native/environment.json)
- [Bộ mixed filesystem](../results/full_hash/local_wsl/summary.csv)

Cả hai bộ có raw JSON của từng lượt, manifest/ground truth và bản SVG của biểu đồ.
File sinh ra mặc định bị bỏ qua theo .gitignore. Bảng/biểu đồ/metadata được chọn
để lưu khi tích hợp; JSON từng lượt của các bộ lịch sử này còn ở máy.
Các thư mục /tmp có thể bị dọn giữa những phiên WSL trong môi trường này.
Manifest, seed và script đã lưu đủ để sinh lại dataset; không dựa vào việc
dataset tạm còn tồn tại ở đường dẫn ghi trong environment.json.

## Tái lập cấu hình native Linux

Để tránh mất artifact tạm giữa các phiên, đo và chép kết quả trong cùng shell.
Chọn đường dẫn mới cho mỗi lần, không ghi đè bộ kết quả cũ:

~~~bash
native_dir=$(mktemp -d /tmp/pdfd-full-hash-native-XXXXXX)
cp build/full_hash/dedup_full "$native_dir/dedup_full"
python3 methods/full_hash/tools/legacy_experiment.py \
  --exe "$native_dir/dedup_full" --output "$native_dir/results" --runs 7
# Chỉ chạy dòng chép sau khi script thành công:
cp -a "$native_dir/results" results/full_hash/native_reproduce_01
~~~

Khi tự động hóa, dùng && để chỉ chép sau lượt đo thành công.
Tài liệu [full_hash.md](full_hash.md) có hướng dẫn test, sanitizer và vẽ biểu đồ.

## Giới hạn còn lại

Chưa kiểm chứng native Windows/macOS, chưa benchmark chính thức chung bốn
phương pháp, chưa đo cold-cache/peak RSS/SSD so với HDD. Kiểm tra metadata
không thay filesystem snapshot; dữ liệu nguồn phải bất biến.
Đây là các giới hạn được ghi nhận, không phải số liệu đã đo.
