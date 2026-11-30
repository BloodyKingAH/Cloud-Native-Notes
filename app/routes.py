import logging

from flask import Blueprint, Response, current_app, g, jsonify, render_template, request
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import or_, text

from app.auth import login_required
from app.models import Note, db

main_bp = Blueprint("main", __name__)
logger = logging.getLogger("notes_app.routes")


def _normalize_tags(raw_tags) -> str:
    if isinstance(raw_tags, list):
        cleaned = [str(tag).strip() for tag in raw_tags if str(tag).strip()]
        return ", ".join(cleaned)[:255]
    if isinstance(raw_tags, str):
        cleaned = [tag.strip() for tag in raw_tags.split(",") if tag.strip()]
        return ", ".join(cleaned)[:255]
    return ""


@main_bp.route("/", methods=["GET"])
def index():
    return render_template(
        "index.html",
        app_version=current_app.config["APP_VERSION"],
        deployment_color=current_app.config["DEPLOYMENT_COLOR"],
    )


@main_bp.route("/health", methods=["GET"])
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return (
            jsonify(
                {
                    "status": "healthy",
                    "database": "connected",
                    "version": current_app.config["APP_VERSION"],
                    "deployment_color": current_app.config["DEPLOYMENT_COLOR"],
                }
            ),
            200,
        )
    except Exception as exc:
        logger.error("health_check_failed", extra={"event": "health_check_failed", "detail": str(exc)})
        return (
            jsonify(
                {
                    "status": "unhealthy",
                    "database": "disconnected",
                    "error": "Database connectivity check failed",
                }
            ),
            503,
        )


@main_bp.route("/metrics", methods=["GET"])
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


@main_bp.route("/api/notes", methods=["GET"])
@login_required
def list_notes():
    from app import NOTES_OPERATIONS_TOTAL

    query = Note.query.filter_by(user_id=g.current_user.id)

    search_term = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()

    if search_term:
        like_pattern = f"%{search_term}%"
        query = query.filter(
            or_(
                Note.title.ilike(like_pattern),
                Note.content.ilike(like_pattern),
                Note.tags.ilike(like_pattern),
            )
        )

    if category and category.lower() != "all":
        query = query.filter(Note.category == category)

    notes = query.order_by(Note.updated_at.desc()).all()
    NOTES_OPERATIONS_TOTAL.labels(operation="list").inc()
    return jsonify({"notes": [n.to_dict() for n in notes], "count": len(notes)}), 200


@main_bp.route("/api/notes", methods=["POST"])
@login_required
def create_note():
    from app import NOTES_OPERATIONS_TOTAL

    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    category = (data.get("category") or "General").strip() or "General"
    tags = _normalize_tags(data.get("tags", ""))

    if not title:
        return jsonify({"error": "Note title is required", "status": 400}), 400
    if len(title) > 200:
        return jsonify({"error": "Note title must be 200 characters or fewer", "status": 400}), 400
    if not content:
        return jsonify({"error": "Note content is required", "status": 400}), 400

    note = Note(
        title=title,
        content=content,
        category=category[:50],
        tags=tags,
        user_id=g.current_user.id,
    )
    db.session.add(note)
    db.session.commit()

    NOTES_OPERATIONS_TOTAL.labels(operation="create").inc()
    logger.info(
        "note_created",
        extra={"event": "note_created", "user_id": g.current_user.id, "note_id": note.id},
    )
    return jsonify({"message": "Note created", "note": note.to_dict()}), 201


@main_bp.route("/api/notes/<int:note_id>", methods=["GET"])
@login_required
def get_note(note_id: int):
    note = db.session.get(Note, note_id)
    if not note:
        return jsonify({"error": "Note not found", "status": 404}), 404
    if note.user_id != g.current_user.id:
        return jsonify({"error": "You do not have permission to view this note", "status": 403}), 403
    return jsonify({"note": note.to_dict()}), 200


@main_bp.route("/api/notes/<int:note_id>", methods=["PUT"])
@login_required
def update_note(note_id: int):
    from app import NOTES_OPERATIONS_TOTAL

    note = db.session.get(Note, note_id)
    if not note:
        return jsonify({"error": "Note not found", "status": 404}), 404
    if note.user_id != g.current_user.id:
        return jsonify({"error": "You do not have permission to edit this note", "status": 403}), 403

    data = request.get_json(silent=True) or {}
    if "title" in data:
        title = (data.get("title") or "").strip()
        if not title or len(title) > 200:
            return jsonify({"error": "Note title must be 1–200 characters", "status": 400}), 400
        note.title = title

    if "content" in data:
        content = (data.get("content") or "").strip()
        if not content:
            return jsonify({"error": "Note content cannot be empty", "status": 400}), 400
        note.content = content

    if "category" in data:
        category = (data.get("category") or "General").strip() or "General"
        note.category = category[:50]

    if "tags" in data:
        note.tags = _normalize_tags(data.get("tags"))

    db.session.commit()
    NOTES_OPERATIONS_TOTAL.labels(operation="update").inc()
    logger.info(
        "note_updated",
        extra={"event": "note_updated", "user_id": g.current_user.id, "note_id": note.id},
    )
    return jsonify({"message": "Note updated", "note": note.to_dict()}), 200


@main_bp.route("/api/notes/<int:note_id>", methods=["DELETE"])
@login_required
def delete_note(note_id: int):
    from app import NOTES_OPERATIONS_TOTAL

    note = db.session.get(Note, note_id)
    if not note:
        return jsonify({"error": "Note not found", "status": 404}), 404
    if note.user_id != g.current_user.id:
        return jsonify({"error": "You do not have permission to delete this note", "status": 403}), 403

    db.session.delete(note)
    db.session.commit()
    NOTES_OPERATIONS_TOTAL.labels(operation="delete").inc()
    logger.info(
        "note_deleted",
        extra={"event": "note_deleted", "user_id": g.current_user.id, "note_id": note_id},
    )
    return jsonify({"message": "Note deleted successfully", "id": note_id}), 200
