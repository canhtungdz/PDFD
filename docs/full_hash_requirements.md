# Đối chiếu yêu cầu Full Hashing — Tường

> Tài liệu lịch sử của bản Tường (PR #2). Phiên bản hiện hành dùng [full hashing từ four-methods](../methods/full_hash/README.md); các lệnh, metrics và số đo bên dưới thuộc bản cũ.

Ngày kiểm tra: **25/11/2026**. Nhánh local: **vantuong**.
Đối chiếu README Contract v1.0 tại main **f54142f** sau khi fetch origin.

## Kết luận

Phần Full Hashing đáp ứng sáu tiêu chí kỹ thuật trong Definition of Done của
README: build độc lập, đúng CLI/JSON, correctness, chạy một/nhiều luồng,
benchmark tái lập và tài liệu giải thích OpenMP/giới hạn.
Kết luận áp dụng cho code local và môi trường Ubuntu WSL đã kiểm chứng.
Chưa đồng nghĩa toàn bộ đồ án đã tích hợp xong hoặc đã nộp qua pull request.

## Cập nhật tích hợp ngày 08/12/2026

Đã cập nhật nhánh vantuong tới main 97c4394 (PR #1 của chunk_based đã merge).
Các ghi nhận main f54142f và nhánh chunk chưa merge ở mục lịch sử bên dưới
phản ánh đúng thời điểm audit 25/11, không phải trạng thái hiện tại.
Phần Full Hashing được chuẩn bị để commit, push và merge theo yêu cầu Tường.

## Trạng thái main tại thời điểm audit 25/11/2026

Fetch ngày 25/11/2026: origin/main vẫn ở f54142f, không có commit mới so với
HEAD của vantuong (ahead/behind 0/0 đối với các commit).
Các thay đổi Full Hashing đang nằm trong working tree, chưa commit/push.

Remote có thêm nhánh origin/feat/tuan-chunk-based, commit 41376e2 ngày 13/11/2026.
Đó là nhánh riêng chưa vào main; lần rà soát này không merge nhánh đó vào phần Tường.

## Bằng chứng theo yêu cầu

| Yêu cầu README | Trạng thái | Bằng chứng |
|---|---|---|
| C++17, CMake, OpenMP, OpenSSL Crypto | Đạt | Build Release sạch, độc lập và qua CMake gốc |
| Tên executable dedup_full | Đạt | Target trong methods/full_hash/CMakeLists.txt |
| Không phụ thuộc executable thành viên khác | Đạt | Standalone build chỉ link OpenSSL/OpenMP và full_hash_core |
| Nhóm size → SHA-256 toàn file → nhóm hash → xác minh byte | Đạt | src/full_hash.cpp; vector SHA-256 và collision cưỡng bức trong unit test |
| CLI input/threads/output và --help | Đạt | CLI test giá trị hợp lệ/sai/thiếu/lặp; không bắt buộc --schedule |
| Exit lỗi khác 0, stderr rõ | Đạt | CLI, quyền đọc/duyệt/ghi, output không hợp lệ |
| JSON schema_version/method/threads/duplicate_groups/errors | Đạt | Contract test và 704 JSON benchmark chung |
| Path tương đối UTF-8, dấu /, escape JSON và thứ tự ổn định | Đạt trên Linux | Unicode, ký tự đặc biệt, 32 lượt luồng/schedule/lặp |
| Nhóm >= 2, size đúng, không lặp đường dẫn giữa nhóm | Đạt | Oracle byte độc lập trong contract test và manifest chung |
| Quét đệ quy, file ẩn/rỗng, giữ hardlink, bỏ symlink | Đạt | Test riêng và dataset chung D7/D8 |
| Cùng size khác byte, cùng đầu/cuối khác giữa | Đạt | Test riêng, D5/D6; bước hash toàn file và verify |
| Chỉ đọc nguồn, output ngoài input | Đạt | Hash trước/sau, từ chối source/output alias và output trong input |
| Lỗi đọc và kiểm tra dữ liệu thay đổi | Đạt các tình huống đã kiểm tra; có giới hạn metadata | Permission tests, stale metadata, kiểm tra size/mtime và file set; xem giới hạn bên dưới |
| Mỗi tác vụ có stream/buffer/digest riêng | Đạt qua rà soát | Biến cục bộ trong hash_file, ghi candidates[i]/errors[i] riêng |
| Thử static/dynamic, --threads 1 và N cùng thuật toán | Đạt | Vòng lặp schedule(runtime), tests 1/2/4/8 và cả hai schedule |
| Thời gian hash và tổng thời gian | Đạt | metrics.hash_ms; raw.csv dùng wall-clock ngoài tiến trình |
| Warm-cache, >= 5 lượt, median, speedup/efficiency | Đạt | 7 lượt đo + một warm-up mỗi cấu hình; summary.csv |
| Dataset chung D1–D8, seed và ground truth | Đạt | Manifest giống canonical datasets/common, oracle kiểm tra trước/sau |
| Tài liệu thuật toán, đồng bộ, độ phức tạp và hạn chế | Đạt | docs/full_hash.md và docs/full_hash_benchmark.md |

## Kiểm tra chạy lại trong lần rà soát

- Build Release mới hoàn toàn tại build/audit_20261125_release: thành công;
  cả 3 CTest target đạt (unit, contract, shared experiment).
- Build CMake gốc mới tại build/audit_20261125_all: thành công.
- Build Debug với AddressSanitizer/UndefinedBehaviorSanitizer mới tại
  build/audit_20261125_sanitize: cả 2 CTest target đạt.
- Công cụ dataset chung: cả 9 test đạt.
- Xác minh lại nội dung thật của cả 11 dataset tại datasets/common bằng --verify:
  đạt. Chạy CLI chỉ có input/threads/output (4 thread, không truyền --schedule)
  trên D7: JSON khớp ground truth và dùng dynamic mặc định.
- Build cũ có cảnh báo timestamp lệch nhẹ trên ổ Windows gắn vào WSL;
  các kết luận build ở trên dùng thư mục build mới, không dựa vào build cache cũ.
- Đối chiếu artifact benchmark đã lưu: 704 JSON đúng manifest, errors rỗng;
  616 lượt đo, 88 cấu hình, mỗi cấu hình đủ 7 lần. Median và công thức efficiency
  khớp raw.csv. Hash nguồn/binary dùng cho bộ số đo vẫn khớp code/build đã lưu.
  Không cần đo lại benchmark vì thuật toán và runner không đổi.
  Khi tích hợp, 704 JSON được lưu nguyên bản trong per_run_json.zip; CSV và
  manifest vẫn là file riêng. Đã kiểm CRC và đối chiếu từng byte trong ZIP.

CTest logs của lần rà soát nằm dưới build/audit_20261125_*/Testing/Temporary/LastTest.log.
Số liệu benchmark được đo ngày 30/10/2026, không đổi nhãn thành số đo ngày rà soát.

## Những việc còn thuộc bước tích hợp/nộp bài

- Tường review và hiểu code, sau đó quyết định commit/push/PR.
- Dataset chung đã có, nhưng benchmark so sánh cả bốn phương pháp cần được chạy
  cùng máy, cùng filesystem/vị trí executable/output và cùng điều kiện cache.
- tools/test_correctness.py và tools/benchmark.py trên main vẫn là khung.
  Full Hashing dùng công cụ riêng đã hoàn chỉnh theo contract, không cần chờ
  hai script chung để build/test/đo phương pháp của mình.
- byte_compare vẫn là khung; chunk_based đã được merge vào main ngày tích hợp
  nêu trên. Việc này không thay đổi contract hoặc thuật toán Full Hashing.

## Giới hạn được ghi nhận

Benchmark cục bộ dùng bản sao cp -a của dataset chung trên ext4 WSL; manifest
khớp canonical. Chưa có so sánh SSD/HDD, cold-cache, peak RSS hoặc native
Windows/macOS. Peak RSS và byte I/O vật lý là chỉ số tùy khả năng đo trong README.

Kiểm tra metadata không thay thế filesystem snapshot, không bảo đảm phát hiện
mọi thay đổi cố ý giữ nguyên size/mtime. Dataset bất biến vẫn là tiền điều kiện.
Sanitizer và test lặp không phải bằng chứng hình thức loại trừ mọi data race;
thiết kế phân vùng ghi và barrier đã được rà soát trực tiếp.

## Tài liệu để review

- [Hướng dẫn chạy nhanh](../methods/full_hash/README.md)
- [Giải thích thuật toán và OpenMP](full_hash.md)
- [Benchmark trên dataset chung](full_hash_benchmark.md)
- [Raw CSV](../results/full_hash/shared_main_f54142f_native/raw.csv)
- [Summary CSV](../results/full_hash/shared_main_f54142f_native/summary.csv)
