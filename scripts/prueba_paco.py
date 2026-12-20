#!/usr/bin/env python3
"""Prueba histórica de la «entrada favorita de Paco Gómez» (curso Barcelona 2013, «Análisis de gráficos»).

Secuencia (diario):
  1. Volumen fuerte / constante tras una caída: vela de volumen >= 2x (o 3 velas >= 1,5x en 5 sesiones) cerca de un mínimo.
  2. Primer tramo al alza (A): al menos 2 ATR desde el mínimo del volumen.
  3. Corrección en A-B-C que vuelve a la zona del volumen sin perderla (C >= mínimo del volumen - 0,3 ATR),
     con el volumen secándose (media de la corrección < media del tramo A).
  4. Entrada: primer cierre por encima del «B horizontal» (máximo menor de la corrección).
  Stop: mínimo de C - 0,3 ATR.  Objetivo: tramo proporcional (altura de A proyectada desde C); variantes 2R y 3R.
Filtro: semanal y mensual alcistas. Coste: 0,1 % ida y vuelta (en R).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scan as S  # noqa: E402
import seleccion as SE  # noqa: E402
from prueba_seleccion import agrupar, corte, simular  # noqa: E402

COSTE = 0.001


def senal(d, a, i, vm):
    """Devuelve dict de la entrada si hoy (i) es el primer cierre sobre B, o None."""
    A = a[i]
    if not A:
        return None
    # 1) buscar la vela/grupo de volumen fuerte en las últimas 60 sesiones (al menos 6 sesiones atrás)
    best = None
    for k in range(i - 60, i - 5):
        m = vm[k]
        if not m:
            continue
        fuerte = d["v"][k] >= 2 * m
        grupo = sum(1 for j in range(max(0, k - 4), k + 1) if vm[j] and d["v"][j] >= 1.5 * vm[j]) >= 3
        if not (fuerte or grupo):
            continue
        lo_k = min(d["l"][max(0, k - 4):k + 1])
        # cerca del mínimo de las 30 sesiones previas
        if lo_k > min(d["l"][max(0, k - 30):k + 1]) + 0.5 * a[k]:
            continue
        best = k  # nos quedamos con la más reciente
    if best is None:
        return None
    k = best
    zlo = min(d["l"][max(0, k - 4):k + 1])
    # 2) tramo A: máximo posterior
    seg = range(k + 1, i)
    if not seg:
        return None
    pA = max(seg, key=lambda j: d["h"][j])
    hA = d["h"][pA]
    if hA - zlo < 2 * A or pA >= i - 2:
        return None
    # 3) corrección: mínimo C después de A
    segC = range(pA + 1, i)
    pC = min(segC, key=lambda j: d["l"][j])
    lC = d["l"][pC]
    if lC < zlo - 0.3 * A or lC > hA - 0.382 * (hA - zlo):  # vuelve al menos al 38,2 % y no pierde la zona
        return None
    if i - pC > 10:
        return None
    volA = sum(d["v"][k + 1:pA + 1]) / max(1, pA - k)
    volC = sum(d["v"][pA + 1:pC + 1]) / max(1, pC - pA)
    if volC >= volA:
        return None
    # B horizontal: máximo entre A y C (el rebote b); si no hay barras entre medias, el máximo de las 3 previas a C
    segB = range(pA + 1, pC) if pC - pA >= 2 else range(max(pA + 1, pC - 3), pC + 1)
    B = max(d["h"][j] for j in segB) if segB else None
    if B is None or B >= hA:
        return None
    # 4) hoy primer cierre por encima de B (desde C)
    if d["c"][i] <= B or any(d["c"][j] > B for j in range(pC, i)):
        return None
    stop = lC - 0.3 * A
    if stop >= d["c"][i]:
        return None
    return {"k": k, "zlo": zlo, "hA": hA, "lC": lC, "B": B, "stop": stop, "prop": lC + (hA - zlo),
            "volk": d["v"][k] / vm[k]}


def main():
    anos = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    lista = json.loads(S.CONFIG.read_text())
    res = []
    for info in lista:
        if info.get("tipo") == "indice":
            continue
        d = S.cargar(info["symbol"], "1d")
        if not d or d["n"] < 800:
            continue
        a = S.atr(d)
        vm = [SE._vm(d["v"], j) for j in range(d["n"])]
        ini = max(700, d["n"] - 252 * anos)
        tend, ult = False, -99
        for i in range(ini, d["n"] - 1):
            if (i - ini) % 5 == 0:
                x = corte(d, i, max(0, i - 2600))
                tend = S.tendencia(agrupar(x, 5)) == "alcista" and S.tendencia(agrupar(x, 21)) == "alcista"
            if not tend or i - ult < 10:
                continue
            s = senal(d, a, i, vm)
            if not s:
                continue
            e = d["c"][i]
            R = e - s["stop"]
            out = {}
            for nom, ob in (("prop", s["prop"]), ("2R", e + 2 * R), ("3R", e + 3 * R)):
                if ob <= e:
                    out[nom] = None
                    continue
                r, dur = simular(d, i, e, s["stop"], ob)
                out[nom] = (round(r - COSTE * e / R, 3), dur, (ob - e) / R)
            # base: misma fecha, entrada al cierre con stop en la zona del volumen (para comparar anclas)
            st2 = s["zlo"] - 0.3 * a[i]
            r2, _ = simular(d, i, e, st2, e + 2 * (e - st2)) if st2 < e else (None, 0)
            out["2R_zona"] = (round(r2 - COSTE * e / (e - st2), 3), 0, 2) if r2 is not None else None
            res.append({"s": info["symbol"], "t": d["t"][i], "br_prop": (s["prop"] - e) / R, "volk": s["volk"],
                        "riesgo_atr": R / a[i], **out})
            ult = i
    Path("/tmp/prueba_paco.json").write_text(json.dumps(res))
    print("señales:", len(res))
    for nom in ("prop", "2R", "3R", "2R_zona"):
        for filtro, F in (("todas", res), ("B/R prop >= 1,5", [x for x in res if x["br_prop"] >= 1.5])):
            Rs = [x[nom][0] for x in F if x.get(nom)]
            if not Rs:
                continue
            g = [r for r in Rs if r > 0]; p = [r for r in Rs if r <= 0]
            pf = sum(g) / -sum(p) if p and sum(p) else 0
            top = sorted(Rs, reverse=True)
            sin5 = sum(top[5:]) / max(1, len(top) - 5)
            print(f"{nom:8} {filtro:16} n={len(Rs):4} gana {len(g) / len(Rs) * 100:3.0f} %  media {sum(Rs) / len(Rs):+.2f}R"
                  f"  (sin top5 {sin5:+.2f})  factor {pf:.2f}")
    anos_r = {}
    for x in res:
        if x.get("2R"):
            anos_r.setdefault(x["t"][:4] if isinstance(x["t"], str) else str(x["t"])[:4], []).append(x["2R"][0])
    print("por año (2R):", {k: (len(v), round(sum(v) / len(v), 2)) for k, v in sorted(anos_r.items())})


if __name__ == "__main__":
    main()
