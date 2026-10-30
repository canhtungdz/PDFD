# Thiết kế Multi-Stage Hashing — Tùng

## Pipeline

1. Quét đệ quy các file thường, giữ từng đường dẫn hardlink riêng và bỏ qua
   symlink/file đặc biệt. Sắp xếp đường dẫn tương đối theo từ điển.
2. Mở kiểm tra tất cả file, kể cả file có kích thước duy nhất và file rỗng,
   để không âm thầm bỏ qua file không đọc được.
3. Nhóm theo kích thước; chỉ giữ nhóm có ít nhất hai file.
4. SHA-256 `min(file_size, 65536)` byte đầu của từng file ứng viên.
5. SHA-256 `min(file_size, 65536)` byte cuối của từng file còn lại.
6. SHA-256 toàn bộ các file còn lại.
7. Chia từng bucket hash thành các nhóm nội dung thực sự giống nhau bằng
   so sánh byte với các file đại diện. Chỉ xuất nhóm có từ hai đường dẫn.
8. Quét lại metadata và danh sách file để phát hiện thay đổi trước khi ghi JSON.

Sau mỗi bước hash, chỉ tinh chỉnh từng nhóm ứng viên hiện có, không gộp lại
các file đã bị phân biệt bởi kích thước hoặc giai đoạn trước.
Với file ngắn, đoạn đầu và cuối được phép chồng lấp; file <= 64 KiB được
hash toàn nội dung ở cả hai bước. File rỗng có SHA-256 của chuỗi rỗng và
được xác minh như mọi nhóm khác. Quy tắc này giống nhau ở 1 và N luồng.

## OpenMP và dữ liệu chia sẻ

- Kiểm tra khả năng mở file và hash song song **theo file**. Dùng
  `parallel` + `for schedule(dynamic, 1)` để phân phối file khác kích thước.
- Xác minh byte song song **theo bucket hash**; việc tạo nhóm bên trong một
  bucket được xử lý tuần tự để tránh race khi cập nhật nhóm tương đương.
- Danh sách file và ứng viên chỉ đọc. Mảng digest, bộ đếm và kết quả cục bộ
  được cấp phát trước; tác vụ thứ `i` chỉ ghi phần tử thứ `i` của mình.
- Mỗi lần hash/so sánh sở hữu file descriptor, buffer và digest context riêng.
  `pread` đọc theo offset, không có stream hoặc vị trí seek dùng chung.
- Mỗi vùng OpenMP có barrier cuối; sau đó luồng điều khiển mới gom nhóm,
  cộng bộ đếm và chuyển sang giai đoạn sau. Số luồng thực tế dùng reduction max.
- Exception trong tác vụ được lưu theo chỉ số và ném lại sau barrier;
  không ném exception ra khỏi vùng song song. Không đặt đọc/hash trong critical.
- Kết quả cuối được sắp xếp theo đường dẫn, độc lập với lịch xử lý của OpenMP.

## Tính đúng đắn

Hai file bằng nhau theo byte có cùng kích thước và cùng digest ở mọi giai đoạn,
nên các bước lọc không loại nhầm bản sao trong dataset bất biến.
Hai file khác nhau có thể còn chung fingerprint; bước xác minh byte mới quyết
định kết quả cuối. Trong một bucket, mỗi file được thử với các đại diện nội dung
đã có, nên trường hợp va chạm không làm mất một nhóm trùng khác trong bucket đó.
Test lõi chủ động đưa nhiều nội dung khác nhau vào cùng bucket để kiểm tra điều này.

## I/O và lỗi

Snapshot mỗi file gồm device, inode, kích thước, mode, mtime và ctime với độ
phân giải hệ điều hành cung cấp. Kiểm tra snapshot trước/sau đọc và khi quét lại;
lỗi mở/đọc, đọc thiếu, file thay đổi hoặc danh sách file thay đổi làm chương trình
trả exit 1. Đọc ngắn được tiếp tục, EINTR được thử lại.

File nguồn chỉ mở read-only, không đi theo symlink ở thành phần tên file cuối.
Output phải nằm ngoài input, không được là symlink hay hardlink tới file nguồn.
Ghi qua file tạm cùng thư mục rồi rename để không để lại JSON viết dở. Lỗi được
ghi stderr; không xuất nhóm trùng một phần như một kết quả thành công.

Tên đường dẫn phải là UTF-8 hợp lệ để xuất JSON UTF-8; tên POSIX chứa byte không
hợp lệ sẽ được báo lỗi rõ ràng. Unicode, dấu nháy, backslash và ký tự điều khiển
được hỗ trợ; các ký tự cần thiết được escape khi serialize JSON.

Đây không phải filesystem snapshot hay cơ chế chống mọi thay đổi đối kháng.
Dataset vẫn phải bất biến trong lúc chạy theo README. Kiểm tra metadata giúp
phát hiện các thay đổi thông thường, không thay thế việc khóa hoặc snapshot dữ liệu.

## Chi phí và giới hạn

Gọi `n` là số file, `S` là cỡ mẫu 64 KiB, `C1` là tập file qua lọc kích thước,
`C2` là tập qua lọc đầu và `C3` là tập qua lọc cuối.
Lượng đọc hash xấp xỉ:

```text
sum(min(size(f), S), f in C1)
+ sum(min(size(f), S), f in C2)
+ sum(size(f), f in C3)
```

Cộng thêm lượng đọc ở bước xác minh byte. Scan/validation duyệt metadata
hai lần và lần đầu mở thử mọi file. Gom nhóm dùng ordered map, có chi phí
khoảng O(n log n) cho từng bước ngoài chi phí đọc/hash.

Xác minh bằng đại diện thường cần k-1 lần so sánh cho một nhóm k file giống
nhau. Nếu nhiều nội dung khác nhau cùng va chạm hash, có thể cần O(k²) phép
so sánh trong bucket đó. Đây là lý do vẫn kiểm thử tình huống va chạm dù SHA-256
không được cố ý làm yếu trong chương trình.

Bộ nhớ chính O(n) cho metadata, nhóm, kết quả và digest; buffer đọc chỉ cấp phát
theo tác vụ đang chạy, tối đa hai buffer 256 KiB cho một tác vụ xác minh,
cộng context SHA-256 và bộ nhớ của runtime.

Lọc đầu/cuối có thể tăng overhead khi file rất nhỏ hoặc nhiều file cùng phần
đầu/cuối. Một bucket xác minh lớn vẫn tuần tự bên trong; tăng số luồng không
loại bỏ giới hạn này. Hiệu năng cũng bị giới hạn bởi bandwidth I/O, metadata,
gom nhóm tuần tự, tạo vùng OpenMP và khởi chạy process trên dataset nhỏ.

Các API file hiện hỗ trợ POSIX, đã chạy trên macOS; có nhánh timestamp cho Linux.
Chưa kiểm thử thực thi trên Linux hoặc Windows trong phiên này.
