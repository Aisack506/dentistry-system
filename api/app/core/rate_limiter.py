from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

# Función para obtener la ip real del usuario por si usa proxy
def get_real_ip(request:Request):
    # Si hay proxy, se extrae la ip real de la cabezera
    ip = request.headers.get('X-Forwarded-For')
    if ip:
        return ip.split(',')[0]

    # Si no hay proxy, se usa su ip
    return get_remote_address(request)


limiter = Limiter(key_func=get_real_ip)