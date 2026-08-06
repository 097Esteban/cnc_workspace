import json
from pathlib import Path
import cv2

DEFAULT_CONFIG = {
    "conversor de svg a pbm": {"dpi": 1200, "input_dir": "1.0_rawsvg", "output_dir": "2.0_rawpbm"},
    "conversor de pbm a gcode": {
        "safe_z": 5.0, "etch_z": -0.1, "plunge_feed": 150, "cut_feed": 400,
        "spindle_speed": 10000, "dpi": 1200, "threshold_val": 127,
        "input_dir": "2.0_rawpbm", "output_dir": "3_gcode"
    }
}

def cargar_config() -> dict:
    """Carga config.json buscando en raíz o workspace, aplicando valores por defecto."""
    for path in [Path("config.json"), Path("cnc_workspace/config.json")]:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    for sec, vals in DEFAULT_CONFIG.items():
                        cfg.setdefault(sec, {}).update({k: v for k, v in vals.items() if k not in cfg[sec]})
                    return cfg
            except Exception:
                pass
    return DEFAULT_CONFIG

def pbm_to_gcode(pbm_path: Path, gcode_path: Path, config: dict):
    img = cv2.imread(str(pbm_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        print(f"[✖] Error al abrir '{pbm_path.name}' con OpenCV.")
        return

    cfg = config["conversor de pbm a gcode"]
    px_to_mm = 25.4 / cfg["dpi"]
    h_px, w_px = img.shape
    w_mm, h_mm = w_px * px_to_mm, h_px * px_to_mm

    _, binaria = cv2.threshold(img, cfg["threshold_val"], 255, cv2.THRESH_BINARY)
    contornos, _ = cv2.findContours(binaria, cv2.RETR_LIST, cv2.CHAIN_APPROX_TC89_KCOS)

    if not contornos:
        print(f"[!] Sin trazos detectados en '{pbm_path.name}'.")
        return

    gcode_path.parent.mkdir(parents=True, exist_ok=True)

    # Encabezado estándar CNC / GRBL
    lines = [
        f"( G-CODE PCB - DPI: {cfg['dpi']} | {pbm_path.name} )",
        f"( Dimensiones: {w_mm:.2f}mm x {h_mm:.2f}mm | Contornos: {len(contornos)} )",
        "G21 (mm)", "G90 (Absoluto)", "G17 (XY)",
        f"M3 S{cfg['spindle_speed']}", f"G00 Z{cfg['safe_z']:.3f}"
    ]

    for contorno in contornos:
        pts = contorno.squeeze()
        if pts.ndim < 2 or len(pts) < 2:
            continue

        # Primer punto de la pista (Inversión de eje Y para origen CNC en esquina inferior izquierda)
        x0, y0 = pts[0][0] * px_to_mm, (h_px - pts[0][1]) * px_to_mm

        lines.append(f"G00 Z{cfg['safe_z']:.3f}")
        lines.append(f"G00 X{x0:.4f} Y{y0:.4f}")
        lines.append(f"G01 Z{cfg['etch_z']:.3f} F{cfg['plunge_feed']}")

        # Recorrido de los vértices del contorno
        for pt in pts[1:]:
            x, y = pt[0] * px_to_mm, (h_px - pt[1]) * px_to_mm
            lines.append(f"G01 X{x:.4f} Y{y:.4f} F{cfg['cut_feed']}")

        # Cierre explícito del contorno
        lines.append(f"G01 X{x0:.4f} Y{y0:.4f} F{cfg['cut_feed']}")

    # Cierre de programa
    lines.extend([f"G00 Z{cfg['safe_z']:.3f}", "G00 X0 Y0", "M5", "M30"])

    with open(gcode_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"[✔] Exportado: {gcode_path.name} ({len(contornos)} pistas | {w_mm:.2f} x {h_mm:.2f} mm)")

def main():
    cfg_all = cargar_config()
    cfg = cfg_all["conversor de pbm a gcode"]

    # Resolución de carpetas en raíz o workspace
    dir_in = Path(cfg["input_dir"])
    if not dir_in.exists() and Path(f"cnc_workspace/{cfg['input_dir']}").exists():
        dir_in = Path(f"cnc_workspace/{cfg['input_dir']}")

    dir_out = Path(cfg["output_dir"])
    if "cnc_workspace" in str(dir_in):
        dir_out = Path(f"cnc_workspace/{cfg['output_dir']}")

    archivos = list(dir_in.glob("*.pbm")) if dir_in.exists() else []
    if not archivos:
        print(f"[!] No se encontraron archivos PBM en '{dir_in}'.")
        return

    print(f"\n[i] Generando G-code para {len(archivos)} archivo(s) PBM...")
    for pbm_file in archivos:
        pbm_to_gcode(pbm_file, dir_out / f"{pbm_file.stem}.gcode", cfg_all)

if __name__ == "__main__":
    main()