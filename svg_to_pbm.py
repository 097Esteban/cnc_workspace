import argparse
import io
import json
import re
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image
import resvg_py

DEFAULT_CONFIG = {
    "conversor de svg a pbm": {"dpi": 1200, "input_dir": "1.0_rawsvg", "output_dir": "2.0_rawpbm"},
    "conversor de pbm a gcode": {
        "safe_z": 5.0, "etch_z": -0.1, "plunge_feed": 150, "cut_feed": 400,
        "spindle_speed": 10000, "dpi": 1200, "threshold_val": 127,
        "input_dir": "2.0_rawpbm", "output_dir": "3_gcode"
    }
}

UNITS_TO_INCHES = {"in": 1.0, "mm": 1/25.4, "cm": 1/2.54, "pt": 1/72.0, "pc": 1/6.0, "px": 1/96.0, "": 1/96.0}

def cargar_config() -> dict:
    """Busca config.json en la raíz o subcarpetas y fusiona defaults."""
    for path in [Path("config.json"), Path("cnc_workspace/config.json")]:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    user_cfg = json.load(f)
                    for sec, vals in DEFAULT_CONFIG.items():
                        user_cfg.setdefault(sec, {}).update({k: v for k, v in vals.items() if k not in user_cfg[sec]})
                    return user_cfg
            except Exception:
                pass
    return DEFAULT_CONFIG

def parse_pulgadas(dim_str: str) -> float | None:
    """Convierte cadenas de dimensión de SVG (ej: '50mm', '2in') a pulgadas."""
    if not dim_str or "%" in dim_str:
        return None
    match = re.match(r"^([0-9.]+)\s*([a-z]*)$", dim_str.strip().lower())
    return float(match.group(1)) * UNITS_TO_INCHES.get(match.group(2), 1/96.0) if match else None

def preparar_svg_para_resvg(svg_path: Path, dpi: int) -> tuple[str, float, float]:
    """Sanitiza el XML, calcula dimensiones en pulgadas e inyecta píxeles según el DPI."""
    tree = ET.parse(svg_path)
    root = tree.getroot()
    
    vb = [float(p) for p in re.split(r"[\s,]+", (root.get("viewBox") or root.get("viewbox") or "").strip()) if p]
    vb_w, vb_h = (vb[2], vb[3]) if len(vb) == 4 else (None, None)

    w_in = parse_pulgadas(root.get("width")) or (vb_w / 96.0 if vb_w else None)
    h_in = parse_pulgadas(root.get("height")) or (vb_h / 96.0 if vb_h else None)

    if not w_in or not h_in:
        raise ValueError("Imposible determinar las dimensiones reales del SVG.")

    if not vb_w:
        root.set("viewBox", f"0 0 {w_in * 96.0} {h_in * 96.0}")

    root.set("width", f"{int(round(w_in * dpi))}px")
    root.set("height", f"{int(round(h_in * dpi))}px")

    return ET.tostring(root, encoding="unicode"), w_in * 25.4, h_in * 25.4

def procesar_lote_svg_a_pbm(dir_entrada: Path, dir_salida: Path, dpi: int = 1200):
    if not dir_entrada.exists():
        print(f"[✖] La carpeta de origen '{dir_entrada.name}' no existe.")
        return

    archivos = list(dir_entrada.glob("*.svg"))
    if not archivos:
        print(f"[i] No se encontraron archivos SVG en '{dir_entrada.name}'.")
        return

    dir_salida.mkdir(parents=True, exist_ok=True)
    print(f"\n[i] Procesando {len(archivos)} archivo(s) SVG a {dpi} DPI\n")

    for svg_file in archivos:
        try:
            svg_xml, w_mm, h_mm = preparar_svg_para_resvg(svg_file, dpi)
            png_bytes = resvg_py.svg_to_bytes(svg_xml)
            
            # Composición Alpha -> Escala de grises -> Binarización Monocromática (PBM)
            img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
            bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
            img_bw = Image.alpha_composite(bg, img).convert("L").point(lambda p: 255 if p > 128 else 0, mode="1")
            
            pbm_path = dir_salida / svg_file.with_suffix(".pbm").name
            img_bw.save(pbm_path)

            print(f"[✔] {svg_file.name} -> {img.size[0]}x{img.size[1]}px ({w_mm:.2f} x {h_mm:.2f} mm)")
        except Exception as e:
            print(f"[✖] Error procesando '{svg_file.name}': {e}")

def main():
    cfg = cargar_config()["conversor de svg a pbm"]

    parser = argparse.ArgumentParser(description="Conversor SVG a PBM para placas PCB.")
    parser.add_argument("--input", default=cfg["input_dir"], help="Carpeta de origen con SVGs.")
    parser.add_argument("--output", default=cfg["output_dir"], help="Carpeta de destino para PBMs.")
    parser.add_argument("--dpi", type=int, default=cfg["dpi"], help="Resolución DPI aplicada.")
    args = parser.parse_args()

    procesar_lote_svg_a_pbm(Path(args.input).resolve(), Path(args.output).resolve(), args.dpi)

if __name__ == "__main__":
    main()