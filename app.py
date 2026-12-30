import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import Flask, jsonify, make_response, request
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.utils import send_from_directory


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "public"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
if os.environ.get("TRUST_PROXY", "false").lower() == "true":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
_DATABASE_INIT_LOCK = threading.Lock()
_INITIALIZED_DATABASES = set()

DEPARTMENTS = ["BSC CS", "BSC IT", "BSC CT", "BCA", "BSC AI&DS", "BSC CYS", "MSC SS", "MSC CS"]
QUESTIONS = [
    {
        "title": "SwitchQuest",
        "prompt": "Identify which switch controls each bulb. Operate the switches, wait if necessary, and enter the room only once.",
        "kind": "switch",
        "marks": 20,
    },
    {
        "title": "Find the Fault",
        "prompt": "Eight identical-looking components contain one lighter defective part. You have a balance scale and may weigh only twice. How many components should be placed on each side in your first weighing?",
        "kind": "text",
        "answer": "3",
        "marks": 20,
    },
    {
        "title": "Water Measurement",
        "prompt": "You have an empty 5-litre container and an empty 3-litre container, both unmarked. You can fill, empty or pour between them. What is the minimum number of actions needed to leave exactly 4 litres in either container? Count each fill, empty or pour as one action.",
        "kind": "text",
        "answer": "6",
        "marks": 20,
    },
    {
        "title": "Resource Allocation",
        "prompt": "One meeting room can host A (9–12), B (9–10), C (10–11), D (11–12), E (10:30–12:30). Meetings cannot overlap; a room can be reused immediately. What is the maximum number of teams you can accommodate?",
        "kind": "text",
        "answer": "3",
        "marks": 20,
    },
    {
        "title": "Inventory Logic",
        "prompt": "A shop has six laptops. Three customers request quantities of 4, 3 and 3. Each request must be accepted in full or rejected. What is the maximum number of customers the shop can serve?",
        "kind": "text",
        "answer": "2",
        "marks": 20,
    },
]


def now_ms():
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def question_duration():
    try:
        seconds = int(os.environ.get("QUESTION_SECONDS", "300"))
        if seconds <= 0:
            raise ValueError
        return seconds * 1000
    except ValueError as exc:
        raise ValueError("QUESTION_SECONDS must be a positive integer.") from exc


def new_state(student, now=None):
    now = now_ms() if now is None else now
    mapping = [0, 1, 2]
    for i in range(2, 0, -1):
        j = secrets.randbelow(i + 1)
        mapping[i], mapping[j] = mapping[j], mapping[i]
    return {
        "student": student,
        "index": 0,
        "questionStarted": now,
        "deadline": now + question_duration(),
        "started": now,
        "finished": False,
        "score": 0,
        "responses": [],
        "logs": [],
        "switches": [False, False, False],
        "heat": [0, 0, 0],
        "mapping": mapping,
        "entered": False,
        "operations": 0,
        "simMinutes": 0,
        "observations": [],
        "draft": {"answer": "", "explanation": "", "connections": ["", "", ""]},
    }


def log_event(state, event, detail="", now=None):
    if len(state["logs"]) < 500:
        state["logs"].append({
            "at": datetime.fromtimestamp((now_ms() if now is None else now) / 1000, timezone.utc).isoformat().replace("+00:00", "Z"),
            "event": event,
            "detail": detail,
        })


def public_view(state, now=None):
    now = now_ms() if now is None else now
    if state["finished"]:
        return {"status": "submitted", "count": len(QUESTIONS)}
    question = QUESTIONS[state["index"]]
    view = {
        "status": "active",
        "student": state["student"],
        "index": state["index"],
        "count": len(QUESTIONS),
        "deadline": state["deadline"],
        "serverNow": now,
        "question": {key: question[key] for key in ("title", "prompt", "kind")},
        "draft": state["draft"],
    }
    if question["kind"] == "switch":
        view.update({
            "switches": state["switches"],
            "entered": state["entered"],
            "observations": state["observations"] if state["entered"] else [],
            "operations": state["operations"],
            "simMinutes": state["simMinutes"],
        })
    return view


def finish_question(state, reason, now=None):
    now = now_ms() if now is None else now
    question = QUESTIONS[state["index"]]
    draft = state["draft"]
    score = 0
    if question["kind"] == "switch" and state["entered"]:
        correct = sum(
            answer != "" and state["mapping"][int(answer)] == i
            for i, answer in enumerate(draft["connections"])
        )
        score = correct * 6 + (2 if correct == 3 and state["operations"] <= 3 else 0)
    elif question["kind"] == "text" and draft["answer"].strip() == question["answer"]:
        score = question["marks"]

    response = {
        "question": question["title"],
        "answer": draft["answer"],
        "explanation": draft["explanation"],
        "score": score,
        "max": question["marks"],
        "reason": reason,
        "time": max(0, min(question_duration(), now - state["questionStarted"])),
    }
    if question["kind"] == "switch":
        response["connections"] = draft["connections"]
    state["responses"].append(response)
    state["score"] += score
    log_event(state, "question_submitted", question["title"], now)
    state["index"] += 1
    state["draft"] = {"answer": "", "explanation": "", "connections": ["", "", ""]}
    if state["index"] >= len(QUESTIONS):
        state["finished"] = True
        state["finishedAt"] = now
    else:
        state["questionStarted"] = now
        state["deadline"] = now + question_duration()


def expire_state(state, now=None):
    now = now_ms() if now is None else now
    changed = False
    while not state["finished"] and now >= state["deadline"]:
        finish_question(state, "Time expired", state["deadline"])
        changed = True
    return changed


def require_text(value, maximum):
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError("Invalid response.")
    return value


def update_state(state, event, data=None, now=None):
    data = {} if data is None else data
    if not isinstance(data, dict):
        raise ValueError("Invalid response.")
    now = now_ms() if now is None else now
    if expire_state(state, now) or state["finished"]:
        return
    question = QUESTIONS[state["index"]]
    if event == "toggle" and question["kind"] == "switch" and not state["entered"]:
        index = data.get("index")
        if type(index) is not int or index not in (0, 1, 2):
            raise ValueError("Invalid switch.")
        state["switches"][index] = not state["switches"][index]
        state["operations"] += 1
        log_event(state, event, "Switch {} {}".format("ABC"[index], "ON" if state["switches"][index] else "OFF"), now)
    elif event == "wait" and question["kind"] == "switch" and not state["entered"]:
        minutes = data.get("minutes")
        if type(minutes) is not int or minutes not in (1, 5):
            raise ValueError("Invalid waiting time.")
        state["simMinutes"] += minutes
        state["heat"] = [
            min(100, heat + minutes * 25) if state["switches"][i] else max(0, heat - minutes * 20)
            for i, heat in enumerate(state["heat"])
        ]
        log_event(state, event, "{} min".format(minutes), now)
    elif event == "enter" and question["kind"] == "switch" and not state["entered"]:
        state["entered"] = True
        state["observations"] = [
            {
                "glowing": state["switches"][switch],
                "temperature": (
                    "Heating" if state["switches"][switch] and state["heat"][switch] == 0
                    else "Hot" if state["heat"][switch] >= 70
                    else "Warm" if state["heat"][switch] > 0
                    else "Cold"
                ),
            }
            for switch in state["mapping"]
        ]
        log_event(state, event, "Room entered", now)
    elif event in ("draft", "submit"):
        explanation = require_text(data.get("explanation", ""), 2000)
        answer = ""
        connections = ["", "", ""]
        if question["kind"] == "switch":
            if not state["entered"]:
                raise ValueError("Enter the room first.")
            connections = data.get("connections")
            if not isinstance(connections, list) or len(connections) != 3 or any(
                value not in ("", "0", "1", "2") for value in connections
            ):
                raise ValueError("Invalid connections.")
            filled = [value for value in connections if value]
            if len(set(filled)) != len(filled):
                raise ValueError("Choose a different bulb for each switch.")
            if event == "submit" and len(filled) != 3:
                raise ValueError("Choose all three connections.")
        else:
            answer = require_text(data.get("answer", ""), 60)
            if event == "submit" and not answer.strip():
                raise ValueError("Type your answer.")
        state["draft"] = {"answer": answer, "connections": connections, "explanation": explanation}
        if event == "submit":
            if not explanation.strip():
                raise ValueError("Explain your reasoning.")
            finish_question(state, "Submitted", now)
    elif event in ("tab_hidden", "focus_lost", "blocked_action"):
        log_event(state, event, "Reported by browser", now)
    elif event != "status":
        raise ValueError("Action is not available.")


def validate_student(student):
    if not isinstance(student, dict):
        raise ValueError("Check your registration details.")
    output = {
        "name": require_text(student.get("name"), 80).strip(),
        "register": require_text(student.get("register"), 40).strip().upper(),
        "department": require_text(student.get("department"), 30),
        "section": require_text(student.get("section"), 15).strip(),
        "year": "II Year",
    }
    if (
        not output["name"] or not output["register"] or not output["section"]
        or output["department"] not in DEPARTMENTS
        or re.fullmatch(r"[A-Z0-9_-]+", output["register"]) is None
    ):
        raise ValueError("Check your registration details.")
    return output


class APIError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def database_connection():
    configured_path = os.environ.get(
        "SQLITE_DATABASE", os.path.join("instance", "codefusion.sqlite")
    )
    database_path = (
        configured_path if os.path.isabs(configured_path)
        else os.path.join(BASE_DIR, configured_path)
    )
    os.makedirs(os.path.dirname(database_path), exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 10000")
    try:
        with _DATABASE_INIT_LOCK:
            if database_path not in _INITIALIZED_DATABASES:
                with open(os.path.join(BASE_DIR, "database", "setup.sql"), encoding="utf-8") as schema:
                    connection.executescript(schema.read())
                _INITIALIZED_DATABASES.add(database_path)
    except Exception:
        connection.close()
        raise
    return connection


def query_database(sql, params=()):
    connection = database_connection()
    try:
        return [dict(row) for row in connection.execute(sql, params).fetchall()]
    finally:
        connection.close()


def execute_database(sql, params=()):
    connection = database_connection()
    try:
        cursor = connection.execute(sql, params)
        affected = cursor.rowcount
        connection.commit()
        return affected
    except sqlite3.Error:
        connection.rollback()
        raise
    finally:
        connection.close()


def decode_json(value):
    return json.loads(value) if isinstance(value, (str, bytes, bytearray)) else value


def cookie_options(max_age):
    return {
        "max_age": max_age,
        "httponly": True,
        "secure": os.environ.get("COOKIE_SECURE", "true").lower() != "false",
        "samesite": "Strict",
        "path": "/",
    }


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_attempt():
    token = request.cookies.get("cf_student", "")
    if re.fullmatch(r"[A-Za-z0-9_]{64}", token) is None:
        return None
    rows = query_database(
        "SELECT id, student, state, status, score, qualified, version FROM codefusion_attempts WHERE token_hash = ? LIMIT 1",
        (token_hash(token),),
    )
    return rows[0] if rows else None


def save_attempt(row, state):
    submitted_at = (
        datetime.fromtimestamp(state["finishedAt"] / 1000, timezone.utc).isoformat()
        if state["finished"] else None
    )
    affected = execute_database(
        "UPDATE codefusion_attempts SET state = ?, status = ?, score = ?, submitted_at = ?, version = version + 1 WHERE id = ? AND version = ?",
        (
            json.dumps(state), "submitted" if state["finished"] else "active",
            state["score"], submitted_at, row["id"], row["version"],
        ),
    )
    if affected == 0:
        raise APIError("Another action was saved. Please retry.", 409)


def parse_row_state(row):
    row["student"] = decode_json(row["student"])
    row["state"] = decode_json(row["state"])
    return row


def admin_expiry():
    value = request.cookies.get("cf_admin", "")
    parts = value.split(".")
    if len(parts) != 2 or not parts[0].isdigit():
        return False
    expected = hmac.new(
        os.environ["SESSION_SECRET"].encode(), parts[0].encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, parts[1]) and int(parts[0]) > now_ms()


def json_response(payload, status=200):
    response = make_response(jsonify(payload), status)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def origin_is_same():
    origin = request.headers.get("Origin")
    if not origin:
        return False
    return origin.rstrip("/") == request.host_url.rstrip("/")


def configuration_error():
    required = ("ADMIN_PASSWORD", "SESSION_SECRET")
    if any(not os.environ.get(key) for key in required):
        return True
    if len(os.environ["ADMIN_PASSWORD"]) < 24 or len(os.environ["SESSION_SECRET"]) < 32:
        return True
    try:
        duration = int(os.environ.get("QUESTION_SECONDS", "300"))
    except ValueError:
        return True
    return duration <= 0


@app.route("/")
def home():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/contest", methods=["GET", "POST"])
def contest_api():
    if os.environ.get("VERCEL") == "1":
        return json_response(
            {"error": "SQLite needs persistent storage. Deploy this app to a host with a persistent disk."},
            503,
        )
    if configuration_error():
        return json_response({"error": "Competition server is not configured. Contact the evaluator."}, 503)
    if request.method == "POST":
        if not origin_is_same():
            return json_response({"error": "Request not allowed."}, 403)
        if not request.is_json:
            return json_response({"error": "A JSON request body is required."}, 400)
        body = request.get_json(silent=False)
        if not isinstance(body, dict):
            return json_response({"error": "A JSON object is required."}, 400)
        action = str(body.get("action", ""))
    else:
        body = {}
        action = request.args.get("action", "status")

    try:
        if action == "admin_login" and request.method == "POST":
            password = body.get("password")
            if not isinstance(password, str) or len(password) > 512 or not hmac.compare_digest(
                hashlib.sha256(password.encode()).digest(),
                hashlib.sha256(os.environ["ADMIN_PASSWORD"].encode()).digest(),
            ):
                return json_response({"error": "Invalid admin credentials."}, 401)
            expiry = str(now_ms() + 8 * 60 * 60 * 1000)
            signature = hmac.new(
                os.environ["SESSION_SECRET"].encode(), expiry.encode(), hashlib.sha256
            ).hexdigest()
            response = json_response({"ok": True})
            response.set_cookie("cf_admin", "{}.{}".format(expiry, signature), **cookie_options(28800))
            return response

        if action.startswith("admin_"):
            if not admin_expiry():
                return json_response({"error": "Administrator login required."}, 401)
            if action == "admin_logout" and request.method == "POST":
                response = json_response({"ok": True})
                response.set_cookie("cf_admin", "", **cookie_options(0))
                return response
            if action == "admin_list" and request.method == "GET":
                rows = query_database(
                    "SELECT id, student, status, score, qualified, state, version, created_at, submitted_at "
                    "FROM codefusion_attempts ORDER BY created_at DESC LIMIT 1000"
                )
                items = []
                for row in rows:
                    row = parse_row_state(row)
                    state = row["state"]
                    if expire_state(state):
                        try:
                            save_attempt(row, state)
                        except APIError as error:
                            if error.status != 409:
                                raise
                            continue
                    items.append({
                        "id": row["id"],
                        "student": row["student"],
                        "status": "submitted" if state["finished"] else "active",
                        "score": state["score"] if state["finished"] else None,
                        "qualified": bool(row["qualified"]),
                        "responses": state["responses"],
                        "logs": state["logs"],
                        "submittedAt": (
                            datetime.fromtimestamp(state["finishedAt"] / 1000, timezone.utc)
                            .isoformat().replace("+00:00", "Z")
                            if state["finished"] else None
                        ),
                    })
                return json_response({"items": items, "max": sum(question["marks"] for question in QUESTIONS)})
            if action == "admin_qualify" and request.method == "POST":
                attempt_id = body.get("id")
                qualified = body.get("qualified")
                if (
                    not isinstance(attempt_id, str)
                    or re.fullmatch(r"[0-9a-f-]{36}", attempt_id) is None
                    or type(qualified) is not bool
                ):
                    return json_response({"error": "Invalid selection."}, 400)
                changed = execute_database(
                    "UPDATE codefusion_attempts SET qualified = ? WHERE id = ? AND status = 'submitted'",
                    (qualified, attempt_id),
                )
                return json_response({"ok": bool(changed)}, 200 if changed else 404)
            return json_response({"error": "Unknown admin action."}, 400)

        if action == "start" and request.method == "POST":
            if os.environ.get("STAGE1_OPEN", "true").lower() == "false":
                return json_response({"error": "Stage 1 registration is closed."}, 403)
            row = get_attempt()
            if row:
                row = parse_row_state(row)
                state = row["state"]
                if expire_state(state):
                    save_attempt(row, state)
                return json_response(public_view(state))
            student = validate_student(body.get("student", {}))
            state = new_state(student)
            token = secrets.token_hex(32)
            execute_database(
                "INSERT INTO codefusion_attempts "
                "(id, register_no, token_hash, student, state, status, score) "
                "VALUES (?, ?, ?, ?, ?, 'active', 0)",
                (
                    str(uuid.uuid4()), student["register"], token_hash(token),
                    json.dumps(student), json.dumps(state),
                ),
            )
            response = json_response(public_view(state))
            response.set_cookie("cf_student", token, **cookie_options(60 * 60 * 24 * 30))
            return response

        row = get_attempt()
        if not row:
            return json_response({"status": "unregistered"})
        row = parse_row_state(row)
        state = row["state"]
        if action == "status" and request.method == "GET":
            if expire_state(state):
                save_attempt(row, state)
            return json_response(public_view(state))
        if action == "event" and request.method == "POST":
            index = body.get("index")
            if type(index) is not int or index != state["index"]:
                return json_response({"error": "Question changed. Refresh the question."}, 409)
            update_state(state, body.get("event"), body.get("data") or {})
            save_attempt(row, state)
            return json_response(public_view(state))
        return json_response({"error": "Unknown action."}, 400)
    except APIError as error:
        return json_response({"error": str(error)}, error.status)
    except ValueError as error:
        return json_response({"error": str(error)}, 400)
    except sqlite3.IntegrityError as error:
        app.logger.error("SQLite integrity error: %s", error)
        if "register_no" in str(error):
            return json_response({"error": "This register number already has an attempt."}, 409)
        return json_response({"error": "Database request failed. Contact the evaluator."}, 503)
    except sqlite3.Error as error:
        app.logger.error("SQLite request failed: %s", error)
        return json_response({"error": "Database request failed. Contact the evaluator."}, 503)


@app.errorhandler(413)
def request_too_large(_error):
    return json_response({"error": "Request body is too large."}, 413)


@app.errorhandler(400)
def bad_request(_error):
    return json_response({"error": "Invalid request."}, 400)


@app.errorhandler(500)
def internal_error(_error):
    app.logger.exception("Unhandled request error")
    return json_response({"error": "Unable to complete the request."}, 500)


if __name__ == "__main__":
    from waitress import serve

    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
