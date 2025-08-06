import os
import psycopg2
from flask import Flask, request, jsonify, render_template, send_file, session, redirect, url_for, flash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import json

app = Flask(__name__)

# --- Configuration de l'application Flask ---
app.secret_key = 'votre_cle_secrete_tres_securisee_et_aleatoire' # REMPLACEZ PAR UNE VRAIE CLÉ SECRÈTE

# --- Configuration de la base de données PostgreSQL ---
DB_HOST = "localhost"
DB_NAME = "DASH"  # Remplacez par le nom de votre base de données
DB_USER = "postgres"  # Remplacez par votre utilisateur
DB_PASS = "rootroot"  # Remplacez par votre mot de passe

# Nouveaux noms de tables
DB_TABLE_FILES = "laDATA"
DB_TABLE_USERS = "utilisateurs"
DB_TABLE_WIDGETS = "widgets"
DB_TABLE_GEOJSON_FILES = "geojson_files"
DB_TABLE_WIDGET_CONFIGS = "widget_configurations"

def get_db_connection():
    conn = psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASS
    )
    return conn

# --- Décorateur pour les routes nécessitant une connexion ---
def login_required(view):
    def wrapped_view(**kwargs):
        if 'user_id' not in session:
            flash('Vous devez être connecté pour accéder à cette page.', 'danger')
            return redirect(url_for('show_login'))
        return view(**kwargs)
    wrapped_view.__name__ = view.__name__
    return wrapped_view

# --- Routes d'authentification ---

@app.route('/login', methods=['GET', 'POST'])
def show_login():
    if 'user_id' in session:
        return redirect(url_for('index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        cur = conn.cursor()
        
        try:
            cur.execute(f"SELECT id, nom_utilisateur, mot_de_passe_hache, role FROM {DB_TABLE_USERS} WHERE nom_utilisateur = %s", (username,))
            user_data = cur.fetchone()
            
            if user_data:
                user_id, db_username, hashed_password, role = user_data
                if check_password_hash(hashed_password, password):
                    session['user_id'] = user_id
                    session['username'] = db_username
                    session['role'] = role
                    # Initialiser le client actif pour les admins
                    if role == 'admin':
                        session['active_client_id'] = None # Aucun client sélectionné par défaut
                        session['active_client_name'] = None
                    flash(f'Bienvenue, {db_username}!', 'success')
                    return redirect(url_for('index'))
                else:
                    flash('Nom d\'utilisateur ou mot de passe incorrect.', 'danger')
            else:
                flash('Nom d\'utilisateur ou mot de passe incorrect.', 'danger')
        except psycopg2.Error as e:
            flash(f'Erreur de base de données lors de la connexion: {e}', 'danger')
            print(f"Erreur DB: {e}")
        finally:
            cur.close()
            conn.close()
            
    return render_template('login.html')

@app.route('/register', methods=['POST'])
def register_user():
    username = request.form['username']
    password = request.form['password']
    confirm_password = request.form['confirm_password']
    role = request.form['role']

    if not username or not password or not confirm_password:
        flash('Tous les champs sont requis.', 'warning')
        return redirect(url_for('show_login'))

    if password != confirm_password:
        flash('Les mots de passe ne correspondent pas.', 'warning')
        return redirect(url_for('show_login'))

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(f"SELECT id FROM {DB_TABLE_USERS} WHERE nom_utilisateur = %s", (username,))
        if cur.fetchone():
            flash('Ce nom d\'utilisateur existe déjà.', 'warning')
            return redirect(url_for('show_login'))

        hashed_password = generate_password_hash(password)

        cur.execute(f"INSERT INTO {DB_TABLE_USERS} (nom_utilisateur, mot_de_passe_hache, role) VALUES (%s, %s, %s)",
                    (username, hashed_password, role))
        conn.commit()
        flash(f'Compte {username} créé avec succès ! Vous pouvez maintenant vous connecter.', 'success')
        return redirect(url_for('show_login'))

    except psycopg2.Error as e:
        conn.rollback()
        flash(f'Erreur lors de la création du compte : {e}', 'danger')
        print(f"Erreur DB lors de l'inscription: {e}")
    finally:
        cur.close()
        conn.close()
    
    return redirect(url_for('show_login'))

@app.route('/logout')
@login_required
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('role', None)
    session.pop('active_client_id', None) # Supprimer le client actif à la déconnexion
    session.pop('active_client_name', None)
    flash('Vous avez été déconnecté.', 'info')
    return redirect(url_for('show_login'))

# --- Route pour récupérer les infos utilisateur (pour la navbar JS) ---
@app.route('/get_user_info', methods=['GET'])
def get_user_info():
    if 'username' in session and 'role' in session:
        return jsonify({
            'logged_in': True,
            'username': session['username'],
            'role': session['role'],
            'active_client_id': session.get('active_client_id'),
            'active_client_name': session.get('active_client_name')
        })
    return jsonify({'logged_in': False})

# --- Nouvelle route pour lister les clients (pour les admins) ---
@app.route('/api/clients', methods=['GET'])
@login_required
def list_clients():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé.'}), 403

    conn = get_db_connection()
    cur = conn.cursor()
    clients_list = []
    try:
        cur.execute(f"SELECT id, nom_utilisateur FROM {DB_TABLE_USERS} WHERE role = 'client' ORDER BY nom_utilisateur;")
        clients = cur.fetchall()
        for client_id, client_name in clients:
            clients_list.append({'id': client_id, 'name': client_name})
        return jsonify(clients_list), 200
    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des clients: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des clients : {e}'}), 500
    finally:
        cur.close()
        conn.close()

# --- Nouvelle route pour définir le client actif (pour les admins) ---
@app.route('/set_active_client/<int:client_id>', methods=['POST'])
@login_required
def set_active_client(client_id):
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé.'}), 403

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Vérifier si le client existe et a le rôle 'client'
        cur.execute(f"SELECT nom_utilisateur FROM {DB_TABLE_USERS} WHERE id = %s AND role = 'client';", (client_id,))
        client_name_data = cur.fetchone()
        if client_name_data:
            session['active_client_id'] = client_id
            session['active_client_name'] = client_name_data[0]
            return jsonify({'message': f'Client actif défini sur {client_name_data[0]}', 'active_client_id': client_id, 'active_client_name': client_name_data[0]}), 200
        else:
            session['active_client_id'] = None
            session['active_client_name'] = None
            return jsonify({'error': 'Client non trouvé ou n\'est pas un client valide.'}), 404
    except psycopg2.Error as e:
        print(f"Erreur DB lors de la définition du client actif: {e}")
        return jsonify({'error': f'Erreur lors de la définition du client actif : {e}'}), 500
    finally:
        cur.close()
        conn.close()

# --- Routes pour les fichiers CSV ---

@app.route('/')
@login_required
def index():
    return render_template('tables.html')

@app.route('/upload_file', methods=['POST'])
@login_required
def upload_file():
    if 'csvFile' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    file = request.files['csvFile']

    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    if file:
        filename = secure_filename(file.filename)
        file_content = file.read()
        conn = get_db_connection()
        cur = conn.cursor()

        # Déterminer le client_id à associer au fichier
        target_client_id = session.get('user_id') # Par défaut, l'ID de l'utilisateur connecté
        if session.get('role') == 'admin' and session.get('active_client_id'):
            target_client_id = session['active_client_id'] # Si admin et client actif sélectionné

        try:
            cur.execute(f"INSERT INTO {DB_TABLE_FILES} (nom_du_fichier, contenu_du_fichier, uploaded_by_user_id) VALUES (%s, %s, %s)",
                        (filename, psycopg2.Binary(file_content), target_client_id))
            conn.commit()
            return jsonify({'message': f'Fichier {filename} stocké avec succès!'}), 200
        except psycopg2.Error as e:
            conn.rollback()
            return jsonify({'error': f'Erreur lors du stockage des données : {e}'}), 500
        finally:
            cur.close()
            conn.close()

    return jsonify({'error': 'Une erreur est survenue lors de l\'upload du fichier.'}), 500

@app.route('/files', methods=['GET'])
@login_required
def list_files():
    conn = get_db_connection()
    cur = conn.cursor()
    files_list = []

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    try:
        if user_role == 'admin' and active_client_id:
            # Admin voit les fichiers du client sélectionné
            cur.execute(f"SELECT id, nom_du_fichier, date_upload FROM {DB_TABLE_FILES} WHERE uploaded_by_user_id = %s ORDER BY date_upload DESC;", (active_client_id,))
        elif user_role == 'admin':
            # Admin voit tous les fichiers si aucun client actif sélectionné
            cur.execute(f"SELECT f.id, f.nom_du_fichier, f.date_upload, u.nom_utilisateur FROM {DB_TABLE_FILES} f JOIN {DB_TABLE_USERS} u ON f.uploaded_by_user_id = u.id ORDER BY f.date_upload DESC;")
            for file_id, file_name, date_upload, uploader_name in cur.fetchall():
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S'),
                    'uploader': uploader_name
                })
            return jsonify(files_list), 200
        else:
            # Client voit ses propres fichiers
            cur.execute(f"SELECT id, nom_du_fichier, date_upload FROM {DB_TABLE_FILES} WHERE uploaded_by_user_id = %s ORDER BY date_upload DESC;", (user_id,))
        
        # Pour les cas où la requête est filtrée par uploaded_by_user_id
        if user_role != 'admin' or active_client_id:
            for file_id, file_name, date_upload in cur.fetchall():
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S')
                })
        return jsonify(files_list), 200
    except psycopg2.Error as e:
        return jsonify({'error': f'Erreur lors de la récupération des fichiers : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/download_file/<int:file_id>', methods=['GET'])
@login_required
def download_file(file_id):
    conn = get_db_connection()
    cur = conn.cursor()

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    try:
        # Vérifier les permissions de téléchargement
        if user_role == 'admin' and active_client_id:
            cur.execute(f"SELECT nom_du_fichier, contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (file_id, active_client_id))
        elif user_role == 'admin':
            cur.execute(f"SELECT nom_du_fichier, contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s;", (file_id,))
        else:
            cur.execute(f"SELECT nom_du_fichier, contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (file_id, user_id))

        file_data = cur.fetchone()

        if file_data:
            filename, content = file_data
            temp_filepath = os.path.join(app.root_path, 'temp_downloads', filename)
            os.makedirs(os.path.dirname(temp_filepath), exist_ok=True)
            with open(temp_filepath, 'wb') as f:
                f.write(content)
            
            return send_file(
                temp_filepath,
                as_attachment=True,
                download_name=filename,
                mimetype='application/octet-stream'
            )
        else:
            return jsonify({'error': 'Fichier non trouvé ou accès non autorisé'}), 404
    except psycopg2.Error as e:
        print(f"Erreur DB lors du téléchargement : {e}")
        return jsonify({'error': f'Erreur lors du téléchargement : {e}'}), 500
    finally:
        cur.close()
        conn.close()

# --- Routes pour les Widgets ---

@app.route('/widgets', methods=['GET'])
@login_required
def show_widgets_page():
    """Affiche la page de gestion des widgets."""
    return render_template('widgets.html')

@app.route('/api/widgets', methods=['POST'])
@login_required
def create_widget():
    """Crée un nouveau widget dans la base de données."""
    data = request.json
    widget_type = data.get('widget_type')
    widget_name = data.get('widget_name')
    description = data.get('description')
    csv_file_id = data.get('csv_file_id')
    geojson_file_id = data.get('geojson_file_id')
    config_data = data.get('config_data')

    if not all([widget_type, widget_name, config_data]):
        return jsonify({'error': 'Type de widget, nom et configuration sont requis.'}), 400

    target_client_id = session.get('user_id') # Par défaut, l'ID de l'utilisateur connecté
    if session.get('role') == 'admin' and session.get('active_client_id'):
        target_client_id = session['active_client_id'] # Si admin et client actif sélectionné

    if not target_client_id:
        return jsonify({'error': 'Impossible de déterminer le client pour le widget.'}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"INSERT INTO {DB_TABLE_WIDGETS} (client_id, widget_type, widget_name, description, csv_file_id, geojson_file_id) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id;",
            (target_client_id, widget_type, widget_name, description, csv_file_id, geojson_file_id)
        )
        widget_id = cur.fetchone()[0]

        cur.execute(
            f"INSERT INTO {DB_TABLE_WIDGET_CONFIGS} (widget_id, config_data) VALUES (%s, %s);",
            (widget_id, json.dumps(config_data))
        )
        conn.commit()
        return jsonify({'message': 'Widget créé avec succès!', 'widget_id': widget_id}), 201
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Erreur DB lors de la création du widget: {e}")
        return jsonify({'error': f'Erreur lors de la création du widget : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/widgets', methods=['GET'])
@login_required
def get_widgets():
    """Récupère la liste des widgets pour l'utilisateur connecté ou le client actif."""
    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    conn = get_db_connection()
    cur = conn.cursor()
    widgets_list = []

    try:
        if user_role == 'admin' and active_client_id:
            # Admin voit les widgets du client sélectionné
            cur.execute(f"""
                SELECT w.id, w.widget_type, w.widget_name, w.description, w.created_at, u.nom_utilisateur as client_name, wc.config_data
                FROM {DB_TABLE_WIDGETS} w
                JOIN {DB_TABLE_USERS} u ON w.client_id = u.id
                LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
                WHERE w.client_id = %s
                ORDER BY w.created_at DESC;
            """, (active_client_id,))
        elif user_role == 'admin':
            # Admin voit tous les widgets si aucun client actif sélectionné
            cur.execute(f"""
                SELECT w.id, w.widget_type, w.widget_name, w.description, w.created_at, u.nom_utilisateur as client_name, wc.config_data
                FROM {DB_TABLE_WIDGETS} w
                JOIN {DB_TABLE_USERS} u ON w.client_id = u.id
                LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
                ORDER BY w.created_at DESC;
            """)
        else:
            # Client voit ses propres widgets
            cur.execute(f"""
                SELECT w.id, w.widget_type, w.widget_name, w.description, w.created_at, u.nom_utilisateur as client_name, wc.config_data
                FROM {DB_TABLE_WIDGETS} w
                JOIN {DB_TABLE_USERS} u ON w.client_id = u.id
                LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
                WHERE w.client_id = %s
                ORDER BY w.created_at DESC;
            """, (user_id,))
        
        widgets = cur.fetchall()
        for widget_id, widget_type, widget_name, description, created_at, client_name, config_data in widgets:
            widgets_list.append({
                'id': widget_id,
                'type': widget_type,
                'name': widget_name,
                'description': description,
                'created_at': created_at.strftime('%Y-%m-%d %H:%M:%S'),
                'client_name': client_name,
                'config': config_data
            })
        return jsonify(widgets_list), 200
    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des widgets: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des widgets : {e}'}), 500
    finally:
        cur.close()
        conn.close()

# --- Routes pour les fichiers GeoJSON ---

@app.route('/api/geojson/upload', methods=['POST'])
@login_required
def upload_geojson_file():
    """Upload un fichier GeoJSON dans la base de données."""
    if 'geojsonFile' not in request.files:
        return jsonify({'error': 'Aucun fichier GeoJSON fourni.'}), 400

    file = request.files['geojsonFile']
    if file.filename == '':
        return jsonify({'error': 'Nom de fichier GeoJSON vide.'}), 400

    if not file.filename.lower().endswith(('.geojson', '.json')):
        return jsonify({'error': 'Seuls les fichiers .geojson ou .json sont acceptés.'}), 400

    filename = secure_filename(file.filename)
    file_content = file.read()
    
    target_user_id = session.get('user_id')
    if session.get('role') == 'admin' and session.get('active_client_id'):
        target_user_id = session['active_client_id']

    if not target_user_id:
        return jsonify({'error': 'Impossible de déterminer l\'utilisateur pour le fichier GeoJSON.'}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"INSERT INTO {DB_TABLE_GEOJSON_FILES} (file_name, file_content, uploaded_by_user_id) VALUES (%s, %s, %s) RETURNING id;",
            (filename, psycopg2.Binary(file_content), target_user_id)
        )
        geojson_id = cur.fetchone()[0]
        conn.commit()
        return jsonify({'message': f'Fichier GeoJSON "{filename}" uploadé avec succès!', 'id': geojson_id}), 201
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Erreur DB lors de l'upload GeoJSON: {e}")
        return jsonify({'error': f'Erreur lors de l\'upload du fichier GeoJSON : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/geojson/list', methods=['GET'])
@login_required
def list_geojson_files():
    """Liste les fichiers GeoJSON disponibles pour l'utilisateur connecté ou le client actif."""
    conn = get_db_connection()
    cur = conn.cursor()
    geojson_files_list = []

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    try:
        if user_role == 'admin' and active_client_id:
            cur.execute(f"SELECT id, file_name, uploaded_at FROM {DB_TABLE_GEOJSON_FILES} WHERE uploaded_by_user_id = %s ORDER BY uploaded_at DESC;", (active_client_id,))
        elif user_role == 'admin':
            cur.execute(f"SELECT gf.id, gf.file_name, gf.uploaded_at, u.nom_utilisateur FROM {DB_TABLE_GEOJSON_FILES} gf JOIN {DB_TABLE_USERS} u ON gf.uploaded_by_user_id = u.id ORDER BY gf.uploaded_at DESC;")
            for file_id, file_name, uploaded_at, uploader_name in cur.fetchall():
                geojson_files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'uploaded_at': uploaded_at.strftime('%Y-%m-%d %H:%M:%S'),
                    'uploader': uploader_name
                })
            return jsonify(geojson_files_list), 200
        else:
            cur.execute(f"SELECT id, file_name, uploaded_at FROM {DB_TABLE_GEOJSON_FILES} WHERE uploaded_by_user_id = %s ORDER BY uploaded_at DESC;", (user_id,))
        
        if user_role != 'admin' or active_client_id:
            for file_id, file_name, uploaded_at in cur.fetchall():
                geojson_files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'uploaded_at': uploaded_at.strftime('%Y-%m-%d %H:%M:%S')
                })
        return jsonify(geojson_files_list), 200
    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des fichiers GeoJSON: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des fichiers GeoJSON : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/geojson/download/<int:file_id>', methods=['GET'])
@login_required
def download_geojson_file(file_id):
    """Télécharge un fichier GeoJSON par son ID."""
    conn = get_db_connection()
    cur = conn.cursor()

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    try:
        if user_role == 'admin' and active_client_id:
            cur.execute(f"SELECT file_name, file_content FROM {DB_TABLE_GEOJSON_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (file_id, active_client_id))
        elif user_role == 'admin':
            cur.execute(f"SELECT file_name, file_content FROM {DB_TABLE_GEOJSON_FILES} WHERE id = %s;", (file_id,))
        else:
            cur.execute(f"SELECT file_name, file_content FROM {DB_TABLE_GEOJSON_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (file_id, user_id))

        file_data = cur.fetchone()

        if file_data:
            filename, content = file_data
            temp_filepath = os.path.join(app.root_path, 'temp_downloads', filename)
            os.makedirs(os.path.dirname(temp_filepath), exist_ok=True)
            with open(temp_filepath, 'wb') as f:
                f.write(content)
            
            return send_file(
                temp_filepath,
                as_attachment=True,
                download_name=filename,
                mimetype='application/json'
            )
        else:
            return jsonify({'error': 'Fichier GeoJSON non trouvé ou accès non autorisé'}), 404
    except psycopg2.Error as e:
        print(f"Erreur DB lors du téléchargement GeoJSON: {e}")
        return jsonify({'error': f'Erreur lors du téléchargement du fichier GeoJSON : {e}'}), 500
    finally:
        cur.close()
        conn.close()


if __name__ == '__main__':
    os.makedirs(os.path.join(app.root_path, 'temp_downloads'), exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5000)
