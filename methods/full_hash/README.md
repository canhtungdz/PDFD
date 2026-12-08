# Full-File Hashing — Tường

Chương trình C++17/OpenMP/OpenSSL độc lập, executable **dedup_full**.

Từ gốc repo, trong Ubuntu/WSL:

~~~bash
cmake -S methods/full_hash -B build/full_hash -DCMAKE_BUILD_TYPE=Release -DFULL_HASH_BUILD_TESTS=ON
cmake --build build/full_hash -j 4
ctest --test-dir build/full_hash --output-on-failure

if [ -e datasets/common ]; then
  python3 tools/generate_dataset.py --root datasets/common --verify
else
  python3 tools/generate_dataset.py --root datasets/common --seed 20261030
fi
./build/full_hash/dedup_full --input ./datasets/common/d1_small --threads 4 \
  --output ./results/full_hash/d1_small/threads_4.json
~~~

Thêm --schedule static hoặc --schedule dynamic để chọn cách phân lịch.
Dataset phải bất biến. Output nằm ngoài input. Exit khác 0 là lỗi, xem stderr.

Sau khi chuẩn bị dataset như trên, chạy benchmark trên bộ chung:

~~~bash
python3 methods/full_hash/tools/experiment.py --exe build/full_hash/dedup_full \
  --build-dir build/full_hash --root datasets/common \
  --output results/full_hash/shared_reproduce_01 --runs 7
~~~

Runner chỉ đọc suite chung và manifest, kiểm tra Release và dữ liệu trước/sau.
Không tự tạo dataset riêng. Chọn output mới để giữ nguyên các thí nghiệm cũ.

- [Hướng dẫn thuật toán, OpenMP, kiểm thử và review](../../docs/full_hash.md)
- [Báo cáo benchmark tại máy](../../docs/full_hash_benchmark.md)
- [Đối chiếu yêu cầu và kiểm tra ngày 25/11/2026](../../docs/full_hash_requirements.md)
- include/full_hash.hpp: các kiểu dữ liệu và giao diện.
- src/main.cpp: CLI; src/full_hash.cpp: thuật toán và ghi JSON.
- tests/: unit và contract test; tools/: thí nghiệm tái lập và vẽ biểu đồ.

Không cần executable hoặc mã nguồn của ba phương pháp còn lại.
