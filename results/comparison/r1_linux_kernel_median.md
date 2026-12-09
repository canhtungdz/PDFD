# R1 Linux Kernel · Median thời gian chạy

Kết quả người dùng cung cấp ngày 2026-12-09. Dữ liệu đầu vào gồm hai cây
mã nguồn Linux 2.6.33 và 2.6.33.1 trên filesystem Linux của Ubuntu WSL
(63.125 file thường, 739.261.939 byte). Mỗi cấu hình có một lượt làm nóng
và bảy lượt đo. Bảng ghi median thời gian toàn tiến trình, tính bằng giây.

```bash
python3 -B tools/run_terminal.py --input "$HOME/datasets/R1_Linux_Kernel" --threads 1 2 4 8
```

| Phương pháp | 1 luồng | 2 luồng | 4 luồng | 8 luồng |
|---|---:|---:|---:|---:|
| Byte Compare | 1.405973 | 1.156582 | 1.017402 | 1.000158 |
| Full Hash | 1.897081 | 1.358051 | 1.072941 | 1.016491 |
| Multi-stage | 2.156081 | 1.358168 | 0.978160 | 0.817639 |
| Chunk-based | 1.859828 | 1.733525 | 1.665503 | 1.634443 |

`ok` xuất hiện ở cả 16 cấu hình. Script kiểm tra tiến trình thành công và
JSON hợp lệ. Lượt chạy này chưa đối chiếu các nhóm trùng với ground truth
riêng của gói R1. Các mẫu thời gian riêng lẻ không được lưu.

Multi-stage ở 8 luồng có median thấp nhất, **0,817639 giây**, nhanh gấp
**2,64 lần** so với cùng phương pháp ở 1 luồng. Byte Compare có median
thấp nhất ở các mức 1, 2 và 4 luồng.
