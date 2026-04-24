document.addEventListener('DOMContentLoaded', async () => {
    try {
        const response = await fetch('/api/summary');
        if (!response.ok) throw new Error('Failed to fetch summary data');
        const data = await response.json();
        
        renderParams(data.args);
        renderOverallStats(data.overall);
        renderCategories(data.categories);
        setupSearch();
    } catch (error) {
        console.error('Error initializing application:', error);
        document.getElementById('categoriesContainer').innerHTML = 
            `<div class="glass-card"><p style="color: var(--error)">Failed to load data. Ensure backend is running and data is extracted.</p></div>`;
    }
});

function renderParams(args) {
    const table = document.getElementById('paramsTable');
    let html = '';
    const importantParams = ['model', 'model_provider', 'model_api_key', 'ground_model', 'ground_api_key', 'action_space', 'observation_type', 'max_steps'];
    
    for (const key of importantParams) {
        if (args[key] !== undefined) {
            html += `<tr><th>${key}</th><td>${args[key]}</td></tr>`;
        }
    }
    table.innerHTML = html;
}

function renderOverallStats(overall) {
    document.getElementById('totalScore').textContent = overall.total_score.toFixed(2);
    document.getElementById('totalTasks').textContent = overall.total_tasks;
    document.getElementById('avgScore').textContent = overall.avg_score.toFixed(4);
    document.getElementById('avgSteps').textContent = overall.avg_steps.toFixed(2);
}

function renderCategories(categories) {
    const container = document.getElementById('categoriesContainer');
    let html = '';

    for (const [catName, catData] of Object.entries(categories)) {
        let tasksHtml = `
            <table class="tasks-table">
                <thead>
                    <tr>
                        <th>Task ID</th>
                        <th>Score</th>
                        <th>Steps</th>
                    </tr>
                </thead>
                <tbody>
        `;

        catData.tasks.forEach(task => {
            tasksHtml += `
                <tr class="task-row" data-taskid="${task.task_id}" onclick="window.location.href='/task?category=${catName}&id=${task.task_id}'">
                    <td style="font-family: monospace;">${task.task_id}</td>
                    <td>
                        <span class="badge ${task.score > 0.5 ? 'success' : (task.score == 0 ? 'error' : '')}">
                            ${task.score.toFixed(2)}
                        </span>
                    </td>
                    <td>${task.steps}</td>
                </tr>
            `;
        });

        tasksHtml += `</tbody></table>`;

        html += `
            <div class="category-item" data-category="${catName}">
                <div class="category-header" onclick="this.parentElement.classList.toggle('active')">
                    <div class="category-title">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path>
                        </svg>
                        ${catName}
                    </div>
                    <div class="category-stats">
                        <span>Tasks: <strong>${catData.total_tasks}</strong></span>
                        <span>Avg Score: <strong>${catData.avg_score.toFixed(2)}</strong></span>
                        <span>Avg Steps: <strong>${catData.avg_steps.toFixed(1)}</strong></span>
                    </div>
                </div>
                <div class="category-content glass-card" style="margin-top: 1rem;">
                    ${tasksHtml}
                </div>
            </div>
        `;
    }

    container.innerHTML = html;
}

function setupSearch() {
    const searchInput = document.getElementById('taskSearch');
    
    searchInput.addEventListener('input', (e) => {
        const query = e.target.value.toLowerCase().trim();
        const categories = document.querySelectorAll('.category-item');
        
        categories.forEach(category => {
            let hasVisibleTask = false;
            const rows = category.querySelectorAll('.task-row');
            
            rows.forEach(row => {
                const taskId = row.getAttribute('data-taskid').toLowerCase();
                if (taskId.includes(query)) {
                    row.style.display = '';
                    hasVisibleTask = true;
                } else {
                    row.style.display = 'none';
                }
            });
            
            if (hasVisibleTask) {
                category.style.display = '';
                if (query.length > 0) {
                    // Auto-expand if searching and found matches
                    category.classList.add('active');
                }
            } else {
                category.style.display = 'none';
                category.classList.remove('active');
            }
            
            // if query is empty, collapse all except those manually opened (we just remove active for simplicity)
            if (query.length === 0) {
                category.classList.remove('active');
            }
        });
    });
}
