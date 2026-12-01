"""Microbenchmark da primitiva nativa; não representa velocidade do ClamAV."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from native_accel import count_byte, backend_name

payload = (b"Linux Guard native benchmark\n" * 1_000_000)
rounds = 8
for label, fn in (("Python bytes.count", lambda: payload.count(b"\n")),
                  ("Linux Guard native", lambda: count_byte(payload, 10))):
    start = time.perf_counter()
    result = None
    for _ in range(rounds): result = fn()
    elapsed = time.perf_counter() - start
    print(f"{label}: {elapsed:.4f}s total; result={result}")
print("Backend:", backend_name())
print("Aviso: microbenchmark isolado; não mede a duração de uma varredura ClamAV.")
