from app import fmt_time, parse_time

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
