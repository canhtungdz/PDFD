# Full Hashing: bộ benchmark chung ngày 30/10/2026

- manifest.json: ground truth và inventory của suite chung.
- environment.json: cấu hình đo và provenance.
- raw.csv / summary.csv: 616 lượt đo, 88 cấu hình, median/speedup/efficiency.
- PNG/SVG: runtime, speedup, efficiency và tỷ lệ duplicate.
- per_run_json.zip: 704 JSON nguyên bản (616 lượt đo + 88 warm-up), giữ cấu trúc
  dataset/schedule/threads_*.json. Đã kiểm CRC và đối chiếu từng byte với file gốc.

JSON được đóng gói để không làm PR vượt giới hạn diff số file của GitHub.
Trên máy phát triển, các JSON đã giải nén vẫn được giữ nguyên và bị Git bỏ qua.

Trong checkout mới, chạy từ gốc repo nếu cần xem từng JSON (chỉ giải nén khi
các đường dẫn JSON đích chưa tồn tại):

~~~bash
python3 -m zipfile -e results/full_hash/shared_main_f54142f_native/per_run_json.zip \
  results/full_hash/shared_main_f54142f_native
~~~

Số đo là cục bộ trên bản sao dataset chung giữ nguyên manifest trong ext4 WSL;
không coi đây là số đo mới ngày tích hợp hoặc benchmark so sánh bốn phương pháp.
