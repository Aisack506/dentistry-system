import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from app.core.config import settings

def setup_logging():
    base_dir = Path(__file__).resolve().parents[2]
    log_dir = base_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Inicializamos root (administra los handlers)
    root = logging.getLogger()  # Obtenemos acceso al logger base/raiz
    root.setLevel(logging.INFO)  # Solo aceptará loggings que vengan desde info en adelante
    root.handlers.clear()  # Limpiamos los handlers por default

    # Formato a utilizar para guardar y mostrar loggings
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")

    # Handler para que se muestre en consola cualquier logging
    if not settings.TESTING:
        console = logging.StreamHandler()
        console.setFormatter(formatter) # Para que imprima con el formato dado
        root.addHandler(console)

        # handler de app
        app_handler = RotatingFileHandler(
            log_dir / "app.log",
            maxBytes=5_000_000,
            backupCount=5,
            encoding="utf-8",
        )
        app_handler.setFormatter(formatter) # Para que guarde el log con el formato dado
        root.addHandler(app_handler) # Agregar handlers creados
