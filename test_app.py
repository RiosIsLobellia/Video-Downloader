import os
import subprocess
import tempfile

from app import (CROSSES, GIF_WIDTH, SPARK_LEVELS, ease, fmt_time, fold_layout, lit_count, next_frame, parse_time,
                 spark_level, to_gif, unique_path)

# gaveta: aberta = altura cheia e nada deslocado; fechada = 1 px e o resto sobe o vão inteiro
assert fold_layout(1, 120, 138) == (120, 0) and fold_layout(0, 120, 138) == (1, -138)
assert fold_layout(0.5, 120, 138) == (60, -69)
# inverter no meio não pula: abrir a partir de t equivale a fechar a partir de 1 - t
assert all(abs(ease(t) - (1 - ease(1 - t))) < 1e-9 for t in (0, 0.2, 0.5, 0.8, 1))

# vídeo de teste de 1 s em 1280 px vira GIF de verdade, reduzido para a largura máxima
with tempfile.TemporaryDirectory() as d:
    src, dst = os.path.join(d, "clip.mp4"), os.path.join(d, "clip.gif")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=1",
                    src], check=True)
    to_gif(src, dst)
    with open(dst, "rb") as f:
        head = f.read(10)
    assert head[:6] == b"GIF89a", head
    assert int.from_bytes(head[6:8], "little") == GIF_WIDTH

life = [spark_level(s) for s in range(2 * SPARK_LEVELS + 1)]
assert life[0] == 0 and max(life[:-1]) == SPARK_LEVELS - 1 and life[-2] == 0 and life[-1] is None

# quadros sempre 1 ms depois de um refresh: 180 Hz -> 1 em 3 (60 fps), 144 Hz -> 1 em 2, 60 Hz -> todos
for hz, every in ((180, 3), (144, 2), (60, 1)):
    sync = (0.0, 1 / hz)
    assert abs(next_frame(0.001, 0.003, sync) - (every / hz + 0.001)) < 1e-9
# atrasado: pula para o próximo refresh depois de agora, sem tentar recuperar os quadros perdidos
assert abs(next_frame(0.001, 0.5, (0.0, 1 / 60)) - (30 / 60 + 0.001)) < 1e-9
assert next_frame(1.0, 1.001, None) == 1.0 + 1 / 60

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
