from app.services.pos.errors import PosError


class DinnerError(PosError):
    """Error de negocio de la cena. Las rutas lo traducen a {'error': message, **extra} con `status`."""

    def __init__(self, message, status=400, **extra):
        super().__init__(message, status, **extra)
