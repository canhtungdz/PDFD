# Dataset dùng chung cho cả bốn phương pháp

Trí, Tường, Tùng và Tuấn dùng **cùng các file trong `datasets/common/`** để
kiểm tra tính đúng và so sánh hiệu năng. Chạy các lệnh bên dưới từ gốc repo.
Python >= 3.9, chỉ dùng thư viện chuẩn, không cần cài thêm package.

## Sinh và kiểm tra dữ liệu

Trên một checkout mới, sinh dữ liệu một lần:

```bash
python3 tools/generate_dataset.py --root datasets/common --seed 20261030
```

Bộ dữ liệu trên máy hiện tại đã có sẵn và được chuyển nguyên vẹn từ thư mục
datasets/multi_stage. Với dữ liệu đã tồn tại, kiểm tra bằng:

```bash
python3 tools/generate_dataset.py --root datasets/common --verify
```

Lệnh sinh từ chối ghi đè thư mục đã tồn tại. Muốn thay đổi quy mô, chọn một
root mới và truyền `--small-files` hoặc `--large-mib`; ghi nhận thông số và
thống nhất cả nhóm dùng cùng phiên bản dataset khi benchmark.

## Cấu trúc và quy mô mặc định

```text
datasets/common/
├── manifest.json
├── d1_small/
├── d2_large/
├── d3_mixed/
├── d4_ratio_0/
├── d4_ratio_20/
├── d4_ratio_50/
├── d4_ratio_80/
├── d5_equal_size/
├── d6_same_ends/
├── d7_edges/
└── d8_links/
```

| Dataset | Nội dung |
|---|---|
| D1 | 1.000 file × 4 KiB, gồm 20% bản sao dư |
| D2 | 8 file × 8 MiB, gồm 50% bản sao dư |
| D3 | File từ 0 byte đến 1 MiB, kích thước hỗn hợp |
| D4 | 200 file × 4 KiB ở mỗi tỷ lệ trùng 0%, 20%, 50%, 80% |
| D5 | 64 file × 128 KiB, cùng kích thước và khác nội dung |
| D6 | 14 file cùng đầu/cuối 64 KiB; có phần giữa khác nhau và hai nhóm bản sao |
| D7 | File rỗng, một byte, file ẩn, thư mục lồng nhau, Unicode và ký tự đặc biệt |
| D8 | Bản sao thường, hardlink, symlink tới file/thư mục và symlink hỏng |

Tỷ lệ trùng = số bản sao dư / tổng số đường dẫn file thường. Các file sinh ra
bằng seed cố định. D8 cần hệ thống hỗ trợ hardlink và symbolic link (macOS/Linux).

## Input và ground truth

Mỗi executable nhận **một thư mục dataset con**, ví dụ:

```bash
./build/multi_stage/dedup_multi \
  --input datasets/common/d1_small \
  --threads 4 \
  --output results/multi_stage/d1_small/threads_4_run_01.json
```

Các phương pháp khác dùng cùng `--input`, đổi executable và đường dẫn output.
Giữ dataset bất biến và chạy benchmark lần lượt trên cùng máy.

`manifest.json` nằm ngoài các thư mục input. Trường
`datasets["d1_small"]["duplicate_groups"]` là ground truth để đối chiếu với
`duplicate_groups` của **bất kỳ phương pháp nào** theo Contract v1.0.
Ground truth được lập bằng nội dung byte, gồm mỗi đường dẫn hardlink riêng
và bỏ qua symlink. Manifest cũng lưu seed, kích thước và SHA-256 từng file.

## Kiểm thử công cụ chung

```bash
python3 tools/tests/test_generate_dataset.py
```

Kiểm tra tính tái lập, cấu trúc D1–D8, tỷ lệ bản sao, file cùng đầu/cuối,
symlink/hardlink, dữ liệu thay đổi và việc từ chối ghi đè.

Dữ liệu sinh ra và manifest được bỏ qua bởi Git theo quy tắc repo.
Thành viên khác có thể tạo lại từ script và seed; không commit dataset lớn.

