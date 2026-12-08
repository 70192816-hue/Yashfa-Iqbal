"""Nexora event website: web server + API + SQLite database. Needs only Python 3.8+."""
import base64, csv, hmac, io, json, re, secrets, sqlite3, sys, threading, webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
DB = ROOT / "nexora.db"
PW_FILE = ROOT / "admin_password.txt"
PORT = 8080
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def db():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init():
    con = db()
    with con:
        con.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        seed = json.loads((ROOT / "content.json").read_text(encoding="utf-8"))
        for m in seed["modules"]:
            con.execute("INSERT OR IGNORE INTO modules(slug) VALUES(?)", (m["slug"],))
        for w in seed["workshops"]:
            con.execute("INSERT OR IGNORE INTO workshops(slug,seats) VALUES(?,?)", (w["slug"], w["seats"]))
            con.execute("UPDATE workshops SET seats=? WHERE slug=?", (w["seats"], w["slug"]))
    con.close()
    if not PW_FILE.exists():
        PW_FILE.write_text(secrets.token_urlsafe(9), encoding="utf-8")


def content():
    data = json.loads((ROOT / "content.json").read_text(encoding="utf-8"))
    con = db()
    for w in data["workshops"]:
        n = con.execute("SELECT COUNT(*) FROM workshop_signups WHERE workshop=?", (w["slug"],)).fetchone()[0]
        w["left"] = max(w["seats"] - n, 0)
    con.close()
    return data


class Bad(Exception):
    pass


def field(d, name, required=True, limit=200):
    v = str(d.get(name, "")).strip()
    if required and not v:
        raise Bad(f"Please fill in: {name.replace('_', ' ')}")
    if len(v) > limit:
        raise Bad(f"Too long: {name.replace('_', ' ')}")
    if name == "email" and not EMAIL.match(v):
        raise Bad("Please enter a valid email address")
    return v.lower() if name == "email" else v


def save(kind, d, con):
    if kind == "register":
        team, module = field(d, "team"), field(d, "module")
        data = content()
        mod = next((m for m in data["modules"] if m["slug"] == module), None)
        if not mod:
            raise Bad("Please choose a module")
        try:
            size = int(d.get("size", 0))
        except (TypeError, ValueError):
            raise Bad("Team size must be a number")
        if not 1 <= size <= mod["max_team"]:
            raise Bad(f"Team size for {mod['name']} is 1 to {mod['max_team']}")
        con.execute("INSERT OR IGNORE INTO modules(slug) VALUES(?)", (module,))
        con.execute("INSERT INTO teams(team,module,size,leader,email,phone,institute) VALUES(?,?,?,?,?,?,?)",
                    (team, module, size, field(d, "leader"), field(d, "email"), field(d, "phone"), field(d, "institute")))
        return "Team registered. Keep your email handy for updates."
    if kind == "workshop":
        slug, name, email = field(d, "workshop"), field(d, "name"), field(d, "email")
        con.execute("BEGIN IMMEDIATE")  # lock so the last seat can't be sold twice
        row = con.execute("SELECT seats FROM workshops WHERE slug=?", (slug,)).fetchone()
        if not row:
            raise Bad("Please choose a workshop")
        if con.execute("SELECT COUNT(*) FROM workshop_signups WHERE workshop=?", (slug,)).fetchone()[0] >= row["seats"]:
            raise Bad("Sorry, this workshop is full")
        con.execute("INSERT INTO workshop_signups(workshop,name,email) VALUES(?,?,?)", (slug, name, email))
        return "Your seat is reserved."
    if kind == "ambassador":
        con.execute("INSERT INTO ambassadors(name,email,phone,institute,reason) VALUES(?,?,?,?,?)",
                    (field(d, "name"), field(d, "email"), field(d, "phone"), field(d, "institute"), field(d, "reason", False, 1000)))
        return "Application received."
    if kind == "contact":
        con.execute("INSERT INTO messages(name,email,message) VALUES(?,?,?)",
                    (field(d, "name"), field(d, "email"), field(d, "message", True, 2000)))
        return "Message sent."
    raise Bad("Unknown form")


TABLES = ("teams", "workshop_signups", "ambassadors", "messages")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT / "public"), **kw)  # only public/ is served

    def send(self, code, body, ctype="application/json", extra=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def is_admin(self):
        try:
            raw = base64.b64decode(self.headers.get("Authorization", "").split(" ", 1)[1]).decode()
            user, pw = raw.split(":", 1)
        except Exception:
            return False
        return user == "admin" and hmac.compare_digest(pw.encode(), PW_FILE.read_text(encoding="utf-8").strip().encode())

    def do_GET(self):
        request = urlsplit(self.path)
        path = request.path
        query = parse_qs(request.query, keep_blank_values=True)
        if path == "/api/content":
            return self.send(200, content())
        if path.startswith("/admin"):
            if not self.is_admin():
                return self.send(401, b"Login required", "text/plain", {"WWW-Authenticate": 'Basic realm="Nexora admin"'})
            if path in ("/admin", "/admin/"):
                return self.send(200, (ROOT / "admin.html").read_bytes(), "text/html; charset=utf-8")
            if path == "/admin/stats.json":
                con = db()
                try:
                    counts = {table: con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}
                finally:
                    con.close()
                return self.send(200, counts)
            name = path.rsplit("/", 1)[-1]
            table, _, fmt = name.partition(".")
            if table in TABLES and fmt in ("json", "csv"):
                con = db()
                try:
                    cols = [c[0] for c in con.execute(f"SELECT * FROM {table} LIMIT 0").description]
                    search = query.get("search", [""])[0].strip()[:200]
                    where = ""
                    search_values = []
                    if search:
                        escaped = search.replace("!", "!!").replace("%", "!%").replace("_", "!_")
                        where = " WHERE " + " OR ".join(
                            f"""CAST("{column}" AS TEXT) LIKE ? ESCAPE '!'""" for column in cols
                        )
                        search_values = [f"%{escaped}%"] * len(cols)

                    if fmt == "json":
                        if "limit" in query or "offset" in query:
                            try:
                                limit = int(query.get("limit", ["50"])[0])
                                offset = int(query.get("offset", ["0"])[0])
                            except ValueError:
                                return self.send(400, {"error": "Invalid pagination values"})
                            if not 1 <= limit <= 100 or offset < 0:
                                return self.send(400, {"error": "Pagination values are out of range"})
                            total = con.execute(
                                f"SELECT COUNT(*) FROM {table}{where}", search_values
                            ).fetchone()[0]
                            cur = con.execute(
                                f"SELECT * FROM {table}{where} ORDER BY id DESC LIMIT ? OFFSET ?",
                                [*search_values, limit, offset]
                            )
                            return self.send(200, {
                                "columns": cols,
                                "rows": [list(row) for row in cur],
                                "total": total,
                                "limit": limit,
                                "offset": offset
                            })
                        cur = con.execute(f"SELECT * FROM {table}{where} ORDER BY id DESC", search_values)
                        return self.send(200, {"columns": cols, "rows": [list(row) for row in cur]})

                    cur = con.execute(f"SELECT * FROM {table}{where} ORDER BY id DESC", search_values)
                    out = io.StringIO()
                    writer = csv.writer(out)
                    writer.writerow(cols)
                    for row in cur:  # stop spreadsheet apps running user text as formulas
                        writer.writerow(["'" + value if isinstance(value, str) and value[:1] in "=+-@\t\r" else value for value in row])
                    suffix = "-filtered" if search else ""
                    return self.send(200, out.getvalue().encode("utf-8-sig"), "text/csv",
                                     {"Content-Disposition": f"attachment; filename={table}{suffix}.csv"})
                finally:
                    con.close()
            return self.send(404, {"error": "Not found"})
        super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/") or "application/json" not in self.headers.get("Content-Type", ""):
            return self.send(400, {"error": "Bad request"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= 10000:
                raise Bad("Request is empty or too large")
            d = json.loads(self.rfile.read(n))
            if not isinstance(d, dict):
                raise Bad("Bad request")
            con = db()
            try:
                with con:
                    msg = save(self.path[5:], d, con)
            finally:
                con.close()
            self.send(200, {"message": msg})
        except Bad as e:
            self.send(400, {"error": str(e)})
        except sqlite3.IntegrityError:
            self.send(409, {"error": "This is already registered"})
        except ValueError:
            self.send(400, {"error": "Bad request"})


if __name__ == "__main__":
    init()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as error:
        print(f"Could not start Nexora on port {PORT}: {error}")
        print(f"If Nexora is already running, open http://localhost:{PORT}/.")
        raise SystemExit(1)
    url = f"http://localhost:{PORT}/"
    print(f"Nexora is running at {url}\nAdmin: {url}admin  (user: admin, password in admin_password.txt)\nClose this window to stop.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    server.serve_forever()
