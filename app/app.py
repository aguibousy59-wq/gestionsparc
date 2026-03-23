import sqlite3, io, os, random
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

app = Flask(__name__)
app.config['SECRET_KEY'] = 'gestimat-secret-2024'
DB_PATH = os.path.join(os.path.dirname(__file__), 'materiels.db')

CATEGORIES = ['Laptop','Desktop','Téléphone portable','Chargeur','Scanner','Imprimante',
    'Câble HDMI','Casque','Kit antivol','Sac','Clavier','Souris','Moniteur/Écran',
    'Webcam','Câble réseau','Hub USB','Disque dur externe','Clé USB','Routeur',
    'Switch réseau','Batterie de secours','Adaptateur','Autre']
ETATS   = ['Neuf','Bon état','Usagé','En panne','En maintenance','Réformé']
STATUTS = ['Disponible','Attribué','En réparation','Hors service','En stock']

# ─── BASE DE DONNÉES ─────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def q_all(sql, p=()):
    conn = get_db(); r = conn.execute(sql, p).fetchall(); conn.close(); return r

def q_one(sql, p=()):
    conn = get_db(); r = conn.execute(sql, p).fetchone(); conn.close(); return r

def q_exec(sql, p=()):
    conn = get_db(); cur = conn.execute(sql, p); conn.commit(); lid = cur.lastrowid; conn.close(); return lid

def init_db():
    conn = get_db(); c = conn.cursor()
    c.executescript('''
        CREATE TABLE IF NOT EXISTS admin(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            nom_complet TEXT,
            role TEXT DEFAULT 'admin',
            created_at TEXT DEFAULT(datetime('now')),
            last_login TEXT
        );
        CREATE TABLE IF NOT EXISTS employe(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nom TEXT NOT NULL, prenom TEXT NOT NULL,
            email TEXT, telephone TEXT, departement TEXT, poste TEXT,
            created_at TEXT DEFAULT(datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS materiel(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code_inventaire TEXT UNIQUE NOT NULL,
            categorie TEXT NOT NULL,
            marque TEXT, modele TEXT, numero_serie TEXT, description TEXT,
            etat TEXT DEFAULT 'Bon état',
            statut TEXT DEFAULT 'Disponible',
            date_acquisition TEXT, date_mise_service TEXT,
            valeur_achat REAL, fournisseur TEXT, garantie_fin TEXT, localisation TEXT,
            employe_id INTEGER REFERENCES employe(id) ON DELETE SET NULL,
            notes TEXT,
            created_at TEXT DEFAULT(datetime('now')),
            updated_at TEXT DEFAULT(datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS mouvement(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            materiel_id INTEGER NOT NULL REFERENCES materiel(id) ON DELETE CASCADE,
            type_mouvement TEXT,
            employe_source_id INTEGER, employe_dest_id INTEGER,
            date_mouvement TEXT DEFAULT(datetime('now')),
            motif TEXT, admin_id INTEGER
        );
    ''')
    if not c.execute("SELECT id FROM admin WHERE username='admin'").fetchone():
        c.execute("INSERT INTO admin(username,email,password_hash,nom_complet,role) VALUES(?,?,?,?,?)",
                  ('admin','admin@gestimat.com', generate_password_hash('Admin@2024'),
                   'Super Administrateur','superadmin'))
    conn.commit(); conn.close()

# ─── DÉCORATEURS ─────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def d(*a, **k):
        if 'admin_id' not in session:
            flash('Connexion requise.', 'warning')
            return redirect(url_for('login'))
        return f(*a, **k)
    return d

def superadmin_required(f):
    @wraps(f)
    def d(*a, **k):
        if 'admin_id' not in session:
            return redirect(url_for('login'))
        if session.get('admin_role') != 'superadmin':
            flash('Accès refusé.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*a, **k)
    return d

# ─── AUTH ─────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return redirect(url_for('dashboard') if 'admin_id' in session else url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'admin_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        u = request.form.get('username', '').strip()
        p = request.form.get('password', '')
        row = q_one("SELECT * FROM admin WHERE username=?", (u,))
        if row and check_password_hash(row['password_hash'], p):
            session['admin_id']   = row['id']
            session['admin_name'] = row['nom_complet'] or row['username']
            session['admin_role'] = row['role']
            q_exec("UPDATE admin SET last_login=datetime('now') WHERE id=?", (row['id'],))
            flash(f"Bienvenue, {session['admin_name']} !", 'success')
            return redirect(url_for('dashboard'))
        flash('Identifiants incorrects.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Déconnecté.', 'info')
    return redirect(url_for('login'))

# ─── PROFIL ───────────────────────────────────────────────────────────────────

@app.route('/profil', methods=['GET', 'POST'])
@login_required
def profil():
    admin = q_one("SELECT * FROM admin WHERE id=?", (session['admin_id'],))
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'update_info':
            q_exec("UPDATE admin SET nom_complet=?, email=? WHERE id=?",
                   (request.form.get('nom_complet'), request.form.get('email'), session['admin_id']))
            session['admin_name'] = request.form.get('nom_complet') or admin['username']
            flash('Profil mis à jour.', 'success')
        elif action == 'change_password':
            old_pwd = request.form.get('old_password')
            new_pwd = request.form.get('new_password')
            confirm = request.form.get('confirm_password')
            if not check_password_hash(admin['password_hash'], old_pwd):
                flash('Mot de passe actuel incorrect.', 'danger')
            elif new_pwd != confirm:
                flash('Les mots de passe ne correspondent pas.', 'danger')
            elif len(new_pwd) < 6:
                flash('Minimum 6 caractères requis.', 'danger')
            else:
                q_exec("UPDATE admin SET password_hash=? WHERE id=?",
                       (generate_password_hash(new_pwd), session['admin_id']))
                flash('Mot de passe modifié avec succès.', 'success')
        return redirect(url_for('profil'))
    return render_template('profil.html', admin=admin)

# ─── DASHBOARD ────────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    total  = q_one("SELECT COUNT(*) n FROM materiel")['n']
    dispo  = q_one("SELECT COUNT(*) n FROM materiel WHERE statut='Disponible'")['n']
    attrib = q_one("SELECT COUNT(*) n FROM materiel WHERE statut='Attribué'")['n']
    panne  = q_one("SELECT COUNT(*) n FROM materiel WHERE etat='En panne'")['n']
    nb_emp = q_one("SELECT COUNT(*) n FROM employe")['n']
    recents = q_all("""SELECT m.*, e.nom||' '||e.prenom emp_nom
                       FROM materiel m LEFT JOIN employe e ON m.employe_id=e.id
                       ORDER BY m.created_at DESC LIMIT 5""")
    mvts = q_all("""SELECT mv.*, m.code_inventaire
                    FROM mouvement mv JOIN materiel m ON mv.materiel_id=m.id
                    ORDER BY mv.date_mouvement DESC LIMIT 5""")
    return render_template('dashboard.html',
        total=total, disponibles=dispo, attribues=attrib,
        en_panne=panne, employes=nb_emp,
        recents=recents, derniers_mouvements=mvts)

@app.route('/api/stats')
@login_required
def api_stats():
    cats  = q_all("SELECT categorie, COUNT(*) n FROM materiel GROUP BY categorie")
    etats = q_all("SELECT etat, COUNT(*) n FROM materiel GROUP BY etat")
    return jsonify({
        'categories': [{'label': r['categorie'], 'count': r['n']} for r in cats],
        'etats':      [{'label': r['etat'],      'count': r['n']} for r in etats],
    })

# ─── MATÉRIELS ────────────────────────────────────────────────────────────────

@app.route('/materiels')
@login_required
def materiels():
    q      = request.args.get('q', '')
    cat_f  = request.args.get('categorie', '')
    sta_f  = request.args.get('statut', '')
    eta_f  = request.args.get('etat', '')
    page   = max(1, request.args.get('page', 1, type=int))
    per    = 15
    conds, params = ["1=1"], []
    if q:
        conds.append("(m.code_inventaire LIKE ? OR m.marque LIKE ? OR m.modele LIKE ? OR m.numero_serie LIKE ?)")
        params += [f'%{q}%'] * 4
    if cat_f: conds.append("m.categorie=?");  params.append(cat_f)
    if sta_f: conds.append("m.statut=?");     params.append(sta_f)
    if eta_f: conds.append("m.etat=?");       params.append(eta_f)
    wh = " AND ".join(conds)
    total_count = q_one(f"SELECT COUNT(*) n FROM materiel m WHERE {wh}", params)['n']
    total_pages = max(1, (total_count + per - 1) // per)
    page = min(page, total_pages)
    items = q_all(f"""SELECT m.*, e.nom||' '||e.prenom emp_nom, e.departement emp_dept
                      FROM materiel m LEFT JOIN employe e ON m.employe_id=e.id
                      WHERE {wh} ORDER BY m.created_at DESC LIMIT ? OFFSET ?""",
                  params + [per, (page - 1) * per])
    return render_template('materiels.html',
        materiels=items, total_count=total_count, page=page, total_pages=total_pages,
        categories=CATEGORIES, etats=ETATS, statuts=STATUTS,
        q=q, cat_filter=cat_f, statut_filter=sta_f, etat_filter=eta_f)

def gen_code(cat):
    last = q_one("SELECT id FROM materiel ORDER BY id DESC LIMIT 1")
    num  = (last['id'] + 1) if last else 1
    pfx  = ''.join(c for c in (cat or 'MAT')[:3].upper() if c.isalpha())[:3] or 'MAT'
    return f"{pfx}-{num:05d}"

@app.route('/materiels/ajouter', methods=['GET', 'POST'])
@login_required
def ajouter_materiel():
    if request.method == 'POST':
        code = request.form.get('code_inventaire', '').strip() or gen_code(request.form.get('categorie'))
        q_exec("""INSERT INTO materiel(code_inventaire,categorie,marque,modele,numero_serie,description,
                  etat,statut,date_acquisition,date_mise_service,valeur_achat,fournisseur,
                  garantie_fin,localisation,employe_id,notes)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            code,
            request.form.get('categorie'),
            request.form.get('marque') or None,
            request.form.get('modele') or None,
            request.form.get('numero_serie') or None,
            request.form.get('description') or None,
            request.form.get('etat', 'Bon état'),
            request.form.get('statut', 'Disponible'),
            request.form.get('date_acquisition') or None,
            request.form.get('date_mise_service') or None,
            float(request.form.get('valeur_achat') or 0) or None,
            request.form.get('fournisseur') or None,
            request.form.get('garantie_fin') or None,
            request.form.get('localisation') or None,
            int(request.form.get('employe_id')) if request.form.get('employe_id') else None,
            request.form.get('notes') or None,
        ))
        flash(f'Matériel {code} ajouté.', 'success')
        return redirect(url_for('materiels'))
    employes = q_all("SELECT id, nom||' '||prenom nom_complet, departement FROM employe ORDER BY nom")
    return render_template('ajouter_materiel.html',
        categories=CATEGORIES, etats=ETATS, statuts=STATUTS, employes=employes)

@app.route('/materiels/<int:id>/editer', methods=['GET', 'POST'])
@login_required
def editer_materiel(id):
    mat = q_one("SELECT * FROM materiel WHERE id=?", (id,))
    if not mat:
        flash('Introuvable.', 'danger'); return redirect(url_for('materiels'))
    if request.method == 'POST':
        old_emp = mat['employe_id']
        new_emp = int(request.form.get('employe_id')) if request.form.get('employe_id') else None
        q_exec("""UPDATE materiel SET categorie=?,marque=?,modele=?,numero_serie=?,description=?,
                  etat=?,statut=?,date_acquisition=?,date_mise_service=?,valeur_achat=?,
                  fournisseur=?,garantie_fin=?,localisation=?,employe_id=?,notes=?,
                  updated_at=datetime('now') WHERE id=?""", (
            request.form.get('categorie'),
            request.form.get('marque') or None,
            request.form.get('modele') or None,
            request.form.get('numero_serie') or None,
            request.form.get('description') or None,
            request.form.get('etat'),
            request.form.get('statut'),
            request.form.get('date_acquisition') or None,
            request.form.get('date_mise_service') or None,
            float(request.form.get('valeur_achat') or 0) or None,
            request.form.get('fournisseur') or None,
            request.form.get('garantie_fin') or None,
            request.form.get('localisation') or None,
            new_emp,
            request.form.get('notes') or None,
            id,
        ))
        if old_emp != new_emp:
            q_exec("""INSERT INTO mouvement(materiel_id,type_mouvement,employe_source_id,
                      employe_dest_id,motif,admin_id) VALUES(?,?,?,?,?,?)""",
                   (id, 'Attribution' if new_emp else 'Retour', old_emp, new_emp,
                    request.form.get('motif_mouvement') or 'Mise à jour', session['admin_id']))
        flash('Matériel mis à jour.', 'success')
        return redirect(url_for('detail_materiel', id=id))
    employes = q_all("SELECT id, nom||' '||prenom nom_complet, departement FROM employe ORDER BY nom")
    return render_template('editer_materiel.html',
        mat=mat, categories=CATEGORIES, etats=ETATS, statuts=STATUTS, employes=employes)

@app.route('/materiels/<int:id>')
@login_required
def detail_materiel(id):
    mat = q_one("""SELECT m.*, e.nom||' '||e.prenom emp_nom,
                   e.departement emp_dept, e.poste emp_poste, e.email emp_email
                   FROM materiel m LEFT JOIN employe e ON m.employe_id=e.id
                   WHERE m.id=?""", (id,))
    if not mat:
        return redirect(url_for('materiels'))
    mvts = q_all("SELECT * FROM mouvement WHERE materiel_id=? ORDER BY date_mouvement DESC", (id,))
    return render_template('detail_materiel.html', mat=mat, mouvements=mvts)

@app.route('/materiels/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_materiel(id):
    q_exec("DELETE FROM mouvement WHERE materiel_id=?", (id,))
    q_exec("DELETE FROM materiel WHERE id=?", (id,))
    flash('Matériel supprimé.', 'success')
    return redirect(url_for('materiels'))

# ─── EMPLOYÉS ─────────────────────────────────────────────────────────────────

@app.route('/employes')
@login_required
def employes():
    q    = request.args.get('q', '')
    base = "SELECT e.*, COUNT(m.id) nb_mat FROM employe e LEFT JOIN materiel m ON e.id=m.employe_id"
    if q:
        items = q_all(base + " WHERE e.nom LIKE ? OR e.prenom LIKE ? OR e.email LIKE ? OR e.departement LIKE ? GROUP BY e.id ORDER BY e.nom",
                      [f'%{q}%'] * 4)
    else:
        items = q_all(base + " GROUP BY e.id ORDER BY e.nom")
    return render_template('employes.html', employes=items, q=q)

@app.route('/employes/ajouter', methods=['GET', 'POST'])
@login_required
def ajouter_employe():
    if request.method == 'POST':
        q_exec("INSERT INTO employe(nom,prenom,email,telephone,departement,poste) VALUES(?,?,?,?,?,?)",
               (request.form['nom'], request.form['prenom'],
                request.form.get('email') or None,
                request.form.get('telephone') or None,
                request.form.get('departement') or None,
                request.form.get('poste') or None))
        flash('Employé ajouté.', 'success')
        return redirect(url_for('employes'))
    return render_template('ajouter_employe.html')

@app.route('/employes/<int:id>/supprimer', methods=['POST'])
@login_required
def supprimer_employe(id):
    q_exec("UPDATE materiel SET employe_id=NULL WHERE employe_id=?", (id,))
    q_exec("DELETE FROM employe WHERE id=?", (id,))
    flash('Employé supprimé.', 'success')
    return redirect(url_for('employes'))

# ─── ADMINS ───────────────────────────────────────────────────────────────────

@app.route('/admins')
@superadmin_required
def admins():
    return render_template('admins.html', admins=q_all("SELECT * FROM admin ORDER BY created_at"))

@app.route('/admins/ajouter', methods=['GET', 'POST'])
@superadmin_required
def ajouter_admin():
    if request.method == 'POST':
        q_exec("INSERT INTO admin(username,email,password_hash,nom_complet,role) VALUES(?,?,?,?,?)",
               (request.form['username'], request.form['email'],
                generate_password_hash(request.form['password']),
                request.form.get('nom_complet') or None,
                request.form.get('role', 'admin')))
        flash('Administrateur créé.', 'success')
        return redirect(url_for('admins'))
    return render_template('ajouter_admin.html')

@app.route('/admins/<int:id>/supprimer', methods=['POST'])
@superadmin_required
def supprimer_admin(id):
    if id == session['admin_id']:
        flash('Impossible de vous supprimer.', 'danger')
    else:
        q_exec("DELETE FROM admin WHERE id=?", (id,))
        flash('Supprimé.', 'success')
    return redirect(url_for('admins'))

# ─── DONNÉES DE DÉMONSTRATION ─────────────────────────────────────────────────

@app.route('/demo/seed', methods=['POST'])
@superadmin_required
def seed_demo():
    marques = {
        'Laptop':            [('Dell','Latitude 5420'),('HP','EliteBook 840'),('Lenovo','ThinkPad T14'),('Apple','MacBook Pro 14')],
        'Desktop':           [('Dell','OptiPlex 7090'),('HP','ProDesk 600'),('Lenovo','ThinkCentre M90')],
        'Téléphone portable':[('Samsung','Galaxy S23'),('Apple','iPhone 14 Pro'),('Huawei','P50')],
        'Imprimante':        [('HP','LaserJet Pro M404'),('Canon','imageCLASS MF445'),('Brother','HL-L2350DW')],
        'Scanner':           [('Fujitsu','fi-7160'),('HP','ScanJet Pro 2000')],
        'Moniteur/Écran':    [('Dell','U2722D 27"'),('LG','27UK850'),('Samsung','S27A800NMU')],
        'Chargeur':          [('Dell','65W USB-C'),('HP','90W'),('Apple','96W USB-C')],
        'Casque':            [('Jabra','Evolve2 40'),('Sony','WH-1000XM5'),('Logitech','H600')],
        'Clavier':           [('Logitech','MX Keys'),('Dell','KB216'),('Apple','Magic Keyboard')],
        'Souris':            [('Logitech','MX Master 3'),('Dell','MS3220'),('Microsoft','Arc Mouse')],
        'Câble HDMI':        [('Belkin','HDMI 2.0 2m'),('Amazon Basics','HDMI 4K')],
        'Hub USB':           [('Anker','7-Port USB Hub'),('Belkin','USB-C Hub 7-in-1')],
        'Clé USB':           [('SanDisk','Ultra 64GB'),('Kingston','DataTraveler 32GB')],
        'Disque dur externe':[('Seagate','Backup Plus 1TB'),('WD','My Passport 2TB')],
        'Sac':               [('Targus','CityGear 15.6"'),('Samsonite','Pro-DLX')],
        'Kit antivol':       [('Kensington','MicroSaver'),('Targus','ASP66GLX')],
    }
    depts = ['Direction Générale','Finance & Comptabilité','Ressources Humaines',
             'Informatique & SI','Commercial','Marketing','Logistique','Juridique']
    postes = ['Directeur','Chef de service','Responsable','Analyste','Technicien','Assistant','Ingénieur']
    localisations = ['Bureau 101','Bureau 102','Bureau 201','Salle serveur',
                     'Open Space A','Open Space B','Salle de réunion','Dépôt']

    emp_ids = []
    noms = [('DIALLO','Mamadou'),('FALL','Fatou'),('NDIAYE','Ibrahima'),('SOW','Aissatou'),
            ('KANE','Cheikh'),('MBAYE','Mariama'),('GUEYE','Ousmane'),('TRAORE','Kadiatou'),
            ('BALDE','Moussa'),('SY','Aminata'),('TOURE','Lamine'),('BADJI','Rokhaya')]
    for nom, prenom in noms:
        existing = q_one("SELECT id FROM employe WHERE nom=? AND prenom=?", (nom, prenom))
        if not existing:
            eid = q_exec("INSERT INTO employe(nom,prenom,email,telephone,departement,poste) VALUES(?,?,?,?,?,?)",
                         (nom, prenom,
                          f"{prenom.lower()}.{nom.lower()}@entreprise.sn",
                          f"+221 7{random.randint(0,9)} {random.randint(100,999)} {random.randint(10,99)} {random.randint(10,99)}",
                          random.choice(depts), random.choice(postes)))
            emp_ids.append(eid)
        else:
            emp_ids.append(existing['id'])

    count = 0
    for cat, modeles in marques.items():
        for _ in range(random.randint(3, 6)):
            marque, modele = random.choice(modeles)
            last = q_one("SELECT id FROM materiel ORDER BY id DESC LIMIT 1")
            num  = (last['id'] + 1) if last else 1
            pfx  = ''.join(c for c in cat[:3].upper() if c.isalpha())[:3]
            code = f"{pfx}-{num:05d}"
            etat   = random.choices(ETATS,   weights=[10, 50, 20, 8, 8, 4])[0]
            statut = random.choices(STATUTS, weights=[30, 45, 10, 5, 10])[0]
            emp_id = random.choice(emp_ids + [None, None]) if statut == 'Attribué' else None
            annee  = random.randint(2020, 2024)
            q_exec("""INSERT OR IGNORE INTO materiel(code_inventaire,categorie,marque,modele,etat,statut,
                      date_acquisition,valeur_achat,fournisseur,localisation,employe_id)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                   (code, cat, marque, modele, etat, statut,
                    f"{annee}-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
                    random.choice([150000,250000,500000,750000,1000000,1500000,2000000,3000000]),
                    random.choice(['Informatique Pro','TechShop Dakar','IT Solutions SN','Matinfo']),
                    random.choice(localisations), emp_id))
            count += 1

    flash(f'✅ {count} matériels et {len(emp_ids)} employés de démo insérés.', 'success')
    return redirect(url_for('dashboard'))

# ─── EXPORTS EXCEL ────────────────────────────────────────────────────────────

def _hdr(ws, row, n):
    for col in range(1, n + 1):
        c = ws.cell(row=row, column=col)
        c.fill      = PatternFill("solid", fgColor="1a3a5c")
        c.font      = Font(bold=True, color="FFFFFF", size=10)
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[row].height = 22

def _drow(ws, row, n, even=False):
    for col in range(1, n + 1):
        c = ws.cell(row=row, column=col)
        c.fill      = PatternFill("solid", fgColor="EBF3FB" if even else "FFFFFF")
        c.alignment = Alignment(vertical='center', wrap_text=True)
    ws.row_dimensions[row].height = 16

def _title(ws, txt, n):
    ws.merge_cells(f'A1:{get_column_letter(n)}1')
    c = ws['A1']; c.value = txt
    c.font      = Font(bold=True, size=13, color="1a3a5c")
    c.alignment = Alignment(horizontal='center', vertical='center')
    c.fill      = PatternFill("solid", fgColor="D6E8F7")
    ws.row_dimensions[1].height = 30

@app.route('/export/materiels')
@login_required
def export_materiels():
    conds, params = ["1=1"], []
    for k, col in [('categorie','m.categorie'),('statut','m.statut'),('etat','m.etat')]:
        v = request.args.get(k, '')
        if v: conds.append(f"{col}=?"); params.append(v)
    wh = " AND ".join(conds)
    items = q_all(f"""SELECT m.*, e.nom||' '||e.prenom emp_nom, e.departement emp_dept
                      FROM materiel m LEFT JOIN employe e ON m.employe_id=e.id
                      WHERE {wh} ORDER BY m.categorie, m.code_inventaire""", params)
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Inventaire"
    hdrs = ['Code','Catégorie','Marque','Modèle','N° Série','État','Statut','Localisation',
            'Affecté à','Département','Acquisition','Mise en service','Valeur FCFA',
            'Fournisseur','Fin Garantie','Notes']
    _title(ws, f"INVENTAIRE MATÉRIELS — {datetime.now().strftime('%d/%m/%Y')}", len(hdrs))
    ws.append(hdrs); _hdr(ws, 2, len(hdrs))
    sc = {'Attribué':'C8E6C9','Disponible':'B3E5FC','En réparation':'FFF9C4','Hors service':'FFCDD2'}
    for i, m in enumerate(items, 3):
        ws.append([m['code_inventaire'],m['categorie'],m['marque'] or '',m['modele'] or '',
                   m['numero_serie'] or '',m['etat'],m['statut'],m['localisation'] or '',
                   m['emp_nom'] or '',m['emp_dept'] or '',m['date_acquisition'] or '',
                   m['date_mise_service'] or '',m['valeur_achat'] or '',m['fournisseur'] or '',
                   m['garantie_fin'] or '',m['notes'] or ''])
        _drow(ws, i, len(hdrs), even=(i % 2 == 0))
        if m['statut'] in sc:
            ws.cell(row=i, column=7).fill = PatternFill("solid", fgColor=sc[m['statut']])
    for i, w in enumerate([14,18,13,15,16,11,13,14,20,16,12,13,13,15,12,22], 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws2 = wb.create_sheet("Par catégorie")
    h2  = ['Catégorie','Total','Disponibles','Attribués','En panne']
    _title(ws2, "RÉSUMÉ PAR CATÉGORIE", len(h2)); ws2.append(h2); _hdr(ws2, 2, len(h2))
    for j, s in enumerate(q_all("""SELECT categorie,COUNT(*) total,
            SUM(CASE WHEN statut='Disponible' THEN 1 ELSE 0 END) dispo,
            SUM(CASE WHEN statut='Attribué'   THEN 1 ELSE 0 END) attr,
            SUM(CASE WHEN etat='En panne'     THEN 1 ELSE 0 END) panne
            FROM materiel GROUP BY categorie ORDER BY total DESC"""), 3):
        ws2.append([s['categorie'],s['total'],s['dispo'] or 0,s['attr'] or 0,s['panne'] or 0])
        _drow(ws2, j, len(h2), even=(j % 2 == 0))
    for col, w in zip('ABCDE', [22, 8, 12, 10, 10]):
        ws2.column_dimensions[col].width = w

    ws3 = wb.create_sheet("Par employé")
    h3  = ['Employé','Département','Poste','Catégorie','Marque/Modèle','Code','État','Statut']
    _title(ws3, "MATÉRIELS PAR EMPLOYÉ", len(h3)); ws3.append(h3); _hdr(ws3, 2, len(h3))
    for k, r in enumerate(q_all("""SELECT e.nom||' '||e.prenom emp, e.departement, e.poste,
            m.categorie, m.marque, m.modele, m.code_inventaire, m.etat, m.statut
            FROM employe e JOIN materiel m ON m.employe_id=e.id
            ORDER BY e.nom, m.categorie"""), 3):
        ws3.append([r['emp'],r['departement'] or '',r['poste'] or '',r['categorie'],
                    f"{r['marque'] or ''} {r['modele'] or ''}".strip(),
                    r['code_inventaire'],r['etat'],r['statut']])
        _drow(ws3, k, len(h3), even=(k % 2 == 0))
    for i, w in enumerate([22,18,18,16,22,14,12,12], 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    out = io.BytesIO(); wb.save(out); out.seek(0)
    return send_file(out, as_attachment=True,
                     download_name=f"inventaire_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/export/employes')
@login_required
def export_employes():
    items = q_all("""SELECT e.*, COUNT(m.id) nb_mat FROM employe e
                     LEFT JOIN materiel m ON e.id=m.employe_id
                     GROUP BY e.id ORDER BY e.nom""")
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Employés"
    hdrs = ['Nom','Prénom','Email','Téléphone','Département','Poste','Nb Matériels']
    _title(ws, f"LISTE DES EMPLOYÉS — {datetime.now().strftime('%d/%m/%Y')}", len(hdrs))
    ws.append(hdrs); _hdr(ws, 2, len(hdrs))
    for i, e in enumerate(items, 3):
        ws.append([e['nom'],e['prenom'],e['email'] or '',e['telephone'] or '',
                   e['departement'] or '',e['poste'] or '',e['nb_mat']])
        _drow(ws, i, len(hdrs), even=(i % 2 == 0))
    for col, w in zip('ABCDEFG', [18,18,24,14,18,18,12]):
        ws.column_dimensions[col].width = w
    out = io.BytesIO(); wb.save(out); out.seek(0)
    return send_file(out, as_attachment=True,
                     download_name=f"employes_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# ─── LANCEMENT ────────────────────────────────────────────────────────────────
# IMPORTANT : app.run() doit toujours être EN DERNIER

if __name__ == '__main__':
    init_db()
    print("🚀 GestiMat lancé sur http://localhost:5000")
    print("   Login : admin / Admin@2024")
    app.run(debug=True, port=5000)