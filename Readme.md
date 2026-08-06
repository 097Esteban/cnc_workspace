# Fritzing to UGS: Pipeline CAM para Aislamiento PCB y Controladores GRBL

Este repositorio contiene un motor CAM CLI en Python diseñado para la conversión de esquemáticos vectoriales (.svg) exportados desde la vista PCB de Fritzing (EDA/CAD) a programas G-code de alta precisión para grabado de aislamiento (isolation routing). El sistema está optimizado para su ejecución en entornos de control numérico basados en firmware GRBL 1.1 y transmisores de comandos como Universal Gcode Sender (UGS), Candle o bCNC.

El pipeline elimina las distorsiones de interpretación vectorial y la generación de "trazos fantasma" intercalando un puente de aislamiento matricial en PBM binarizado a 1200 DPI (47.24 píxeles por milímetro). Esta etapa garantiza una aproximación discreta de alta fidelidad de los bordes del cobre. La eliminación de archivos residuales tras el procesamiento entrega programas G-code finales comprimidos (< 300 KB / < 11.000 líneas), previniendo la saturación del buffer serie en la controladora CNC.

---

## Entorno de Pruebas y Hardware Comprobado

Este sistema fue desarrollado, testeado y validado operativamente utilizando el siguiente ecosistema de software y hardware:

* **CAD / EDA:** Fritzing (Versión 1.0.1).
* **Edición Vectorial y Preprocesamiento:** Inkscape.
* **Visualización de Matrices Ráster:** XnView MP.
* **Control Numérico y Envío de G-code:** Candle / Universal Gcode Sender (UGS / CGU).
* **Mecanizado Mecánico:** Router CNC 3018 (Controladora GRBL 1.1).

---

## 1. Historial Técnico y Evolución del Sistema

### v1.0.0 — Modificación Vectorial Directa
* **Detalle:** Sanitización manual de archivos XML/SVG exportados desde la vista PCB de Fritzing.
* **Estado:** *Depreciado*. El intérprete vectorial introducía artefactos en el renderizado final, generando cortes erróneos del husillo sobre pistas válidas.

### v1.1.0 — Conversor Directo SVG a G-code
* **Detalle:** Implementación del primer módulo conversor de entidades vectoriales SVG directamente a comandos de movimiento G-code.
* **Estado:** *Depreciado*. Mantuvo limitaciones estructurales al intentar calcular compensaciones de herramienta sobre nodos complejos sin una etapa intermedia de rasterización.

### v2.0.0 — Aislamiento Matricial PBM
* **Detalle:** Incorporación del puente ráster a **1200 DPI** (**47.24 px/mm**) mediante archivos PBM monocromáticos.
* **Impacto:** Eliminación completa de las líneas fantasma en el G-code y estructuración limpia del código generado, asumiendo un consumo temporal en disco proporcional a la superficie (2.00 MB para placas de ~75 cm²).

### v2.1.0 — Compresión de G-code y Optimización de Trayectoria
* **Detalle:** Modificación profunda en la generación del G-code, reestructuración del ordenamiento de cortes y optimización del recorrido de desplazamiento rápido entre trazo y trazo.
* **Impacto:** Erradicación definitiva de líneas fantasma, recorrido mucho más ordenado entre trayecto y trazo, manteniendo los archivos finales en un rango optimizado (< 300 KB) para evitar pausas por saturación del buffer serie.

### v2.2.0 — Entorno Final y MVP
* **Detalle:** Cierre de la fase experimental y consolidación del sistema como Producto Mínimo Viable (MVP) preparado para entorno de producción.
* **Impacto:** Inclusión del orquestador `launcher.py` para ejecución en lote, telemetría verbosa en tiempo real (`-v`) y política de purga atómica de archivos intermedios (`-x`).

---

## 2. Arquitectura de Archivos y Dinámica del Espacio de Trabajo

El sistema opera directamente sobre la estructura del workspace `cnc_workspace/`:

```text
cnc_workspace/
├── config.json           # Configuración global: DPI, profundidades, avances y husillo
├── launcher.py           # Orquestador principal CLI: Ejecución en lote, telemetría y purga (-x)
├── svg_to_pbm.py         # Módulo 1: Sanitización XML, renderizado ráster e inyección PBM
├── pbm_to_gcode.py       # Módulo 2: Extracción de contornos OpenCV y compilación G-code
├── requirements.txt      # Archivo de dependencias del entorno Python
├── Readme.md             # Documentación técnica del sistema
├── fzz/                  # PASIVO: Resguardo de proyectos nativos Fritzing (.fzz)
├── rawsvg/               # PASIVO: Depósito de SVG crudos exportados
├── svg/                  # COLA ACTIVA: Directorio de entrada (.svg) a procesar por el pipeline
├── rawpbm/               # VOLÁTIL: Bitmaps temporales binarizados a 1200 DPI
└── gcode/                # ENTREGABLE: Programas .gcode listos para transmisión CNC
```

### Contrato de Ingesta y Selección de Archivos
El pipeline requiere **estrictamente archivos SVG exportados desde Fritzing** y está diseñado **exclusivamente para procesar la capa de cobre inferior** (`*etch_copper_bottom.svg`). 

No deberían colocarse en la cola activa `cnc_workspace/svg/` archivos de otros programas CAD ni otras capas exportadas por Fritzing, ya que no se ha probado con otras fuentes.

---

## 3. Especificaciones Técnicas y Telemetría Real

### Escala de Binarización (1200 DPI)
El sistema rasteriza el vectorial SVG a una rejilla de píxeles de alta densidad para permitir la extracción topológica limpia mediante OpenCV (`cv2.findContours`).

* **Resolución de conversión:** 1200 DPI equivalen a **47.24 píxeles por milímetro** (1200 / 25.4).
* **Resolución espacial efectiva:** Cada píxel de la matriz PBM representa **0.0211 mm (21.16 micrones)**.
* **Criterio de margen físico:** Un cabello humano promedio mide unos 70 micrones de grosor. La resolución de 21.16 micrones opera a menos de un tercio de ese grosor, lo que permite detectar bordes de cobre sin deformar esquinas o pistas finas.

### Flujo de Transformación
1. **Renderizado Ráster:** Conversión del SVG a matriz PBM monocromática a 1200 DPI.
2. **Detección Topológica:** Identificación de bordes mediante OpenCV sobre la matriz de píxeles.
3. **Generación de Trayectorias:** Conversión de coordenadas de píxeles a coordenadas milimétricas absolutas en movimientos `G1`.

### Muestreo Telemétrico de Rendimiento (Benchmark Real)

Datos reales obtenidos de la ejecución del orquestador (`launcher.py -v -x`):

* **Placa Pequeña (`pcb_etch_copper_bottom.svg`):**
  * **Dimensiones físicas:** 28.70 x 32.86 mm | 25 pistas
  * **Matriz PBM:** 1356 x 1553 px @ 1200 DPI (257.83 KB | 278.1 ms)
  * **G-code generado:** 58.75 KB (2.226 líneas | 32.9 ms)
  * **Relación de peso:** G-code equivale al 203.8% del SVG original (28.83 KB)
  * **Tiempo total del lote:** 312.2 ms

* **Placa Estándar / Densa (`boostrap_engineer_1.0_etch_copper_bottom.svg`):**
  * **Dimensiones físicas:** 104.48 x 72.02 mm | 110 pistas
  * **Matriz PBM:** 4936 x 3402 px @ 1200 DPI (2.00 MB | 2182.3 ms)
  * **G-code generado:** 293.47 KB (10.978 líneas | 183.3 ms)
  * **Relación de peso:** G-code equivale al 181.4% del SVG original (161.75 KB)
  * **Tiempo total del lote:** 2368.6 ms (~2.37 segundos)

---

## 4. Parámetros de Configuración (`config.json`)

Los parámetros de maquinado y resolución se gestionan desde `config.json`:

* **`dpi` (Valor: `1200` | Unidad: DPI)**
  Resolución de la matriz intermedia (47.24 px/mm).

* **`feed_rate` (Valor: `400` | Unidad: mm/min)**
  Velocidad de avance horizontal de trabajo (`F400`).

* **`plunge_rate` (Valor: `100` | Unidad: mm/min)**
  Velocidad de penetración en el eje Z (`F100`).

* **`cut_depth` (Valor: `-0.1` | Unidad: mm)**
  Profundidad de grabado en el eje Z (`Z-0.1`).

* **`safe_height` (Valor: `2.0` | Unidad: mm)**
  Altura Z de seguridad para desplazamientos rápidos `G0` (`Z2.0`).

* **`spindle_speed` (Valor: `10000` | Unidad: RPM)**
  Velocidad de giro del husillo (`M3 S10000`).

---

## 5. Instalación y Uso CLI

### Requisitos e Instalación
Requiere Python 3.10 o superior. Instalá las dependencias listadas en `requirements.txt`:

```bash
pip install -r requirements.txt
```

### Flujo de Ejecución

1. Exportá desde Fritzing el archivo para producción en .svg en `cnc_workspace/rawsvg/`.
2. Copiá el archivo que termine en `etch_copper_bottom.svg` a la carpeta activa `cnc_workspace/svg/`.
3. Ejecutá el orquestador desde la consola de comandos:

```bash
# Modo Estándar: Genera el G-code manteniendo los archivos intermedios PBM para inspección
python launcher.py

# Modo Verbose (Diagnóstico): Muestra telemetría completa, tiempos y métricas de peso
python launcher.py -v

# Modo Purga Atómica: Genera el G-code y borra automáticamente los archivos SVG y PBM origen
python launcher.py -x
```

### Salida de Telemetría Real (Ejemplo de Consola)

```text
C:\Users\...\cnc_workspace>python launcher.py -v -x
🚀 Procesando 2 archivo(s) | Modo verbose: ACTIVO
⚠️  Modo purga activo (-x): Se eliminarán SVG y PBM intermedios.
[✔] Exportado: boostrap_engineer_1.0_etch_copper_bottom.gcode (110 pistas | 104.48 x 72.01 mm)

─── Telemetría: boostrap_engineer_1.0_etch_copper_bottom.svg ───
  ├─ Dimensiones PCB : 104.48 x 72.02 mm | Matriz: 4936x3402 px @ 1200 DPI
  ├─ SVG Origen      : 161.75 KB
  ├─ PBM Matriz      : 2.00 MB (Generado en 2182.3 ms)
  ├─ G-code Salida   : 293.47 KB (10,978 líneas | Generado en 183.3 ms)
  ├─ Relación de Peso: G-code equivale al 181.4% del SVG original
  └─ Tiempo Lote     : 2368.6 ms total
  [🗑] Archivos intermedios y origen eliminados.
[✔] Exportado: pcb_etch_copper_bottom.gcode (25 pistas | 28.70 x 32.87 mm)

─── Telemetría: pcb_etch_copper_bottom.svg ───
  ├─ Dimensiones PCB : 28.70 x 32.86 mm | Matriz: 1356x1553 px @ 1200 DPI
  ├─ SVG Origen      : 28.83 KB
  ├─ PBM Matriz      : 257.83 KB (Generado en 278.1 ms)
  ├─ G-code Salida   : 58.75 KB (2,226 líneas | Generado en 32.9 ms)
  ├─ Relación de Peso: G-code equivale al 203.8% del SVG original
  └─ Tiempo Lote     : 312.2 ms total
  [🗑] Archivos intermedios y origen eliminados.

📊 Resumen: 2 procesado(s) OK | 0 error(es) | Tiempo total: 2705.9 ms
```

### Política de Borrado Atómico (`-x`)
El comando de purga (`-x`) opera bajo **condición de éxito atómico**: los archivos de origen (`.svg`) y los mapas de bits intermedios (`.pbm`) solo se eliminan si el programa finaliza la generación del `.gcode` con código de retorno `exit_code = 0`. Ante cualquier excepción o interrupción, los archivos permanecen intactos en `cnc_workspace/svg/` y `cnc_workspace/rawpbm/`.