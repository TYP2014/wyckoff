#!/usr/bin/env python3
"""Selección de los mejores escenarios: todo lo de los cursos integrado.

Cinco pasos de Schroeder (curso Wyckoff de Precio & Volumen):
  1. ¿A favor de la línea de menor resistencia?  -> tendencia mensual, semanal y diaria.
  2. ¿Fuerza o debilidad del activo?             -> fuerza relativa frente a su índice (3 y 6 meses).
  3. ¿Hay causa evidente y significativa?         -> rango / acumulación (SC, ST, spring, test) o
                                                     trinchera de soporte defendida muchas veces.
  4. ¿Está en el sitio adecuado?                  -> en una trinchera de soporte fuerte, en el back de una
                                                     resistencia rota o justo debajo de la resistencia que
                                                     hay que romper (para la orden de compra).
  5. ¿Cumple el timing de entrada?                -> spring en soporte fuerte (agresiva), rotura con
                                                     intención (conservadora), corrección sin volumen,
                                                     patrones de Paco Gómez.

TRINCHERAS (soportes y resistencias como ZONA, no como precio exacto): giros del diario de los últimos
~2 años agrupados a menos de 1 ATR. De cada zona: toques, defensas (giros que después se alejaron 2 ATR o más
en 10 sesiones: alguien la defendió) y volumen en los toques frente a su media de 50 sesiones.

Las probabilidades de perder existen siempre: esto ordena escenarios, no adivina. Apoyo a la decisión,
no ejecuta órdenes ni es asesoramiento financiero.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def fm(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


def fe(t):
    return f"{t[8:10]}/{t[5:7]}"


def _vm(v, i, n=50):
    s = v[max(0, i - n):i]
    return sum(s) / len(s) if s else 0


# ------------------------------------------------------------------ trincheras
def trincheras(d, a, ventana=500, k=4, tol=0.6):
    import scan as S
    n, h, l, c, v = d["n"], d["h"], d["l"], d["c"], d["v"]
    if n < 60:
        return []
    A = a[-1]
    G = sorted(S.giros(d, max(k, n - ventana), n, k), key=lambda q: q["p"])
    grupos, g = [], []
    for q in G:
        if g and q["p"] - g[0]["p"] > tol * A:
            grupos.append(g); g = []
        g.append(q)
    if g:
        grupos.append(g)
    out = []
    for x in grupos:
        if len(x) < 2:
            continue
        lo, hi = min(q["p"] for q in x), max(q["p"] for q in x)
        defensas, vols = 0, []
        for q in x:
            i = q["i"]
            fut = range(i + 1, min(n, i + 11))
            if fut:
                if q["t"] == "L" and max(h[j] for j in fut) - l[i] >= 2 * a[i]:
                    defensas += 1
                if q["t"] == "H" and h[i] - min(l[j] for j in fut) >= 2 * a[i]:
                    defensas += 1
            vm = _vm(v, i)
            if vm:
                vols.append(max(v[max(0, i - 1):i + 2]) / vm)
        vol = sum(vols) / len(vols) if vols else 0
        ult = max(q["i"] for q in x)
        fuerza = len(x) + 0.5 * defensas + (1 if vol >= 1.5 else 0) + (0.5 if n - ult < 120 else 0)
        out.append({"lo": round(lo, 2), "hi": round(hi, 2), "toques": len(x), "defensas": defensas,
                    "vol": round(vol, 2), "fuerza": round(fuerza, 1), "ult": d["t"][ult] if isinstance(d["t"][ult], str) else int(d["t"][ult]),
                    "fuertes": len(x) >= 4 or (len(x) >= 3 and defensas >= 2)})
    return out


def texto_zona(z):
    return (f"{fm(z['lo'])}-{fm(z['hi'])} ({z['toques']} toques, defendida {z['defensas']} "
            f"{'vez' if z['defensas'] == 1 else 'veces'}, volumen {fm(z['vol'], 1)}× en los toques)")


# ------------------------------------------------------------------ gatillos
def spring_en_zona(d, a, z, dias=10):
    """Perfora la trinchera de soporte y vuelve dentro en 3 sesiones o menos; hoy sigue dentro o encima."""
    n, h, l, c, v = d["n"], d["h"], d["l"], d["c"], d["v"]
    if c[-1] < z["lo"]:
        return None
    for j in range(n - 1, max(0, n - 1 - dias), -1):
        if l[j] < z["lo"] - 0.1 * a[j] and any(c[m] >= z["lo"] for m in range(j, min(n, j + 4))) and min(l[j:]) >= l[j]:
            vm = _vm(v, j) or 1
            test = None
            for k in range(j + 2, n):          # test: vuelve a la zona sin perforar el spring, con menos volumen
                if l[j] < l[k] <= z["hi"] + 0.3 * a[k] and v[k] < v[j]:
                    test = k
            # recuperación con intención (prueba histórica: mejora el resultado): alguna vela entre el spring y 3 después
            # cierra dentro de la zona, en su tercio alto y con volumen >= su media
            intencion = any(c[k] >= z["lo"] and h[k] > l[k] and (c[k] - l[k]) >= 0.6 * (h[k] - l[k]) and v[k] >= (_vm(v, k) or 1)
                            for k in range(j, min(n, j + 4)))
            return {"i": j, "fecha": d["t"][j], "min": round(l[j], 2), "vol": round(v[j] / vm, 2), "intencion": intencion,
                    "test": d["t"][test] if test is not None else None,
                    "vol_test": round(v[test] / (_vm(v, test) or 1), 2) if test is not None else None}
    return None


def trincheras_mayores(sym):
    """Trincheras de la temporalidad SEMANAL de los últimos ~5 años (resistencias antiguas que ahora son soporte
    incluidas). Lección del usuario (29/11, WSM y ACS): mirar siempre dónde llega el precio y cómo llega."""
    import scan as S
    w = S.cargar(sym, "1wk")
    if not w or w["n"] < 60:
        return [], 0
    aw = S.atr(w)
    Z = [z for z in trincheras(w, aw, ventana=260, k=3, tol=0.6) if z["toques"] >= 3]
    return Z, aw[-1]


def mayores_cerca(Z, Aw, precio):
    """La trinchera semanal más cercana por debajo (o en la que está el precio) y por encima."""
    deb = [z for z in Z if z["lo"] - 0.3 * Aw <= precio]
    sop = max(deb, key=lambda z: z["hi"]) if deb else None
    enc = [z for z in Z if z["lo"] > precio and z is not sop]
    return sop, (min(enc, key=lambda z: z["lo"]) if enc else None)


def absorcion_previa(d, a, zonas, desde=60):
    """Absorción (Enrique Díaz Valdecantos, 01/12/2026): en un soporte, vela con volumen muy alto (>= 2x su media)
    y poco desplazamiento: cierra en la mitad alta, lejos de mínimos. Devuelve la de MÁS volumen de las últimas
    `desde` sesiones (el mayor esfuerzo)."""
    n, h, l, c, v = d["n"], d["h"], d["l"], d["c"], d["v"]
    mejor = None
    for j in range(n - 1, max(1, n - desde), -1):
        r = h[j] - l[j]
        if r > 0 and v[j] >= 2 * (_vm(v, j) or 1) and (c[j] - l[j]) >= 0.5 * r and \
                any(z["lo"] - 0.5 * a[j] <= l[j] <= z["hi"] + 0.5 * a[j] for z in zonas):
            seco = sum(v[j + 1:]) / max(1, n - j - 1) < (_vm(v, j) or 1) if j < n - 1 else None
            x = {"i": j, "fecha": d["t"][j], "vol": round(v[j] / (_vm(v, j) or 1), 1), "min": round(l[j], 2), "seco": seco}
            if not mejor or x["vol"] > mejor["vol"]:
                mejor = x
    return mejor


def no_supply(d, a, zonas, dias=3):
    """VSA (Tom Williams), lámina del usuario 13/12/2026: vela «no supply» en un soporte.
    Vela bajista de rango estrecho (< 0,7 ATR), volumen menor que el de las dos anteriores y cierre en la mitad alta,
    con el mínimo dentro de una trinchera fuerte. Prueba 2018-2026 (548 valores, costes incl.): +0,13R de media
    (n=902) frente a +0,02R de cualquier toque de la trinchera; con B/R >= 1,5: +0,22R (n=571)."""
    n, h, l, c, v = d["n"], d["h"], d["l"], d["c"], d["v"]
    for i in range(n - 1, max(2, n - 1 - dias), -1):
        r = h[i] - l[i]
        if r <= 0 or not (c[i] < c[i - 1] and r < 0.7 * a[i] and v[i] < min(v[i - 1], v[i - 2]) and (c[i] - l[i]) >= 0.5 * r):
            continue
        zs = [z for z in zonas if z["lo"] - 0.3 * a[i] <= l[i] <= z["hi"] + 0.5 * a[i] and c[i] >= z["lo"] - 0.1 * a[i]]
        if zs and min(l[i:]) >= l[i] - 0.3 * a[i]:
            z = max(zs, key=lambda z: z["hi"])
            return {"i": i, "fecha": d["t"][i], "min": round(l[i], 2), "max": round(h[i], 2), "zona": z,
                    "vol": round(v[i] / (_vm(v, i) or 1), 1)}
    return None


def rotura_b(d, a):
    """Entrada favorita de Paco Gómez (curso Barcelona 2013): volumen fuerte cerca de un mínimo -> primer tramo al alza (A)
    -> corrección A-B-C que vuelve a la zona con menos volumen -> compra al romper el «B horizontal».
    Prueba 2018-2026 (scripts/prueba_paco.py): +0,27R con stop <= 2,5 ATR (n=1109, EE. UU. +0,29R; España sin ventaja).
    Devuelve el montaje (activo si rompió B en las últimas 3 sesiones, pendiente si aún no) o None."""
    n, h, l, c, v = d["n"], d["h"], d["l"], d["c"], d["v"]
    i = n - 1
    if n < 120:
        return None
    vm = [_vm(v, j) for j in range(n)]
    for desde in range(0, 3):                     # ¿rompió B hoy, ayer o anteayer? (o pendiente con desde=0)
        e = i - desde
        A = a[e]
        k = None
        for j in range(e - 60, e - 5):
            m = vm[j]
            if not m:
                continue
            fuerte = v[j] >= 2 * m
            grupo = sum(1 for t in range(max(0, j - 4), j + 1) if vm[t] and v[t] >= 1.5 * vm[t]) >= 3
            if (fuerte or grupo) and min(l[max(0, j - 4):j + 1]) <= min(l[max(0, j - 30):j + 1]) + 0.5 * a[j]:
                k = j
        if k is None:
            continue
        zlo = min(l[max(0, k - 4):k + 1])
        pA = max(range(k + 1, e), key=lambda j: h[j], default=None)
        if pA is None or h[pA] - zlo < 2 * A or pA >= e - 2:
            continue
        pC = min(range(pA + 1, e + (1 if desde == 0 else 0)), key=lambda j: l[j])
        lC, hA = l[pC], h[pA]
        if lC < zlo - 0.3 * A or lC > hA - 0.382 * (hA - zlo) or e - pC > 10:
            continue
        volA = sum(v[k + 1:pA + 1]) / max(1, pA - k)
        volC = sum(v[pA + 1:pC + 1]) / max(1, pC - pA)
        if volC >= volA:
            continue
        segB = range(pA + 1, pC) if pC - pA >= 2 else range(max(pA + 1, pC - 3), pC + 1)
        B = max((h[j] for j in segB), default=None)
        if B is None or B >= hA:
            continue
        rota = [j for j in range(pC, i + 1) if c[j] > B]
        rel = [(v[t] / vm[t], t) for t in range(max(0, k - 4), k + 1) if vm[t]]
        vmax, kmax = max(rel)
        grupo_k = sum(1 for r_, _ in rel if r_ >= 1.5) >= 3
        base = {"k": k, "fecha_vol": d["t"][kmax], "vol": round(vmax, 1), "grupo": grupo_k, "zlo": zlo, "A": hA, "C": lC,
                "fecha_C": d["t"][pC], "B": B, "stop": lC - 0.3 * A, "atr": A}
        if rota:
            if rota[0] == e and desde <= 2:
                return dict(base, estado="activa", hace=desde, fecha=d["t"][e])
            continue
        if desde == 0 and i - pC <= 10:
            return dict(base, estado="pendiente", hace=None, fecha=None)
    return None


def rotura(d, a, z, dias=5):
    """Cierre por encima de la trinchera de resistencia con intención: rango >= 1 ATR, cierre en el tercio
    alto y volumen >= 1,3 veces la media. Hoy no ha vuelto a meterse por debajo de la zona."""
    n, h, l, c, v = d["n"], d["h"], d["l"], d["c"], d["v"]
    for j in range(n - 1, max(0, n - 1 - dias), -1):
        r = h[j] - l[j]
        vm = _vm(v, j) or 1
        if c[j] > z["hi"] and c[j - 1] <= z["hi"] + 0.2 * a[j] and r >= a[j - 1] and (c[j] - l[j]) >= 0.65 * r and v[j] >= 1.3 * vm:
            if min(c[j:]) < z["lo"]:
                return None
            return {"i": j, "fecha": d["t"][j], "cierre": round(c[j], 2), "vol": round(v[j] / vm, 2)}
    return None


# ------------------------------------------------------------------ lectura del volumen en 60 min
def cargar60(sym):
    f = DATA / sym / "60m.json"
    if not f.exists():
        return None
    B = json.loads(f.read_text())["barras"]
    return {"t": [x[0] for x in B], "o": [x[1] for x in B], "h": [x[2] for x in B], "l": [x[3] for x in B],
            "c": [x[4] for x in B], "v": [x[5] for x in B], "n": len(B)}


def lectura_60(sym, ses=2):
    """Flechas importantes de las últimas `ses` sesiones en 60 min (mismo criterio que el graficador:
    cada vela frente a las 20 anteriores de su misma hora)."""
    f = DATA / sym / "60m.json"
    if not f.exists():
        return None
    B = json.loads(f.read_text())["barras"]
    if len(B) < 200:
        return None
    hist, marcas = {}, []
    dias = sorted({b[0] // 86400 for b in B})[-ses:]
    for i, (t, o, h, l, c, v) in enumerate(B):
        r, key = h - l, t % 86400
        H = hist.setdefault(key, [])
        if len(H) >= 10 and i >= 2 and t // 86400 in dias:
            vm = sum(q[0] for q in H) / len(H); rm = sum(q[1] for q in H) / len(H)
            cp = (c - l) / r if r > 0 else 0.5
            sube, baja = c > B[i - 1][4], c < B[i - 1][4]
            seco = v < 0.8 * vm and v < B[i - 1][5] and v < B[i - 2][5]
            if v >= 2 * vm and r <= 0.8 * rm:
                marcas.append("absorción")
            elif sube and v >= 2 * vm and r >= 1.2 * rm and cp >= 0.65:
                marcas.append("compras")
            elif baja and v >= 2 * vm and r >= 1.2 * rm and cp <= 0.35:
                marcas.append("ventas")
            elif baja and r <= 0.8 * rm and seco:
                marcas.append("sin oferta")
            elif sube and r <= 0.8 * rm and seco:
                marcas.append("sin demanda")
        H.append((v, r))
        if len(H) > 20:
            H.pop(0)
    cuenta = {k: marcas.count(k) for k in ("compras", "absorción", "sin oferta", "ventas", "sin demanda") if marcas.count(k)}
    a_favor = cuenta.get("compras", 0) + cuenta.get("absorción", 0) + cuenta.get("sin oferta", 0)
    en_contra = cuenta.get("ventas", 0) + cuenta.get("sin demanda", 0)
    txt = ", ".join(f"{n} {k}" for k, n in cuenta.items()) or "sin flechas importantes"
    return {"cuenta": cuenta, "txt": txt, "tono": "favor" if a_favor > en_contra else "contra" if en_contra > a_favor else "neutro"}


# ------------------------------------------------------------------ fuerza relativa
def rendimiento(c, k):
    return c[-1] / c[-1 - k] - 1 if len(c) > k else None


# ------------------------------------------------------------------ evaluación completa
OK, MEDIO, NO = "si", "medio", "no"


def evaluar(d, a, r, ev, rango, bench, sym=None, intradia=True):
    """r: resultado del scan (tendencias, fib, entrada, patron). ev: eventos Wyckoff del rango.
    bench: (rend_3m, rend_6m) del índice de referencia."""
    n, h, l, c = d["n"], d["h"], d["l"], d["c"]
    A, cierre = a[-1], c[-1]
    pasos, escenario, entradas_ = [], [], []

    # 1. línea de menor resistencia
    tM, tS, tD = r["tendM"], r["tendS"], r["tendD"]
    if tM == "alcista" and tS == "alcista" and tD == "alcista":
        pasos.append((OK, "Mensual, semanal y diario alcistas: las tres a favor"))
    elif tM == "alcista" and tS == "alcista":
        pasos.append((MEDIO, f"Mensual y semanal alcistas; el diario está {tD or 'sin definir'} (corrigiendo dentro de la tendencia)"))
    elif tM == "alcista" and tS == "rango":
        pasos.append((MEDIO, "Mensual alcista, semanal lateral: esperar a que una parte abandone"))
    else:
        pasos.append((NO, f"Tendencia en contra (mensual {tM or '—'}, semanal {tS or '—'})"))

    # 2. fuerza relativa
    r3, r6 = rendimiento(c, 63), rendimiento(c, 126)
    if r3 is None or r6 is None or not bench or bench[0] is None:
        pasos.append((MEDIO, "Fuerza relativa sin datos suficientes"))
        fr = None
    else:
        f3, f6 = (r3 - bench[0]) * 100, (r6 - bench[1]) * 100
        fr = {"f3": round(f3, 1), "f6": round(f6, 1)}
        t = f"Frente a su índice: {'+' if f3 >= 0 else ''}{fm(f3, 1)} puntos en 3 meses y {'+' if f6 >= 0 else ''}{fm(f6, 1)} en 6 meses"
        pasos.append((OK if f3 > 0 and f6 > 0 else MEDIO if f3 > 0 or f6 > 0 else NO, t))

    # trincheras
    Z = trincheras(d, a)
    dentro = [z for z in Z if z["lo"] - 0.3 * A <= cierre <= z["hi"]]      # el precio está en la trinchera
    sop = [z for z in Z if z["hi"] < cierre] + dentro
    res = dentro + [z for z in Z if z["lo"] > cierre]
    sop_c = max(sop, key=lambda z: z["hi"]) if sop else None                       # soporte más cercano
    sop_f = max([z for z in sop if z["fuertes"]], key=lambda z: z["hi"], default=None)
    res_f = min([z for z in res if z["fuertes"]], key=lambda z: z["lo"], default=None)
    en_medio = bool(res_f and res_f in dentro)
    res_c = min(res, key=lambda z: z["lo"]) if res else None

    # 3. causa
    dist = [k for k in ("UT", "SOW", "LPSY") if k in ev]
    acum = [k for k in ("SC", "ST", "Spring", "Test", "SOS", "LPS") if k in ev]
    if dist:
        pasos.append((NO, "Señales de distribución: " + ", ".join(dist)))
    elif rango and rango["dias"] >= 30 and (acum or rango["origen"] == "caida"):
        pasos.append((OK, f"Rango de {rango['dias']} sesiones ({fm(rango['inf'])}-{fm(rango['sup'])})"
                      + (f" con {', '.join(acum)}" if acum else " tras una caída")))
    elif sop_f and sop_f["toques"] >= 4:
        pasos.append((OK if sop_f["defensas"] >= 3 else MEDIO, f"Trinchera {texto_zona(sop_f)}" + (" — el precio está dentro" if sop_f in dentro else "")))
    elif rango:
        pasos.append((MEDIO, f"Rango de {rango['dias']} sesiones sin eventos de acumulación claros"))
    else:
        pasos.append((NO, "Sin rango ni trinchera fuerte que construya causa"))

    # gatillos
    sp = spring_en_zona(d, a, sop_f) if sop_f else None
    rot = None
    for z in sorted([z for z in Z if z["fuertes"] and z["hi"] < cierre + 2 * A], key=lambda z: -z["hi"])[:2]:
        rot = rotura(d, a, z)
        if rot:
            rot["zona"] = z
            break
    stop_swing = min(l[-10:]) - 0.3 * A
    ZM, Aw = trincheras_mayores(sym) if sym else ([], 0)
    sop_M, res_M = mayores_cerca(ZM, Aw, cierre) if ZM else (None, None)

    def objetivo(entrada):
        sig = [z for z in Z if z["lo"] > entrada + 0.5 * A and z["toques"] >= 3]
        if res_M and res_M["lo"] > entrada + 0.5 * A:      # la resistencia semanal también para el objetivo
            sig.append(dict(res_M, semanal=True))
        if sig:
            z = min(sig, key=lambda z: z["lo"])
            return z["lo"], f"siguiente trinchera{' semanal' if z.get('semanal') else ''} {fm(z['lo'])}-{fm(z['hi'])}"
        if rango:
            return entrada + rango["alto"], "altura del rango (causa → efecto)"
        return max(h[-260:]), "máximo de un año"

    def anotar(tipo, entrada, stop, nota, valida=True):
        if stop >= entrada:
            return
        obj, que = objetivo(entrada)
        br = (obj - entrada) / (entrada - stop)
        entradas_.append({"tipo": tipo, "entrada": round(entrada, 2), "stop": round(stop, 2), "obj": round(obj, 2),
                          "obj_txt": que, "br": round(br, 2), "riesgo_pct": round((entrada - stop) / entrada * 100, 1), "nota": nota,
                          "valida": bool(valida and br >= 1.5)})

    ns = no_supply(d, a, [z for z in Z if z["fuertes"]])
    if ns:
        z = ns["zona"]
        escenario.append(f"No supply el {fe(ns['fecha'])} en la trinchera {fm(z['lo'])}-{fm(z['hi'])}: vela bajista estrecha, "
                         f"volumen menor que las dos anteriores ({fm(ns['vol'], 1)}×) y cierre en la mitad alta: no hay vendedores. "
                         f"Compra si supera {fm(ns['max'])}; stop bajo {fm(ns['min'] - 0.3 * A)}")
        anotar("no supply", max(cierre, ns["max"]), ns["min"] - 0.3 * A, "VSA: sin vendedores en el soporte (prueba 2018-2026: +0,22R con B/R ≥ 1,5)")
    rb = rotura_b(d, a)
    if rb:
        es_mc = bool(sym and sym.endswith(".MC"))
        riesgo_atr = (max(cierre, rb["B"]) - rb["stop"]) / A if A else 9
        base_t = ((f"Volumen constante (varias velas, hasta {fm(rb['vol'], 1)}× el {fe(rb['fecha_vol'])})" if rb["grupo"]
                   else f"Volumen fuerte el {fe(rb['fecha_vol'])} ({fm(rb['vol'], 1)}×)")
                  + f" cerca de mínimos, primer tramo hasta {fm(rb['A'])} "
                  f"y corrección hasta {fm(rb['C'])} ({fe(rb['fecha_C'])}) con menos volumen")
        nota_b = "Entrada de Paco Gómez: rotura del B horizontal tras la corrección A-B-C (prueba 2018-2026: +0,27R con stop ≤ 2,5 ATR"
        nota_b += "; en España no dio ventaja)" if es_mc else ")"
        valida_b = riesgo_atr <= 2.5 and not es_mc
        if rb["estado"] == "activa":
            escenario.append(base_t + f"; el {fe(rb['fecha'])} cierra por encima del B ({fm(rb['B'])}): entrada de Paco Gómez")
            anotar("rotura B", cierre, rb["stop"], nota_b, valida_b and cierre <= rb["B"] + A)
        else:
            escenario.append(base_t + f"; falta cerrar por encima del B ({fm(rb['B'])}) para la entrada de Paco Gómez")
            anotar("rotura B pendiente", rb["B"] + 0.05 * A, rb["stop"], "Orden si cierra por encima del B. " + nota_b, False)
    if sp:
        t = f"Spring el {fe(sp['fecha'])} en {fm(sp['min'])} (volumen {fm(sp['vol'], 1)}×) que recupera la trinchera"
        if sp["test"]:
            t += f"; test el {fe(sp['test'])} con menos volumen ({fm(sp['vol_test'], 1)}×)"
        t += "; recupera con intención (cierre arriba y volumen)" if sp["intencion"] else "; la recuperación aún no muestra intención"
        escenario.append(t)
        anotar("agresiva", cierre, sp["min"] - 0.3 * A, "Tras el spring: más riesgo, mejor precio", sp["intencion"])
    if rot:
        z = rot["zona"]
        escenario.append(f"Rompe la trinchera {fm(z['lo'])}-{fm(z['hi'])} el {fe(rot['fecha'])} con intención (volumen {fm(rot['vol'], 1)}×)")
        anotar("back", z["hi"], z["lo"] - 0.5 * A, "Compra en el back a la zona rota", z["toques"] >= 4 and z["defensas"] >= 3)
    elif res_f and cierre >= res_f["lo"] - 3 * A and pasos[0][0] != NO:
        entrada = res_f["hi"] + 0.1 * A
        escenario.append((f"Dentro de la trinchera {texto_zona(res_f)}: aquí se decide; si sale por arriba con intención, entrada"
                          if en_medio else f"Debajo de la trinchera de resistencia {texto_zona(res_f)}: si la rompe con intención, entrada"))
        anotar("conservadora", entrada, res_f["lo"] - 0.5 * A, f"Orden de compra si cierra por encima de {fm(entrada)} con volumen; stop si vuelve debajo de la zona",
               res_f["toques"] >= 4 and res_f["defensas"] >= 3)
    # afinar en 60 min: trinchera de 60 min más cercana por encima y por debajo (cerca del precio)
    z60 = None
    d60 = cargar60(sym) if intradia and sym else None
    if d60 and d60["n"] > 300 and pasos[0][0] != NO:
        import scan as S
        a60 = S.atr(d60)
        T = trincheras(d60, a60, ventana=600, k=4, tol=0.6)
        c60, A60 = d60["c"][-1], a60[-1]
        r60 = [z for z in T if z["lo"] >= c60 - 0.3 * A60 and z["hi"] > c60 and z["toques"] >= 3 and z["lo"] - c60 <= A]
        s60 = [z for z in T if z["hi"] <= c60 + 0.3 * A60 and z["toques"] >= 3 and c60 - z["hi"] <= A]
        z60 = {"res": min(r60, key=lambda z: z["lo"]) if r60 else None, "sop": max(s60, key=lambda z: z["hi"]) if s60 else None}
        if z60["res"]:
            zr = z60["res"]
            entrada = zr["hi"] + 0.1 * A60
            stop = (z60["sop"]["lo"] - 0.3 * A60) if z60["sop"] else entrada - A
            escenario.append(f"En 60 min: resistencia {fm(zr['lo'])}-{fm(zr['hi'])} ({zr['toques']} toques)"
                             + (f", soporte {fm(z60['sop']['lo'])}-{fm(z60['sop']['hi'])} ({z60['sop']['toques']} toques)" if z60["sop"] else ""))
            anotar("60 min", entrada, stop, f"Solo para afinar: rotura de la resistencia de 60 min ({fm(entrada)}). La prueba del 23/11 dio peor resultado con este stop corto: usa el stop diario", False)
    if r.get("entrada"):
        e = r["entrada"]
        anotar("corrección", e["entrada"], e["stop"], f"Corrección del {fm(e['retr'])} % sin volumen")
    if r.get("patron"):
        e = r["patron"]
        anotar("patrón", e["entrada"], e["stop"], e["tipo"])

    # lectura de Enrique: primero la absorción, después el do de pecho (intención que rompe la resistencia)
    abso = absorcion_previa(d, a, [z for z in Z if z["fuertes"]] + ([sop_M] if sop_M else []))
    ddp = None
    if abso:
        t = f"Absorción el {fe(abso['fecha'])}: volumen {fm(abso['vol'], 1)}× que no consigue bajar el precio (cierra lejos de mínimos)"
        if abso["seco"]:
            t += "; después el volumen se seca"
        if rot and rot["i"] > abso["i"]:
            ddp = rot
            t += f". Do de pecho el {fe(rot['fecha'])}: rompe {fm(rot['zona']['lo'])}-{fm(rot['zona']['hi'])} con intención; falta el back-up con poco volumen"
        else:
            arriba = [z for z in (res_f, res_c, res_M) if z and z["lo"] > cierre]   # la resistencia que queda POR ENCIMA del precio
            obj_r = min(arriba, key=lambda z: z["lo"]) if arriba else None
            t += (f". Falta el do de pecho: romper {fm(obj_r['lo'])}-{fm(obj_r['hi'])} con velas amplias, cierre en máximos y volumen creciente"
                  if obj_r else ". Falta el do de pecho (rotura con intención)")
            t += " — entrar antes es asumir riesgo extra"
        escenario.insert(0, t)
    if sop_M or res_M:
        partes = []
        if sop_M:
            partes.append(f"soporte {fm(sop_M['lo'])}-{fm(sop_M['hi'])} ({sop_M['toques']} toques, último {fe(sop_M['ult'])})")
        if res_M:
            partes.append(f"resistencia {fm(res_M['lo'])}-{fm(res_M['hi'])} ({res_M['toques']} toques, último {fe(res_M['ult'])})")
        escenario.append("Trincheras semanales (5 años): " + "; ".join(partes))

    # 4. sitio
    en_sop = sop_f and sop_f["lo"] - 0.5 * A <= cierre <= sop_f["hi"] + 1.5 * A
    techo_M = res_M and res_M["lo"] - cierre <= A and not rot
    fib = r.get("fib")
    if techo_M:
        pasos.append((MEDIO, f"Pegado a la resistencia semanal {fm(res_M['lo'])}-{fm(res_M['hi'])}: poco recorrido hasta que la rompa"))
    elif en_sop:
        pasos.append((OK, f"En la trinchera de soporte {fm(sop_f['lo'])}-{fm(sop_f['hi'])}"))
    elif rot:
        pasos.append((OK, f"En el back de la resistencia rota {fm(rot['zona']['lo'])}-{fm(rot['zona']['hi'])}"))
    elif res_f and res_f["lo"] - 1.5 * A <= cierre <= res_f["hi"]:
        pasos.append((MEDIO, f"Pegado a la resistencia {fm(res_f['lo'])}-{fm(res_f['hi'])}: sitio para la orden de rotura, no para comprar ya"))
    elif fib and 38.2 <= fib["retr"] <= 61.8:
        pasos.append((MEDIO, f"Retroceso del {fm(fib['retr'], 0)} % del tramo semanal (zona 38,2-61,8 %), sin trinchera cerca"))
    else:
        pasos.append((NO, "En tierra de nadie: lejos de soportes y resistencias importantes"))

    # 5. timing
    activos = [e for e in entradas_ if e["tipo"] in ("agresiva", "back", "corrección", "patrón", "no supply", "rotura B")]
    buenos = [e for e in activos if e["valida"]]
    if buenos:
        pasos.append((OK, "Gatillo activo: " + ", ".join(f"{e['tipo']} (B/R {fm(e['br'], 1)})" for e in buenos)))
    elif activos:
        pasos.append((MEDIO, "Gatillo activo pero flojo: poco recorrido hasta la siguiente trinchera (B/R < 1,5) o recuperación sin intención"))
    elif any(e["tipo"] in ("conservadora", "60 min", "rotura B pendiente") for e in entradas_):
        pasos.append((MEDIO, "Pendiente: falta la rotura con intención"))
    else:
        pasos.append((NO, "Sin gatillo de entrada todavía"))

    # lectura 60 min (para afinar la entrada)
    l60 = lectura_60(sym) if intradia and sym else None
    nota = sum(2 if p[0] == OK else 1 if p[0] == MEDIO else 0 for p in pasos)
    mejor = max(entradas_, key=lambda e: (e["valida"], e["br"]), default=None)
    return {"pasos": [{"estado": p[0], "txt": p[1]} for p in pasos], "nota": nota, "fr": fr,
            "zonas": sorted(Z, key=lambda z: -z["hi"]),
            "soporte": sop_f or sop_c, "resistencia": res_f or res_c,
            "escenario": escenario, "entradas": entradas_, "mejor": mejor, "l60": l60, "z60": z60,
            "absorcion": abso, "do_de_pecho": bool(ddp), "mayor_sop": sop_M, "mayor_res": res_M,
            "no_supply": ns and {k: ns[k] for k in ("fecha", "min", "max", "vol")},
            "rotura_b": rb and {k: rb[k] for k in ("estado", "B", "C", "A", "stop", "fecha_vol", "fecha_C")},
            "descartada": bool(dist) or pasos[0][0] == NO}
