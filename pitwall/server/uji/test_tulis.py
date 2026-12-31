"""Angka di kalimat server dibulatkan sama dengan angka yang ditulis web."""
import json
import subprocess

import pytest

from server.tulis import bulat, dibulatkan, koma


@pytest.mark.parametrize(("x", "teks"), [(.25, "0,3"), (.75, "0,8"), (1.25, "1,3"), (.85, "0,8"), (12.35, "12,3"), (-.25, "-0,3"), (0, "0,0")])
def test_seri_dibulatkan_ke_atas_seperti_di_web(x, teks):
    assert koma(x) == teks


def test_sama_dengan_javascript():
    A = [i / 1000 for i in range(0, 20000, 7)] + [i / 4 for i in range(400)]
    js = subprocess.run(["node", "-e", "const A=JSON.parse(require('fs').readFileSync(0));console.log(JSON.stringify([A.map(x=>x.toFixed(1)),A.map(x=>x.toFixed(2)),A.map(Math.round)]))"], input=json.dumps(A), capture_output=True, text=True, check=True)
    satu, dua, utuh = json.loads(js.stdout)
    assert [koma(x) for x in A] == [x.replace(".", ",") for x in satu]
    assert [koma(x, 2) for x in A] == [x.replace(".", ",") for x in dua]
    assert [bulat(x) for x in A] == utuh
    assert [dibulatkan(x) for x in A] == [float(x) for x in satu]
