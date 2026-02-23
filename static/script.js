document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const navItems = document.querySelectorAll('.nav-item');
    const views = document.querySelectorAll('.view-content');
    const viewTitle = document.getElementById('view-title');
    const runBtn = document.getElementById('run-btn');
    const dryRunToggle = document.getElementById('dry-run-toggle');
    const consoleOutput = document.getElementById('console-output');
    const activityList = document.getElementById('activity-list');
    const prospectsTableBody = document.getElementById('prospects-table-body');
    const addDataBtn = document.getElementById('add-data-btn');
    const fileInput = document.getElementById('file-upload-input');
    const logoutBtn = document.getElementById('logout-btn');

    // New Elements
    const prospectSearch = document.getElementById('prospect-search');
    const statusFilter = document.getElementById('status-filter');
    const manualAddBtn = document.getElementById('manual-add-btn');
    const exportCsvBtn = document.getElementById('export-csv-btn');
    const bulkDeleteBtn = document.getElementById('bulk-delete-btn');
    const addProspectModal = document.getElementById('add-prospect-modal');
    const addProspectForm = document.getElementById('add-prospect-form');
    const closeModalBtns = document.querySelectorAll('.close-modal');

    // State
    let currentView = 'dashboard';
    let isRunning = false;
    let selectedProspects = new Set();

    // --- Navigation ---
    navItems.forEach(item => {
        item.addEventListener('click', (e) => {
            e.preventDefault();
            const targetView = item.dataset.view;
            switchView(targetView);
        });
    });

    function switchView(viewName) {
        navItems.forEach(i => i.classList.remove('active'));
        const activeNav = document.querySelector(`[data-view="${viewName}"]`);
        if (activeNav) activeNav.classList.add('active');

        views.forEach(v => v.classList.remove('active'));
        const targetView = document.getElementById(`${viewName}-view`);
        if (targetView) targetView.classList.add('active');

        currentView = viewName;
        viewTitle.textContent = viewName.charAt(0).toUpperCase() + viewName.slice(1) + (viewName === 'dashboard' ? ' Overview' : '');

        if (viewName === 'prospects') fetchProspects();
        if (viewName === 'dashboard') {
            fetchStats();
            fetchFiles();
        }
    }

    // --- API Calls ---
    async function fetchStats() {
        try {
            const res = await fetch('/api/stats');
            if (res.status === 401) {
                window.location.href = '/login';
                return;
            }
            const data = await res.json();
            if (data.error) return;

            document.getElementById('stat-total-prospects').textContent = data.total_prospects || 0;
            document.getElementById('stat-total-sent').textContent = data.total_sent || 0;
            document.getElementById('stat-failed').textContent = data.failed || 0;
            document.getElementById('stat-replied').textContent = data.replied || 0;
            document.getElementById('stat-pending').textContent = data.pending || 0;
            document.getElementById('stat-followups').textContent = data.followups_sent || 0;
            document.getElementById('stat-opens').textContent = data.total_opens || 0;
        } catch (err) {
            console.error('Failed to fetch stats:', err);
        }
    }

    async function fetchFiles() {
        try {
            const res = await fetch('/api/files');
            const data = await res.json();
            const fileList = document.getElementById('file-list');

            fileList.innerHTML = '';
            if (!data.files || data.files.length === 0) {
                fileList.innerHTML = '<div class="empty">No files uploaded</div>';
                return;
            }
            data.files.forEach(file => {
                const item = document.createElement('div');
                const isExcel = file.endsWith('.xlsx') || file.endsWith('.xls');
                item.className = `file-item ${isExcel ? 'excel' : ''}`;
                item.innerHTML = `
                    <i data-lucide="${isExcel ? 'file-spreadsheet' : 'file-text'}"></i>
                    <span>${file}</span>
                `;
                fileList.appendChild(item);
            });
            lucide.createIcons();
        } catch (err) {
            console.error('Failed to fetch files:', err);
        }
    }

    async function fetchProspects() {
        const search = prospectSearch.value;
        const status = statusFilter.value;
        try {
            const res = await fetch(`/api/prospects?search=${encodeURIComponent(search)}&status=${status}`);
            if (res.status === 401) {
                window.location.href = '/login';
                return;
            }
            const prospects = await res.json();

            prospectsTableBody.innerHTML = '';
            if (prospects.length === 0) {
                prospectsTableBody.innerHTML = '<tr><td colspan="8" style="text-align:center; padding: 40px;">No prospects found</td></tr>';
                return;
            }

            prospects.forEach(p => {
                const row = document.createElement('tr');
                const isSelected = selectedProspects.has(p.id);
                row.innerHTML = `
                    <td><input type="checkbox" class="prospect-select" data-id="${p.id}" ${isSelected ? 'checked' : ''}></td>
                    <td>${p.name || 'Unknown'}</td>
                    <td>${p.email}</td>
                    <td>${p.company}</td>
                    <td><span class="status-badge status-${p.status.toLowerCase()}">${p.status}</span></td>
                    <td>
                        <select class="stage-select followup-dropdown" data-id="${p.id}">
                            <option value="">Stage...</option>
                            <option value="1">Stage 1</option>
                            <option value="2">Stage 2</option>
                            <option value="3">Stage 3</option>
                        </select>
                    </td>
                    <td>${p.last_followup_date ? new Date(p.last_followup_date).toLocaleDateString() : '-'}</td>
                    <td>
                        <div class="row-actions">
                            <button class="btn btn-icon mark-replied" data-id="${p.id}" title="Mark as Replied"><i data-lucide="check-circle"></i></button>
                            <button class="btn btn-icon delete-prospect" data-id="${p.id}" title="Delete"><i data-lucide="trash-2"></i></button>
                        </div>
                    </td>
                `;
                prospectsTableBody.appendChild(row);
            });
            lucide.createIcons();
            attachTableEvents();
        } catch (err) {
            console.error('Failed to fetch prospects:', err);
        }
    }

    function attachTableEvents() {
        // Selection
        document.querySelectorAll('.prospect-select').forEach(cb => {
            cb.addEventListener('change', () => {
                const id = parseInt(cb.dataset.id);
                if (cb.checked) selectedProspects.add(id);
                else selectedProspects.delete(id);
            });
        });

        // Follow-up dropdown
        document.querySelectorAll('.followup-dropdown').forEach(select => {
            select.addEventListener('change', async () => {
                const id = select.dataset.id;
                const stage = select.value;
                if (!stage) return;

                if (!confirm(`Send Stage ${stage} follow-up email now?`)) {
                    select.value = '';
                    return;
                }

                try {
                    const res = await fetch(`/api/campaigns/send-followup?prospect_id=${id}&stage=${stage}`, { method: 'POST' });
                    const data = await res.json();
                    if (res.ok) {
                        showNotification('Follow-up sent!', 'success');
                        fetchProspects();
                    } else {
                        showNotification(data.detail || 'Failed to send', 'error');
                    }
                } catch (err) {
                    showNotification('Error sending follow-up', 'error');
                }
            });
        });

        // Mark as Replied
        document.querySelectorAll('.mark-replied').forEach(btn => {
            btn.addEventListener('click', async () => {
                const id = btn.dataset.id;
                try {
                    const res = await fetch(`/api/prospects/${id}`, {
                        method: 'PATCH',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ status: 'Replied' })
                    });
                    if (res.ok) {
                        showNotification('Marked as Replied', 'success');
                        fetchProspects();
                    }
                } catch (err) {
                    console.error(err);
                }
            });
        });

        // Single Delete
        document.querySelectorAll('.delete-prospect').forEach(btn => {
            btn.addEventListener('click', async () => {
                const id = parseInt(btn.dataset.id);
                if (!confirm('Delete this prospect?')) return;
                try {
                    const res = await fetch('/api/prospects', {
                        method: 'DELETE',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify([id])
                    });
                    if (res.ok) {
                        showNotification('Prospect deleted', 'success');
                        fetchProspects();
                    } else {
                        showNotification('Delete failed', 'error');
                    }
                } catch (err) {
                    console.error(err);
                    showNotification('Error deleting prospect', 'error');
                }
            });
        });
    }

    // --- Search & Filters ---
    let searchTimeout;
    prospectSearch.addEventListener('input', () => {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(fetchProspects, 500);
    });

    statusFilter.addEventListener('change', fetchProspects);

    // --- Add Prospect Modal ---
    manualAddBtn.addEventListener('click', () => {
        addProspectModal.classList.add('active');
    });

    closeModalBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            addProspectModal.classList.remove('active');
        });
    });

    addProspectForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const formData = new FormData(addProspectForm);
        const data = Object.fromEntries(formData.entries());
        data.status = 'Pending';

        try {
            const res = await fetch('/api/prospects/add', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            if (res.ok) {
                showNotification('Prospect added successfully', 'success');
                addProspectModal.classList.remove('active');
                addProspectForm.reset();
                if (currentView === 'prospects') fetchProspects();
            } else {
                const err = await res.json();
                showNotification(err.detail || 'Failed to add prospect', 'error');
            }
        } catch (err) {
            showNotification('Server error', 'error');
        }
    });

    // --- Bulk Actions ---
    bulkDeleteBtn.addEventListener('click', async () => {
        if (selectedProspects.size === 0) {
            showNotification('No prospects selected', 'info');
            return;
        }
        if (!confirm(`Delete ${selectedProspects.size} selected prospects?`)) return;

        try {
            await fetch('/api/prospects', {
                method: 'DELETE',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(Array.from(selectedProspects))
            });
            selectedProspects.clear();
            const selectAll = document.getElementById('select-all');
            if (selectAll) selectAll.checked = false;
            fetchProspects();
            showNotification('Deleted selected prospects', 'success');
        } catch (err) {
            console.error(err);
            showNotification('Failed to delete', 'error');
        }
    });

    exportCsvBtn.addEventListener('click', () => {
        window.location.href = '/api/prospects/export';
    });

    // --- Automation Trigger ---
    runBtn.addEventListener('click', async () => {
        if (isRunning) return;

        if (!confirm('Start the outreach campaign for all new prospects?')) return;

        isRunning = true;
        runBtn.disabled = true;
        const btnText = runBtn.querySelector('span');
        if (btnText) btnText.textContent = 'Automation Running...';

        const sysStatus = document.getElementById('system-status');
        if (sysStatus) sysStatus.textContent = 'Processing...';

        try {
            const isDryRun = dryRunToggle.checked;
            const res = await fetch(`/api/run?dry_run=${isDryRun}`, { method: 'POST' });
            if (res.status === 401) {
                window.location.href = '/login';
                return;
            }
            showNotification('Outreach campaign started!', 'success');
            switchView('logs');
        } catch (err) {
            showNotification('Failed to start campaign', 'error');
            isRunning = false;
        }
    });

    // --- Log Streaming ---
    const evtSource = new EventSource("/api/logs");
    evtSource.onmessage = (event) => {
        const data = JSON.parse(event.data);
        appendLog(data.message, data.type);

        if (data.type === 'finish') {
            isRunning = false;
            runBtn.disabled = false;
            const btnText = runBtn.querySelector('span');
            if (btnText) btnText.textContent = 'Start Campaign';
            const sysStatus = document.getElementById('system-status');
            if (sysStatus) sysStatus.textContent = 'System Ready';
            fetchStats();
        }

        // Refresh views if something changed
        if (data.type === 'success' || data.type === 'error') {
            if (currentView === 'prospects') fetchProspects();
            if (currentView === 'dashboard') fetchStats();
        }
    };

    // --- File Upload ---
    addDataBtn.addEventListener('click', () => {
        fileInput.click();
    });

    fileInput.addEventListener('change', async (e) => {
        const file = e.target.files[0];
        if (!file) return;

        const formData = new FormData();
        formData.append('file', file);

        showNotification(`Uploading ${file.name}...`, 'info');

        try {
            const res = await fetch('/api/upload', {
                method: 'POST',
                body: formData
            });

            if (res.status === 401) {
                window.location.href = '/login';
                return;
            }

            if (res.ok) {
                showNotification('Upload successful!', 'success');
                fetchFiles();
                if (currentView === 'prospects') fetchProspects();
                fetchStats();
            } else {
                const err = await res.json();
                showNotification(err.detail || 'Upload failed', 'error');
            }
        } catch (err) {
            console.error('Server error during upload', 'error');
        } finally {
            fileInput.value = ''; // Reset input
        }
    });

    // --- Logout ---
    logoutBtn.addEventListener('click', async (e) => {
        e.preventDefault();
        try {
            await fetch('/api/logout', { method: 'POST' });
            window.location.href = '/login';
        } catch (err) {
            console.error(err);
        }
    });

    function appendLog(message, type) {
        if (!consoleOutput) return;
        const line = document.createElement('div');
        line.className = `log-line ${type}`;
        line.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;
        consoleOutput.appendChild(line);
        consoleOutput.scrollTop = consoleOutput.scrollHeight;

        // Also update activity feed if on dashboard
        if (type === 'success' || type === 'error' || type === 'start') {
            if (!activityList) return;
            const activityItem = document.createElement('div');
            activityItem.className = 'activity-item';
            activityItem.textContent = message;

            if (activityList.querySelector('.empty')) activityList.innerHTML = '';
            activityList.prepend(activityItem);
            if (activityList.children.length > 5) activityList.lastChild.remove();
        }
    }

    // --- UI Helpers ---
    function showNotification(message, type) {
        const container = document.getElementById('notification-container');
        if (!container) return;
        const notification = document.createElement('div');
        notification.className = `notification ${type}`;

        let icon = 'info';
        if (type === 'success') icon = 'check-circle';
        if (type === 'error') icon = 'alert-circle';

        notification.innerHTML = `
            <i data-lucide="${icon}"></i>
            <span>${message}</span>
        `;
        container.appendChild(notification);
        lucide.createIcons();

        setTimeout(() => {
            notification.style.opacity = '0';
            notification.style.transform = 'translateX(20px)';
            setTimeout(() => notification.remove(), 300);
        }, 3000);
    }

    // Initial load
    fetchStats();
    fetchFiles();
});
