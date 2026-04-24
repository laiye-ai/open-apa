document.addEventListener('DOMContentLoaded', async () => {
    const urlParams = new URLSearchParams(window.location.search);
    const category = urlParams.get('category');
    const taskId = urlParams.get('id');

    if (!category || !taskId) {
        document.getElementById('taskSubtitle').textContent = "Error: Missing parameters";
        return;
    }

    try {
        const response = await fetch(`/api/task/${category}/${taskId}`);
        if (!response.ok) throw new Error('Failed to fetch task data');
        const data = await response.json();
        
        // Use the returned task description if available, otherwise just use ID
        const displaySubtitle = data.task_description 
            ? `<b>Description:</b> ${data.task_description}<br><br><span style="color: var(--text-secondary); font-size: 0.9rem;">Category: ${category} | Task ID: ${taskId}</span>`
            : `Category: ${category} | Task ID: ${taskId}`;
            
        document.getElementById('taskSubtitle').innerHTML = displaySubtitle;
        
        renderHeader(data);
        renderTimeline(data, category, taskId);
        setupScrollSpy();
    } catch (error) {
        console.error('Error fetching task:', error);
        document.getElementById('timelineContainer').innerHTML = 
            `<div class="glass-card"><p style="color: var(--error)">Failed to load task details.</p></div>`;
    }
});

function renderHeader(data) {
    document.getElementById('taskTitle').innerHTML = `
        Task Details 
        <span class="badge ${data.score > 0.5 ? 'success' : (data.score == 0 ? 'error' : '')}" style="vertical-align: middle; margin-left: 1rem;">
            Score: ${data.score.toFixed(2)}
        </span>
    `;
    
    if (data.execution_plan) {
        document.getElementById('executionPlanContent').textContent = data.execution_plan;
        document.getElementById('executionPlanContainer').style.display = 'block';
    }
}

function renderTimeline(data, category, taskId) {
    const container = document.getElementById('timelineContainer');
    const sidebar = document.getElementById('sidebarLinks');
    let html = '';
    
    let sidebarHtml = `<a href="#top" class="sidebar-link active" id="nav-step-top">Top</a>`;
    if (data.execution_plan) {
        sidebarHtml += `<a href="#executionPlanContainer" class="sidebar-link" id="nav-step-plan">Execution Plan</a>`;
    }

    data.details.forEach((step, index) => {
        // Build sidebar navigation
        sidebarHtml += `<a href="#step-card-${step.step_num}" class="sidebar-link" id="nav-step-${step.step_num}">Step ${step.step_num}</a>`;

        // Base URL for media
        const mediaBaseUrl = `/media/${category}/${taskId}`;
        
        // Build Step Info Tags
        let stepInfoHtml = '';
        if (step.timestamp) {
            stepInfoHtml += `<span class="timestamp-tag">Step Time: ${step.timestamp}</span>`;
        }
        
        let stepInfoContainer = stepInfoHtml ? `<div class="usage-stats">${stepInfoHtml}</div>` : '';

        // Setup tabs
        let tabsHtml = '';
        let contentsHtml = '';
        
        const addTab = (id, label, content, isActive = false, extraHtml = '') => {
            if (!content) return;
            tabsHtml += `<button class="tab-btn ${isActive ? 'active' : ''}" onclick="switchTab(this, 'step${index}-${id}')">${label}</button>`;
            contentsHtml += `<div id="step${index}-${id}" class="tab-content ${isActive ? 'active' : ''}">${extraHtml}${escapeHtml(content)}</div>`;
        };
        
        const buildUsageBadge = (usageObj) => {
            if (!usageObj) return '';
            let html = '<div style="margin-bottom: 10px;">';
            if (usageObj.duration) {
                html += `<span class="timestamp-tag" style="margin-right: 10px;">Time: ${usageObj.duration}s</span>`;
            }
            if (usageObj.usage) {
                let u = usageObj.usage;
                let totalIn = u.input_tokens || 0;
                let totalOut = u.output_tokens || 0;
                if (totalIn > 0 || totalOut > 0) {
                    html += `<span class="usage-tag">Tokens: ${totalIn} in / ${totalOut} out</span>`;
                }
            }
            html += '</div>';
            return html;
        };

        addTab('reflection', 'Reflection', step.reflection, true, buildUsageBadge(step.reflection_usage));
        addTab('cot', 'Agent Thought', step.agent_thought, !step.reflection, buildUsageBadge(step.agent_thought_usage));
        addTab('action', 'Raw Action', step.action_code);
        addTab('pyautogui', 'PyAutoGUI Code', step.pyautogui_code);
        
        // Grounding string builder
        if (step.grounding_results && step.grounding_results.length > 0) {
            let groundingExtraHtml = '';
            let groundingStr = '';
            step.grounding_results.forEach((g, i) => {
                if (g.usage || g.duration) {
                    groundingExtraHtml += `<div style="margin-bottom: 5px;"><strong>Query ${i+1}:</strong> `;
                    if (g.duration) {
                        groundingExtraHtml += `<span class="timestamp-tag" style="margin-right: 10px;">Time: ${g.duration}s</span>`;
                    }
                    if (g.usage) {
                        let totalIn = g.usage.input_tokens || 0;
                        let totalOut = g.usage.output_tokens || 0;
                        if (totalIn > 0 || totalOut > 0) {
                            groundingExtraHtml += `<span class="usage-tag">Tokens: ${totalIn} in / ${totalOut} out</span>`;
                        }
                    }
                    groundingExtraHtml += `</div>`;
                }
                groundingStr += `=== Grounding Query ${i+1} ===\n`;
                groundingStr += `Query: ${g.query}\n`;
                groundingStr += `Response: ${g.response}\n`;
                if (g.parsed_info) {
                    groundingStr += `Analysis: ${g.parsed_info}\n`;
                }
                groundingStr += `\n`;
            });
            if (groundingExtraHtml) {
                groundingExtraHtml = `<div style="margin-bottom: 15px; padding-bottom: 10px; border-bottom: 1px solid #eee;">${groundingExtraHtml}</div>`;
            }
            addTab('grounding', 'Grounding', groundingStr, false, groundingExtraHtml);
        }

        // Determine images with labels
        let imagesHtml = `
            <div class="image-container">
                <img src="${mediaBaseUrl}/${step.screenshot}" alt="Step ${step.step_num} Screen" onclick="openModal(this.src)" onerror="this.style.display='none'">
                <div class="image-label">Full Screen Screenshot</div>
            </div>`;
            
        if (step.media_files && step.media_files.length > 0) {
            step.media_files.forEach(m => {
                let label = m.type === 'mark' ? 'Grounding Target (Mark)' : 'Grounding Sub-region (Crop)';
                imagesHtml += `
                <div class="image-container" style="margin-top: 1.5rem;">
                    <img src="${mediaBaseUrl}/${m.file}" alt="${m.type}" onclick="openModal(this.src)" onerror="this.style.display='none'">
                    <div class="image-label">${label}</div>
                </div>`;
            });
        }

        html += `
            <div class="step-card glass-card" id="step-card-${step.step_num}">
                <div class="step-marker"></div>
                <div class="step-media">
                    <h3 style="margin-bottom: 0.5rem; color: var(--accent-primary);">Step ${step.step_num}</h3>
                    ${stepInfoContainer}
                    ${imagesHtml}
                </div>
                <div class="step-data">
                    <div class="tabs">
                        ${tabsHtml || '<span style="color: var(--text-secondary); padding: 0.5rem;">No detailed logs available for this step</span>'}
                    </div>
                    ${contentsHtml}
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
    sidebar.innerHTML = sidebarHtml;
}

function switchTab(btn, targetId) {
    const stepData = btn.closest('.step-data');
    stepData.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    stepData.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(targetId).classList.add('active');
}

// Modal Logic
function openModal(src) {
    const modal = document.getElementById('imageModal');
    const modalImg = document.getElementById('modalImage');
    modalImg.src = src;
    modal.classList.add('active');
    document.body.style.overflow = 'hidden'; // Prevent background scrolling
}

function closeModal() {
    const modal = document.getElementById('imageModal');
    modal.classList.remove('active');
    document.body.style.overflow = '';
}

// ScrollSpy logic for sidebar navigation
function setupScrollSpy() {
    const sections = Array.from(document.querySelectorAll('.step-card'));
    const topSection = document.getElementById('top');
    const planSection = document.getElementById('executionPlanContainer');
    
    if (planSection) sections.unshift(planSection);
    if (topSection) sections.unshift(topSection);
    
    const navLinks = document.querySelectorAll('.sidebar-link');
    
    window.addEventListener('scroll', () => {
        let current = '';
        sections.forEach(section => {
            if (section.style.display === 'none') return;
            const sectionTop = section.offsetTop || 0;
            if (scrollY >= (sectionTop - 150)) {
                current = section.getAttribute('id');
            }
        });

        if (!current && sections.length > 0) current = sections[0].getAttribute('id');

        navLinks.forEach(link => {
            link.classList.remove('active');
            if (link.getAttribute('href') === `#${current}`) {
                link.classList.add('active');
            }
        });
    });
    
    // Trigger scroll event on load to highlight the correct item initially
    window.dispatchEvent(new Event('scroll'));
}

function escapeHtml(unsafe) {
    if (typeof unsafe !== 'string') return '';
    return unsafe
         .replace(/&/g, "&amp;")
         .replace(/</g, "&lt;")
         .replace(/>/g, "&gt;")
         .replace(/"/g, "&quot;")
         .replace(/'/g, "&#039;");
}
