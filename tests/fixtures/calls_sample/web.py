"""Fixture : route en factory (handler imbriqué décoré) — entry point `route` + caller imbriqué."""
from pkg import util


def make_router(app):
    @app.get("/ping")
    def ping():
        return util.helper()  # le corps du handler imbriqué EST le flot de la requête

    return ping
