import os

import psycopg
from dotenv import load_dotenv
from flask import Flask, jsonify, request

load_dotenv()

app = Flask(__name__)


def get_db_connection():
    conn = psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=3
    )

    return conn

@app.route("/live", methods=["GET"])
def live():
    return jsonify({
        "status": "alive",
        "application": "Task Manager API"
    }), 200

@app.route("/health", methods=["GET"])
def health():
    try:
        conn = get_db_connection()
        conn.close()

        return jsonify({
            "status": "healthy",
            "application": "Task Manager API",
            "database": "connected"
        }), 200

    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "database": "disconnected",
            "error": str(e)
        }), 500


@app.route("/tasks", methods=["POST"])
def create_task():
    data = request.get_json()

    if not data or not data.get("title"):
        return jsonify({
            "error": "title is required"
        }), 400

    conn = get_db_connection()

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO tasks (title, description)
                VALUES (%s, %s)
                RETURNING id, title, description, completed, created_at;
                """,
                (data["title"], data.get("description"))
            )

            row = cur.fetchone()

        conn.commit()

        task = {
            "id": row[0],
            "title": row[1],
            "description": row[2],
            "completed": row[3],
            "created_at": row[4].isoformat()
        }

        return jsonify(task), 201

    except psycopg.Error:
        conn.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500

    finally:
        conn.close()

@app.route("/tasks", methods=["GET"])
def get_tasks():
    conn = get_db_connection()

    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, title, description, completed, created_at
                FROM tasks
                ORDER BY id;
            """)

            rows = cur.fetchall()

        tasks = []

        for row in rows:
            task = {
                "id": row[0],
                "title": row[1],
                "description": row[2],
                "completed": row[3],
                "created_at": row[4].isoformat()
            }

            tasks.append(task)

        return jsonify(tasks), 200

    except psycopg.Error:
        return jsonify({
            "error": "Database operation failed"
        }), 500

    finally:
        conn.close()

@app.route("/tasks/<int:task_id>", methods=["GET"])
def get_task(task_id):
    conn = get_db_connection()

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, title, description, completed, created_at
                FROM tasks
                WHERE id = %s;
                """,
                (task_id,)
            )

            row = cur.fetchone()

        if row is None:
            return jsonify({
                "error": "Task not found"
            }), 404

        task = {
            "id": row[0],
            "title": row[1],
            "description": row[2],
            "completed": row[3],
            "created_at": row[4].isoformat()
        }

        return jsonify(task), 200

    except psycopg.Error:
        return jsonify({
            "error": "Database operation failed"
        }), 500

    finally:
        conn.close()

@app.route("/tasks/<int:task_id>", methods=["PUT"])
def update_task(task_id):
    data = request.get_json()

    if not data or not all(key in data for key in ["title", "description", "completed"]):
        return jsonify({
            "error": "title, description and completed are required"
        }), 400

    if not data["title"] or not isinstance(data["completed"], bool):
        return jsonify({
            "error": "Invalid task data"
        }), 400

    conn = get_db_connection()

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET title = %s,
                    description = %s,
                    completed = %s
                WHERE id = %s
                RETURNING id, title, description, completed, created_at;
                """,
                (
                    data["title"],
                    data["description"],
                    data["completed"],
                    task_id
                )
            )

            row = cur.fetchone()

        if row is None:
            return jsonify({
                "error": "Task not found"
            }), 404

        conn.commit()

        task = {
            "id": row[0],
            "title": row[1],
            "description": row[2],
            "completed": row[3],
            "created_at": row[4].isoformat()
        }

        return jsonify(task), 200

    except psycopg.Error:
        conn.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500

    finally:
        conn.close()

@app.route("/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    conn = get_db_connection()

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM tasks
                WHERE id = %s
                RETURNING id;
                """,
                (task_id,)
            )

            row = cur.fetchone()

        if row is None:
            return jsonify({
                "error": "Task not found"
            }), 404

        conn.commit()

        return jsonify({
            "message": "Task deleted successfully",
            "id": row[0]
        }), 200

    except psycopg.Error:
        conn.rollback()

        return jsonify({
            "error": "Database operation failed"
        }), 500

    finally:
        conn.close()
