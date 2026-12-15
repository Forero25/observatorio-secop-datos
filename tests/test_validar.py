"""Pruebas del validador con un release sintético mínimo: primero pasa limpio y luego se rompe una cosa a la vez."""
import datetime as dt
import pathlib
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import validar  # noqa: E402

HOY = dt.date(2026, 12, 15)
MESES = pd.date_range("2025-01-01", "2026-12-01", freq="MS").strftime("%Y-%m-%d")


def pronostico(conteos: dict) -> pd.DataFrame:
    """Lo observado son los meses cerrados (todos menos el último) y el pronóstico, los 12 meses siguientes."""
    cerrados = list(conteos)[:-1]
    futuros = pd.date_range(pd.Timestamp(cerrados[-1]) + pd.DateOffset(months=1), periods=12, freq="MS").strftime("%Y-%m-%d")
    obs = pd.DataFrame({"fecha": cerrados, "tipo": "observado", "observado": [conteos[m] for m in cerrados]})
    fut = pd.DataFrame({"fecha": futuros, "tipo": "pronostico", "pronostico": 90.0, "inferior_80": 50.0, "superior_80": 150.0})
    return pd.concat([obs, fut], ignore_index=True)[["fecha", "tipo", "observado", "pronostico", "inferior_80", "superior_80"]]


def release(carpeta: pathlib.Path, conteos=None) -> pathlib.Path:
    conteos = conteos or {m: 100 for m in MESES}
    t = {
        "calendario.csv": pd.DataFrame({"fecha": MESES, "anio": [int(m[:4]) for m in MESES], "mes_numero": [int(m[5:7]) for m in MESES],
                                        "mes": "x", "anio_mes": [m[:7] for m in MESES], "tipo_anio": "x",
                                        "eleccion_presidencial": ["Año de elección presidencial" if m.startswith("2026") else "Otro año" for m in MESES]}),
        "entidad.csv": pd.DataFrame({"id_entidad": [1], "orden": ["Territorial"], "clase_entidad": ["Alcaldía"]}),
        "hechos_contratos.csv": pd.DataFrame({"fecha": list(conteos), "id_territorio": 1, "id_entidad": 1, "id_modalidad": 1,
                                              "id_tipo_contrato": 1, "tipo_proveedor": "Persona natural", "contratos": list(conteos.values())}),
        "metadatos.csv": pd.DataFrame({"clave": ["ultima_firma", "generado"], "valor": ["2026-12-03", "2026-12-15 06:44 UTC"]}),
        "modalidad.csv": pd.DataFrame({"id_modalidad": [1], "modalidad": ["Directa"], "grupo_modalidad": ["Directa"], "seleccion": ["Directa"]}),
        "municipio_anio.csv": pd.DataFrame({"id_territorio": [1, 1], "fecha": ["2025-01-01", "2026-01-01"], "contratos": [5, 3],
                                            "proveedores": [2, None], "hhi_proveedores": [0.5, None]}),
        "pronostico.csv": pronostico(conteos),
        "pronostico_evaluacion.csv": pd.DataFrame({"modelo": ["A"], "predicciones": [1], "mape": [0.1], "mediana_ape": [0.1],
                                                   "cobertura_80": [0.8], "elegido": ["si"]}),
        "pronostico_resumen.csv": pd.DataFrame({"clave": ["total_12_meses"], "valor": [1.0], "texto": [None]}),
        "pronostico_retro.csv": pd.DataFrame({"modelo": ["A"], "origen": ["2026-01-01"], "fecha": ["2026-02-01"], "horizonte": [1],
                                              "prediccion": [10], "inferior_80": [5], "superior_80": [20], "observado": [12], "destacado": ["no"]}),
        "rangos.csv": pd.DataFrame({"orden": [1], "desde": [0.0], "hasta": [1.0], "etiqueta": ["todo"]}),
        "serie_mensual.csv": pd.DataFrame({"fecha": list(conteos), "contratos": list(conteos.values()),
                                           "completo": ["true"] * (len(conteos) - 1) + ["false"]}),
        "territorio.csv": pd.DataFrame({"id_territorio": [1], "departamento": ["Meta"], "municipio": ["Acacías"], "municipio_etiqueta": ["Acacías (Meta)"]}),
        "tipo_contrato.csv": pd.DataFrame({"id_tipo_contrato": [1], "tipo_contrato": ["Obra"]}),
    }
    for nombre, df in t.items():
        df.to_csv(carpeta / nombre, index=False)
    return carpeta


def editar(carpeta, nombre, f):
    df = pd.read_csv(carpeta / nombre)
    f(df).to_csv(carpeta / nombre, index=False)


def test_release_sano_no_tiene_errores_ni_avisos(tmp_path):
    assert validar.validar(release(tmp_path), HOY) == ([], [])


@pytest.mark.parametrize("romper, mensaje", [
    (lambda c: (c / "entidad.csv").unlink(), "falta entidad.csv"),
    (lambda c: editar(c, "hechos_contratos.csv", lambda d: d.assign(documento_proveedor="800123456")), "hechos_contratos.csv: columnas"),
    (lambda c: pd.DataFrame({"x": [1]}).to_csv(c / "proveedores.csv", index=False), "lista permitida"),
    (lambda c: editar(c, "hechos_contratos.csv", lambda d: d.assign(id_territorio=2)), "id_territorio sin fila"),
    (lambda c: editar(c, "hechos_contratos.csv", lambda d: d.assign(contratos=0)), "menores que 1"),
    (lambda c: editar(c, "serie_mensual.csv", lambda d: d.assign(contratos=d.contratos + 1)), "no cuadra"),
    (lambda c: editar(c, "serie_mensual.csv", lambda d: d.drop(index=3)), "no son consecutivos"),
    (lambda c: editar(c, "serie_mensual.csv", lambda d: d.assign(completo=["false"] + ["true"] * (len(d) - 2) + ["false"])), "mes abierto antes"),
    (lambda c: editar(c, "municipio_anio.csv", lambda d: d.assign(proveedores=[9, None])), "más proveedores"),
    (lambda c: editar(c, "pronostico.csv", lambda d: d.assign(inferior_80=d.inferior_80 + 45)), "pronostico.csv: intervalos"),
    (lambda c: editar(c, "pronostico.csv", lambda d: d.assign(observado=d.observado.where(d.fecha != "2026-10-01", 7))), "no coincide"),
    (lambda c: editar(c, "pronostico.csv", lambda d: d[d.fecha != "2026-12-01"]), "12 meses seguidos"),
    (lambda c: editar(c, "metadatos.csv", lambda d: d.assign(valor=["2026-12-03", "2026-12-01 06:44 UTC"])), "hace más de 3 días"),
])
def test_cada_problema_da_un_error(tmp_path, romper, mensaje):
    romper(release(tmp_path))
    errores, _ = validar.validar(tmp_path, HOY)
    assert any(mensaje in e for e in errores), errores


def test_mes_reciente_muy_bajo_da_aviso_y_no_error(tmp_path):
    conteos = {m: 100 for m in MESES}
    conteos["2026-11-01"] = 45                     # 45 % de noviembre de 2025
    errores, avisos = validar.validar(release(tmp_path, conteos), HOY)
    assert errores == [] and len(avisos) == 1 and avisos[0].startswith("2026-11")


def test_ley_de_garantias_y_meses_viejos_no_dan_aviso(tmp_path):
    conteos = {m: 100 for m in MESES}
    conteos["2026-03-01"] = 10                     # caída real en año de elección presidencial: no es aviso
    conteos["2026-08-01"] = 10                     # 10 % de un año antes, pero no es de los dos últimos meses cerrados
    conteos["2026-10-01"] = 70                     # 70 % de un año antes: por encima del umbral
    assert validar.validar(release(tmp_path, conteos), HOY) == ([], [])
