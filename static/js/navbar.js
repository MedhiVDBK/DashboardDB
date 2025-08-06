document.addEventListener('DOMContentLoaded', async function() {
    const navbarContainer = document.getElementById('navbar-container');
    let usernameDisplay = 'Invité';
    let logoutButtonHtml = '';
    let adminClientSelectorHtml = ''; // Pour le sélecteur de client admin

    let userData = { logged_in: false, username: 'Guest', role: 'guest', active_client_id: null, active_client_name: null };

    // Récupérer les informations de l'utilisateur depuis le serveur
    try {
        const response = await fetch('/get_user_info');
        if (response.ok) {
            userData = await response.json();
        } else {
            console.error('Erreur lors de la récupération des infos utilisateur:', response.statusText);
        }
    } catch (error) {
        console.error('Erreur de connexion lors de la récupération des infos utilisateur:', error);
    }

    if (userData.logged_in) {
        usernameDisplay = userData.username;
        if (userData.role === 'admin') {
            usernameDisplay = `Admin (${userData.username})`;

            // Si l'utilisateur est admin, ajouter le sélecteur de client
            let clients = [];
            try {
                const clientsResponse = await fetch('/api/clients');
                if (clientsResponse.ok) {
                    clients = await clientsResponse.json();
                } else {
                    console.error('Erreur lors du chargement des clients:', clientsResponse.statusText);
                }
            } catch (error) {
                console.error('Erreur de connexion lors du chargement des clients:', error);
            }

            let clientOptionsHtml = '<option value="">Tous les clients</option>';
            clients.forEach(client => {
                const selected = (userData.active_client_id === client.id) ? 'selected' : '';
                clientOptionsHtml += `<option value="${client.id}" ${selected}>${client.name}</option>`;
            });

            const activeClientName = userData.active_client_name ? ` (${userData.active_client_name})` : '';

            adminClientSelectorHtml = `
                <li class="nav-item dropdown no-arrow mx-1">
                    <a class="nav-link dropdown-toggle" href="#" id="clientSelectDropdown" role="button"
                        data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
                        <i class="fas fa-users fa-fw"></i>
                        <span class="d-none d-lg-inline text-gray-600 small">Client Actif: ${userData.active_client_name || 'Aucun'}</span>
                    </a>
                    <div class="dropdown-menu dropdown-menu-right shadow animated--grow-in"
                        aria-labelledby="clientSelectDropdown">
                        <h6 class="dropdown-header">Sélectionner un client</h6>
                        <div class="p-2">
                            <select class="form-control" id="activeClientSelector">
                                ${clientOptionsHtml}
                            </select>
                        </div>
                    </div>
                </li>
            `;
        }

        logoutButtonHtml = `
            <a class="dropdown-item" href="/logout">
                <i class="fas fa-sign-out-alt fa-sm fa-fw mr-2 text-gray-400"></i>
                Déconnexion
            </a>
        `;
    } else {
        logoutButtonHtml = `
            <a class="dropdown-item" href="/login">
                <i class="fas fa-sign-in-alt fa-sm fa-fw mr-2 text-gray-400"></i>
                Connexion
            </a>
        `;
    }

    const navbarHtml = `
        <nav class="navbar navbar-expand navbar-light bg-white topbar mb-4 static-top shadow">
            <button id="sidebarToggleTop" class="btn btn-link d-md-none rounded-circle mr-3">
                <i class="fa fa-bars"></i>
            </button>
            <!-- Topbar Navbar -->
            <ul class="navbar-nav ml-auto">
                ${adminClientSelectorHtml} <!-- Insérer le sélecteur de client ici -->
                <div class="topbar-divider d-none d-sm-block"></div>
                <!-- Nav Item - User Information -->
                <li class="nav-item dropdown no-arrow">
                    <a class="nav-link dropdown-toggle" href="#" id="userDropdown" role="button"
                        data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
                        <span class="mr-2 d-none d-lg-inline text-gray-600 small">${usernameDisplay}</span>
                        <img class="img-profile rounded-circle"
                            src="{{ url_for('static', filename='img/undraw_profile.svg') }}">
                    </a>
                    <!-- Dropdown - User Information -->
                    <div class="dropdown-menu dropdown-menu-right shadow animated--grow-in"
                        aria-labelledby="userDropdown">
                        <a class="dropdown-item" href="#">
                            <i class="fas fa-user fa-sm fa-fw mr-2 text-gray-400"></i>
                            Profile
                        </a>
                        <a class="dropdown-item" href="#">
                            <i class="fas fa-cogs fa-sm fa-fw mr-2 text-gray-400"></i>
                            Settings
                        </a>
                        <a class="dropdown-item" href="#">
                            <i class="fas fa-list fa-sm fa-fw mr-2 text-gray-400"></i>
                            Activity Log
                        </a>
                        <div class="dropdown-divider"></div>
                        ${logoutButtonHtml}
                    </div>
                </li>
            </ul>
        </nav>
    `;
    navbarContainer.innerHTML = navbarHtml;

    // Ajouter l'écouteur d'événement pour le sélecteur de client après que le HTML soit injecté
    if (userData.logged_in && userData.role === 'admin') {
        const clientSelectDropdownToggle = $('#clientSelectDropdown'); // Utilisation de jQuery pour le sélecteur
        if (clientSelectDropdownToggle.length) {
            // Empêcher la fermeture du dropdown lorsque l'on clique à l'intérieur du menu
            clientSelectDropdownToggle.parent().find('.dropdown-menu').on('click', function (e) {
                e.stopPropagation();
            });
            
            // Empêcher également la fermeture lors du clic sur le sélecteur <select> lui-même
            $('#activeClientSelector').on('click', function(e) {
                e.stopPropagation();
            });
        }

        const activeClientSelector = document.getElementById('activeClientSelector');
        if (activeClientSelector) {
            activeClientSelector.addEventListener('change', async function() {
                const selectedClientId = this.value;
                const url = selectedClientId ? `/set_active_client/${selectedClientId}` : `/set_active_client/0`; // 0 pour "Tous les clients" ou désélection
                
                try {
                    const response = await fetch(url, { method: 'POST' });
                    const result = await response.json();
                    if (response.ok) {
                        console.log(result.message);
                        // Recharger la page ou les données pour refléter le changement de client
                        window.location.reload(); 
                    } else {
                        console.error('Erreur lors de la définition du client actif:', result.error);
                    }
                } catch (error) {
                    console.error('Erreur de connexion lors de la définition du client actif:', error);
                }
            });
        }
    }
});
