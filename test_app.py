import os
import tempfile

from app import CROSSES, fmt_time, lit_count, parse_time, unique_path

assert lit_count(0) == 0 and lit_count(1) == CROSSES and lit_count(1.5) == CROSSES
assert lit_count(0.5) == CROSSES // 2 and lit_count(-0.1) == 0

with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "clipe [5s-10s].mp4")
    assert unique_path(p) == p
    open(p, "w").close()
    assert unique_path(p) == os.path.join(d, "clipe [5s-10s] (1).mp4")
    open(os.path.join(d, "clipe [5s-10s] (1).mp4"), "w").close()
    assert unique_path(p) == os.path.join(d, "clipe [5s-10s] (2).mp4")

assert parse_time("30") == 30
assert parse_time("1:30") == 90
assert parse_time(" 1:02:03 ") == 3723
for bad in ("", "1:xx", "-5", "1:2:3:4"):
    try:
        parse_time(bad)
        raise AssertionError(f"aceitou {bad!r}")
    except ValueError:
        pass
assert fmt_time(90) == "1:30"
assert fmt_time(3723) == "1:02:03"
print("ok")
