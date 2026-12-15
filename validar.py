"""Valida los CSV del release `datos` antes de que alguien los use.

Uso: python validar.py CARPETA   (la carpeta con los CSV descargados del release)

Errores (el flujo falla): falta un archivo o cambian sus columnas, aparece una columna que no está en la lista
permitida (así nunca se cuela un dato de contratistas), un identificador de los hechos no existe en su dimensión,
hay conteos no positivos, la serie mensual no cuadra con los hechos, hay un mes abierto antes de uno cerrado, los
intervalos del pronóstico están al revés, el pronóstico no parte de los mismos meses cerrados de la serie o no cubre
los HORIZONTE meses siguientes, o el corte tiene más de DIAS_MAXIMOS días.

Avisos (el flujo sigue): uno de los MESES_RECIENTES últimos meses marcados como completos tiene menos de
UMBRAL_INTERANUAL del mismo mes del año anterior. Suele ser contratación que todavía no llegó a la fuente, no una caída
real. Solo se miran los meses recientes, que son los que pueden estar incompletos, y no los de febrero a junio de un
año de elección presidencial, cuando la Ley de Garantías restringe la contratación directa y la caída es real.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import sys

import pandas as pd

COLUMNAS = {
    "calendario.csv": ["fecha", "anio", "mes_numero", "mes", "anio_mes", "tipo_anio", "eleccion_presidencial"],
    "entidad.csv": ["id_entidad", "orden", "clase_entidad"],
    "hechos_contratos.csv": ["fecha", "id_territorio", "id_entidad", "id_modalidad", "id_tipo_contrato", "tipo_proveedor", "contratos"],
    "metadatos.csv": ["clave", "valor"],
    "modalidad.csv": ["id_modalidad", "modalidad", "grupo_modalidad", "seleccion"],
    "municipio_anio.csv": ["id_territorio", "fecha", "contratos", "proveedores", "hhi_proveedores"],
    "pronostico.csv": ["fecha", "tipo", "observado", "pronostico", "inferior_80", "superior_80"],
    "pronostico_evaluacion.csv": ["modelo", "predicciones", "mape", "mediana_ape", "cobertura_80", "elegido"],
    "pronostico_resumen.csv": ["clave", "valor", "texto"],
    "pronostico_retro.csv": ["modelo", "origen", "fecha", "horizonte", "prediccion", "inferior_80", "superior_80", "observado", "destacado"],
    "rangos.csv": ["orden", "desde", "hasta", "etiqueta"],
    "serie_mensual.csv": ["fecha", "contratos", "completo"],
    "territorio.csv": ["id_territorio", "departamento", "municipio", "municipio_etiqueta"],
    "tipo_contrato.csv": ["id_tipo_contrato", "tipo_contrato"],
}
DIMENSIONES = {"id_territorio": "territorio.csv", "id_entidad": "entidad.csv", "id_modalidad": "modalidad.csv",
               "id_tipo_contrato": "tipo_contrato.csv"}
TIPOS_PROVEEDOR = {"Persona natural", "Persona jurídica u otro"}
DIAS_MAXIMOS = 3
UMBRAL_INTERANUAL = 0.6
MESES_RECIENTES = 2
HORIZONTE = 12


def _verdad(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower().eq("true")


def validar(carpeta: pathlib.Path, hoy: dt.date | None = None) -> tuple[list[str], list[str]]:
    """Devuelve (errores, avisos)."""
    hoy = hoy or dt.datetime.now(dt.timezone.utc).date()
    errores, avisos = [], []
    d = {}
    for nombre, cols in COLUMNAS.items():
        ruta = carpeta / nombre
        if not ruta.exists():
            errores.append(f"falta {nombre}")
            continue
        d[nombre] = pd.read_csv(ruta)
        if list(d[nombre].columns) != cols:
            errores.append(f"{nombre}: columnas {list(d[nombre].columns)}, se esperaban {cols}")
    sobrantes = sorted(p.name for p in carpeta.glob("*.csv") if p.name not in COLUMNAS)
    if sobrantes:
        errores.append(f"archivos que no están en la lista permitida: {sobrantes}")
    if errores:
        return errores, avisos

    h = d["hechos_contratos.csv"]
    for col, dim in DIMENSIONES.items():
        ids = d[dim][col]
        if not ids.is_unique:
            errores.append(f"{dim}: {col} repetido")
        faltan = set(h[col]) - set(ids)
        if faltan:
            errores.append(f"hechos_contratos: {len(faltan)} valores de {col} sin fila en {dim}")
    if (h["contratos"] < 1).any():
        errores.append("hechos_contratos: hay conteos menores que 1")
    otros = set(h["tipo_proveedor"]) - TIPOS_PROVEEDOR
    if otros:
        errores.append(f"hechos_contratos: tipos de proveedor inesperados {sorted(otros)}")
    if set(h["fecha"]) - set(d["calendario.csv"]["fecha"]):
        errores.append("hechos_contratos: meses que no están en el calendario")

    s = d["serie_mensual.csv"].assign(fecha=lambda x: pd.to_datetime(x["fecha"]), completo=lambda x: _verdad(x["completo"]))
    s = s.sort_values("fecha").reset_index(drop=True)
    esperadas = pd.date_range(s["fecha"].iloc[0], s["fecha"].iloc[-1], freq="MS")
    if len(esperadas) != len(s) or not (esperadas == s["fecha"]).all():
        errores.append("serie_mensual: los meses no son consecutivos")
    if s["completo"].any() and not s["completo"].iloc[: s["completo"][::-1].idxmax() + 1].all():
        errores.append("serie_mensual: hay un mes abierto antes de un mes cerrado")
    suma = h.groupby(pd.to_datetime(h["fecha"]))["contratos"].sum()
    dif = s.set_index("fecha")["contratos"].sub(suma.reindex(s["fecha"]).fillna(0))  # la serie empieza en 2019
    if (dif != 0).any():
        errores.append(f"serie_mensual no cuadra con hechos_contratos en {int((dif != 0).sum())} meses")

    m = d["municipio_anio.csv"]
    con = m.dropna(subset=["proveedores"])
    if (con["proveedores"] > con["contratos"]).any():
        errores.append("municipio_anio: más proveedores que contratos")
    if not m["hhi_proveedores"].dropna().between(0, 1).all():
        errores.append("municipio_anio: HHI fuera de [0, 1]")

    for nombre, (bajo, medio, alto) in {"pronostico.csv": ("inferior_80", "pronostico", "superior_80"),
                                        "pronostico_retro.csv": ("inferior_80", "prediccion", "superior_80")}.items():
        p = d[nombre].dropna(subset=[medio])
        if not ((p[bajo] <= p[medio]) & (p[medio] <= p[alto])).all():
            errores.append(f"{nombre}: intervalos al revés")

    pr = d["pronostico.csv"].assign(fecha=lambda x: pd.to_datetime(x["fecha"]))
    obs, fut = pr[pr["tipo"] == "observado"], pr[pr["tipo"] == "pronostico"]
    cerr = s[s["completo"]].set_index("fecha")["contratos"]
    if not obs.set_index("fecha")["observado"].equals(cerr.reindex(obs["fecha"]).astype(obs["observado"].dtype)):
        errores.append("pronostico.csv: lo observado no coincide con los meses cerrados de serie_mensual")
    if len(obs) and (len(fut) != HORIZONTE or fut["fecha"].iloc[0] != obs["fecha"].max() + pd.DateOffset(months=1)
                     or not (fut["fecha"].diff().dropna().dt.days.between(28, 31)).all()):
        errores.append(f"pronostico.csv: no son {HORIZONTE} meses seguidos desde el mes siguiente al último observado")

    meta = dict(zip(d["metadatos.csv"]["clave"], d["metadatos.csv"]["valor"]))
    try:
        generado = dt.date.fromisoformat(str(meta["generado"])[:10])
        if (hoy - generado).days > DIAS_MAXIMOS:
            errores.append(f"metadatos: el corte es del {generado}, hace más de {DIAS_MAXIMOS} días")
    except (KeyError, ValueError):
        errores.append("metadatos: falta la fecha de generación o no se puede leer")

    cal = d["calendario.csv"]
    eleccion = set(cal.loc[cal["eleccion_presidencial"].eq("Año de elección presidencial"), "anio"])
    cerrados = s[s["completo"]].set_index("fecha")["contratos"]
    for fecha, n in cerrados.tail(MESES_RECIENTES).items():
        previo = cerrados.get(fecha - pd.DateOffset(years=1))
        garantias = 2 <= fecha.month <= 6 and {fecha.year, fecha.year - 1} & eleccion
        if previo and not garantias and n < UMBRAL_INTERANUAL * previo:
            avisos.append(f"{fecha:%Y-%m} está marcado como completo con {n} contratos, {n / previo:.0%} de los {previo} "
                          f"de un año antes: puede faltar contratación que todavía no llegó a la fuente")
    return errores, avisos


def main() -> None:
    carpeta = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    errores, avisos = validar(carpeta)
    for a in avisos:
        print(f"::warning::{a}")
    for e in errores:
        print(f"::error::{e}")
    print(f"{len(errores)} errores, {len(avisos)} avisos")
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
