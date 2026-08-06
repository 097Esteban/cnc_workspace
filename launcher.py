import argparse
import io
import time
from pathlib import Path
from PIL import Image
import resvg_py

from svg_to_pbm import cargar_config, preparar_svg_para_resvg
from pbm_to_gcode import pbm_to_gcode

def obtener_tamano_formateado(ruta: Path) -> tuple[float, str]:
    """Retorna el tamaño en KB o MB según corresponda."""
    bytes_size = ruta.stat().st_size
    if bytes_size >= 1024 * 1024:
        return bytes_size / (1024 * 1024), "MB"
    return bytes_size / 1024, "KB"

def launcher(borrar_archivos: bool = False, verbose: bool = False):
    t_global_inicio = time.perf_counter()
    
    config = cargar_config()
    cfg_svg = config["conversor de svg a pbm"]

    dir_svg = Path(cfg_svg["input_dir"])
    dir_pbm = Path(cfg_svg["output_dir"])
    dir_gcode = Path(config["conversor de pbm a gcode"]["output_dir"])

    if not dir_svg.exists():
        print(f"[✖] La carpeta de origen '{dir_svg}' no existe.")
        return

    archivos_svg = list(dir_svg.glob("*.svg"))
    if not archivos_svg:
        print(f"[!] No se encontraron archivos SVG en '{dir_svg}'.")
        return

    dir_pbm.mkdir(parents=True, exist_ok=True)
    dir_gcode.mkdir(parents=True, exist_ok=True)

    print(f"🚀 Procesando {len(archivos_svg)} archivo(s) | Modo verbose: {'ACTIVO' if verbose else 'INACTIVO'}")
    if borrar_archivos:
        print("⚠️  Modo purga activo (-x): Se eliminarán SVG y PBM intermedios.")

    exitosos, fallidos = 0, 0

    for svg_file in archivos_svg:
        t_file_inicio = time.perf_counter()
        pbm_file = dir_pbm / f"{svg_file.stem}.pbm"
        gcode_file = dir_gcode / f"{svg_file.stem}.gcode"

        svg_size, svg_unit = obtener_tamano_formateado(svg_file)

        # Paso 1: SVG -> PBM
        try:
            t_pbm_inicio = time.perf_counter()
            svg_xml, w_mm, h_mm = preparar_svg_para_resvg(svg_file, cfg_svg["dpi"])
            png_bytes = resvg_py.svg_to_bytes(svg_xml)

            img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
            bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
            img_bw = Image.alpha_composite(bg, img).convert("L").point(
                lambda p: 255 if p > 128 else 0, mode="1"
            )
            img_bw.save(pbm_file)
            t_pbm_ms = (time.perf_counter() - t_pbm_inicio) * 1000
            pbm_size, pbm_unit = obtener_tamano_formateado(pbm_file)
        except Exception as e:
            print(f"[✖] Error SVG -> PBM en '{svg_file.name}': {e}")
            fallidos += 1
            continue

        # Paso 2: PBM -> G-code
        try:
            t_gcode_inicio = time.perf_counter()
            pbm_to_gcode(pbm_file, gcode_file, config)
            t_gcode_ms = (time.perf_counter() - t_gcode_inicio) * 1000
            gcode_size, gcode_unit = obtener_tamano_formateado(gcode_file)
            
            # Contar líneas del G-code
            with open(gcode_file, "r", encoding="utf-8") as f:
                lineas_gcode = sum(1 for _ in f)
                
        except Exception as e:
            print(f"[✖] Error PBM -> G-code en '{svg_file.name}': {e}")
            fallidos += 1
            continue
        else:
            exitosos += 1
            t_file_ms = (time.perf_counter() - t_file_inicio) * 1000

            # Salida de información
            if verbose:
                ratio = (gcode_file.stat().st_size / svg_file.stat().st_size) if svg_file.stat().st_size > 0 else 0
                print(f"\n─── Telemetría: {svg_file.name} ───")
                print(f"  ├─ Dimensiones PCB : {w_mm:.2f} x {h_mm:.2f} mm | Matriz: {img.size[0]}x{img.size[1]} px @ {cfg_svg['dpi']} DPI")
                print(f"  ├─ SVG Origen      : {svg_size:.2f} {svg_unit}")
                print(f"  ├─ PBM Matriz      : {pbm_size:.2f} {pbm_unit} (Generado en {t_pbm_ms:.1f} ms)")
                print(f"  ├─ G-code Salida   : {gcode_size:.2f} {gcode_unit} ({lineas_gcode:,} líneas | Generado en {t_gcode_ms:.1f} ms)")
                print(f"  ├─ Relación de Peso: G-code equivale al {ratio * 100:.1f}% del SVG original")
                print(f"  └─ Tiempo Lote     : {t_file_ms:.1f} ms total")
            else:
                print(f"[✔] {svg_file.name} ➔ {gcode_file.name} ({gcode_size:.1f} {gcode_unit} | {lineas_gcode:,} líneas | {t_file_ms:.0f} ms)")

            # Paso 3: Borrado (-x)
            if borrar_archivos:
                if pbm_file.exists():
                    pbm_file.unlink()
                if svg_file.exists():
                    svg_file.unlink()
                if verbose:
                    print(f"  [🗑] Archivos intermedios y origen eliminados.")

    t_global_total = (time.perf_counter() - t_global_inicio) * 1000
    print(f"\n📊 Resumen: {exitosos} procesado(s) OK | {fallidos} error(es) | Tiempo total: {t_global_total:.1f} ms")

def main():
    parser = argparse.ArgumentParser(description="Launcher del pipeline SVG -> PBM -> G-code.")
    parser.add_argument("-x", action="store_true", help="Borra el SVG original y el PBM intermedio tras generar el G-code.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Muestra telemetría detallada de tiempos, tamaños de archivo y resolución.")
    args = parser.parse_args()

    launcher(borrar_archivos=args.x, verbose=args.verbose)

if __name__ == "__main__":
    main()