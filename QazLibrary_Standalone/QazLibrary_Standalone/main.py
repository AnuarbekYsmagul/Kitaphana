from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path
import json, sqlite3, threading, re, os

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "frontend"
DB = ROOT / "qazlibrary.db"
LOCK = threading.Lock()

SEED = [
("Балалар","Алтын сақа","Қазақ халық ертегілері","Қазақ халық ауыз әдебиеті","Қазақша",2018,12),
("Балалар","Менің атым Қожа","Бердібек Соқпақбаев","Балалық шақ пен достық туралы шығарма","Қазақша",2020,10),
("Балалар","Кішкентай ханзада","Антуан де Сент-Экзюпери","Қиял мен достық туралы повесть","Қазақша",2021,8),
("Балалар","Ертегілер әлемі","Құрастырушылар","Балаларға арналған танымдық ертегілер","Қазақша",2022,15),
("Балалар","Қазақ балалар әдебиеті","Авторлар ұжымы","Балаларға арналған әңгімелер мен өлеңдер","Қазақша",2023,9),
("IT","Python бағдарламалау негіздері","Оқу құралы","Python тілін бастауыш деңгейден үйрену","Қазақша",2023,5),
("IT","Жасанды интеллектке кіріспе","Оқу құралы","ЖИ ұғымдары мен қолданылуы","Қазақша",2024,4),
("Ғылыми","Деректер қоры жүйелері","Оқу құралы","SQL және деректер қорын жобалау","Қазақша",2022,7),
("Тарих","Қазақстан тарихы","Авторлар ұжымы","Қазақстан тарихының негізгі кезеңдері","Қазақша",2021,9),
("Әдебиет","Абай жолы","Мұхтар Әуезов","Абай өмірі туралы роман-эпопея","Қазақша",2019,6),
("Әдебиет","Қара сөздер","Абай Құнанбайұлы","Философиялық және тәрбиелік ойлар","Қазақша",2020,11),
("Ғылыми","Физика негіздері","Оқу құралы","Физиканың негізгі заңдары","Қазақша",2022,3),
("IT","Компьютерлік желілер","Оқу құралы","Желілік технологиялар негіздері","Қазақша",2023,4),
]

def db():
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with LOCK, db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS books(
            id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL,
            title TEXT NOT NULL, author TEXT NOT NULL, description TEXT,
            language TEXT, year INTEGER, stock INTEGER DEFAULT 1)""")
        c.execute("""CREATE TABLE IF NOT EXISTS readers(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS loans(
            id INTEGER PRIMARY KEY AUTOINCREMENT, book_id INTEGER, book_title TEXT,
            reader_name TEXT, status TEXT DEFAULT 'Берілді',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS chat_history(
            id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, answer TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        if c.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0:
            c.executemany("""INSERT INTO books(category,title,author,description,language,year,stock)
                VALUES(?,?,?,?,?,?,?)""", SEED)
        c.execute("INSERT OR IGNORE INTO readers(name,email) VALUES(?,?)",
                  ("Демо оқырман","reader@qazlibrary.kz"))

def rows(sql, args=()):
    with LOCK, db() as c:
        return [dict(x) for x in c.execute(sql,args).fetchall()]

def ai_answer(question):
    q = question.lower().strip()
    categories = {
        "Балалар": ["бала","балалар","ертегі","ертегілер","мектеп жас","балама","балаларға"],
        "IT": ["python","бағдарламалау","компьютер","it","жасанды интеллект","код","программалау"],
        "Ғылыми": ["ғылым","ғылыми","физика","деректер қоры","деректер базасы","sql"],
        "Тарих": ["тарих","қазақстан тарихы"],
        "Әдебиет": ["әдебиет","абай","роман","поэзия","көркем"]
    }
    category = next((cat for cat, words in categories.items() if any(w in q for w in words)), None)
    all_books = rows("SELECT * FROM books ORDER BY id DESC")
    if category:
        found = [b for b in all_books if b["category"] == category]
        answer = f"Сұрағыңыз бойынша «{category}» санатынан {len(found)} кітап табылды. Мына кітаптарды ұсынамын:"
        return answer, found, category
    terms = [x for x in re.findall(r"[a-zа-яәіңғүұқөһ]+", q) if len(x) >= 4]
    found = [b for b in all_books if any(t in (b["title"]+" "+b["author"]+" "+(b["description"] or "")).lower() for t in terms)]
    if found:
        answer = f"Сұрағыңызға сәйкес {len(found)} кітап табылды:"
    elif any(x in q for x in ["қалай","алу","қайтар","ереж","кітапхана"]):
        answer = "Кітапты алу үшін каталогтан кітапты таңдап, «Оқуға алу» батырмасын басыңыз. Өтінім кітап беру бөліміне тіркеледі. Қайтарылған кезде «Қайтарылды» батырмасын пайдалануға болады."
    elif any(x in q for x in ["сәлем","салем","қайырлы"]):
        answer = "Сәлеметсіз бе! Мен QazLibrary көмекшісімін. Кітапты тақырыбы, авторы немесе санаты бойынша табуға көмектесемін."
    elif any(x in q for x in ["қандай","не істей","мүмкіндік"]):
        answer = "Мен кітаптарды санат бойынша іздеймін, автор мен тақырыпқа қарай ұсынамын және кітап алу тәртібін түсіндіремін. Мысалы: «Балаларға арналған кітаптар» немесе «Python үйренгім келеді» деп сұраңыз."
    else:
        answer = "Сұрағыңызды толық түсіну үшін кітаптың тақырыбын, авторын немесе санатын нақтылап жазыңыз. Мысалы: «Балаларға арналған кітаптар», «Python үйрену», «Абай туралы кітап»."
    return answer, found, None

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)

    def log_message(self, fmt, *args):
        print("[QazLibrary]", fmt % args)

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        n = int(self.headers.get("Content-Length",0))
        return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        qs = parse_qs(u.query)
        if p == "/api/health":
            return self.send_json({"status":"ok","mode":"single_python_process","database":"SQLite"})
        if p == "/api/books":
            category = qs.get("category",[None])[0]
            q = (qs.get("q",[""])[0] or "").lower()
            result = rows("SELECT * FROM books ORDER BY id DESC")
            if category and category != "Барлығы":
                result = [b for b in result if b["category"] == category]
            if q:
                result = [b for b in result if q in (b["title"]+" "+b["author"]+" "+(b["description"] or "")).lower()]
            return self.send_json(result)
        if p == "/api/readers":
            return self.send_json(rows("SELECT * FROM readers ORDER BY id DESC"))
        if p == "/api/loans":
            return self.send_json(rows("SELECT * FROM loans ORDER BY id DESC"))
        if p == "/api/stats":
            return self.send_json({
                "books": rows("SELECT COUNT(*) n FROM books")[0]["n"],
                "readers": rows("SELECT COUNT(*) n FROM readers")[0]["n"],
                "loans": rows("SELECT COUNT(*) n FROM loans")[0]["n"]})
        if p == "/" or p == "/index.html":
            self.path = "/index.html"
            return super().do_GET()
        if p.startswith("/api/"):
            return self.send_json({"error":"API жолы табылмады"},404)
        return super().do_GET()

    def do_POST(self):
        p = urlparse(self.path).path
        try:
            data = self.read_json()
            if p == "/api/ai/ask":
                answer, books, category = ai_answer(data.get("question",""))
                with LOCK, db() as c:
                    c.execute("INSERT INTO chat_history(question,answer) VALUES(?,?)",
                              (data.get("question",""),answer))
                return self.send_json({"answer":answer,"books":books,"detected_category":category})
            if p == "/api/books":
                required = ["title","author","category"]
                if not all(data.get(k) for k in required):
                    return self.send_json({"error":"Атауы, авторы және санаты міндетті"},400)
                with LOCK, db() as c:
                    cur = c.execute("""INSERT INTO books(category,title,author,description,language,year,stock)
                        VALUES(?,?,?,?,?,?,?)""",(data["category"],data["title"],data["author"],
                        data.get("description",""),data.get("language","Қазақша"),
                        int(data.get("year",2025)),int(data.get("stock",1))))
                return self.send_json({"id":cur.lastrowid,"message":"Кітап каталогқа қосылды"})
            if p == "/api/readers":
                with LOCK, db() as c:
                    cur=c.execute("INSERT INTO readers(name,email) VALUES(?,?)",(data["name"],data["email"]))
                return self.send_json({"id":cur.lastrowid,"message":"Оқырман тіркелді"})
            if p == "/api/loans":
                with LOCK, db() as c:
                    cur=c.execute("INSERT INTO loans(book_id,book_title,reader_name) VALUES(?,?,?)",
                        (data["book_id"],data["book_title"],data.get("reader_name","Демо оқырман")))
                    c.execute("UPDATE books SET stock=MAX(0,stock-1) WHERE id=?",(data["book_id"],))
                return self.send_json({"id":cur.lastrowid,"message":"Кітап алу өтінімі тіркелді"})
            m=re.fullmatch(r"/api/loans/(\d+)/return",p)
            if m:
                with LOCK, db() as c:
                    loan=c.execute("SELECT book_id,status FROM loans WHERE id=?",(int(m.group(1)),)).fetchone()
                    if not loan: return self.send_json({"message":"Өтінім табылмады"},404)
                    if loan["status"] != "Қайтарылды":
                        c.execute("UPDATE loans SET status='Қайтарылды' WHERE id=?",(int(m.group(1)),))
                        c.execute("UPDATE books SET stock=stock+1 WHERE id=?",(loan["book_id"],))
                return self.send_json({"message":"Кітап қайтарылды"})
            return self.send_json({"error":"API жолы табылмады"},404)
        except sqlite3.IntegrityError:
            return self.send_json({"error":"Бұл email бұрын тіркелген"},409)
        except Exception as e:
            return self.send_json({"error":str(e)},400)

    def do_DELETE(self):
        m=re.fullmatch(r"/api/books/(\d+)",urlparse(self.path).path)
        if not m: return self.send_json({"error":"API жолы табылмады"},404)
        with LOCK, db() as c:
            cur=c.execute("DELETE FROM books WHERE id=?",(int(m.group(1)),))
        return self.send_json({"message":"Кітап жойылды" if cur.rowcount else "Кітап табылмады"})

if __name__ == "__main__":
    init_db()
    host, port = "127.0.0.1", 8000
    print("="*58)
    print(" QazLibrary іске қосылды!")
    print(f" Браузер: http://localhost:{port}")
    print(" Тоқтату үшін Ctrl + C басыңыз.")
    print("="*58)
    try:
        ThreadingHTTPServer((host,port),Handler).serve_forever()
    except OSError as e:
        print(f"Серверді іске қосу қатесі: {e}")
        print("8000 портын басқа бағдарлама пайдаланып тұрған болуы мүмкін.")
