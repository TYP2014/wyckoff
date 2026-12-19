"""Calidad del negocio (Enrique Díaz Valdecantos, 17/12/2026: «el fundamental decide qué; Wyckoff decide cuándo»).

Guarda en data/calidad.json, por valor:
- ROCE = EBIT / (activo total - pasivo corriente), del último ejercicio;
- deuda neta / EBITDA;
- ROE y margen operativo (para bancos y aseguradoras, donde el ROCE no tiene sentido).

Fuente: Yahoo (yfinance). Se ejecuta en GitHub Actions como mucho una vez cada 7 días (los fundamentales
cambian por trimestres). Si Yahoo falla en un valor, se conserva el dato anterior.
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
SALIDA = DATA / "calidad.json"
CONFIG = RAIZ / "config" / "tickers.json"
DIAS = 7


def fila(df, *nombres):
    for n in nombres:
        if df is not None and n in df.index:
            s = df.loc[n].dropna()
            if len(s):
                return float(s.iloc[0])
    return None


def nota(x):
    """alta / media / baja. Financieras por ROE; el resto por ROCE y deuda."""
    if x.get("financiera"):
        roe = x.get("roe")
        if roe is None:
            return None
        return "alta" if roe >= 12 else "media" if roe >= 8 else "baja"
    roce, deu = x.get("roce"), x.get("deuda_ebitda")
    if roce is None:
        return None
    if roce >= 15 and (deu is None or deu <= 2):
        return "alta"
    if roce >= 8 and (deu is None or deu <= 3.5):
        return "media"
    return "baja"


def uno(ticker):
    t = yf.Ticker(ticker)
    info = t.info or {}
    sector = info.get("sector") or ""
    x = {"sector": sector, "financiera": sector in ("Financial Services",) or "Bank" in (info.get("industry") or "")}
    roe = info.get("returnOnEquity")
    x["roe"] = round(roe * 100, 1) if roe is not None else None
    mo = info.get("operatingMargins")
    x["margen_op"] = round(mo * 100, 1) if mo is not None else None
    if not x["financiera"]:
        fin, bal = t.financials, t.balance_sheet
        ebit = fila(fin, "EBIT", "Operating Income")
        act = fila(bal, "Total Assets")
        pc = fila(bal, "Current Liabilities", "Total Current Liabilities")
        if ebit is not None and act and pc is not None and act - pc > 0:
            x["roce"] = round(ebit / (act - pc) * 100, 1)
        deuda = info.get("totalDebt")
        caja = info.get("totalCash") or 0
        ebitda = info.get("ebitda")
        if deuda is not None and ebitda and ebitda > 0:
            x["deuda_ebitda"] = round((deuda - caja) / ebitda, 1)
    x["calidad"] = nota(x)
    return x


def main():
    previo = json.loads(SALIDA.read_text()) if SALIDA.exists() else {"valores": {}}
    if previo.get("fecha"):
        dias = (datetime.now(timezone.utc) - datetime.fromisoformat(previo["fecha"])).days
        if dias < DIAS:
            print(f"Calidad: datos de hace {dias} días, no toca actualizar")
            return
    lista = [t for t in json.loads(CONFIG.read_text()) if t.get("tipo") != "indice"]
    V, err = previo.get("valores", {}), 0
    for k, info in enumerate(lista):
        sym = info["symbol"]
        try:
            V[sym] = uno(info.get("yahoo") or sym)
        except Exception as e:  # noqa: BLE001
            err += 1
            print(sym, "error:", e)
        time.sleep(0.3)
    SALIDA.write_text(json.dumps({"fecha": datetime.now(timezone.utc).isoformat(), "valores": V},
                                 ensure_ascii=False, separators=(",", ":")))
    print(f"Calidad: {len(V)} valores, {err} errores")


if __name__ == "__main__":
    main()
