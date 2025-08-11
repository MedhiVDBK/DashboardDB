// widget-display.js
// Ce fichier est responsable de l'affichage des widgets stockés sur le tableau de bord.

document.addEventListener('DOMContentLoaded', function() {
    const widgetsContainer = document.getElementById('widgetsContainer');

    // Fonction pour récupérer les données d'un fichier du localStorage
    function getFileData(fileName) {
        try {
            const files = JSON.parse(localStorage.getItem('uploadedFiles') || '{}');
            return files[fileName];
        } catch (e) {
            console.error("Error reading uploadedFiles from localStorage:", e);
            return null;
        }
    }

    // Fonction pour récupérer tous les widgets stockés
    function getStoredWidgets() {
        try {
            const widgets = localStorage.getItem('dashboardWidgets');
            return widgets ? JSON.parse(widgets) : [];
        } catch (e) {
            console.error("Error reading dashboardWidgets from localStorage:", e);
            return [];
        }
    }

    // Fonction pour supprimer un widget par son ID
    function deleteWidget(widgetId) {
        let widgets = getStoredWidgets();
        widgets = widgets.filter(widget => widget.id !== widgetId);
        localStorage.setItem('dashboardWidgets', JSON.stringify(widgets));
        renderWidgets(); // Re-render les widgets après suppression
    }

    // Fonction pour créer un graphique Chart.js
    function createChart(canvasId, type, data, options) {
        const ctx = document.getElementById(canvasId).getContext('2d');
        return new Chart(ctx, {
            type: type,
            data: data,
            options: options
        });
    }

    // Fonction principale pour rendre tous les widgets
    function renderWidgets() {
        widgetsContainer.innerHTML = ''; // Nettoyer le conteneur avant de re-rendre
        const widgets = getStoredWidgets();

        if (widgets.length === 0) {
            widgetsContainer.innerHTML = `
                <div class="col-lg-12">
                    <div class="card shadow mb-4">
                        <div class="card-body">
                            <p class="text-center text-gray-500">Aucun widget à afficher. Créez-en un nouveau !</p>
                        </div>
                    </div>
                </div>
            `;
            return;
        }

        widgets.forEach(widget => {
            const widgetCard = document.createElement('div');
            widgetCard.className = 'col-xl-6 col-lg-6 mb-4'; // Chaque widget prend la moitié de la largeur

            let cardContent = `
                <div class="card shadow h-100 py-2">
                    <div class="card-body">
                        <div class="d-flex justify-content-between align-items-center mb-3">
                            <h6 class="m-0 font-weight-bold text-primary">${widget.title}</h6>
                            <button class="btn btn-sm btn-danger delete-widget" data-widget-id="${widget.id}">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                        <div class="mt-3">
            `;

            if (widget.type === 'bar' || widget.type === 'line' || widget.type === 'pie') {
                const fileData = getFileData(widget.dataSource);
                if (fileData) {
                    const headers = fileData.headers;
                    const dataRows = fileData.data;

                    const xIndex = headers.indexOf(widget.xColumn);
                    const yIndex = headers.indexOf(widget.yColumn);

                    if (xIndex !== -1 && yIndex !== -1) {
                        const labels = dataRows.map(row => row[xIndex]);
                        const values = dataRows.map(row => parseFloat(row[yIndex]));

                        // Filtrer les valeurs non numériques pour éviter les erreurs de Chart.js
                        const validValues = values.filter(v => !isNaN(v));
                        const validLabels = labels.filter((l, i) => !isNaN(values[i]));

                        if (validValues.length > 0) {
                            cardContent += `<canvas id="chart-${widget.id}"></canvas>`;
                            widgetCard.innerHTML = cardContent;
                            widgetsContainer.appendChild(widgetCard);

                            const chartData = {
                                labels: validLabels,
                                datasets: [{
                                    label: widget.yColumn,
                                    data: validValues,
                                    backgroundColor: widget.type === 'pie' ? [
                                        'rgba(78, 115, 223, 0.8)', // Primary blue
                                        'rgba(28, 200, 138, 0.8)', // Success green
                                        'rgba(246, 194, 62, 0.8)', // Warning yellow
                                        'rgba(231, 74, 59, 0.8)', // Danger red
                                        'rgba(141, 145, 172, 0.8)', // Secondary gray
                                        'rgba(54, 185, 204, 0.8)'  // Info cyan
                                    ] : 'rgba(78, 115, 223, 0.8)', // Default for bar/line
                                    borderColor: widget.type === 'pie' ? [
                                        'rgba(78, 115, 223, 1)',
                                        'rgba(28, 200, 138, 1)',
                                        'rgba(246, 194, 62, 1)',
                                        'rgba(231, 74, 59, 1)',
                                        'rgba(141, 145, 172, 1)',
                                        'rgba(54, 185, 204, 1)'
                                    ] : 'rgba(78, 115, 223, 1)',
                                    borderWidth: 1
                                }]
                            };

                            const chartOptions = {
                                responsive: true,
                                maintainAspectRatio: false,
                                plugins: {
                                    legend: {
                                        display: widget.type === 'pie' ? true : false,
                                        position: 'bottom'
                                    },
                                    title: {
                                        display: false, // Title is in the card header
                                    }
                                }
                            };
                            if (widget.type !== 'pie') {
                                chartOptions.scales = {
                                    x: {
                                        beginAtZero: true
                                    },
                                    y: {
                                        beginAtZero: true
                                    }
                                };
                            }

                            // Initialisation de Chart.js après que le canvas est dans le DOM
                            setTimeout(() => { // Petite pause pour s'assurer que le DOM est à jour
                                createChart(`chart-${widget.id}`, widget.type, chartData, chartOptions);
                            }, 0);

                        } else {
                            cardContent += `<p class="text-center text-danger">Données invalides pour le graphique.</p>`;
                            widgetCard.innerHTML = cardContent + `</div></div></div>`;
                            widgetsContainer.appendChild(widgetCard);
                        }
                    } else {
                        cardContent += `<p class="text-center text-danger">Colonnes X ou Y introuvables dans la source de données.</p>`;
                        widgetCard.innerHTML = cardContent + `</div></div></div>`;
                        widgetsContainer.appendChild(widgetCard);
                    }
                } else {
                    cardContent += `<p class="text-center text-danger">Source de données introuvable.</p>`;
                    widgetCard.innerHTML = cardContent + `</div></div></div>`;
                    widgetsContainer.appendChild(widgetCard);
                }
            } else if (widget.type === 'text') {
                cardContent += `<p class="text-center">Ceci est un widget de texte. Son contenu serait configuré ici.</p>`;
                // Future enhancement: Allow user to input custom text
                widgetCard.innerHTML = cardContent + `</div></div></div>`;
                widgetsContainer.appendChild(widgetCard);
            } else if (widget.type === 'map') {
                cardContent += `<div id="map-${widget.id}" style="height: 300px;"></div>`;
                widgetCard.innerHTML = cardContent + `</div></div></div>`;
                widgetsContainer.appendChild(widgetCard);

                // Initialisation de Leaflet après que la div est dans le DOM
                setTimeout(() => {
                    const map = L.map(`map-${widget.id}`).setView([50.4545, 4.8427], 13); // Centré sur Mons, Belgique
                    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
                        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                    }).addTo(map);
                    // Add a marker for example
                    L.marker([50.4545, 4.8427]).addTo(map)
                        .bindPopup('Bonjour de Mons!')
                        .openPopup();
                }, 0);
            } else {
                cardContent += `<p class="text-center text-danger">Type de widget non pris en charge: ${widget.type}</p>`;
                widgetCard.innerHTML = cardContent + `</div></div></div>`;
                widgetsContainer.appendChild(widgetCard);
            }

            // Ajouter l'écouteur d'événements pour le bouton de suppression après que le widget soit ajouté au DOM
            const deleteButton = widgetCard.querySelector('.delete-widget');
            if (deleteButton) {
                deleteButton.addEventListener('click', function() {
                    showCustomConfirm('Êtes-vous sûr de vouloir supprimer ce widget ?', function(confirmed) {
                        if (confirmed) {
                            deleteWidget(widget.id);
                        }
                    });
                });
            }
        });
    }

    // Fonction pour afficher une boîte de dialogue de confirmation personnalisée (réutilisée de table-upload.js)
    function showCustomConfirm(message, callback) {
        // Supprimer toute modal existante pour éviter les doublons
        $('#customConfirmModal').remove();

        const modalHtml = `
            <div class="modal fade" id="customConfirmModal" tabindex="-1" role="dialog" aria-labelledby="customConfirmModalLabel" aria-hidden="true">
                <div class="modal-dialog" role="document">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h5 class="modal-title" id="customConfirmModalLabel">Confirmation</h5>
                            <button type="button" class="close" data-dismiss="modal" aria-label="Close">
                                <span aria-hidden="true">&times;</span>
                            </button>
                        </div>
                        <div class="modal-body">
                            ${message}
                        </div>
                        <div class="modal-footer">
                            <button type="button" class="btn btn-secondary" data-dismiss="modal">Annuler</button>
                            <button type="button" class="btn btn-primary" id="confirmYesButton">Confirmer</button>
                        </div>
                    </div>
                </div>
            </div>
        `;
        $('body').append(modalHtml);
        $('#customConfirmModal').modal('show');

        $('#confirmYesButton').on('click', function() {
            $('#customConfirmModal').data('confirmed', true); // Marquer que le bouton Confirmer a été cliqué
            $('#customConfirmModal').modal('hide');
            callback(true);
        });

        $('#customConfirmModal').on('hidden.bs.modal', function (e) {
            // S'assurer que le callback est appelé même si la modal est fermée sans cliquer sur Confirmer
            if (!$(e.target).data('confirmed')) {
                 callback(false);
            }
            $(this).remove(); // Supprimer la modal du DOM après qu'elle soit cachée
        });
    }

    // Écouteur pour re-rendre les widgets lorsqu'un nouveau est créé
    document.addEventListener('widgetCreated', renderWidgets);

    // Rendre les widgets au chargement initial de la page
    renderWidgets();
});