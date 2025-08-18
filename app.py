import os
import psycopg2
from flask import Flask, request, jsonify, render_template, send_file, session, redirect, url_for, flash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import json
import csv
from io import StringIO
from datetime import datetime

# --- Initialisation de l'application Flask ---
app = Flask(__name__)
app.secret_key = 'votre_cle_secrete_tres_securisee_et_aleatoire' 

# --- Configuration de la base de données PostgreSQL ---
DB_HOST = "localhost"
DB_NAME = "DASH"
DB_USER = "postgres"
DB_PASS = "rootroot"

# Noms des tables
DB_TABLE_FILES = "laDATA"
DB_TABLE_USERS = "utilisateurs"
DB_TABLE_WIDGETS = "widgets"
DB_TABLE_GEOJSON_FILES = "geojson_files"
DB_TABLE_WIDGET_CONFIGS = "widget_configurations"
DB_TABLE_CSS_FILES = "css_files"

def get_db_connection():
    """Établit et retourne une connexion à la base de données."""
    conn = psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASS
    )
    return conn

def login_required(view):
    """Décorateur pour les routes nécessitant une connexion."""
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
    """Affiche la page de connexion et gère la logique de connexion."""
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
                    if role == 'admin':
                        session['active_client_id'] = None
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
    """Gère la création d'un nouvel utilisateur."""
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
    """Déconnecte l'utilisateur et vide la session."""
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('role', None)
    session.pop('active_client_id', None)
    session.pop('active_client_name', None)
    flash('Vous avez été déconnecté.', 'info')
    return redirect(url_for('show_login'))

@app.route('/get_user_info', methods=['GET'])
def get_user_info():
    """Renvoie les informations de l'utilisateur de la session."""
    if 'username' in session and 'role' in session:
        return jsonify({
            'logged_in': True,
            'username': session['username'],
            'role': session['role'],
            'active_client_id': session.get('active_client_id'),
            'active_client_name': session.get('active_client_name')
        })
    return jsonify({'logged_in': False})

@app.route('/api/clients', methods=['GET'])
@login_required
def list_clients():
    """Liste les clients (utilisateurs avec le rôle 'client')."""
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

@app.route('/set_active_client/<int:client_id>', methods=['POST'])
@login_required
def set_active_client(client_id):
    """Permet à un administrateur de sélectionner un client actif."""
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé.'}), 403

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if client_id == 0:
            session['active_client_id'] = None
            session['active_client_name'] = None
            return jsonify({'message': 'Client actif désélectionné.', 'active_client_id': None, 'active_client_name': None}), 200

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

# --- Routes pour l'affichage des pages ---
@app.route('/')
@login_required
def index():
    return render_template('index.html') 

@app.route('/index.html')
@login_required
def show_index_page():
    return render_template('index.html')

@app.route('/tables.html') 
@login_required
def show_tables_page():
    return render_template('tables.html')

@app.route('/ma-page1.html')
@login_required
def show_ma_page1():
    """Affiche la nouvelle page client."""
    return render_template('ma-page1.html')

@app.route('/ma-page2.html')
@login_required
def show_ma_page2():
    """Affiche la nouvelle page client."""
    return render_template('ma-page2.html')

@app.route('/ma-page3.html')
@login_required
def show_ma_page3():
    """Affiche la nouvelle page client."""
    return render_template('ma-page3.html')

@app.route('/ma-page4.html')
@login_required
def show_ma_page4():
    """Affiche la nouvelle page client."""
    return render_template('ma-page4.html')

@app.route('/ma-page5.html')
@login_required
def show_ma_page5():
    """Affiche la nouvelle page client."""
    return render_template('ma-page5.html')

# --- Routes pour les fichiers CSV ---

@app.route('/upload_file', methods=['POST'])
@login_required
def upload_file():
    """Gère l'upload d'un fichier CSV et son stockage en base de données."""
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

        # Le fichier est toujours lié à l'utilisateur qui l'a téléchargé
        uploader_id = session.get('user_id')

        try:
            cur.execute(f"INSERT INTO {DB_TABLE_FILES} (nom_du_fichier, contenu_du_fichier, uploaded_by_user_id) VALUES (%s, %s, %s)",
                        (filename, psycopg2.Binary(file_content), uploader_id))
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
    """Liste tous les fichiers pour l'admin, et seulement les siens pour un client."""
    conn = get_db_connection()
    cur = conn.cursor()
    files_list = []

    user_id = session.get('user_id')
    user_role = session.get('role')

    try:
        if user_role == 'admin':
            # L'administrateur a accès à TOUS les fichiers.
            cur.execute(f"SELECT f.id, f.nom_du_fichier, f.date_upload, u.nom_utilisateur FROM {DB_TABLE_FILES} f JOIN {DB_TABLE_USERS} u ON f.uploaded_by_user_id = u.id ORDER BY f.date_upload DESC;")
            files = cur.fetchall()
            for file_id, file_name, date_upload, uploader_name in files:
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S'),
                    'uploader': uploader_name
                })
        else:
            # Un client n'a accès qu'à ses propres fichiers.
            cur.execute(f"SELECT id, nom_du_fichier, date_upload FROM {DB_TABLE_FILES} WHERE uploaded_by_user_id = %s ORDER BY date_upload DESC;", (user_id,))
            files = cur.fetchall()
            for file_id, file_name, date_upload in files:
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S'),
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
    """Permet le téléchargement d'un fichier, avec vérification des droits d'accès."""
    conn = get_db_connection()
    cur = conn.cursor()

    user_id = session.get('user_id')
    user_role = session.get('role')

    try:
        query = f"SELECT nom_du_fichier, contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s"
        params = [file_id]

        if user_role != 'admin':
            query += " AND uploaded_by_user_id = %s"
            params.append(user_id)

        cur.execute(query, tuple(params))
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

@app.route('/api/widget/headers/<int:file_id>', methods=['GET'])
@login_required
def get_csv_headers(file_id):
    """
    Récupère les en-têtes d'un fichier CSV. L'admin peut accéder à tout.
    """
    conn = get_db_connection()
    cur = conn.cursor()
    user_id = session.get('user_id')
    user_role = session.get('role')

    try:
        query = f"SELECT contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s"
        params = [file_id]

        if user_role != 'admin':
            query += " AND uploaded_by_user_id = %s"
            params.append(user_id)

        cur.execute(query, tuple(params))
        file_data = cur.fetchone()

        if file_data:
            content = file_data[0]
            csv_string = str(content, 'utf-8')
            f = StringIO(csv_string)
            reader = csv.reader(f)
            headers = next(reader, None)

            if headers:
                return jsonify({'headers': headers}), 200
            else:
                return jsonify({'error': 'Fichier CSV vide ou en-têtes introuvables.'}), 404
        else:
            return jsonify({'error': 'Fichier CSV non trouvé ou accès non autorisé'}), 404
    except Exception as e:
        print(f"Erreur lors de la récupération des en-têtes du CSV: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des en-têtes du CSV : {e}'}), 500
    finally:
        cur.close()
        conn.close()


@app.route('/api/widgets', methods=['POST'])
@login_required
def create_widget():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé. Seuls les administrateurs peuvent créer des widgets.'}), 403
        
    data = request.json
    widget_type = data.get('widget_type')
    widget_name = data.get('widget_name')
    csv_file_id = data.get('csv_file_id')
    config_data = data.get('config_data')
    destination_page = data.get('destination_page')
    # Valide les champs de base (nom, type et page de destination)
    if not widget_name or not widget_type or not destination_page:
        return jsonify({'error': 'Le nom, le type et la page de destination du widget sont requis.'}), 400
    
    # Validation spécifique au type de widget
    if widget_type in ['bar', 'pie']:
        if not csv_file_id or 'dataColumn' not in config_data:
            return jsonify({'error': 'Pour un graphique, un fichier et une colonne de données sont requis.'}), 400
    elif widget_type == 'textual':
        if 'text_content' not in config_data or not config_data['text_content']:
            return jsonify({'error': 'Pour un widget textuel, le contenu du texte est requis.'}), 400

    # Assurez-vous que le client actif est sélectionné pour l'admin
    target_client_id = session.get('active_client_id')
    if not target_client_id:
        return jsonify({'error': 'Un client actif doit être sélectionné pour créer un widget.'}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            f"INSERT INTO {DB_TABLE_WIDGETS} (client_id, widget_type, widget_name, description, csv_file_id, destination_page) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id;",
            (target_client_id, widget_type, widget_name, None, csv_file_id, destination_page)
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


@app.route('/api/widgets/<int:widget_id>', methods=['DELETE'])
@login_required
def delete_widget(widget_id):
    """Supprime un widget existant et sa configuration. Réservé aux admins."""
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé.'}), 403

    conn = get_db_connection()
    cur = conn.cursor()
    
    active_client_id = session.get('active_client_id')
    if not active_client_id:
        return jsonify({'error': 'Veuillez sélectionner un client pour effectuer cette action.'}), 400
    
    try:
        cur.execute(f"DELETE FROM {DB_TABLE_WIDGET_CONFIGS} WHERE widget_id = %s;", (widget_id,))
        cur.execute(f"DELETE FROM {DB_TABLE_WIDGETS} WHERE id = %s AND client_id = %s RETURNING id;", (widget_id, active_client_id,))
        deleted_widget = cur.fetchone()
        
        if deleted_widget:
            conn.commit()
            return jsonify({'message': 'Widget supprimé avec succès!'}), 200
        else:
            conn.rollback()
            return jsonify({'error': 'Widget non trouvé ou ne correspond pas au client actif.'}), 404
            
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Erreur DB lors de la suppression du widget: {e}")
        return jsonify({'error': f'Erreur lors de la suppression du widget : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/widgets', methods=['GET'])
@login_required
def list_widgets():
    """Liste les widgets pour le client actif ou le client connecté."""
    conn = get_db_connection()
    cur = conn.cursor()
    widgets_list = []

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')
    destination_page = request.args.get('destination_page')
    
    target_client_id = active_client_id if user_role == 'admin' and active_client_id else user_id
    
    if not target_client_id:
        # Pour le cas où un admin est connecté sans client actif, on n'affiche rien
        return jsonify([]), 200
    
    try:
        query = f"""
            SELECT w.id, w.widget_type, w.widget_name, w.description, w.csv_file_id, w.geojson_file_id, wc.config_data, w.destination_page
            FROM {DB_TABLE_WIDGETS} w
            LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
            WHERE w.client_id = %s
        """
        params = [target_client_id]

        if destination_page:
            query += " AND w.destination_page = %s"
            params.append(destination_page)
        
        query += " ORDER BY w.created_at DESC;"
        
        cur.execute(query, tuple(params))
        
        widgets = cur.fetchall()
        for widget_id, widget_type, widget_name, description, csv_file_id, geojson_file_id, config_data, dest_page in widgets:
            a = config_data
            s = json.dumps(a)
            widget_config = json.loads(s) if config_data else {}
            widgets_list.append({
                'id': widget_id,
                'widget_type': widget_type,
                'widget_name': widget_name,
                'description': description,
                'csv_file_id': csv_file_id,
                'geojson_file_id': geojson_file_id,
                'config': widget_config,
                'destination_page': dest_page
            })
        return jsonify(widgets_list), 200
    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des widgets: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des widgets : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/widget/<int:widget_id>/data', methods=['GET'])
@login_required
def get_widget_data(widget_id):
    """Récupère les données brutes pour un widget spécifique."""
    conn = get_db_connection()
    cur = conn.cursor()

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')
    
    target_client_id = active_client_id if user_role == 'admin' and active_client_id else user_id

    if not target_client_id:
         return jsonify({'error': 'Impossible de déterminer le client pour le widget.'}), 400

    try:
        # Récupère le widget pour vérifier les droits d'accès
        cur.execute(f"""
            SELECT w.csv_file_id, w.geojson_file_id, wc.config_data, w.client_id
            FROM {DB_TABLE_WIDGETS} w
            LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
            WHERE w.id = %s;
        """, (widget_id,))

        widget_data = cur.fetchone()

        if not widget_data:
            return jsonify({'error': 'Widget non trouvé.'}), 404
        
        csv_file_id, geojson_file_id, config_data_json, widget_owner_id = widget_data
        print(widget_data)
        # Vérification d'accès : le client du widget doit correspondre au client ciblé
        if user_role == 'admin' and active_client_id is not None and widget_owner_id != active_client_id:
            return jsonify({'error': 'Accès non autorisé au widget de ce client.'}), 403
        elif user_role != 'admin' and widget_owner_id != user_id:
             return jsonify({'error': 'Accès non autorisé au widget de ce client.'}), 403


        csv_data = None
        if csv_file_id:
            # L'accès au fichier est universel pour les admins, et pour les clients on vérifie la propriété du fichier
            if user_role == 'admin' or user_role=='client':
                cur.execute(f"SELECT contenu_du_fichier, nom_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s;", (csv_file_id,))
            else:
                cur.execute(f"SELECT contenu_du_fichier, nom_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (csv_file_id, user_id))
            
            file_record = cur.fetchone()
            if file_record:
                file_content, file_name = file_record
                sio = StringIO(str(file_content, 'utf-8'))
                print(f'sio: {sio}')
                reader = csv.reader(sio)
                headers = next(reader)
                rows = [row for row in reader]
                print(f'headers: {headers}')
                print(f'rows: {rows[0]}')
                csv_data = {
                    'fileName': file_name,
                    'headers': headers,
                    'data': rows
                }
            print(f'file_record: {file_record}')
            
        geojson_data = None
        if geojson_file_id:
            cur.execute(f"SELECT contenu_du_fichier FROM {DB_TABLE_GEOJSON_FILES} WHERE id = %s;", (geojson_file_id,))
            geojson_content = cur.fetchone()
            if geojson_content:
                geojson_data = json.loads(geojson_content[0])

        s = json.dumps(config_data_json)
        config_data = json.loads(s) if config_data_json else {}

        response_data = {
            'csvData': csv_data,
            'geojsonData': geojson_data,
            'configData': config_data
        }

        return jsonify(response_data), 200

    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des données du widget: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des données du widget : {e}'}), 500
    finally:
        cur.close()
        conn.close()
@app.route('/api/widget/headers/<int:file_id>')
@login_required
def get_file_headers(file_id):
    active_client_id = session.get('active_client_id')
    if not active_client_id:
        return jsonify({'error': 'Veuillez sélectionner un client pour effectuer cette action.'}), 400

    conn = get_db_connection()
    cur = conn.cursor()
    
    try:
        # Récupère le nom du fichier et le chemin depuis la base de données
        cur.execute(f"SELECT file_path, client_id FROM {DB_TABLE_FILES} WHERE id = %s;", (file_id,))
        file_info = cur.fetchone()

        if not file_info or file_info[1] != active_client_id:
            return jsonify({'error': 'Fichier non trouvé ou accès non autorisé.'}), 404

        file_path = file_info[0]

        # Ouvre et lit le fichier pour obtenir les en-têtes
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            headers = next(reader) # Lit la première ligne pour obtenir les en-têtes
            return jsonify({'headers': headers}), 200

    except FileNotFoundError:
        return jsonify({'error': 'Fichier non trouvé sur le serveur. Vérifiez le chemin du fichier dans la base de données.'}), 404
    except Exception as e:
        print(f"Erreur lors de la récupération des en-têtes: {e}")
        return jsonify({'error': f"Erreur lors de la récupération des en-têtes: {str(e)}"}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/widgets/<int:widget_id>', methods=['PUT'])
@login_required
def update_widget(widget_id):
    """
    Met à jour un widget existant. Réservé aux admins.
    Permet de modifier le nom et la taille du widget.
    """
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé.'}), 403

    active_client_id = session.get('active_client_id')
    if not active_client_id:
        return jsonify({'error': 'Veuillez sélectionner un client pour effectuer cette action.'}), 400

    data = request.json
    new_widget_name = data.get('widget_name')
    new_widget_size = data.get('size')

    conn = get_db_connection()
    cur = conn.cursor()

    try:
        # Vérification des droits d'accès
        cur.execute(f"SELECT client_id, widget_type FROM {DB_TABLE_WIDGETS} WHERE id = %s;", (widget_id,))
        widget_info = cur.fetchone()

        if not widget_info or widget_info[0] != active_client_id:
            return jsonify({'error': 'Widget non trouvé ou ne correspond pas au client actif.'}), 404
        
        # Mise à jour du nom du widget si fourni
        if new_widget_name:
            cur.execute(f"UPDATE {DB_TABLE_WIDGETS} SET widget_name = %s WHERE id = %s;", (new_widget_name, widget_id))

        # Mise à jour de la taille dans config_data
        if new_widget_size:
            # Récupère la config actuelle, la met à jour et la sauvegarde
            cur.execute(f"SELECT config_data FROM {DB_TABLE_WIDGET_CONFIGS} WHERE widget_id = %s;", (widget_id,))
            config_record = cur.fetchone()
            
            # config_data est déjà un objet Python.
            if config_record and config_record[0]:
                current_config = config_record[0]
                current_config['size'] = new_widget_size
                cur.execute(f"UPDATE {DB_TABLE_WIDGET_CONFIGS} SET config_data = %s WHERE widget_id = %s;", (json.dumps(current_config), widget_id))
            else:
                # Si la configuration n'existe pas encore, on la crée.
                new_config = {'size': new_widget_size}
                cur.execute(f"INSERT INTO {DB_TABLE_WIDGET_CONFIGS} (widget_id, config_data) VALUES (%s, %s);", (widget_id, json.dumps(new_config)))

        conn.commit()
        return jsonify({'message': 'Widget mis à jour avec succès!'}), 200

    except psycopg2.Error as e:
        conn.rollback()
        print(f"Erreur DB lors de la mise à jour du widget: {e}")
        return jsonify({'error': f'Erreur lors de la mise à jour du widget : {e}'}), 500
    except Exception as e:
        conn.rollback()
        print(f"Erreur lors de la mise à jour du widget: {e}")
        return jsonify({'error': f'Une erreur inattendue est survenue : {e}'}), 500
    finally:
        cur.close()
        conn.close()


if __name__ == '__main__':
    app.run(debug=True)