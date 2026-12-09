# Chuẩn bị triển khai Full-File Hashing — Tường

> Tài liệu lịch sử của bản Tường (PR #2). Phiên bản hiện hành dùng [full hashing từ four-methods](../methods/full_hash/README.md); các lệnh, metrics và số đo bên dưới thuộc bản cũ.

Ngày chuẩn bị: 30/10/2026. Nhánh: `vantuong`.
Đây là kế hoạch trước triển khai, chưa phải báo cáo kiểm thử hoặc benchmark.

Triển khai sau đó đã hoàn tất; xem [hướng dẫn](full_hash.md) và
[báo cáo thực tế](full_hash_benchmark.md). Các trạng thái thiếu toolchain ở dưới
là ghi nhận tại thời điểm chuẩn bị, đã được xử lý trong giai đoạn triển khai.

## Phạm vi

- Mã nguồn, CMake, test và script riêng: `methods/full_hash/`.
- Tài liệu giải thích khi hoàn thành: `docs/full_hash.md`.
- Kết quả thực nghiệm: `results/full_hash/`.
- Giữ Contract v1.0 trong README gốc. Không cần executable của thành viên khác.
- Các script chung trong `tools/` hiện chỉ là khung; chưa thể dùng làm bằng chứng correctness.

## Thiết kế dự kiến

1. Kiểm tra CLI: `--input`, số nguyên dương `--threads`, `--output`, `--help`.
2. Kiểm tra vị trí output trước khi ghi: bên ngoài cây input; tránh ghi đè dữ liệu
   nguồn qua đường dẫn tương đương, symbolic link hoặc hardlink hiện hữu.
3. Quét đệ quy bằng C++17 filesystem, dùng trạng thái không đi theo symlink.
   Giữ file ẩn, file rỗng và từng đường dẫn hardlink. Lỗi duyệt phải được báo rõ.
4. Lưu đường dẫn, kích thước và metadata để kiểm tra thay đổi trong quá trình chạy.
   Dataset bất biến là tiền điều kiện; kiểm tra metadata không phải filesystem snapshot
   và không thể bảo đảm phát hiện mọi thay đổi cố tình che giấu metadata.
5. Nhóm kích thước; chỉ hash nhóm có ít nhất hai file. Xử lý file rỗng nhất quán.
6. Hash toàn bộ nội dung theo thứ tự bằng OpenSSL EVP SHA-256, đọc từng buffer
   có kích thước cố định. Kiểm tra mã trả về của OpenSSL và lỗi/đọc thiếu của stream.
7. Song song hóa vòng lặp trên danh sách file ứng viên. Cấp phát trước kết quả và
   lỗi theo chỉ số; mỗi tác vụ có stream, buffer và digest context riêng.
   Không thay đổi kích thước container dùng chung trong vùng song song.
   Thu lỗi trong tác vụ, xử lý sau vùng song song; không để exception thoát qua OpenMP.
8. Thử `static` và `dynamic` qua cấu hình được tài liệu hóa, giữ nguyên ba tham số
   CLI bắt buộc. Bản 1 luồng dùng cùng thuật toán với bản nhiều luồng.
9. Gom nhóm theo cặp (kích thước, toàn bộ digest 256 bit). Trong mỗi bucket,
   so sánh với các đại diện để tách thành các nhóm tương đương thực sự.
   Không bỏ toàn bộ bucket chỉ vì một cặp khác byte; cách đó sẽ sai khi có collision.
10. Chỉ xuất nhóm có ít nhất hai đường dẫn; chuẩn hóa UTF-8, dấu `/`, đường dẫn
    tương đối; escape JSON đúng, sắp xếp file và nhóm theo contract.
11. Báo lỗi đọc/ghi và thay đổi phát hiện được bằng exit khác 0. Kiểm tra lỗi
    khi flush/đóng output. Không xuất kết quả một phần như thành công.

## Kiểm thử có ý nghĩa

- Oracle độc lập trên dataset nhỏ dựa trên nội dung byte, không dựa vào hash
  của chương trình đang kiểm thử. Ground truth nằm ngoài input.
- File giống byte khác tên; nhiều bản sao; cùng kích thước khác byte;
  khác kích thước; file đơn lẻ; thư mục rỗng; nhiều file rỗng.
- Cùng 64 KiB đầu/cuối nhưng khác giữa; dữ liệu nhị phân chứa NUL.
- Kích thước quanh biên buffer; file lớn hơn buffer; tên Unicode, dấu cách,
  dấu ngoặc kép, ký tự cần escape được hệ điều hành hỗ trợ.
- File ẩn, thư mục lồng nhau, symlink file/thư mục bị bỏ qua và hardlink được giữ.
- CLI thiếu/sai/trùng tham số; threads không hợp lệ; input sai;
  output không ghi được; lỗi quyền đọc bằng tài khoản không có đặc quyền.
- Kiểm tra output nằm trong input hoặc trỏ tới file nguồn bị từ chối.
- Kiểm tra digest bằng giá trị SHA-256 chuẩn hoặc thư viện độc lập.
- Kiểm thử bucket có collision giả lập ở cấp hàm gom nhóm, không cố tạo
  collision SHA-256 thật và không thêm chế độ hash yếu vào executable phát hành.
- Chạy lặp lại với 1/2/4/8 luồng và cả hai schedule; nhóm và thứ tự phải giống nhau.
- Kiểm tra mã nguồn không ghi dữ liệu nguồn; dùng build warnings và sanitizer
  phù hợp nếu toolchain hỗ trợ. Test thành công không tự chứng minh hết data race.

## Benchmark

- Release, cùng máy và dataset có seed cố định; chạy lần lượt.
- Một warm-up mỗi cấu hình, 7 lần đo; kiểm tra correctness từng lần.
- Đo wall-clock bằng script ngoài; báo riêng thời gian hash và các stage nội bộ.
- Lưu raw JSON, CSV, median, độ phân tán, speedup T(1)/T(p), efficiency S(p)/p.
- Dùng dataset nhiều file nhỏ, ít file lớn, kích thước hỗn hợp, tỷ lệ trùng khác nhau.
- Lưu OS/WSL, compiler, OpenSSL, CPU, filesystem/vị trí dữ liệu và cache policy.
  Dữ liệu trên ổ Windows qua `/mnt/d` có thể cho đặc tính I/O khác filesystem Linux;
  kết quả phải ghi rõ môi trường và không thay thế benchmark chung của nhóm.

## Nguồn và cách áp dụng

Đã truy cập sáu nguồn trong README, đọc các phần phục vụ thiết kế dưới đây.
Không coi việc truy cập là đã đọc toàn bộ mọi mục của tiêu chuẩn OpenMP hoặc SHS.

1. [Henson (2003)](https://www.usenix.org/legacy/events/hotos03/tech/full_papers/henson/henson.pdf):
   rủi ro coi hash là định danh duy nhất; giữ bước xác minh trực tiếp.
2. [Policroniades & Pratt (2004)](https://www.usenix.org/legacy/publications/library/proceedings/usenix04/tech/general/full_papers/policroniades/policroniades_html/index.html):
   whole-file, fixed-block và content-defined chunking có phạm vi phát hiện khác nhau;
   kết quả cũ dùng SHA-1, không phải benchmark OpenMP/SHA-256 của đồ án.
3. [Black (2006)](https://www.usenix.org/legacy/event/usenix06/tech/full_papers/black/black_html/index.html):
   phản biện Henson và phân biệt xác suất một cặp với birthday effect.
   Nhận định SHA-1 trong bài có bối cảnh lịch sử; contract của nhóm vẫn yêu cầu xác minh byte.
4. [rdfind — Algorithm](https://github.com/pauldreik/rdfind/blob/main/README.md#algorithm):
   tham khảo lọc kích thước; không sao chép quy tắc loại file rỗng/gộp hardlink
   hoặc hành vi xóa file vì khác contract của nhóm.
5. [FIPS 180-4](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf), phần SHA-256:
   digest 256 bit và xử lý block theo thứ tự. Dùng thư viện thay vì tự viết primitive.
6. [OpenMP 5.2](https://www.openmp.org/spec-html/5.2/openmp.html):
   mô hình dữ liệu shared/private, vòng lặp, đồng bộ và scheduling.
   Một số trang con của bản HTML trả 404; cần đối chiếu tài liệu chính thức
   khác khi triển khai các điều khoản liên quan, không dựa vào URL lỗi.
7. [OpenSSL EVP](https://docs.openssl.org/3.5/man3/EVP_DigestInit/):
   Init/Update/Final và kiểm tra mã trả về; context độc lập cho mỗi tác vụ.

## Trạng thái công cụ đã kiểm tra

- Windows PATH hiện không tìm thấy CMake, g++, clang++, cl hoặc openssl.
- WSL có Ubuntu; Python 3 có sẵn, `nproc` báo 20.
- Trong Ubuntu, chưa có `g++`, `cmake` và `pkg-config` trên PATH.
- Bước môi trường tiếp theo: chuẩn bị compiler C++17, CMake, OpenMP và OpenSSL
  development package trong Ubuntu, rồi build và chạy smoke test thực tế.
  Chưa cài package và chưa khẳng định môi trường build đã hoạt động.

## Tiêu chí bàn giao

Build độc lập được; CLI/JSON đúng; test correctness đạt; kết quả nhất quán giữa
số luồng/schedule; có benchmark tái lập và giới hạn được ghi rõ; có hướng dẫn
đọc code, giải thích chia việc, đồng bộ, độ phức tạp và các câu hỏi thuyết trình.
