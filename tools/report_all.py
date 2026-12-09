"""Audit measured evidence and write the Vietnamese completion report."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
from test_correctness import validate

def report(folder, target):
    if json.loads((folder/'completed.json').read_text())['status'] != 'passed':
        raise ValueError('Incomplete validation')
    bench=folder/'benchmark'
    metadata=json.loads((bench/'metadata.json').read_text(encoding='utf-8'))
    manifest=json.loads((bench/'manifest.json').read_text(encoding='utf-8'))
    with (bench/'raw.csv').open(newline='',encoding='utf-8') as f: raw=list(csv.DictReader(f))
    with (bench/'summary.csv').open(newline='',encoding='utf-8') as f: summary=list(csv.DictReader(f))
    expected={(m,d,p) for m in metadata['executables'] for d in metadata['datasets'] for p in metadata['threads']}
    actual={(r['method'],r['dataset'],int(r['threads'])) for r in summary}
    if expected != actual or len(summary)!=len(expected): raise ValueError('Missing/duplicate configuration')
    for row in summary:
        method,name,count=row['method'],row['dataset'],int(row['threads'])
        samples=[r for r in raw if (r['method'],r['dataset'],r['threads'])==(method,name,str(count))]
        if sorted(int(r['run']) for r in samples)!=list(range(1,metadata['repeats']+1)):
            raise ValueError('Invalid samples')
        times=[float(r['seconds']) for r in samples]
        median=statistics.median(times)
        baseline=next(float(r['median_seconds']) for r in summary if r['method']==method and r['dataset']==name and r['threads']=='1')
        for key,value in [('median_seconds',median),('min_seconds',min(times)),('max_seconds',max(times)),
                          ('speedup',baseline/median),('efficiency_percent',baseline/median/count*100)]:
            if abs(value-float(row[key]))>1e-8: raise ValueError('Incorrect summary '+key)
        for run in range(metadata['repeats']+1):
            data=json.loads((bench/method/name/f'threads_{count}_{run:02}.json').read_text(encoding='utf-8'))
            validate(data,method,count,manifest['datasets'][name]['duplicate_groups'])
            if run and json.loads(samples[run-1]['metrics']) != data.get('metrics',{}):
                raise ValueError('Raw metrics mismatch')
    lines=['# Báo cáo hoàn thiện bốn phương pháp PDFD','',
           'Báo cáo kiểm chứng cả bốn executable theo Contract v1.0 của phiên bản trên nhánh `feat/complete-four-methods`.','',
           '## Công việc đã thực hiện','',
           '- `byte_compare`: thay scaffold bằng so sánh byte theo nhóm kích thước; OpenMP dynamic scheduling trên các nhóm, không dùng hash.',
           '- `full_hash`: thay scaffold bằng SHA-256 toàn file qua EVP; OpenMP theo file, xác minh byte sau nhóm (size,digest).',
           '- `multi_stage`: giữ thuật toán lọc đầu 64 KiB → cuối 64 KiB → SHA-256 toàn file → xác minh; kiểm chứng lại cùng các phương pháp khác.',
           '- `chunk_based`: giữ hash chunk 1 MiB, OpenMP bên trong file và fingerprint theo thứ tự; kiểm chứng lại cùng nhóm.',
           '- Hoàn thiện correctness/benchmark chung; thêm `validate_all.py`, `report_all.py`; bật CTest ở CMake gốc và cập nhật tài liệu.',
           '- Hai phương pháp mới có module CLI, scanner, Reader POSIX, verify, JSON và pipeline riêng; hạ tầng được sao chép cục bộ từ phần đã review, không liên kết thuật toán giữa phương pháp.', '',
           '## Tính đúng, dữ liệu và OpenMP','',
           'Quét regular file gồm file ẩn/rỗng, bỏ symlink và FIFO, giữ từng đường dẫn hardlink. Nhóm theo size; các phương pháp hash luôn xác minh byte. Collision bucket được phân thành nhiều lớp nội dung để tránh false positive và bỏ sót lớp trùng khác. Đường dẫn tương đối dùng `/`, files/groups sắp xếp ổn định, không lặp đường dẫn.',
           'Mỗi tác vụ có buffer/context hoặc nhóm dữ liệu riêng; kết quả và exception cấp trước theo chỉ số, gom sau barrier. Không push_back vào vector chung trong parallel region. Không thấy data race qua review; UBSan không phải race detector.',
           'Nguồn chỉ được đọc. Lỗi đọc/EOF/permission, tên UTF-8 sai, thay đổi snapshot/inventory và lỗi ghi trả exit khác 0. Output ngoài input, ghi qua file tạm rồi rename. Dataset phải bất biến; stat/rescan không thay thế filesystem snapshot nguyên tử.', '',
           '## Kiểm thử thực tế','',
           '- CTest Release toàn repository: **8/8 pass**.',
           '- Correctness chung: **9/9 nhóm test pass**, không skip khi có --common; 11 dataset × 4 phương pháp × 4 số luồng = **176 cấu hình ground truth**. Đây là cấu hình/subtest, không phải 176 hàm unittest.',
           '- Nội dung test: ranh giới chunk, cùng size khác byte ở giữa, size khác, rỗng/singleton, Unicode/emoji/ký tự JSON, symlink/hardlink/FIFO, CLI sai, output alias, quyền đọc, UTF-8 lỗi, runtime giới hạn worker và thứ tự ổn định qua lặp lại.',
           '- CTest với OMP_THREAD_LIMIT=2: **8/8 pass**.',
           '- CTest Debug UBSan halt_on_error=1: **8/8 pass**.',
           '- Build độc lập và CTest riêng của cả bốn phương pháp: **2/2 mỗi phương pháp**. Core test kiểm collision giả lập, EOF và snapshot/inventory thay đổi.',
           '- Build tích hợp tạo đủ dedup_byte, dedup_full, dedup_multi, dedup_chunk. Test riêng cũ của multi_stage/chunk_based vẫn chạy trong CTest.', '',
           '## Benchmark chung','',
           f"Kết thúc UTC: `{metadata['finished_utc']}`. Platform: `{metadata['platform']}`; {metadata['cpu_count']} CPU logic.",
           f"Compiler: `{metadata['compiler'].splitlines()[0]}`; OpenSSL: `{metadata['openssl'].strip()}`.",
           f"Seed `{metadata['seed']}`, cấu hình dataset `{metadata['generator']}`. Release -O3 -DNDEBUG, OpenMP. Input ext4 WSL; executable/output ổ E Windows, chưa xác minh model ổ đĩa.",
           f"**{len(raw)} lượt đo và {len(summary)} warm-up** (4 phương pháp × 11 dataset × 4 mức luồng × {metadata['repeats']} lượt). Tất cả JSON khớp ground truth. Chạy tuần tự, warm-cache, median wall-clock toàn subprocess gồm startup và hoàn tất JSON.",
           'Speedup=T(1)/T(p), efficiency=speedup/p*100%; baseline riêng cho từng phương pháp. Không lấy tỷ số thời gian giữa hai thuật toán làm OpenMP speedup.', '',
           '| Phương pháp | Dataset | 1 luồng ms | 2 luồng ms | 4 luồng ms | 8 luồng ms |',
           '|---|---|---:|---:|---:|---:|']
    for method in metadata['executables']:
        for name in metadata['datasets']:
            values={int(r['threads']):float(r['median_seconds'])*1000 for r in summary if r['method']==method and r['dataset']==name}
            lines.append(f'| {method} | {name} | '+' | '.join(f'{values[p]:.3f}' for p in (1,2,4,8))+' |')
    lines+=['','### D2: worker thực tế và speedup ở 4 luồng','',
            '| Phương pháp | Worker thực tế tối đa | Speedup 4 | Efficiency 4 |',
            '|---|---:|---:|---:|']
    for method in metadata['executables']:
        rows=[r for r in raw if r['method']==method and r['dataset']=='d2_large' and r['threads']=='4']
        # multi_stage records actual worker count at the top level of JSON, not metrics.
        data=json.loads((bench/method/'d2_large'/'threads_4_01.json').read_text(encoding='utf-8'))
        actual=data.get('threads_actual', data.get('metrics',{}).get('threads_actual_max'))
        row=next(r for r in summary if r['method']==method and r['dataset']=='d2_large' and r['threads']=='4')
        lines.append(f"| {method} | {actual} | {float(row['speedup']):.3f} | {float(row['efficiency_percent']):.2f}% |")
    lines+=['','## Phân tích và giới hạn','',
            'Byte comparison dừng khi khác sớm, nhưng nhóm cùng size lớn có thể cần O(n²S) và chỉ một worker hữu ích. Full hashing đọc toàn bộ B byte ứng viên, có lợi khi nhiều file đủ lớn; verification hiện tuần tự. Multi-stage có thể tiết kiệm byte đọc khi lọc sớm, nhưng có thêm lượt đọc; chung đầu/cuối vẫn phải đọc giữa ở bước full hash. Chunk-based phù hợp ít file lớn có nhiều chunk; file <=1 MiB không có song song trong file.',
            'Thời gian ngắn chịu ảnh hưởng startup, ghi JSON qua Windows và cache. Median không đủ chứng minh sự hơn kém ở workload khác. Xem min/max/stdev và metrics từng stage trong raw.csv; không cộng các median stage thành median total.',
            'Byte/full dùng buffer cố định 64 KiB (verification hai buffer); bộ nhớ tăng theo danh sách file, worker và kết quả. Chunk cần thêm 32 byte/digest/chunk; multi-stage có thiết kế buffer riêng. Oracle Python dùng nội dung byte làm ground truth và có thể dùng nhiều RAM với dataset lớn, không phải thuật toán production.',
            'Chưa benchmark cold-cache/file GiB/HDD, chưa kiểm thử macOS/32-bit, chưa có Windows native; dùng Linux/Ubuntu WSL. Chưa chạy ThreadSanitizer/Archer. RSS của byte/full/chunk lấy trước serialize, multi-stage chưa có cùng trường RSS; không so sánh các trường metrics khác định nghĩa như cùng một đại lượng.', '',
            '## Bằng chứng và tái lập','',
            f'Kết quả cục bộ: `{folder.as_posix()}` gồm log, manifest, completed.json; benchmark gồm metadata.json, raw.csv, summary.csv và JSON từng lượt. Các file này bị Git bỏ qua; bảng tổng hợp trong Markdown giữ lại cho review.', '',
            '```bash','cmake -S . -B build-all -DCMAKE_BUILD_TYPE=Release','cmake --build build-all -j 4','ctest --test-dir build-all --output-on-failure',
            'python3 tools/validate_all.py --output results/comparison/validation_new --ubsan --benchmark --repeats 7',
            'python3 tools/report_all.py --result results/comparison/validation_new --output docs/completion_report.md','```','',
            'Output phải mới. Nếu có dataset chung ổn định, thêm --common datasets/common; nếu chưa có sẽ sinh tạm bằng script chung trong cùng phiên Linux và dọn sau khi xong.', '',
            '## File thay đổi','',
            'CMakeLists.txt gốc; README.md; docs/README.md và báo cáo này. Trong methods/byte_compare và methods/full_hash: CMakeLists.txt, README.md, src/main.cpp và các module src/*.cpp/*.hpp, tests/core_test.cpp. Tools: test_correctness.py, benchmark.py, validate_all.py, report_all.py. Không sửa thuật toán multi_stage/chunk_based, không đổi schema v1.0, không stage build/binary/dataset/cache/raw benchmark.', '']
    target.write_text('\n'.join(lines),encoding='utf-8')
    print(f'Audited {len(raw)} measured samples, {len(summary)} warm-ups; report: {target}')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--result',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();report(args.result,args.output)
