// widget-display.js
// Affiche les widgets sur une page donnée

document.addEventListener('DOMContentLoaded', async function() {
    const widgetsContainer = document.getElementById('widgetsContainer');
    const currentPagePath = window.location.pathname.split('/').pop();
    
    function createChart(canvasId, type, data, config,index) {
        const ctx = document.getElementById(canvasId).getContext('2d');
        
        // Grouper les données pour les graphiques (nombre d'occurrences par valeur de colonne)
        const counts = {};
        data.forEach(row => {
            
            //const value = row[config.dataColumn];
            const value = row[index];
            counts[value] = (counts[value] || 0) + 1;
        });

        const labels = Object.keys(counts);
        const values = Object.values(counts);
        
        const chartData = {
            labels: labels,
            datasets: [{
                label: config.dataColumn,
                data: values,
                backgroundColor: type === 'pie' ? [
                    'rgba(255, 99, 132, 0.5)', 'rgba(54, 162, 235, 0.5)', 'rgba(255, 206, 86, 0.5)',
                    'rgba(75, 192, 192, 0.5)', 'rgba(153, 102, 255, 0.5)', 'rgba(255, 159, 64, 0.5)'
                ] : 'rgba(78, 115, 223, 0.5)',
                borderColor: type === 'pie' ? [
                    'rgba(255, 99, 132, 1)', 'rgba(54, 162, 235, 1)', 'rgba(255, 206, 86, 1)',
                    'rgba(75, 192, 192, 1)', 'rgba(153, 102, 255, 1)', 'rgba(255, 159, 64, 1)'
                ] : 'rgba(78, 115, 223, 1)',
                borderWidth: 1
            }]
        };

        const chartOptions = {
            maintainAspectRatio: false,
            responsive: true,
            legend: {
                display: type === 'pie'
            },
            tooltips: {
                backgroundColor: "rgb(255,255,255)",
                bodyFontColor: "#858796",
                borderColor: '#dddfeb',
                borderWidth: 1,
                xPadding: 15,
                yPadding: 15,
                displayColors: false,
                caretPadding: 10,
            },
            scales: {
                xAxes: [{
                    display: type !== 'pie',
                    gridLines: {
                        display: false,
                        drawBorder: false
                    },
                    ticks: {
                        maxTicksLimit: 6
                    }
                }],
                yAxes: [{
                    display: type !== 'pie',
                    ticks: {
                        maxTicksLimit: 5,
                        padding: 10,
                        beginAtZero: true
                    },
                    gridLines: {
                        color: "rgb(234, 236, 244)",
                        zeroLineColor: "rgb(234, 236, 244)",
                        drawBorder: false,
                        borderDash: [2],
                        zeroLineBorderDash: [2]
                    }
                }],
            },
        };

        new Chart(ctx, {
            type: type,
            data: chartData,
            options: chartOptions
        });
    }
    
    function renderTextualWidget(widget, container) {
        const card = document.createElement('div');
        card.className = 'col-xl-4 col-lg-6 mb-4';
        card.innerHTML = `
            <div class="card shadow h-100 py-2">
                <div class="card-body">
                    <div class="row no-gutters align-items-center">
                        <div class="col mr-2">
                            <div class="text-xs font-weight-bold text-primary text-uppercase mb-1">
                                ${widget.widget_name}
                            </div>
                            <div class="h5 mb-0 font-weight-bold text-gray-800">
                                <p>${widget.config.text_content}</p>
                            </div>
                        </div>
                        <div class="col-auto">
                            <button class="btn btn-sm btn-danger delete-widget-btn" data-widget-id="${widget.id}">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        `;
        container.appendChild(card);
    }
    
    async function renderWidgets() {
        widgetsContainer.innerHTML = '';
        
        try {
            const response = await fetch(`/api/widgets?destination_page=${currentPagePath}`);
            const widgets = await response.json();
            
            if (widgets.length === 0) {
                widgetsContainer.innerHTML = '<div class="col-12"><p>Aucun widget disponible pour cette page.</p></div>';
                return;
            }

            for (const widget of widgets) {
                const card = document.createElement('div');
                card.className = 'col-xl-6 col-lg-6 mb-4';
                
                if (widget.widget_type === 'textual') {
                    renderTextualWidget(widget, widgetsContainer);
                    continue;
                }
                
                card.innerHTML = `
                    <div class="card shadow h-100">
                        <div class="card-header py-3 d-flex flex-row align-items-center justify-content-between">
                            <h6 class="m-0 font-weight-bold text-primary">${widget.widget_name}</h6>
                            <div class="dropdown no-arrow">
                                <a class="dropdown-toggle" href="#" role="button" id="dropdownMenuLink" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
                                    <i class="fas fa-ellipsis-v fa-sm fa-fw text-gray-400"></i>
                                </a>
                                <div class="dropdown-menu dropdown-menu-right shadow animated--fade-in" aria-labelledby="dropdownMenuLink">
                                    <div class="dropdown-header">Actions:</div>
                                    <button class="dropdown-item delete-widget-btn" data-widget-id="${widget.id}">Supprimer</button>
                                </div>
                            </div>
                        </div>
                        <div class="card-body">
                            <div class="chart-area">
                                <canvas id="widgetChart-${widget.id}"></canvas>
                            </div>
                        </div>
                    </div>
                `;
                widgetsContainer.appendChild(card);
                
                try {
                    const dataResponse = await fetch(`/api/widget/${widget.id}/data`);
                    const widgetData = await dataResponse.json();
                    console.log('Données du widget:', widgetData);
                    
                    if (dataResponse.ok && widgetData.csvData) {

                        column = widgetData.configData.dataColumn;
                        index = widgetData.csvData.headers.indexOf(column);
                        createChart(`widgetChart-${widget.id}`, widget.widget_type, widgetData.csvData.data, widgetData.configData,index);
                    } else {
                        console.error('Erreur lors de la récupération des données pour le widget:', widgetData.error);
                    }
                } catch (error) {
                    console.error('Erreur réseau lors de la récupération des données du widget:', error);
                }
            }
            
            document.querySelectorAll('.delete-widget-btn').forEach(button => {
                button.addEventListener('click', async function() {
                    const widgetId = this.dataset.widgetId;
                    const confirmation = confirm('Êtes-vous sûr de vouloir supprimer ce widget ?');
                    if (confirmation) {
                        try {
                            const response = await fetch(`/api/widgets/${widgetId}`, { method: 'DELETE' });
                            const result = await response.json();
                            if (response.ok) {
                                alert(result.message);
                                renderWidgets();
                            } else {
                                alert(result.error);
                            }
                        } catch (error) {
                            console.error('Erreur lors de la suppression du widget:', error);
                        }
                    }
                });
            });
        } catch (error) {
            console.error('Erreur lors du chargement des widgets:', error);
            widgetsContainer.innerHTML = '<div class="col-12"><p>Erreur lors du chargement des widgets.</p></div>';
        }
    }

    document.addEventListener('widgetCreated', renderWidgets);
    renderWidgets();
});