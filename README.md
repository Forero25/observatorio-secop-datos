# observatorio-secop-datos

CSV agregados del [Observatorio de contratación pública](https://nicolasforero.pages.dev) que alimentan el tablero de Power BI. Se reemplazan cada día en el release [`datos`](https://github.com/Forero25/observatorio-secop-datos/releases/tag/datos).

**Artículos del observatorio:**

- [Cómo compran los municipios: un observatorio diario de SECOP II](https://nicolasforero.pages.dev/escritos/observatorio-secop/) · [English](https://nicolasforero.pages.dev/en/writing/secop-observatory/)
- [Un tablero de Power BI que se puede auditar, con pronóstico en R](https://nicolasforero.pages.dev/escritos/tablero-power-bi/) · [English](https://nicolasforero.pages.dev/en/writing/power-bi-dashboard/)

Los genera el pipeline del observatorio (ingesta de SECOP II, modelos en dbt y pronóstico en R) y los sube aquí su flujo diario. El único código de este repositorio es el validador.

## Validación

Cada mañana, después de la publicación, el flujo `Validar el release` descarga los CSV y corre `validar.py`. Falla si falta un archivo o cambian sus columnas, si aparece una columna que no está en la lista permitida (así no se cuela ningún dato de contratistas), si un identificador de los hechos no existe en su dimensión, si la serie mensual no cuadra con los hechos, si hay un mes abierto antes de uno cerrado, si los intervalos del pronóstico están al revés, si el pronóstico no parte de los mismos meses cerrados de la serie o no cubre los doce meses siguientes, o si el corte tiene más de tres días. Deja un aviso, sin fallar, cuando uno de los dos últimos meses cerrados tiene menos del 60 % de los contratos del mismo mes un año antes, salvo de febrero a junio de un año de elección presidencial (Ley de Garantías): suele ser contratación que todavía no llegó a la fuente. Las pruebas del validador (`tests/`) usan un release sintético y rompen una cosa a la vez.

```bash
gh release download datos -R Forero25/observatorio-secop-datos -p "*.csv" -D datos
python validar.py datos
```

## Qué hay

| Archivo | Contenido |
|---|---|
| `hechos_contratos.csv` | Número de contratos firmados por mes, municipio, tipo de entidad, modalidad, tipo de contrato y tipo de proveedor (solo conteos, sin valor) |
| `municipio_anio.csv` | Proveedores distintos y concentración (HHI) por municipio y año |
| `serie_mensual.csv` | Contratos firmados por mes en todo el país; la columna `completo` marca si el mes ya cerró |
| `pronostico*.csv` | Pronóstico de los próximos 12 meses, su evaluación retrospectiva y el resumen del modelo |
| `calendario.csv`, `territorio.csv`, `entidad.csv`, `modalidad.csv`, `tipo_contrato.csv` | Dimensiones |
| `rangos.csv`, `metadatos.csv` | Rangos de referencia y fecha de corte |

Ningún archivo trae nombres, documentos ni seudónimos de contratistas: solo conteos agregados.

## Lo que estos datos no hacen

- **No traen el valor de los contratos.** La fuente tiene errores de digitación en el valor que este proyecto no ha depurado, así que solo se publican conteos. Las cifras por valor que publica el sitio salen de otro cálculo, con topes explícitos para los errores.
- **No cubren toda la contratación pública.** Solo SECOP II: lo que se registra en SECOP I o en otras plataformas no aparece, y el uso de SECOP II crece cada año, así que los conteos de años distintos no son del todo comparables.
- **No tienen el mes en curso completo, y el último mes cerrado todavía puede crecer.** Los contratos se agrupan por mes de firma y `completo` en `serie_mensual.csv` solo dice que ya hay contratos firmados en un mes posterior. Muchos contratos llegan a datos.gov.co con días de retraso: el 15 de diciembre de 2026, la fuente tenía firmas solo hasta el 7 de diciembre. Ese mismo día se corrigió la ingesta del observatorio, que no estaba recogiendo esos contratos tardíos desde el 16 de noviembre, y noviembre de 2026 pasó de 33.720 a 63.011 contratos. La fecha de corte y la última firma están en `metadatos.csv`.
- **No identifican a nadie.** No hay nombres, documentos ni seudónimos de contratistas, y los indicadores no son acusaciones contra ninguna entidad.
- **No guardan historia.** Cada día el release se reemplaza; para comparar cortes hay que descargar y guardar las versiones por cuenta propia.

## Fuente y licencia

Datos de [SECOP II - Contratos Electrónicos](https://www.datos.gov.co/Gastos-Gubernamentales/SECOP-II-Contratos-Electr-nicos/jbjy-vk9h), publicados por la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente en datos.gov.co bajo licencia CC BY-SA 4.0. Estos agregados son una obra derivada y se comparten con la misma licencia ([LICENSE](LICENSE)).

Los indicadores son señales estadísticas para orientar la revisión, no acusaciones contra entidades ni personas.
