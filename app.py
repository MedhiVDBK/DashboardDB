import os
import psycopg2
from flask import Flask, request, jsonify, render_template, send_file, session, redirect, url_for, flash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import json
import csv
from io import StringIO

app = Flask(__name__)

# --- Configuration de l'application Flask ---
app.secret_key = 'votre_cle_secrete_tres_securisee_et_aleatoire' # REMPLACEZ PAR UNE VRAIE CLÉ SECRÈTE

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
    session.pop('active_client_id', None)
    session.pop('active_client_name', None)
    flash('Vous avez été déconnecté.', 'info')
    return redirect(url_for('show_login'))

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

@app.route('/set_active_client/<int:client_id>', methods=['POST'])
@login_required
def set_active_client(client_id):
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé.'}), 403

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if client_id == 0: # Option "Tous les clients"
            session['active_client_id'] = None
            session['active_client_name'] = None
            return jsonify({'message': 'Client actif désélectionné (tous les clients visibles).', 'active_client_id': None, 'active_client_name': None}), 200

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
    return render_template('index.html') # La page d'accueil sera maintenant index.html

@app.route('/tables.html') # Maintenir la route pour tables.html si elle est encore utilisée directement
@login_required
def show_tables_page():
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

        target_client_id = session.get('user_id')
        if session.get('role') == 'admin' and session.get('active_client_id'):
            target_client_id = session['active_client_id']
        elif session.get('role') == 'admin' and session.get('active_client_id') is None:
            # Si admin mais aucun client actif sélectionné, on associe à l'admin lui-même
            target_client_id = session['user_id']


        try:
            # Vérifiez si la colonne uploaded_by_user_id existe avant d'insérer
            # Ceci est une vérification préventive si la DB n'est pas à jour
            cur.execute(f"""
                SELECT column_name FROM information_schema.columns
                WHERE table_name = '{DB_TABLE_FILES}' AND column_name = 'uploaded_by_user_id';
            """)
            if not cur.fetchone():
                conn.rollback() # Annuler la transaction en cours si la colonne manque
                return jsonify({'error': 'La colonne "uploaded_by_user_id" est manquante dans la table laDATA. Veuillez l\'ajouter à votre base de données.'}), 500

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
            cur.execute(f"SELECT id, nom_du_fichier, date_upload FROM {DB_TABLE_FILES} WHERE uploaded_by_user_id = %s ORDER BY date_upload DESC;", (active_client_id,))
            for file_id, file_name, date_upload in cur.fetchall():
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S')
                })
        elif user_role == 'admin':
            cur.execute(f"SELECT f.id, f.nom_du_fichier, f.date_upload, u.nom_utilisateur FROM {DB_TABLE_FILES} f JOIN {DB_TABLE_USERS} u ON f.uploaded_by_user_id = u.id ORDER BY f.date_upload DESC;")
            for file_id, file_name, date_upload, uploader_name in cur.fetchall():
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S'),
                    'uploader': uploader_name # Ajout du nom de l'uploader pour les admins
                })
        else: # Client
            cur.execute(f"SELECT id, nom_du_fichier, date_upload FROM {DB_TABLE_FILES} WHERE uploaded_by_user_id = %s ORDER BY date_upload DESC;", (user_id,))
            for file_id, file_name, date_upload in cur.fetchall():
                files_list.append({
                    'id': file_id,
                    'name': file_name,
                    'upload_date': date_upload.strftime('%Y-%m-%d %H:%M:%S')
                })
        return jsonify(files_list), 200
    except psycopg2.Error as e:
        # Si la colonne n'existe pas, renvoyer une erreur explicite
        if "column \"uploaded_by_user_id\" does not exist" in str(e):
            return jsonify({'error': 'Erreur lors de la récupération des fichiers : la colonne "uploaded_by_user_id" est manquante dans la table laDATA. Veuillez l\'ajouter à votre base de données.'}), 500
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
        query = f"SELECT nom_du_fichier, contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s"
        params = [file_id]

        if user_role == 'admin' and active_client_id:
            query += " AND uploaded_by_user_id = %s"
            params.append(active_client_id)
        elif user_role != 'admin': # Pour les clients
            query += " AND uploaded_by_user_id = %s"
            params.append(user_id)
        # Si admin et active_client_id est None, l'admin peut télécharger n'importe quel fichier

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

# --- Nouvelles routes pour les Widgets ---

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

    target_client_id = session.get('user_id')
    if session.get('role') == 'admin' and session.get('active_client_id'):
        target_client_id = session['active_client_id']
    elif session.get('role') == 'admin' and session.get('active_client_id') is None:
        target_client_id = session['user_id']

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
            cur.execute(f"""
                SELECT w.id, w.widget_type, w.widget_name, w.description, w.created_at, u.nom_utilisateur as client_name, wc.config_data
                FROM {DB_TABLE_WIDGETS} w
                JOIN {DB_TABLE_USERS} u ON w.client_id = u.id
                LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
                WHERE w.client_id = %s
                ORDER BY w.created_at DESC;
            """, (active_client_id,))
        elif user_role == 'admin':
            cur.execute(f"""
                SELECT w.id, w.widget_type, w.widget_name, w.description, w.created_at, u.nom_utilisateur as client_name, wc.config_data
                FROM {DB_TABLE_WIDGETS} w
                JOIN {DB_TABLE_USERS} u ON w.client_id = u.id
                LEFT JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
                ORDER BY w.created_at DESC;
            """)
        else:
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

@app.route('/api/widgets/<int:widget_id>', methods=['PUT'])
@login_required
def update_widget(widget_id):
    """Met à jour un widget existant (nom, description, config_data). Seul l'admin peut faire cela."""
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé. Seuls les administrateurs peuvent modifier les widgets.'}), 403

    data = request.json
    widget_name = data.get('widget_name')
    description = data.get('description')
    config_data = data.get('config_data')

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Vérifier si le widget appartient au client actif si un client est sélectionné
        query = f"SELECT client_id FROM {DB_TABLE_WIDGETS} WHERE id = %s"
        params = [widget_id]
        
        if session.get('active_client_id'):
            query += " AND client_id = %s"
            params.append(session['active_client_id'])
        
        cur.execute(query, tuple(params))
        if not cur.fetchone():
            return jsonify({'error': 'Widget non trouvé ou vous n\'avez pas la permission de le modifier.'}), 404

        # Mettre à jour le widget principal
        cur.execute(
            f"UPDATE {DB_TABLE_WIDGETS} SET widget_name = %s, description = %s WHERE id = %s;",
            (widget_name, description, widget_id)
        )
        # Mettre à jour la configuration du widget
        cur.execute(
            f"UPDATE {DB_TABLE_WIDGET_CONFIGS} SET config_data = %s WHERE widget_id = %s;",
            (json.dumps(config_data), widget_id)
        )
        conn.commit()
        return jsonify({'message': 'Widget mis à jour avec succès!'}), 200
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Erreur DB lors de la mise à jour du widget: {e}")
        return jsonify({'error': f'Erreur lors de la mise à jour du widget : {e}'}), 500
    finally:
        cur.close()
        conn.close()

@app.route('/api/widgets/<int:widget_id>', methods=['DELETE'])
@login_required
def delete_widget(widget_id):
    """Supprime un widget existant. Seul l'admin peut faire cela."""
    if session.get('role') != 'admin':
        return jsonify({'error': 'Accès non autorisé. Seuls les administrateurs peuvent supprimer les widgets.'}), 403

    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Vérifier si le widget appartient au client actif si un client est sélectionné
        query = f"SELECT client_id FROM {DB_TABLE_WIDGETS} WHERE id = %s"
        params = [widget_id]
        
        if session.get('active_client_id'):
            query += " AND client_id = %s"
            params.append(session['active_client_id'])
        
        cur.execute(query, tuple(params))
        if not cur.fetchone():
            return jsonify({'error': 'Widget non trouvé ou vous n\'avez pas la permission de le supprimer.'}), 404

        # Supprimer le widget (ON DELETE CASCADE sur widget_configurations s'occupera de la config)
        cur.execute(f"DELETE FROM {DB_TABLE_WIDGETS} WHERE id = %s;", (widget_id,))
        conn.commit()
        return jsonify({'message': 'Widget supprimé avec succès!'}), 200
    except psycopg2.Error as e:
        conn.rollback()
        print(f"Erreur DB lors de la suppression du widget: {e}")
        return jsonify({'error': f'Erreur lors de la suppression du widget : {e}'}), 500
    finally:
        cur.close()
        conn.close()


@app.route('/api/csv_data/<int:file_id>', methods=['GET'])
@login_required
def get_csv_data(file_id):
    """Récupère les données d'un fichier CSV par son ID et les renvoie sous forme de JSON."""
    conn = get_db_connection()
    cur = conn.cursor()

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    try:
        # Vérifier les permissions d'accès au fichier CSV
        query = f"SELECT nom_du_fichier, contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s"
        params = [file_id]

        if user_role == 'admin' and active_client_id:
            query += " AND uploaded_by_user_id = %s"
            params.append(active_client_id)
        elif user_role != 'admin': # Pour les clients
            query += " AND uploaded_by_user_id = %s"
            params.append(user_id)
        
        cur.execute(query, tuple(params))
        file_data = cur.fetchone()

        if file_data:
            filename, content = file_data
            csv_string = content.decode('utf-8') # Assurez-vous que le CSV est encodé en UTF-8
            
            # Lire le CSV
            f = StringIO(csv_string)
            reader = csv.DictReader(f)
            data = [row for row in reader]
            
            return jsonify(data), 200
        else:
            return jsonify({'error': 'Fichier CSV non trouvé ou accès non autorisé'}), 404
    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des données CSV: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des données CSV : {e}'}), 500
    except Exception as e:
        print(f"Erreur lors du traitement du CSV: {e}")
        return jsonify({'error': f'Erreur lors du traitement du fichier CSV : {e}'}), 500
    finally:
        cur.close()
        conn.close()


@app.route('/api/widget_data/<int:widget_id>', methods=['GET'])
@login_required
def get_widget_data(widget_id):
    """
    Récupère les données nécessaires pour un widget donné, en appliquant les filtres.
    """
    conn = get_db_connection()
    cur = conn.cursor()

    user_id = session.get('user_id')
    user_role = session.get('role')
    active_client_id = session.get('active_client_id')

    try:
        # Récupérer les informations du widget et sa configuration
        query_widget = f"""
            SELECT w.widget_type, w.csv_file_id, w.geojson_file_id, wc.config_data, w.client_id
            FROM {DB_TABLE_WIDGETS} w
            JOIN {DB_TABLE_WIDGET_CONFIGS} wc ON w.id = wc.widget_id
            WHERE w.id = %s
        """
        params_widget = [widget_id]

        # Appliquer le filtre de client pour la sécurité
        if user_role == 'admin' and active_client_id:
            query_widget += " AND w.client_id = %s"
            params_widget.append(active_client_id)
        elif user_role != 'admin': # Pour les clients
            query_widget += " AND w.client_id = %s"
            params_widget.append(user_id)
        
        cur.execute(query_widget, tuple(params_widget))
        widget_info = cur.fetchone()

        if not widget_info:
            return jsonify({'error': 'Widget non trouvé ou accès non autorisé.'}), 404

        widget_type, csv_file_id, geojson_file_id, config_data, widget_owner_id = widget_info

        # Appliquer les filtres actifs passés dans la requête GET (pour le client)
        # Ces filtres sont ceux que le client peut activer/désactiver
        active_filters_json = request.args.get('active_filters', '[]')
        active_filters = json.loads(active_filters_json)
        
        # Récupérer les filtres de la configuration du widget
        widget_filters_config = config_data.get('filters', [])
        
        # Filtrer les filtres du widget pour n'inclure que ceux qui sont "actifs"
        # Cette logique est simplifiée ici, vous devrez affiner comment les filtres sont gérés
        # et s'ils sont "activables" ou "désactivables" par le client.
        # Pour l'instant, on suppose que active_filters contient les noms des colonnes à filtrer
        # et que la config_data contient les détails de ces filtres.
        
        applied_filters = []
        if user_role == 'admin':
            # L'admin applique tous les filtres de la config par défaut
            # Ou peut modifier la config pour en activer/désactiver
            applied_filters = widget_filters_config
        else:
            # Le client n'applique que les filtres qu'il a "activés"
            # On doit trouver les filtres correspondants dans widget_filters_config
            for af_col in active_filters: # active_filters est une liste de noms de colonnes activées
                for wf in widget_filters_config:
                    if wf.get('column') == af_col:
                        applied_filters.append(wf)
                        break

        # Logique de récupération des données en fonction du type de widget
        if widget_type in ['bar_vertical', 'bar_horizontal', 'pie', 'cross_tab']:
            if not csv_file_id:
                return jsonify({'error': 'Fichier CSV non associé à ce widget.'}), 400
            
            # Récupérer le contenu du fichier CSV
            cur.execute(f"SELECT contenu_du_fichier FROM {DB_TABLE_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (csv_file_id, widget_owner_id))
            csv_content_data = cur.fetchone()
            if not csv_content_data:
                return jsonify({'error': 'Fichier CSV introuvable ou accès non autorisé.'}), 404
            
            csv_string = csv_content_data[0].decode('utf-8')
            f = StringIO(csv_string)
            reader = csv.DictReader(f)
            raw_data = [row for row in reader]

            # Appliquer les filtres aux données brutes
            filtered_data = []
            for row in raw_data:
                match = True
                for f_item in applied_filters:
                    col = f_item.get('column')
                    op = f_item.get('operator')
                    val = f_item.get('value')

                    if col not in row:
                        match = False
                        break # La colonne du filtre n'existe pas dans la ligne
                    
                    row_value = row[col]
                    
                    # Tenter de convertir les valeurs pour la comparaison
                    try:
                        if isinstance(val, (int, float)):
                            row_value = float(row_value)
                        elif isinstance(val, str) and (op == '>=' or op == '<=' or op == '>' or op == '<'):
                            # Pour les dates ou chaînes comparables
                            pass
                    except ValueError:
                        match = False # Impossible de convertir pour comparaison
                        break

                    if op == '=':
                        if str(row_value) != str(val): # Comparaison de chaînes pour flexibilité
                            match = False
                            break
                    elif op == '>':
                        if not (row_value > val):
                            match = False
                            break
                    elif op == '<':
                        if not (row_value < val):
                            match = False
                            break
                    elif op == '>=':
                        if not (row_value >= val):
                            match = False
                            break
                    elif op == '<=':
                        if not (row_value <= val):
                            match = False
                            break
                    elif op == 'IN':
                        if row_value not in val: # val doit être une liste pour 'IN'
                            match = False
                            break
                    # Ajoutez d'autres opérateurs si nécessaire
                if match:
                    filtered_data.append(row)
            
            # Retourner les données filtrées et la configuration pour le rendu côté client
            return jsonify({
                'widget_type': widget_type,
                'config': config_data,
                'data': filtered_data,
                'filters_applied': applied_filters # Utile pour le débogage
            }), 200

        elif widget_type == 'geographic':
            if not geojson_file_id:
                return jsonify({'error': 'Fichier GeoJSON non associé à ce widget.'}), 400
            
            # Récupérer le contenu du fichier GeoJSON
            cur.execute(f"SELECT file_content FROM {DB_TABLE_GEOJSON_FILES} WHERE id = %s AND uploaded_by_user_id = %s;", (geojson_file_id, widget_owner_id))
            geojson_content_data = cur.fetchone()
            if not geojson_content_data:
                return jsonify({'error': 'Fichier GeoJSON introuvable ou accès non autorisé.'}), 404
            
            geojson_content = json.loads(geojson_content_data[0].decode('utf-8'))
            
            # Pour GeoJSON, les filtres peuvent être appliqués aux propriétés des features
            # C'est une logique plus complexe et dépendra de la bibliothèque de cartographie utilisée
            # Pour l'instant, nous renvoyons le GeoJSON brut et la config. Le filtrage sera côté client.
            # Ou vous pouvez implémenter un filtrage simple ici si nécessaire.
            
            return jsonify({
                'widget_type': widget_type,
                'config': config_data,
                'data': geojson_content,
                'filters_applied': applied_filters
            }), 200

        elif widget_type == 'textual':
            # Pour les widgets textuels, les données sont directement dans la config
            return jsonify({
                'widget_type': widget_type,
                'config': config_data,
                'data': config_data.get('text_content', '')
            }), 200

        else:
            return jsonify({'error': 'Type de widget non supporté.'}), 400

    except psycopg2.Error as e:
        print(f"Erreur DB lors de la récupération des données du widget: {e}")
        return jsonify({'error': f'Erreur lors de la récupération des données du widget : {e}'}), 500
    except Exception as e:
        print(f"Erreur inattendue lors du traitement du widget: {e}")
        return jsonify({'error': f'Erreur inattendue lors du traitement du widget : {e}'}), 500
    finally:
        cur.close()
        conn.close()


if __name__ == '__main__':
    os.makedirs(os.path.join(app.root_path, 'temp_downloads'), exist_ok=True)
    app.run(debug=True, host='0.0.0.0', port=5000)