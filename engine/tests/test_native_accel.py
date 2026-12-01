import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from native_accel import count_byte, backend_name


def test_count_byte_matches_python():
    rng = random.Random(20261201)
    samples = [b"", b"aaaa\x00bbbb\x00", bytes(range(256))]
    samples += [bytes(rng.randrange(256) for _ in range(n)) for n in (1, 7, 8, 9, 255, 4096, 65537)]
    for data in samples:
        for value in (0, 10, 65, 127, 255):
            assert count_byte(data, value) == data.count(bytes((value,)))


def test_input_validation():
    try:
        count_byte(b"x", 256)
    except ValueError:
        pass
    else:
        raise AssertionError("value fora do intervalo deveria falhar")

if __name__ == "__main__":
    test_count_byte_matches_python()
    test_input_validation()
    print("OK - testes nativos/fallback passaram; backend:", backend_name())
