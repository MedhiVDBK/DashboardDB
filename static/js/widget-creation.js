// widget-creation.js
// Ce fichier gère la logique de création de nouveaux widgets à partir de données chargées.

document.addEventListener('DOMContentLoaded', function() {
    const createWidgetButton = document.getElementById('createWidgetButton');
    const widgetModal = $('#widgetCreationModal'); // Utilisation de jQuery pour la modal Bootstrap
    const widgetTypeSelect = document.getElementById('widgetType');
    const dataSourceSelect = document.getElementById('dataSourceSelect');
    const chartOptionsDiv = document.getElementById('chartOptions');
    const xColumnSelect = document.getElementById('xColumn');
    const yColumnSelect = document.getElementById('yColumn');
    const widgetTitleInput = document.getElementById('widgetTitle');
    const saveWidgetButton = document.getElementById('saveWidget');
    const widgetCreationStatus = document.getElementById('widgetCreationStatus');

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

    // Remplir la liste des sources de données (fichiers CSV/XLSX déjà chargés)
    function populateDataSources() {
        dataSourceSelect.innerHTML = '<option value="">-- Sélectionner une source de données --</option>';
        const files = getStoredFiles(); // Fonction de table-upload.js
        if (files) {
            for (const fileName in files) {
                const option = document.createElement('option');
                option.value = fileName;
                option.textContent = fileName;
                dataSourceSelect.appendChild(option);
            }
        }
    }

    // Mettre à jour les colonnes disponibles lorsque la source de données change
    dataSourceSelect.addEventListener('change', function() {
        const selectedFile = this.value;
        xColumnSelect.innerHTML = '<option value="">-- Sélectionner une colonne X --</option>';
        yColumnSelect.innerHTML = '<option value="">-- Sélectionner une colonne Y --</option>';

        if (selectedFile) {
            const fileData = getFileData(selectedFile);
            if (fileData && fileData.headers) {
                fileData.headers.forEach(header => {
                    const xOption = document.createElement('option');
                    xOption.value = header;
                    xOption.textContent = header;
                    xColumnSelect.appendChild(xOption);

                    const yOption = document.createElement('option');
                    yOption.value = header;
                    yOption.textContent = header;
                    yColumnSelect.appendChild(yOption);
                });
            }
        }
    });

    // Afficher/masquer les options de graphique selon le type de widget
    widgetTypeSelect.addEventListener('change', function() {
        const selectedType = this.value;
        if (selectedType === 'bar' || selectedType === 'line' || selectedType === 'pie') {
            chartOptionsDiv.classList.remove('d-none');
        } else {
            chartOptionsDiv.classList.add('d-none');
        }
        // Gérer d'autres types de widgets ici si nécessaire (ex: carte, texte)
    });

    // Ouvrir la modal de création de widget
    createWidgetButton.addEventListener('click', function() {
        populateDataSources();
        widgetModal.modal('show');
        // Réinitialiser le formulaire
        widgetTitleInput.value = '';
        widgetTypeSelect.value = '';
        dataSourceSelect.value = '';
        chartOptionsDiv.classList.add('d-none');
        xColumnSelect.innerHTML = '<option value="">-- Sélectionner une colonne X --</option>';
        yColumnSelect.innerHTML = '<option value="">-- Sélectionner une colonne Y --</option>';
        widgetCreationStatus.textContent = '';
    });

    // Enregistrer le widget
    saveWidgetButton.addEventListener('click', function() {
        const title = widgetTitleInput.value.trim();
        const type = widgetTypeSelect.value;
        const dataSource = dataSourceSelect.value;
        const xColumn = xColumnSelect.value;
        const yColumn = yColumnSelect.value;

        if (!title || !type || (type !== 'text' && type !== 'map' && (!dataSource || !xColumn || !yColumn))) {
            widgetCreationStatus.textContent = 'Veuillez remplir tous les champs requis pour le widget.';
            widgetCreationStatus.classList.remove('text-success');
            widgetCreationStatus.classList.add('text-danger');
            return;
        }

        const widgetId = 'widget-' + Date.now(); // ID unique pour le widget
        let newWidget = {
            id: widgetId,
            title: title,
            type: type,
            dataSource: dataSource
        };

        if (type === 'bar' || type === 'line' || type === 'pie') {
            newWidget.xColumn = xColumn;
            newWidget.yColumn = yColumn;
        }
        // Ajouter la logique pour d'autres types de widgets si besoin

        saveWidget(newWidget); // Sauvegarder le widget dans le localStorage
        widgetCreationStatus.textContent = 'Widget créé avec succès !';
        widgetCreationStatus.classList.remove('text-danger');
        widgetCreationStatus.classList.add('text-success');

        // Fermer la modal après un court délai pour que l'utilisateur voie le message de succès
        setTimeout(() => {
            widgetModal.modal('hide');
            // Déclencher un événement personnalisé pour informer widget-display.js qu'un nouveau widget a été créé
            document.dispatchEvent(new CustomEvent('widgetCreated'));
        }, 1000);
    });

    // Fonction pour sauvegarder un widget dans le localStorage
    function saveWidget(widget) {
        let widgets = JSON.parse(localStorage.getItem('dashboardWidgets') || '[]');
        widgets.push(widget);
        localStorage.setItem('dashboardWidgets', JSON.stringify(widgets));
    }

    // Helper function to get stored files (reusing logic from table-upload.js)
    function getStoredFiles() {
        try {
            const files = localStorage.getItem('uploadedFiles');
            return files ? JSON.parse(files) : {};
        } catch (e) {
            console.error("Erreur lors de la lecture des fichiers téléchargés:", e);
            return {};
        }
    }
});
