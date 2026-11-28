# Practice Library Blueprint
from app.practice.routes import practice_bp  # noqa: E402,F401
from app.practice import creator_routes  # noqa: E402,F401  (registers /creator/* routes on practice_bp)
