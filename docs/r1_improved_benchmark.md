# Báo cáo thực nghiệm R1 Linux Kernel — phiên bản cải tiến

**Ngày chạy:** 09/12/2026, giờ Việt Nam. **Nguồn số liệu:** file `results/r1/latest.json` của lượt người dùng chạy và lưu. Báo cáo không đo lại để thay các giá trị đã lưu.

**Phạm vi:** `R1_Linux_Kernel` là **bộ dữ liệu thực nghiệm chính và duy nhất** dùng cho báo cáo này, báo cáo tổng kết và slide thuyết trình sau này. Các phép đo trên tập khác trong tài liệu cũ chỉ là tư liệu lịch sử. Lượt này đo bốn phương pháp đã cải tiến, mỗi phương pháp ở 1, 2, 4 và 8 luồng yêu cầu. Biến thể hybrid nằm ngoài kịch bản.

**Kết quả chính:** cả **16 đầu ra được lưu** khớp ground truth. Byte Compare có median thấp nhất ở 1 và 2 luồng. Multi-stage có median thấp nhất ở 4 và 8 luồng. Cấu hình nhanh nhất là **Multi-stage, 8 luồng, 0,813392 giây**. Lượt đo này mô tả hiệu năng và khả năng mở rộng của bản cải tiến trên R1. Để định lượng tác động của cải tiến, cần đo thêm bản gốc trên R1 với cùng chế độ xuất và vị trí lưu trữ.

## 1. Dữ liệu và lý do chọn R1

R1 gồm hai cây mã nguồn phát hành Linux Kernel **2.6.33** và **2.6.33.1**. Chương trình quét hai cây trong cùng thư mục gốc, giữ nguyên nội dung và cấu trúc đường dẫn. Hai phiên bản gần nhau có nhiều tệp giữ nguyên byte, tạo đích kiểm tra trùng lặp tự nhiên. Dữ liệu có đủ nhiều tệp nhỏ và nhiều kích thước khác nhau để quan sát chi phí duyệt cây, đọc metadata, băm và xác minh. Gói có ground truth độc lập để kiểm tra cả thành viên từng nhóm, thay vì chỉ đối chiếu số nhóm.

| Thuộc tính | Giá trị |
|---|---:|
| Tệp thường | 63.125 |
| Tổng byte nội dung | 739.261.939 byte, khoảng 705,02 MiB |
| Kích thước tệp nhỏ nhất / lớn nhất | 1 / 875.265 byte |
| Thư mục, tính cả gốc | 3.886 |
| Symlink được bỏ qua khi phát hiện trùng | 2 |
| Nhóm tệp trùng theo ground truth | 31.045 |
| Đường dẫn tệp thuộc nhóm trùng | 62.850 |
| Tệp dư thừa nếu giữ một đại diện mỗi nhóm | 31.805, tương đương 50,38% số tệp thường |
| Byte nội dung dư thừa | 363.827.992 byte, khoảng 346,97 MiB |

Tập đầu vào đã được kiểm tra SHA-512 theo manifest khi giải nén. Các số lượng nhóm và đường dẫn đến từ ground truth chung của hai phiên bản. Trường hợp R1 có tỷ lệ trùng cao và toàn bộ tệp nhỏ hơn chunk mặc định 1 MiB. Hai đặc điểm đó cần đi kèm mọi kết luận hiệu năng.

## 2. Cấu hình phần cứng và môi trường phần mềm

Thông số bên dưới được đọc lại **sau khi đo trên máy thực nghiệm**, từ Windows, Ubuntu WSL và cấu hình build cục bộ. File kết quả lưu số đo và metrics, nhưng không chứa ảnh chụp môi trường hoặc SHA-256 của executable tại thời điểm chạy. Do đó bảng này mô tả môi trường kiểm tra lại và cấu hình dùng để tái lập. Nó không chứng nhận cấu hình tức thời của từng lượt đo.

| Thành phần | Cấu hình đã kiểm tra |
|---|---|
| Máy chủ | Lenovo, mã máy 21LE |
| CPU vật lý | Intel Core Ultra 5 125H, 14 lõi vật lý, 18 CPU logic theo Windows |
| RAM vật lý | 33.820.106.752 byte, khoảng 31,50 GiB khả dụng theo Windows |
| Tài nguyên WSL nhìn thấy | 18 CPU logic, khoảng 15,37 GiB RAM và 4 GiB swap |
| Máy chủ Windows | Windows 11 Home 25H2, build 26200 |
| Môi trường Linux | WSL 2, Ubuntu 24.04.1 LTS, x86-64, kernel `6.6.114.1-microsoft-standard-WSL2` |
| Compiler và build | GCC 13.3.0, CMake 3.28.3, build Release, `-O3 -DNDEBUG -fopenmp` |
| Thư viện | GNU OpenMP runtime `libgomp.so.1`, OpenSSL 3.0.13 / `libcrypto.so.3` |
| Công cụ đo | Python 3.12.3, `tools/run_terminal.py` |
| Vị trí đọc đầu vào | `$HOME/datasets/R1_Linux_Kernel` trên ext4 của WSL |
| Vị trí executable và file tổng hợp | Repo trên ổ E qua `/mnt/e` (9p); executable xuất JSON vào pipe stdout, kết quả tổng hợp được ghi sau phép đo |

Chưa ghi nhận model ổ lưu trữ, tần số CPU, nhiệt độ, tiến trình nền hoặc trạng thái cấp điện tại từng lượt đo. Runner không tự ghim luồng vào lõi và không xóa cache hệ điều hành.

## 3. Kịch bản và quy trình đo

| Yếu tố | Thiết lập |
|---|---|
| Dataset | Cùng cây R1, quét chung cả hai phiên bản |
| Phương pháp | Byte Compare, Full Hash, Multi-stage, Chunk-based |
| Số luồng yêu cầu | 1, 2, 4, 8 |
| Tham số thuật toán | Multi-stage lấy mẫu mặc định 64 KiB; Chunk-based dùng chunk mặc định 1 MiB |
| Lặp | 1 lượt làm nóng và 7 lượt tính median cho mỗi cấu hình |
| Tổng số subprocess | 16 × 8 = 128, gồm 16 lượt làm nóng và 112 lượt đo |
| Thứ tự | Chạy tuần tự theo phương pháp, sau đó theo số luồng tăng dần; không đảo thứ tự |

1. Mở một tiến trình riêng cho từng lượt bằng executable Release, truyền cùng đường dẫn R1, số luồng tương ứng và `--output -`.
2. Dùng `time.perf_counter()` đo từ ngay trước khi gọi subprocess đến khi tiến trình kết thúc và runner nhận xong stdout/stderr. Thời gian gồm khởi động, quét dữ liệu, xử lý, kiểm tra lại dữ liệu và xuất JSON vào pipe. Thời gian đọc JSON bằng Python, xác minh ground truth và ghi `latest.json` nằm ngoài khoảng đo.
3. Bỏ lượt làm nóng đầu mỗi cấu hình để giảm ảnh hưởng của khởi động và trạng thái cache ban đầu. Hệ thống không xóa cache giữa các lượt, nên đây là quy trình có làm nóng cache, không phải phép đo cold-cache.
4. Lấy median của 7 mẫu. Bảy lượt cho một giá trị giữa xác định và giảm ảnh hưởng của một vài lần đo chậm bất thường mà vẫn giữ thời gian thực nghiệm hợp lý. Đây là lựa chọn của quy trình đo, không phải định lượng độ tin cậy thống kê.
5. In median ngay khi cấu hình hoàn tất. Sau khi toàn bộ cấu hình thành công, runner lưu median và JSON do subprocess đo **cuối cùng** trả về cho mỗi cấu hình. File gốc không chứa bảy mẫu riêng lẻ. Các metrics của lượt cuối không nhất thiết là metrics của lượt có thời gian bằng median.

### Tái lập trên Ubuntu WSL

Chạy từ thư mục gốc PDFD. Dùng cùng bản thuật toán của PR #3 (`bd7a023`, đã tích hợp vào `main` tại `d824445`) cùng phiên bản runner hỗ trợ `--save-latest`. Các executable từ commit PR có cùng cây mã với commit merge `d824445`; tùy chọn lưu output được bổ sung ở runner, bên ngoài phần tính thời gian của subprocess.

```bash
cmake -S . -B build-all -DCMAKE_BUILD_TYPE=Release
cmake --build build-all -j 4
python3 -B tools/run_terminal.py \
  --input "$HOME/datasets/R1_Linux_Kernel" \
  --threads 1 2 4 8 --repeats 7 --timeout 300 \
  --save-latest results/r1/latest.json
```

Đặt duy nhất hai cây nguồn đã giải nén trong thư mục đầu vào, còn ground truth giữ ở ngoài. Cùng lệnh có thể thay file `latest.json` cục bộ khi lượt mới hoàn tất. Bản output công bố bên dưới là snapshot cố định của lượt đang báo cáo.

## 4. Kết quả đo

**Thời gian toàn tiến trình**, median 7 lượt, đơn vị giây. In đậm giá trị thấp nhất ở mỗi cột.

| Phương pháp | 1 luồng | 2 luồng | 4 luồng | 8 luồng |
|---|---:|---:|---:|---:|
| Byte Compare | **1,417882** | **1,129871** | 0,997707 | 0,903428 |
| Full Hash | 1,816069 | 1,329988 | 1,088886 | 0,970190 |
| Multi-stage | 2,086549 | 1,294498 | **0,949637** | **0,813392** |
| Chunk-based | 1,962920 | 1,775733 | 1,683529 | 1,626274 |

Speedup `S(p) = T(1)/T(p)` lấy mốc một luồng của **chính phương pháp đó**. Hiệu suất `E(p) = S(p)/p × 100%` dùng số luồng yêu cầu, không phải số worker có việc trong từng giai đoạn.

| Phương pháp | Speedup 2 luồng | Speedup 4 luồng | Speedup 8 luồng | Hiệu suất 8 luồng |
|---|---:|---:|---:|---:|
| Byte Compare | 1,255× | 1,421× | 1,569× | 19,6% |
| Full Hash | 1,365× | 1,668× | 1,872× | 23,4% |
| Multi-stage | 1,612× | 2,197× | 2,565× | 32,1% |
| Chunk-based | 1,105× | 1,166× | 1,207× | 15,1% |

### Giải thích theo từng phương pháp

- **Byte Compare:** R1 có nhiều kích thước khác nhau và nhiều cặp giống byte giữa hai phiên bản. Chương trình chia bucket theo kích thước, so với tệp đại diện và không thực hiện băm. Số byte đọc logic ở lượt cuối của cấu hình 1 luồng là **1.087.915.612 byte**, thấp nhất trong bốn phương pháp. Khi tăng từ 1 lên 8 luồng, median giảm khoảng 36,3%. Metrics lượt cuối cho thấy bước so sánh giảm từ khoảng 560 xuống 159 ms, còn scan và kiểm tra lại dữ liệu vẫn chiếm thời gian đáng kể.
- **Full Hash:** băm toàn bộ **727.892.303 byte** ứng viên rồi xác minh theo byte. Bước băm có thể chia theo tệp và bước xác minh chia theo nhóm ứng viên. Ở lượt cuối của cấu hình 8 luồng, thời gian hash còn khoảng 157 ms so với khoảng 707 ms ở 1 luồng. Median toàn tiến trình đạt mức tăng tốc 1,872×.
- **Multi-stage:** tại lượt cuối, lọc kích thước để lại 62.928 tệp, lọc vùng đầu còn 62.850 tệp. Hai bước hash vùng cuối và toàn tệp không loại thêm ứng viên trên R1. Phương pháp đọc khoảng **1,664 GB logic** và có median một luồng cao nhất, nhưng cả hash và xác minh đều hưởng lợi từ nhiều luồng. Ở lượt cuối, hash vùng đầu giảm từ khoảng 793 ms xuống 148 ms và xác minh giảm từ khoảng 452 ms xuống 76 ms khi chuyển từ 1 lên 8 luồng. Median toàn tiến trình thấp nhất tại 8 luồng.
- **Chunk-based:** tệp lớn nhất nhỏ hơn 1 MiB. Output xác nhận bước hash dùng tối đa **1 luồng** ở cả bốn cấu hình, còn xác minh dùng lần lượt **1, 2, 4, 8 luồng**. Metrics lượt cuối ghi thời gian hash khoảng 683 ms ở 1 luồng và 702 ms ở 8 luồng, còn xác minh giảm từ khoảng 299 xuống 64 ms. Vì vậy mức tăng tốc toàn tiến trình chủ yếu phù hợp với việc giảm chi phí xác minh, trong khi bước hash trên R1 vẫn đọc từng tệp với một chunk.

Byte đọc logic đếm lượng dữ liệu thuật toán yêu cầu đọc. Một byte có thể được tính nhiều lần qua các giai đoạn và số này không trực tiếp phản ánh lưu lượng ổ đĩa. Các số theo giai đoạn ở trên chỉ lấy từ JSON của lượt đo cuối, không cộng chúng để tái tạo median.

## 5. Kiểm chứng kết quả và giới hạn

Runner in `ok` vì một lượt thực thi thành công và JSON qua kiểm tra hợp đồng. Sau khi thu được file, toàn bộ **16 JSON lưu lại** đã được đối chiếu chính xác với `ground_truth/R1_Linux_Kernel.json` của gói R1. Mọi cấu hình có đúng **31.045 nhóm** và **62.850 đường dẫn**, khớp cả kích thước và danh sách thành viên. Việc đối chiếu này áp dụng cho output được lưu của mỗi cấu hình; file không chứa nhóm của tất cả 128 subprocess để kiểm chứng lại từng lượt.

Một mình median không cho biết mức dao động giữa các mẫu. Chẳng hạn Byte Compare ở 8 luồng thấp hơn Full Hash ở 8 luồng khoảng 67 ms trong lần đo này, nhưng chưa có min/max hay khoảng phân vị để đánh giá độ ổn định của chênh lệch. Lần chạy cũng dùng thứ tự cố định và không đo riêng I/O vật lý. Các kết luận chỉ áp dụng cho workload R1 và môi trường đã mô tả, đặc biệt khi diễn giải Chunk-based với chunk 1 MiB.

## 6. Output công bố và số liệu dùng cho slide

- [Bảng median và speedup dạng CSV](../results/r1/published/2026-12-09-improved/summary.csv) chứa đủ 16 cấu hình để dùng lại khi vẽ.
- [Output JSON đầy đủ, nén Gzip](../results/r1/published/2026-12-09-improved/latest.json.gz) chứa nguyên văn 108.790.168 byte của file JSON gốc sau giải nén. Bản nén khoảng 6,28 MiB. [Giới hạn kích thước file GitHub](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github#file-size-limits)
- [Bằng chứng kiểm chứng và checksum](../results/r1/published/2026-12-09-improved/verification.json) ghi phạm vi đối chiếu, SHA-256 và kiểm tra giải nén khớp từng byte.

Để mở output trong Ubuntu, giải nén vào một tên riêng. File `latest.json` của những lần chạy cục bộ có thể tiếp tục được cập nhật:

```bash
gzip -dc results/r1/published/2026-12-09-improved/latest.json.gz > results/r1/published-output.json
sha256sum results/r1/published-output.json
```

Nếu làm slide, dùng bảng `summary.csv` cho hai đồ thị **thời gian median theo số luồng** và **speedup so với 1 luồng**. Ghi rõ tên R1 Linux Kernel, 7 lượt đo, và dùng 0,813392 giây cho kết quả tốt nhất của lượt công bố này.
