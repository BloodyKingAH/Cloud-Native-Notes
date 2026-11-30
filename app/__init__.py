from datetime import datetime, timezone
import json
import logging
import sys
import time

from flask import Flask, g, jsonify, request
from prometheus_client import Counter, Histogram
from sqlalchemy.exc import OperationalError

from app.config import Config
from app.models import db

HTTP_REQUESTS_TOTAL = Counter(
    "notes_http_requests_total",
    "Total HTTP requests handled by Notes Application",
    ["method", "endpoint", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "notes_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)
NOTES_OPERATIONS_TOTAL = Counter(
    "notes_operations_total",
    "Total note CRUD operations executed",
    ["operation"],
)
AUTH_EVENTS_TOTAL = Counter(
    "notes_auth_events_total",
    "Total authentication events processed",
    ["event", "outcome"],
)


class JsonLogFormatter(logging.Formatter):
    _SKIP_KEYS = {
        "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
        "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
        "created", "msecs", "relativeCreated", "thread", "threadName",
        "processName", "process", "message", "taskName",
    }

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in self._SKIP_KEYS and not key.startswith("_"):
                log_entry[key] = value
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry, default=str)


def configure_logging() -> None:
    root_logger = logging.getLogger("notes_app")
    if not root_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonLogFormatter())
        root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)
    root_logger.propagate = False


def init_database(app: Flask) -> None:
    retries = 1 if app.config.get("TESTING") else 5
    for attempt in range(1, retries + 1):
        try:
            with app.app_context():
                db.create_all()
            return
        except OperationalError:
            if attempt == retries:
                raise
            time.sleep(1.5)


def create_app(config_class=Config) -> Flask:
    configure_logging()
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    from app.auth import auth_bp
    from app.routes import main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)

    request_logger = logging.getLogger("notes_app.http")

    @app.before_request
    def start_timer():
        g.start_time = time.perf_counter()

    @app.after_request
    def track_request(response):
        elapsed = time.perf_counter() - getattr(g, "start_time", time.perf_counter())
        endpoint = request.endpoint or "unknown"
        if endpoint != "main.metrics" and not request.path.startswith("/static"):
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                endpoint=endpoint,
                status=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION.labels(method=request.method, endpoint=endpoint).observe(elapsed)
            request_logger.info(
                "http_request",
                extra={
                    "event": "http_request",
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round(elapsed * 1000, 2),
                },
            )
        return response

    @app.errorhandler(400)
    def handle_400(err):
        return jsonify({"error": getattr(err, "description", "Bad request"), "status": 400}), 400

    @app.errorhandler(401)
    def handle_401(err):
        return jsonify({"error": "Unauthorized", "status": 401}), 401

    @app.errorhandler(403)
    def handle_403(err):
        return jsonify({"error": "Forbidden", "status": 403}), 403

    @app.errorhandler(404)
    def handle_404(err):
        return jsonify({"error": "Resource not found", "status": 404}), 404

    @app.errorhandler(405)
    def handle_405(err):
        return jsonify({"error": "Method not allowed", "status": 405}), 405

    @app.errorhandler(500)
    def handle_500(err):
        request_logger.error("internal_server_error", extra={"event": "internal_server_error", "detail": str(err)})
        return jsonify({"error": "Internal server error", "status": 500}), 500

    init_database(app)
    return app
