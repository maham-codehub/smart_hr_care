import os, secrets, sqlite3, shutil
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, request, redirect, session, flash, abort, g, send_from_directory, render_template_string
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR=os.path.dirname(os.path.abspath(__file__))
DB=os.path.join(BASE_DIR,"hr_care.db")
UP=os.path.join(BASE_DIR,"private_uploads")

app=Flask(__name__)
app.secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(MAX_CONTENT_LENGTH=5*1024*1024,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Lax")

CATS=["Workplace Harassment","Bullying","Workplace Conflict","Unfair Treatment","Salary and Benefits","Management Issues","Health and Safety","Other"]
TRAIN=["Technical Training","Programming Training","Web Development","Mobile App Development","Communication Skills","Leadership Training","Cybersecurity","Project Management"]
AWARDS=["Employee of the Month","Technical Excellence","Best Team Player","Innovation Award","Leadership Excellence","Problem Solver Award","Punctuality Award","Outstanding Performance"]
CSTAT=["Pending","Under Investigation","Resolved","Closed"]
NSTAT=["Pending","Under Review","Approved","Rejected","Awarded"]
TSTAT=["Registration Open","Upcoming","In Progress","Completed","Cancelled"]
REASONS=["Better salary elsewhere","No career growth","Management issues","Work pressure or stress","Poor work environment","Harassment or unfair treatment","Higher studies","Personal or family reasons","Other"]
LEVELS=["Beginner","Intermediate","Advanced"]
ESTAT=["Scheduled","Delayed","Updated","Happening now","Happened"]

SESSIONS=[
("Python Programming Bootcamp","Programming Training","Build confidence with Python through small, practical projects.","Ayesha Khan","3 days","Lab 1",25),
("Modern Web Development","Web Development","HTML, CSS, JavaScript and Flask, from first page to working app.","Ali Raza","2 weeks","Lab 2",30),
("Android App Essentials","Mobile App Development","Design and build your first Android application.","Sara Ahmed","1 week","Lab 3",20),
("Speak with Confidence","Communication Skills","Presentations, active listening and clear workplace writing.","Hina Malik","1 day","Seminar Hall",40),
("Leading Teams Well","Leadership Training","Delegation, feedback and motivating the people around you.","Usman Tariq","2 days","Conference Room",15),
("Cybersecurity Awareness","Cybersecurity","Spot phishing, protect passwords and keep company data safe.","Bilal Hussain","4 hours","Room 204",35),
("Project Management Basics","Project Management","Plan scope, timelines and risks so work finishes on time.","Maryam Iqbal","2 days","Room 105",25)
]

OFFICERS=["Sana Javed","Imran Qureshi","Nida Aslam","Kamran Shah","Rabia Anwar","Faisal Mehmood"]
REG={0:"Pending",1:"Approved",2:"Rejected"}


def db():
    if "db" not in g:
        g.db=sqlite3.connect(DB)
        g.db.row_factory=sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close(e):
    if "db" in g:
        g.pop("db").close()


def q(sql,*a):
    return db().execute(sql,a).fetchall()


def run(sql,*a):
    with db():
        return db().execute(sql,a)


def now():
    return datetime.now().isoformat(sep=" ",timespec="minutes")


def init():
    os.makedirs(UP,exist_ok=True)

    if os.path.exists(DB) and not os.path.exists(DB+".backup"):
        shutil.copy(DB,DB+".backup")

    c=sqlite3.connect(DB)

    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT,email TEXT UNIQUE,password TEXT,role TEXT,department TEXT);
    CREATE TABLE IF NOT EXISTS checkins(id INTEGER PRIMARY KEY,user_id INTEGER,workload INTEGER,stress INTEGER,notes TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY,ref TEXT,category TEXT,details TEXT,anonymous INTEGER,user_id INTEGER,status TEXT DEFAULT 'Pending',assigned TEXT DEFAULT '',resolution TEXT DEFAULT '',created TEXT);
    CREATE TABLE IF NOT EXISTS recognitions(id INTEGER PRIMARY KEY,user_id INTEGER,title TEXT,reason TEXT,points INTEGER DEFAULT 0,status TEXT DEFAULT 'Pending',created TEXT);
    CREATE TABLE IF NOT EXISTS trainings(id INTEGER PRIMARY KEY,title TEXT,category TEXT,description TEXT,trainer TEXT,starts TEXT,duration TEXT,location TEXT,seats INTEGER,status TEXT);
    CREATE TABLE IF NOT EXISTS registrations(id INTEGER PRIMARY KEY,training_id INTEGER REFERENCES trainings(id),user_id INTEGER REFERENCES users(id),attended INTEGER DEFAULT 0,created TEXT,UNIQUE(training_id,user_id));
    CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY,user_id INTEGER,reason TEXT,rating INTEGER,problem TEXT,suggestion TEXT,last_day TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,title TEXT,day TEXT,venue TEXT,details TEXT);
    """)

    for table,cols in {
        "checkins":["balance INTEGER","mood INTEGER","reply TEXT"],
        "complaints":["evidence TEXT","owner_id INTEGER"],
        "events":["status TEXT","note TEXT"],
        "registrations":["phone TEXT","level TEXT","reason TEXT"],
        "recognitions":["nominee_id INTEGER","category TEXT","achieved TEXT","comment TEXT"]
    }.items():
        have=[r[1] for r in c.execute(f"PRAGMA table_info({table})")]
        for col in cols:
            if col.split()[0] not in have:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col}")

    c.execute("UPDATE recognitions SET nominee_id=user_id WHERE nominee_id IS NULL")

    if not c.execute("SELECT 1 FROM users").fetchone():
        for n,e,p,r,d in [
            ("HR Administrator","admin@hrcare.local","Admin123!","admin","HR"),
            ("Demo Employee","employee@hrcare.local","Employee123!","employee","Operations")
        ]:
            c.execute("INSERT INTO users(name,email,password,role,department) VALUES(?,?,?,?,?)",(n,e,generate_password_hash(p),r,d))

    have=[r[0] for r in c.execute("SELECT title FROM trainings")]

    if len(have)<6:
        for n,(t,cat,d,tr,du,loc,seats) in enumerate(SESSIONS,1):
            if t not in have:
                when=(datetime.now()+timedelta(days=7*n)).strftime("%Y-%m-%d 10:00")
                c.execute("INSERT INTO trainings(title,category,description,trainer,starts,duration,location,seats,status) VALUES(?,?,?,?,?,?,?,?,'Registration Open')",(t,cat,d,tr,when,du,loc,seats))

    for n,e,d in [
        ("Ahmed Ali","ahmed@hrcare.local","IT"),
        ("Fatima Noor","fatima@hrcare.local","Finance"),
        ("Hamza Sheikh","hamza@hrcare.local","Marketing"),
        ("Zainab Akhtar","zainab@hrcare.local","HR"),
        ("Omar Farooq","omar@hrcare.local","Operations")
    ]:
        c.execute("INSERT OR IGNORE INTO users(name,email,password,role,department) VALUES(?,?,?,'employee',?)",(n,e,generate_password_hash("Employee123!"),d))

    c.commit()
    c.close()


@app.before_request
def guard():
    session.setdefault("csrf",secrets.token_hex(16))

    if request.method=="POST" and request.form.get("csrf")!=session["csrf"]:
        abort(400)

    g.user=None

    if session.get("uid"):
        r=q("SELECT * FROM users WHERE id=?",session["uid"])
        g.user=r[0] if r else None


def auth(role=None):
    def deco(f):
        @wraps(f)
        def w(*a,**k):
            if not g.user:
                return redirect("/login")
            if role and g.user["role"]!=role:
                abort(403)
            return f(*a,**k)
        return w
    return deco


def pick(name,allowed):
    v=request.form.get(name,"")
    if v not in allowed:
        abort(400)
    return v


def need(name):
    v=request.form.get(name,"").strip()
    if not v:
        abort(400)
    return v


LAYOUT="""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Smart HR Care</title>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Plus+Jakarta+Sans:wght@400;500;700&display=swap" rel=stylesheet><link rel=stylesheet href=/static/hr.css></head><body>
{% if g.user %}<div class=shell><nav class=side>
{% set links=[('/dashboard','Dashboard'),('/wellbeing','Well-being'),('/complaints','Complaints'),('/training','Training Sessions'),('/nominators','Nominators')] %}
{% if g.user.role=='admin' %}{% set links=links+[('/employees','Employee Management')] %}{% endif %}
{% for u,t in links+[('/feedback','Employee Feedback')] %}<a href="{{u}}" class="{{'on' if request.path==u or request.path.startswith(u+'/')}}">{{t}}</a>{% endfor %}
<form method=post action=/logout><input type=hidden name=csrf value="{{session.csrf}}"><button>Logout</button></form></nav><main>
<button class=toggle onclick="document.body.classList.toggle('closed')">☰ Menu</button>
{% else %}<div><header class=top><a href=/><b>✦ Smart HR Care</b></a><span><a href=/login>Login</a> &nbsp; <a class=btn href=/register>Register</a></span></header><main style=padding:0>{% endif %}
{% for m in get_flashed_messages() %}<div class=flash>{{m}}</div>{% endfor %}"""


def page(body,**kw):
    return render_template_string(
        LAYOUT+
        body.replace("[csrf]",'<input type=hidden name=csrf value="{{session.csrf}}">')+
        "</main></div></body></html>",
        **kw
    )


MODULES=[
("♡","Employee Well-being","Check in on workload, stress and balance.","/wellbeing"),
("✉","Complaints Management","Raise concerns, named or anonymous.","/complaints"),
("✎","Training Sessions","Find a session and reserve your seat.","/training"),
("★","Nominators","Recognise a colleague’s good work.","/nominators"),
("✍","Employee Feedback","Leaving? Share why and what to improve.","/feedback")
]

CARDS="""<div class=grid>{% for i,t,d,u in mods %}<a class=card href="{{u}}"><h2>{{i}}</h2><h3>{{t}}</h3><p class=muted>{{d}}</p><b>Explore</b></a>{% endfor %}</div>"""


@app.route("/")
def home():
    return page("""<section class=hero><div><h1>Empowering People. Enhancing Workplaces.</h1><p>A smarter approach to employee well-being, workplace support, professional development and recognition.</p><a class="btn alt" href=/login>Login</a> <a class="btn alt" href=/register>Register</a></div><div class=arch aria-hidden=true><i></i><i></i><i></i></div></section>
    <div class=wrap><h2>Everything your team needs</h2>"""+CARDS+"""<h2>How it works</h2><div class=grid><div class=card><h3>1. Create your account</h3>Register with your work email.</div><div class=card><h3>2. Choose what you need</h3>Check in, report, learn or nominate.</div><div class=card><h3>3. Follow progress</h3>See statuses on your own pages.</div></div>
    <h2>About and contact</h2><p>Smart HR Care brings employee support into one private, simple place. Contact your HR department for help with your account.</p></div>""",mods=MODULES)


@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        pw=request.form.get("password","")
        if len(pw)<8:
            flash("Use at least 8 characters for the password.")
        else:
            try:
                run("INSERT INTO users(name,email,password,role,department) VALUES(?,?,?,'employee',?)",need("name"),need("email").lower(),generate_password_hash(pw),need("department"))
                flash("Account created. Please sign in.")
                return redirect("/login")
            except sqlite3.IntegrityError:
                flash("That email is already registered.")

    return page("""<div class=wrap><form method=post class="card narrow">[csrf]<h1>Create account</h1><label>Full name<input name=name required></label><label>Email<input type=email name=email required></label><label>Department<input name=department required></label><label>Password<input type=password name=password minlength=8 required></label><button>Create account</button></form></div>""")


@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        r=q("SELECT * FROM users WHERE email=?",need("email").lower())

        if r and check_password_hash(r[0]["password"],request.form.get("password","")):
            session.clear()
            session["uid"]=r[0]["id"]
            return redirect("/dashboard")

        flash("Incorrect email or password.")

    return page("""<div class=wrap><form method=post class="card narrow">[csrf]<h1>Welcome back</h1><label>Email<input type=email name=email required></label><label>Password<input type=password name=password required></label><button>Sign in</button></form></div>""")


@app.route("/logout",methods=["POST"])
def logout():
    session.clear()
    return redirect("/")


@app.route("/dashboard")
@auth()
def dashboard():
    u=g.user
    count=lambda s,*a:q(s,*a)[0][0]

    if u["role"]=="admin":
        stats=[
            ("Total employees",count("SELECT COUNT(*) FROM users WHERE role='employee'")),
            ("Well-being check-ins",count("SELECT COUNT(*) FROM checkins")),
            ("Open complaints",count("SELECT COUNT(*) FROM complaints WHERE status NOT IN ('Resolved','Closed')")),
            ("Available sessions",count("SELECT COUNT(*) FROM trainings WHERE status='Registration Open'")),
            ("Training registrations",count("SELECT COUNT(*) FROM registrations")),
            ("Pending nominations",count("SELECT COUNT(*) FROM recognitions WHERE status='Pending'")),
            ("Exit feedback received",count("SELECT COUNT(*) FROM feedback")),
            ("Approved nominations",count("SELECT COUNT(*) FROM recognitions WHERE status IN ('Approved','Awarded')"))
        ]
    else:
        i=u["id"]
        stats=[
            ("My check-ins",count("SELECT COUNT(*) FROM checkins WHERE user_id=?",i)),
            ("My training sessions",count("SELECT COUNT(*) FROM registrations WHERE user_id=?",i)),
            ("Nominations I sent",count("SELECT COUNT(*) FROM recognitions WHERE user_id=?",i)),
            ("Recognition points",count("SELECT COALESCE(SUM(points),0) FROM recognitions WHERE nominee_id=? AND status IN ('Approved','Awarded')",i))
        ]

    up=[]

    if u["role"]!="admin":
        up=[("Complaint "+r["ref"],r["status"]) for r in q("SELECT * FROM complaints WHERE owner_id=? OR user_id=?",u["id"],u["id"])]
        up+=[("Training: "+r["title"],REG[r["attended"]]) for r in q("SELECT t.title,r.attended FROM registrations r JOIN trainings t ON t.id=r.training_id WHERE r.user_id=?",u["id"])]
        up+=[("Event: "+r["title"]+", "+r["day"]+(" ("+r["note"]+")" if r["note"] else ""),r["status"]) for r in q("SELECT * FROM events WHERE status IS NOT NULL AND status!='Scheduled'")]
        up+=[("Nomination: "+r["title"],r["status"]) for r in q("SELECT * FROM recognitions WHERE user_id=?",u["id"])]

    return page("""<div class=banner><h1>Hello, {{g.user.name}}</h1><p>{{g.user.department}}</p></div><div class=grid>{% for n,v in stats %}<div class="card stat">{{n}}<b>{{v}}</b></div>{% endfor %}</div>{% if up %}<div class=card><h3>My updates</h3><table>{% for n,st in up %}<tr><td>{{n}}<td><span class="tag {{st}}">{{st}}</span></tr>{% endfor %}</table></div>{% endif %}"""+CARDS,up=up,stats=stats,mods=MODULES)


@app.route("/wellbeing",methods=["GET","POST"])
@auth()
def wellbeing():
    admin=g.user["role"]=="admin"

    if request.method=="POST" and admin:
        if request.form.get("act")=="event":
            run("INSERT INTO events(title,day,venue,details) VALUES(?,?,?,?)",need("title"),need("day"),need("venue"),request.form.get("details",""))
            flash("Event added.")
        elif request.form.get("act")=="event_update":
            run("UPDATE events SET title=?,day=?,venue=?,details=?,status=?,note=? WHERE id=?",need("title"),need("day"),need("venue"),request.form.get("details",""),pick("status",ESTAT),request.form.get("note","").strip()[:500],need("id"))
            flash("Event updated. Employees can now see the change.")
        else:
            run("UPDATE checkins SET reply=? WHERE id=?",need("reply"),need("id"))
            flash("Response sent to the employee.")
        return redirect("/wellbeing")

    if request.method=="POST":
        v=[int(pick(n,"12345")) for n in ("mood","workload","stress","balance")]
        run("INSERT INTO checkins(user_id,mood,workload,stress,balance,notes,created) VALUES(?,?,?,?,?,?,?)",g.user["id"],*v,request.form.get("notes","")[:1000],now())
        flash("Check-in saved.")
        return redirect("/wellbeing")

    if admin:
        dept=q("SELECT u.department,COUNT(*) n,ROUND(AVG(workload),1) w,ROUND(AVG(stress),1) s FROM checkins c JOIN users u ON u.id=c.user_id GROUP BY u.department")
        rows=q("SELECT c.*,u.name FROM checkins c JOIN users u ON u.id=c.user_id ORDER BY c.id DESC")
    else:
        dept=[]
        rows=q("SELECT * FROM checkins WHERE user_id=? ORDER BY id DESC",g.user["id"])

    return page("""<div class=banner><h1>Well-being</h1><p>Check in, hear back from HR and join relaxation events.</p></div>
    <h2>Wellness events</h2>{% if g.user.role=='admin' %}<details class=card><summary>+ Organise a new event</summary><form method=post>[csrf]<input type=hidden name=act value=event><input name=title placeholder="Event name" required><label>Date<input type=date name=day required></label><input name=venue placeholder=Venue required><textarea name=details placeholder=Details></textarea><button>Add event</button></form></details>{% endif %}
    <div class=grid>{% for e in events %}<div class=card><span class=tag>{{e.status or 'Scheduled'}}</span><h3>{{e.title}}</h3><p><b>Date:</b> {{e.day}}<br><b>Venue:</b> {{e.venue}}</p><p>{{e.details}}</p>{% if e.note %}<p><b>Update from HR:</b> {{e.note}}</p>{% endif %}{% if g.user.role=='admin' %}<details><summary>Update this event</summary><form method=post>[csrf]<input type=hidden name=act value=event_update><input type=hidden name=id value={{e.id}}><label>Status<select name=status>{% for x in estats %}<option {{'selected' if x==e.status}}>{{x}}</option>{% endfor %}</select></label><label>Event name<input name=title value="{{e.title}}" required></label><label>Date<input type=date name=day value="{{e.day}}" required></label><label>Venue<input name=venue value="{{e.venue}}" required></label><label>Details<textarea name=details>{{e.details or ''}}</textarea></label><label>Message to employees<textarea name=note maxlength=500 placeholder="For example: moved to 3 pm because of rain">{{e.note or ''}}</textarea></label><button>Save and notify</button></form></details>{% endif %}</div>{% else %}<p>No events planned yet.</p>{% endfor %}</div>{% if g.user.role!='admin' %}<form method=post class="card narrow">[csrf]{% for n,l in [('mood','Mood'),('workload','Workload'),('stress','Stress'),('balance','Work-life balance')] %}<label>{{l}} (1 low, 5 high)<select name={{n}}>{% for i in range(1,6) %}<option {{'selected' if i==3}}>{{i}}</option>{% endfor %}</select></label>{% endfor %}<label>Private note (optional, HR can read it)<textarea name=notes></textarea></label><button>Submit check-in</button></form>
    <div class=card><h3>Small things that help</h3>Take short screen breaks, stretch, walk for ten minutes, and talk to someone you trust if stress keeps building.</div>
    {% else %}<div class=card><h3>Department trends</h3><table><tr><th>Department<th>Check-ins<th>Workload<th>Stress</tr>{% for d in dept %}<tr><td>{{d.department}}<td>{{d.n}}<td>{{d.w}}<td>{{d.s}}{% if d.w>=4 and d.s>=4 %} <span class="tag Rejected">Burnout risk: both 4 or above</span>{% endif %}</tr>{% endfor %}</table></div>{% endif %}
    <div class=card><h3>History</h3><table><tr>{% if g.user.role=='admin' %}<th>Employee{% endif %}<th>Date<th>Workload<th>Stress<th>Note<th>HR response</tr>{% for r in rows %}<tr>{% if g.user.role=='admin' %}<td>{{r.name}}{% endif %}<td>{{r.created}}<td>{{r.workload}}<td>{{r.stress}}<td>{{r.notes}}<td>{% if g.user.role=='admin' %}<form method=post>[csrf]<input type=hidden name=id value={{r.id}}><input name=reply required value="{{r.reply or 'Your problem will be solved soon.'}}"><button>{{'Update' if r.reply else 'Send'}}</button></form>{% else %}{{r.reply or 'Waiting for HR'}}{% endif %}</tr>{% else %}<tr><td colspan=6>No check-ins yet.</tr>{% endfor %}</table></div>
    {% if g.user.role!='admin' %}<style>
    .sway{animation:sway 5s ease-in-out infinite alternate}@keyframes sway{from{transform:rotate(-4deg)}to{transform:rotate(4deg)}}
    .fly{animation:fly 14s ease-in-out infinite alternate}@keyframes fly{50%{transform:translate(90px,-35px)}100%{transform:translate(190px,10px)}}
    .wing{animation:flap .5s ease-in-out infinite alternate}@keyframes flap{to{transform:scaleX(.35)}}
    .petal{animation:fall 9s linear infinite}@keyframes fall{from{transform:translate(0,-20px);opacity:1}to{transform:translate(60px,240px);opacity:0}}
    .breathe{width:130px;height:130px;margin:20px auto;border-radius:50%;background:radial-gradient(circle,#fbe9f1,#c9a7d8);animation:breathe 5s ease-in-out infinite alternate}@keyframes breathe{from{transform:scale(.65)}to{transform:scale(1.1)}}
    @media (prefers-reduced-motion:reduce){.sway,.fly,.wing,.petal,.breathe{animation:none}}
    </style>
    <div class=card style="text-align:center;background:linear-gradient(135deg,#f3eaf6,#fdeef0);color:#171a38"><h3>Take a calm minute 🌸</h3><div class=breathe aria-hidden=true></div><p>Breathe in as the circle grows. Breathe out as it shrinks.</p></div>{% endif %}
    {% if g.user.role!='admin' %}<svg aria-hidden="true" viewBox="0 0 1200 240" preserveAspectRatio="xMidYMax slice" style="display:block;width:100%;height:240px;margin-top:24px;pointer-events:none">
    <path d="M0 215Q200 185 420 212T820 208T1200 200V240H0Z" fill="#b9c9ae" opacity=".45"/>
    {% for x,h,r,c in [(40,90,17,'#c9a7d8'),(115,150,24,'#e8a9bd'),(190,70,13,'#f2c6a0'),(265,120,19,'#a99bd1'),(350,60,12,'#e8a9bd'),(430,105,16,'#c9a7d8'),(515,55,11,'#f2c6a0'),(600,85,15,'#e8a9bd'),(690,50,11,'#a99bd1'),(770,110,18,'#f2c6a0'),(855,70,13,'#c9a7d8'),(935,135,22,'#a99bd1'),(1015,80,14,'#e8a9bd'),(1090,165,26,'#c9a7d8'),(1165,95,16,'#f2c6a0')] %}
    <g transform="translate({{x}} 232)"><g class=sway style="animation-delay:-{{loop.index*0.7}}s"><path d="M0 8Q{{loop.cycle(14,-14)}} {{-h/2}} 0 {{-h}}" fill="none" stroke="#7f9a7a" stroke-width="3" stroke-linecap="round"/>
    <path d="M0 {{-h/4}}q22 -6 28 -26q-24 2 -28 26M0 {{-h/8}}q-20 -4 -26 -22q22 0 26 22" fill="#9db595"/>
    <g transform="translate(0 {{-h}})" fill="{{c}}" opacity=".9">{% for a in range(0,360,60) %}<ellipse cy="{{-r*0.75}}" rx="{{r*0.48}}" ry="{{r*0.8}}" transform="rotate({{a}})"/>{% endfor %}<circle r="{{r*0.38}}" fill="#f6dd8f"/></g></g></g>{% endfor %}
    {% for x,y,c in [(180,70,'#e8a9bd'),(760,50,'#a99bd1')] %}<g transform="translate({{x}} {{y}})"><g class=fly style="animation-delay:-{{loop.index*5}}s"><g class=wing fill="{{c}}"><ellipse cx="-10" cy="-6" rx="11" ry="9"/><ellipse cx="10" cy="-6" rx="11" ry="9"/><ellipse cx="-7" cy="7" rx="7" ry="6"/><ellipse cx="7" cy="7" rx="7" ry="6"/></g><rect x="-1.5" y="-10" width="3" height="22" rx="1.5" fill="#4a3b5c"/></g></g>{% endfor %}
    {% for x in [90,320,540,720,920,1120] %}<g transform="translate({{x}} 0)"><ellipse class=petal style="animation-delay:-{{loop.index*1.6}}s" rx="6" ry="3.5" fill="#e8a9bd"/></g>{% endfor %}</svg>{% endif %}""",rows=rows,dept=dept,estats=ESTAT,events=q("SELECT * FROM events ORDER BY day"))


@app.route("/complaints",methods=["GET","POST"])
@auth()
def complaints():
    admin=g.user["role"]=="admin"

    if request.method=="POST":
        if admin:
            run("UPDATE complaints SET status=?,assigned=?,resolution=? WHERE id=?",pick("status",CSTAT),pick("assigned",[""]+OFFICERS),request.form.get("resolution",""),need("id"))
            flash("Case saved.")
            return redirect("/complaints")

        category=pick("category",CATS)
        details=need("details")
        f=request.files.get("evidence")
        name=None

        if f and f.filename:
            ext=os.path.splitext(f.filename)[1].lower()
            if ext not in (".pdf",".png",".jpg",".jpeg",".docx"):
                abort(400)
            name=secrets.token_hex(16)+ext
            f.save(os.path.join(UP,name))

        ref="HRC-"+secrets.token_hex(6).upper()
        anon=bool(request.form.get("anonymous"))
        run("INSERT INTO complaints(ref,category,details,anonymous,user_id,owner_id,evidence,created) VALUES(?,?,?,?,?,?,?,?)",ref,category,details,int(anon),None if anon else g.user["id"],g.user["id"],name,now())
        flash("Complaint submitted. Save this reference: "+ref)
        return redirect("/complaints/track")

    if not admin:
        return page("""<div class=banner><h1>Raise a concern</h1><p>Tell HR what happened. We will give you a reference number to follow it.</p></div>
        <p><a class=btn href=/complaints/track>Track my complaints</a></p>
        <form method=post enctype=multipart/form-data class="card narrow">[csrf]<label>Category<select name=category>{% for c in cats %}<option>{{c}}</option>{% endfor %}</select></label><label>What happened? Include when and where.<textarea name=details rows=6 required></textarea></label><label>Supporting file, optional (PDF, image or Word, up to 5 MB; it may contain your name)<input type=file name=evidence accept=".pdf,.png,.jpg,.jpeg,.docx"></label><label><input type=checkbox name=anonymous checked> Hide my name from the HR case screen</label><p><button>Submit complaint</button></p></form>""",cats=CATS)

    rows=q("SELECT c.*,CASE WHEN anonymous=1 THEN 'Anonymous' ELSE u.name END who FROM complaints c LEFT JOIN users u ON u.id=c.user_id ORDER BY c.id DESC")

    return page("""<h1>Complaints</h1>{% for r in rows %}<div class=card><h3>{{r.ref}}: {{r.category}}</h3><span class="tag {{r.status}}">{{r.status}}</span><p>{{r.details}}</p><p class=muted>From {{r.who}}, {{r.created}}</p>{% if r.evidence %}<a href="/evidence/{{r.evidence}}">Download file</a>{% endif %}<form method=post>[csrf]<input type=hidden name=id value={{r.id}}><select name=status>{% for s in stats %}<option {{'selected' if s==r.status}}>{{s}}</option>{% endfor %}</select><select name=assigned><option value="">Select HR officer</option>{% for o in officers %}<option {{'selected' if o==r.assigned}}>{{o}}</option>{% endfor %}</select><textarea name=resolution placeholder="Resolution notes">{{r.resolution}}</textarea><button>Save case</button></form></div>{% else %}<p>No complaints to show.</p>{% endfor %}""",rows=rows,stats=CSTAT,officers=OFFICERS)


@app.route("/complaints/track")
@auth()
def track():
    if g.user["role"]=="admin":
        return redirect("/complaints")

    ref=request.args.get("ref","").strip().upper()

    rows=q("SELECT * FROM complaints WHERE ref=?",ref) if ref else []

    return page("""<style>.steps{display:flex;list-style:none;padding:0;gap:6px;margin:16px 0}.steps li{flex:1;border-top:6px solid currentColor;padding-top:6px;font-size:.85rem;opacity:.25}.steps li.done{opacity:1}.steps li.now{font-weight:700}</style>
    <div class=banner><h1>Track my complaints</h1><p>See where each case stands and what HR has said.</p></div>
    <p><a class=btn href=/complaints>New complaint</a></p>
    <form class="card narrow"><label>Reference number<input name=ref value="{{ref}}" placeholder="HRC-XXXXXXXXXXXX" required></label><button>Track</button>{% if ref %} <a href=/complaints/track>Clear</a>{% endif %}</form>
    {% for r in rows %}{% set at=stats.index(r.status) %}<div class=card><h3>{{r.ref}}: {{r.category}}</h3><p class=muted>Submitted {{r.created}}</p><span class="tag {{r.status}}">{{r.status}}</span>
    <ol class=steps>{% for s in stats %}<li class="{{'done' if loop.index0<=at}} {{'now' if loop.index0==at}}">{{s}}</li>{% endfor %}</ol>
    <p>{{r.details}}</p><p><b>HR officer:</b> {{r.assigned or 'Not assigned yet'}}<br><b>HR response:</b> {{r.resolution or 'No response yet'}}</p></div>
    {% else %}{% if ref %}<div class=card>No complaint matches that reference. Check the number and try again.</div>{% endif %}{% endfor %}""",rows=rows,ref=ref,stats=CSTAT)


@app.route("/evidence/<name>")
@auth("admin")
def evidence(name):
    return send_from_directory(UP,name,as_attachment=True)


@app.route("/training",methods=["GET","POST"])
@auth()
def training():
    admin=g.user["role"]=="admin"
    uid=g.user["id"]

    if request.method=="POST":
        act=need("act")

        if act in ("create","status","approve","reject") and not admin:
            abort(403)

        if act=="create":
            run("INSERT INTO trainings(title,category,description,trainer,starts,duration,location,seats,status) VALUES(?,?,?,?,?,?,?,?,'Registration Open')",need("title"),pick("category",TRAIN),need("description"),need("trainer"),need("starts").replace("T"," "),need("duration"),need("location"),max(1,request.form.get("seats",1,int)))

        elif act=="status":
            run("UPDATE trainings SET status=? WHERE id=?",pick("status",TSTAT),need("id"))

        elif act in ("approve","reject"):
            run("UPDATE registrations SET attended=? WHERE id=?",1 if act=="approve" else 2,need("id"))

        elif act=="join" and not admin:
            cur=run("INSERT OR IGNORE INTO registrations(training_id,user_id,created,phone,level,reason) SELECT id,?,?,?,?,? FROM trainings t WHERE id=? AND status='Registration Open' AND seats>(SELECT COUNT(*) FROM registrations WHERE training_id=t.id AND attended!=2)",uid,now(),need("phone")[:30],pick("level",LEVELS),need("reason")[:1000],need("id"))
            flash("Registration sent to HR for approval." if cur.rowcount else "Registration isn’t available.")
            return redirect("/training/"+str(request.form.get("id",0,int)))

        elif act=="cancel":
            run("DELETE FROM registrations WHERE training_id=? AND user_id=? AND attended!=2",need("id"),uid)
            flash("Registration cancelled.")
            return redirect("/training/"+str(request.form.get("id",0,int)))

        return redirect("/training")

    find="%"+request.args.get("q","")+"%"
    rows=q("SELECT t.*,(SELECT COUNT(*) FROM registrations WHERE training_id=t.id AND attended!=2) taken,(SELECT attended FROM registrations WHERE training_id=t.id AND user_id=?) mine FROM trainings t WHERE title LIKE ? OR category LIKE ? ORDER BY starts",uid,find,find)

    people=q("SELECT r.*,u.name,t.title FROM registrations r JOIN users u ON u.id=r.user_id JOIN trainings t ON t.id=r.training_id") if admin else []

    return page("""<div class=banner><h1>Training Sessions</h1><p>Pick a session to see its details and register.</p></div><form><input name=q placeholder="Search title or category" value="{{request.args.get('q','')}}"></form>
    {% if g.user.role=='admin' %}<details class=card><summary>+ Add a new training session</summary><form method=post>[csrf]<input type=hidden name=act value=create><input name=title placeholder=Title required><select name=category>{% for c in cats %}<option>{{c}}</option>{% endfor %}</select><textarea name=description placeholder=Description required></textarea><input name=trainer placeholder=Trainer required><input type=datetime-local name=starts required><input name=duration placeholder=Duration required><input name=location placeholder="Room or meeting link" required><input type=number min=1 name=seats placeholder=Seats required><button>Create session</button></form></details>{% endif %}
    <div class=grid>{% for t in rows %}<div class=card><span class=tag>{{t.status}}</span><h3><a href="/training/{{t.id}}">{{t.title}}</a></h3><p>{{t.description}}</p><p class=muted>{{t.category}}<br>{{t.trainer}}<br>{{t.starts}}, {{t.duration}}<br>{{t.location}}<br>{{t.taken}} of {{t.seats}} seats taken</p>
    {% if g.user.role=='admin' %}<form method=post>[csrf]<input type=hidden name=id value={{t.id}}><input type=hidden name=act value=status><select name=status>{% for s in stats %}<option {{'selected' if s==t.status}}>{{s}}</option>{% endfor %}</select><button>Update status</button></form>{% else %}<a class=btn href="/training/{{t.id}}">{{'View my registration' if t.mine is not none else 'View details and register'}}</a>{% endif %}</div>{% else %}<p>No sessions found.</p>{% endfor %}</div>
    {% if people %}<div class=card><h3>Registration requests</h3><div style=overflow-x:auto><table><tr><th>Employee<th>Course<th>Phone<th>Level<th>Reason<th>Status<th>Action</tr>{% for p in people %}<tr><td>{{p.name}}<td>{{p.title}}<td>{{p.phone or '-'}}<td>{{p.level or '-'}}<td>{{p.reason or '-'}}<td><span class="tag {{reg[p.attended]}}">{{reg[p.attended]}}</span><td>{% if p.attended==0 %}<form method=post>[csrf]<input type=hidden name=id value={{p.id}}><button name=act value=approve>Approve</button> <button name=act value=reject>Reject</button></form>{% endif %}</tr>{% endfor %}</table></div></div>{% endif %}""",rows=rows,people=people,cats=TRAIN,stats=TSTAT,reg=REG)


@app.route("/training/<int:tid>")
@auth()
def training_detail(tid):
    rows=q("SELECT t.*,(SELECT COUNT(*) FROM registrations WHERE training_id=t.id AND attended!=2) taken FROM trainings t WHERE id=?",tid)

    if not rows:
        abort(404)

    mine=q("SELECT * FROM registrations WHERE training_id=? AND user_id=?",tid,g.user["id"])

    return page("""<p><a href=/training>Back to all sessions</a></p><div class=banner><h1>{{t.title}}</h1><p>{{t.description}}</p></div>
    <div class=card><span class=tag>{{t.status}}</span><p><b>Category:</b> {{t.category}}<br><b>Trainer:</b> {{t.trainer}}<br><b>Starts:</b> {{t.starts}}<br><b>Duration:</b> {{t.duration}}<br><b>Location:</b> {{t.location}}<br><b>Seats left:</b> {{[t.seats-t.taken,0]|max}} of {{t.seats}}</p></div>
    {% if g.user.role=='admin' %}<p>Manage this session and its requests from the sessions page.</p>
    {% elif m %}<div class=card><h3>Your registration</h3><span class="tag {{reg[m.attended]}}">{{reg[m.attended]}}</span><p><b>Phone:</b> {{m.phone or '-'}}<br><b>Experience:</b> {{m.level or '-'}}<br><b>Reason:</b> {{m.reason or '-'}}</p>{% if m.attended!=2 %}<form method=post action=/training>[csrf]<input type=hidden name=id value={{t.id}}><button name=act value=cancel>Cancel registration</button></form>{% endif %}</div>
    {% elif t.status=='Registration Open' and t.taken<t.seats %}<form method=post action=/training class="card narrow">[csrf]<h2>Register for this course</h2><input type=hidden name=id value={{t.id}}><label>Full name<input value="{{g.user.name}}" readonly></label><label>Email<input value="{{g.user.email}}" readonly></label><label>Department<input value="{{g.user.department}}" readonly></label><label>Phone number<input type=tel name=phone maxlength=30 required></label><label>Experience level<select name=level>{% for l in levels %}<option>{{l}}</option>{% endfor %}</select></label><label>Why do you want to join?<textarea name=reason rows=4 maxlength=1000 required></textarea></label><button name=act value=join>Register</button></form>
    {% else %}<div class=card>{{'All seats are taken.' if t.status=='Registration Open' else 'Registration is closed for this session.'}}</div>{% endif %}""",t=rows[0],m=mine[0] if mine else None,reg=REG,levels=LEVELS)


@app.route("/nominators",methods=["GET","POST"])
@auth()
def nominators():
    admin=g.user["role"]=="admin"
    uid=g.user["id"]

    if request.method=="POST":
        if admin:
            run("UPDATE recognitions SET status=?,points=?,comment=? WHERE id=?",pick("status",NSTAT),min(1000,max(0,request.form.get("points",0,int))),request.form.get("comment",""),need("id"))
            flash("Nomination updated.")
        else:
            nominee=request.form.get("nominee",0,int)

            if nominee==uid or not q("SELECT 1 FROM users WHERE id=? AND role='employee'",nominee):
                abort(400)

            run("INSERT INTO recognitions(user_id,nominee_id,category,title,reason,achieved,created) VALUES(?,?,?,?,?,?,?)",uid,nominee,pick("category",AWARDS),need("title"),need("reason"),need("achieved"),now())
            flash("Nomination sent to HR.")

        return redirect("/nominators")

    sql="SELECT r.*,a.name nominator,b.name nominee,b.department FROM recognitions r JOIN users a ON a.id=r.user_id JOIN users b ON b.id=r.nominee_id "

    rows=q(sql+"ORDER BY r.id DESC") if admin else q(sql+"WHERE r.user_id=? OR (r.nominee_id=? AND r.status IN ('Approved','Awarded')) ORDER BY r.id DESC",uid,uid)

    wall=q(sql+"WHERE r.status IN ('Approved','Awarded') ORDER BY r.id DESC LIMIT 6")
    people=q("SELECT id,name,department FROM users WHERE role='employee' AND id!=? ORDER BY name",uid)

    return page("""<h1>Nominators</h1>{% if g.user.role!='admin' %}<form method=post class="card narrow">[csrf]<p class=muted>Nominator: {{g.user.name}}</p><label>Nominee<select name=nominee required>{% for p in people %}<option value={{p.id}}>{{p.name}}, {{p.department}}</option>{% endfor %}</select></label><label>Category<select name=category>{% for c in cats %}<option>{{c}}</option>{% endfor %}</select></label><label>Achievement title<input name=title required></label><label>Description and supporting evidence<textarea name=reason required></textarea></label><label>Achievement date<input type=date name=achieved required></label><button>Submit nomination</button></form>{% endif %}
    <h2>Recognition Wall</h2><div class=grid>{% for r in wall %}<div class=card><h3>★ {{r.nominee}}</h3>{{r.category or 'Recognition'}}<br>{{r.title}}</div>{% else %}<p>No approved achievements yet.</p>{% endfor %}</div><h2>Nominations</h2>
    {% for r in rows %}<div class=card><h3>{{r.title}}</h3><span class="tag {{r.status}}">{{r.status}}</span><p>{{r.nominator}} nominated {{r.nominee}} ({{r.points}} points)</p><p>{{r.reason}}</p><p class=muted>{{r.comment or ''}}</p>{% if g.user.role=='admin' %}<form method=post>[csrf]<input type=hidden name=id value={{r.id}}><select name=status>{% for s in stats %}<option {{'selected' if s==r.status}}>{{s}}</option>{% endfor %}</select><input type=number name=points min=0 max=1000 value={{r.points}}><input name=comment placeholder=Comment value="{{r.comment or ''}}"><button>Save decision</button></form>{% endif %}</div>{% else %}<p>No nominations yet.</p>{% endfor %}""",rows=rows,wall=wall,people=people,cats=AWARDS,stats=NSTAT)


@app.route("/employees")
@auth("admin")
def employees():
    return page("""<h1>Employees</h1><div class=card><input placeholder="Filter by name or department" oninput="for(const r of document.querySelectorAll('tbody tr'))r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())"><table><tbody>{% for r in rows %}<tr><td>{{r.name}}<td>{{r.email}}<td>{{r.department}}</tr>{% endfor %}</tbody></table></div>""",rows=q("SELECT * FROM users WHERE role='employee' ORDER BY name"))


@app.route("/feedback",methods=["GET","POST"])
@auth()
def feedback():
    admin=g.user["role"]=="admin"

    if request.method=="POST":
        if admin:
            abort(403)

        run("INSERT INTO feedback(user_id,reason,rating,problem,suggestion,last_day,created) VALUES(?,?,?,?,?,?,?)",g.user["id"],pick("reason",REASONS),int(pick("rating","12345")),need("problem")[:2000],request.form.get("suggestion","")[:2000],request.form.get("last_day",""),now())
        flash("Thank you. Your feedback has been sent to HR.")
        return redirect("/feedback")

    sql="SELECT f.*,u.name,u.department FROM feedback f JOIN users u ON u.id=f.user_id "

    rows=q(sql+"ORDER BY f.id DESC") if admin else q(sql+"WHERE f.user_id=? ORDER BY f.id DESC",g.user["id"])
    top=q("SELECT reason,COUNT(*) n FROM feedback GROUP BY reason ORDER BY n DESC") if admin else []

    return page("""<div class=banner><h1>Employee Feedback</h1><p>Leaving the company? Tell us why. Honest answers help us fix what is wrong.</p></div>
    {% if g.user.role!='admin' %}<form method=post class="card narrow">[csrf]<label>Main reason for leaving<select name=reason>{% for r in reasons %}<option>{{r}}</option>{% endfor %}</select></label><label>Rate your experience (1 poor, 5 excellent)<select name=rating>{% for i in range(1,6) %}<option {{'selected' if i==3}}>{{i}}</option>{% endfor %}</select></label><label>What problem did you face?<textarea name=problem rows=4 required></textarea></label><label>What should the company improve?<textarea name=suggestion rows=3></textarea></label><label>Expected last working day<input type=date name=last_day></label><p class=muted>HR can see your name with this feedback.</p><button>Send feedback</button></form>
    {% elif top %}<div class=card><h3>Why people are leaving</h3>{% for t in top %}<p>{{t.reason}} <b>({{t.n}})</b><span class=bar><i style="width:{{100*t.n//rows|length}}%"></i></span></p>{% endfor %}</div>{% endif %}
    {% for r in rows %}<div class=card><span class=tag>{{r.reason}}</span><h3>{{r.name}}, {{r.department}}</h3><p>{{r.problem}}</p>{% if r.suggestion %}<p><b>Suggestion:</b> {{r.suggestion}}</p>{% endif %}<p class=muted>Rating {{r.rating}}/5. Last day: {{r.last_day or 'not given'}}. Sent {{r.created}}</p></div>{% else %}<p>No feedback yet.</p>{% endfor %}""",rows=rows,top=top,reasons=REASONS)


init()

if __name__=="__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG")=="1")