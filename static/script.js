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
    let currentSequenceId = null;
    let sequenceSteps = [];
    let currentUser = null;
    let currentProspectForMsg = null;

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
        if (viewName === 'sequences') fetchSequences();
        if (viewName === 'settings') fetchCRMSettings();
        if (viewName === 'team') fetchUsers();
        if (viewName === 'accounts') fetchAccounts();
        if (viewName === 'analytics') fetchAnalytics();
        if (viewName === 'dashboard') {
            fetchStats();
            fetchFiles();
        }
    }

    async function fetchMe() {
        try {
            const res = await fetch('/api/me');
            if (res.ok) {
                currentUser = await res.json();
                if (currentUser.role === 'admin') {
                    document.querySelectorAll('.admin-only').forEach(el => el.style.display = 'flex');
                }
                const userTag = document.createElement('span');
                userTag.className = 'user-tag';
                userTag.innerHTML = `<i data-lucide="user"></i> ${currentUser.username} (${currentUser.role})`;
                document.querySelector('.logo-container').appendChild(userTag);
                lucide.createIcons();
            }
        } catch (err) {
            console.error('Failed to fetch user context');
        }
    }

    // --- API Calls ---
    async function fetchStats() {
        try {
            const res = await fetch('/api/stats');
            if (res.status === 401) {
                console.warn('API returned 401. Auth is disabled.');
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
                console.warn('API returned 401. Auth is disabled.');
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
                            <button class="btn btn-icon open-messages" data-id="${p.id}" data-name="${p.name}" data-email="${p.email}" title="Message Center"><i data-lucide="message-square"></i></button>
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

        // Open Message Center
        document.querySelectorAll('.open-messages').forEach(btn => {
            btn.addEventListener('click', () => {
                currentProspectForMsg = {
                    id: btn.dataset.id,
                    name: btn.dataset.name,
                    email: btn.dataset.email
                };
                openMessageCenter();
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
            const modal = btn.closest('.modal');
            if (modal) {
                modal.classList.remove('active');
            }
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
                console.warn('API returned 401. Auth is disabled.');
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
                console.warn('API returned 401. Auth is disabled.');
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
    if (logoutBtn) {
        logoutBtn.addEventListener('click', async (e) => {
            e.preventDefault();
            console.log("No auth configured to log out from.");
        });
    }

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

    // --- Sequences & Flow Builder ---
    async function fetchSequences() {
        const res = await fetch('/api/sequences');
        const data = await res.json();
        const list = document.getElementById('sequence-list');
        list.innerHTML = '';
        if (!data.length) {
            list.innerHTML = '<div class="empty">No flows defined</div>';
            return;
        }
        data.forEach(seq => {
            const item = document.createElement('div');
            item.className = 'file-item';
            item.innerHTML = `
                <i data-lucide="git-branch"></i>
                <span>${seq.name}</span>
            `;
            item.onclick = () => loadSequence(seq);
            list.appendChild(item);
        });
        lucide.createIcons();
    }

    async function loadSequence(seq) {
        currentSequenceId = seq.id;
        document.getElementById('current-sequence-title').textContent = `Builder: ${seq.name}`;
        document.getElementById('sequence-builder-panel').classList.remove('builder-panel-hidden');

        const res = await fetch(`/api/sequences/${seq.id}/templates`);
        sequenceSteps = await res.json();
        renderSteps();
    }

    function renderSteps() {
        const container = document.getElementById('steps-container');
        container.innerHTML = '';
        sequenceSteps.forEach((step, index) => {
            const card = document.createElement('div');
            card.className = 'step-card';
            card.innerHTML = `
                <div class="step-header">
                    <span class="step-badge">STAGE ${step.stage}</span>
                    <button class="btn btn-icon btn-sm" onclick="removeStep(${index})"><i data-lucide="x"></i></button>
                </div>
                <div class="form-group">
                    <label>Subject Line</label>
                    <input type="text" value="${step.subject}" onchange="updateStep(${index}, 'subject', this.value)">
                </div>
                <div class="form-group">
                    <label>Email Body</label>
                    <textarea style="width:100%; height:80px; background:rgba(0,0,0,0.2); border:1px solid var(--border); color:white; border-radius:8px; padding:10px;" onchange="updateStep(${index}, 'body', this.value)">${step.body}</textarea>
                </div>
                <div class="form-group">
                    <label>Delay (Days)</label>
                    <input type="number" value="${step.delay_days}" onchange="updateStep(${index}, 'delay_days', this.value)">
                </div>
            `;
            container.appendChild(card);
        });
        lucide.createIcons();
    }

    window.updateStep = (index, field, value) => {
        sequenceSteps[index][field] = value;
    };

    window.removeStep = (index) => {
        sequenceSteps.splice(index, 1);
        renderSteps();
    };

    document.getElementById('add-step-btn').onclick = () => {
        const nextStage = sequenceSteps.length + 1;
        sequenceSteps.push({
            stage: nextStage,
            subject: 'New Stage Subject',
            body: 'Hey {{person_name}}, ...',
            delay_days: 3
        });
        renderSteps();
    };

    document.getElementById('add-sequence-btn').onclick = async () => {
        const name = prompt("Enter Flow Name:");
        if (!name) return;
        const res = await fetch('/api/sequences', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name })
        });
        if (res.ok) fetchSequences();
    };

    document.getElementById('save-sequence-btn').onclick = async () => {
        if (!currentSequenceId) return;
        showNotification('Saving sequence...', 'info');
        // Simple strategy: Clear and re-add for now (MVP style)
        // In real app, we'd have a PATCH /templates or similar
        for (const step of sequenceSteps) {
            await fetch(`/api/sequences/${currentSequenceId}/templates`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(step)
            });
        }
        showNotification('Sequence saved successfully', 'success');
    };

    // --- CRM ---
    async function fetchCRMSettings() {
        const res = await fetch('/api/crm/settings');
        const data = await res.json();
        if (data.crm_type) {
            document.getElementById('crm-type').value = data.crm_type;
            document.getElementById('crm-api-key').value = data.api_key;
            document.getElementById('crm-enabled').checked = data.is_enabled;
        }
    }

    document.getElementById('save-settings-btn').onclick = async () => {
        const data = {
            crm_type: document.getElementById('crm-type').value,
            api_key: document.getElementById('crm-api-key').value,
            is_enabled: document.getElementById('crm-enabled').checked
        };
        const res = await fetch('/api/crm/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        if (res.ok) showNotification('Settings saved', 'success');
        else showNotification('Failed to save settings', 'error');
    };

    // --- Analytics ---
    async function fetchAnalytics() {
        try {
            const res = await fetch('/api/analytics');
            const data = await res.json();
            renderAnalytics(data);
        } catch (err) {
            console.error('Failed to fetch analytics:', err);
        }
    }

    function renderAnalytics(data) {
        const variantList = document.getElementById('variant-performance');
        variantList.innerHTML = '';

        data.variants.forEach(v => {
            const rate = v.total > 0 ? ((v.replies / v.total) * 100).toFixed(1) : 0;
            const item = document.createElement('div');
            item.className = 'file-item';
            item.innerHTML = `
                <span>Variant ${v.variant_id}</span>
                <span class="badge ${rate > 5 ? 'badge-success' : 'badge-warning'}">${rate}% Reply</span>
            `;
            variantList.appendChild(item);
        });

        // Simple Chart Visualization (Daily Sent)
        const chartContainer = document.getElementById('outreach-chart');
        chartContainer.innerHTML = '';
        if (data.daily.length === 0) {
            chartContainer.innerHTML = '<span class="text-dim">No recent activity data</span>';
            return;
        }

        const maxSent = Math.max(...data.daily.map(d => d.sent));
        const chart = document.createElement('div');
        chart.style.display = 'flex';
        chart.style.alignItems = 'flex-end';
        chart.style.gap = '15px';
        chart.style.height = '200px';

        data.daily.forEach(d => {
            const height = (d.sent / maxSent) * 150;
            const bar = document.createElement('div');
            bar.style.width = '30px';
            bar.style.height = `${height}px`;
            bar.style.background = 'var(--primary)';
            bar.style.borderRadius = '4px 4px 0 0';
            bar.style.position = 'relative';
            bar.title = `${d.date}: ${d.sent} emails`;

            const label = document.createElement('span');
            label.textContent = d.date.split('-').slice(1).join('/');
            label.style.position = 'absolute';
            label.style.bottom = '-20px';
            label.style.left = '50%';
            label.style.transform = 'translateX(-50%)';
            label.style.fontSize = '10px';
            label.style.color = 'var(--text-dim)';

            bar.appendChild(label);
            chart.appendChild(bar);
        });
        chartContainer.appendChild(chart);
    }

    // --- SMTP Accounts Management ---
    async function fetchAccounts() {
        try {
            const res = await fetch('/api/accounts');
            if (res.status === 401) {
                console.warn('API returned 401. Auth is disabled.');
                return;
            }
            const accounts = await res.json();
            const tableBody = document.getElementById('accounts-table-body');
            tableBody.innerHTML = '';

            if (accounts.length === 0) {
                tableBody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding: 20px;">No SMTP accounts added</td></tr>';
                return;
            }

            accounts.forEach(acc => {
                const row = document.createElement('tr');
                const limitReached = acc.sent_today >= acc.daily_limit;
                row.innerHTML = `
                    <td>${acc.email}</td>
                    <td>${acc.smtp_host}</td>
                    <td>${acc.daily_limit}</td>
                    <td>${acc.sent_today}</td>
                    <td><span class="badge ${limitReached ? 'badge-limit' : 'badge-active'}">${limitReached ? 'Limit Reached' : 'Active'}</span></td>
                    <td>
                        <button class="btn btn-icon delete-account" data-id="${acc.id}"><i data-lucide="trash-2"></i></button>
                    </td>
                `;
                tableBody.appendChild(row);
            });
            lucide.createIcons();
            attachAccountEvents();
        } catch (err) {
            console.error('Failed to fetch accounts:', err);
        }
    }

    function attachAccountEvents() {
        document.querySelectorAll('.delete-account').forEach(btn => {
            btn.addEventListener('click', async () => {
                const id = btn.dataset.id;
                if (!confirm('Delete this SMTP account?')) return;
                try {
                    const res = await fetch(`/api/accounts/${id}`, { method: 'DELETE' });
                    if (res.ok) {
                        showNotification('Account deleted', 'success');
                        fetchAccounts();
                    }
                } catch (err) {
                    console.error(err);
                }
            });
        });
    }

    const addAccountModal = document.getElementById('add-account-modal');
    const addAccountForm = document.getElementById('add-account-form');
    const addAccountBtn = document.getElementById('add-account-btn');
    if (addAccountBtn) {
        addAccountBtn.onclick = () => addAccountModal.classList.add('active');
    }

    if (addAccountForm) {
        addAccountForm.onsubmit = async (e) => {
            e.preventDefault();
            const formData = new FormData(addAccountForm);
            const data = Object.fromEntries(formData.entries());
            data.use_ssl = formData.get('use_ssl') === 'on';
            data.smtp_port = parseInt(data.smtp_port);
            data.daily_limit = parseInt(data.daily_limit);

            try {
                const res = await fetch('/api/accounts', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(data)
                });
                if (res.ok) {
                    showNotification('Account saved', 'success');
                    addAccountModal.classList.remove('active');
                    addAccountForm.reset();
                    fetchAccounts();
                } else {
                    const err = await res.json();
                    showNotification(err.detail || 'Failed to save account', 'error');
                }
            } catch (err) {
                showNotification('Server error', 'error');
            }
        };
    }

    // --- Message Center ---
    const msgModal = document.getElementById('message-center-modal');
    const msgHistory = document.getElementById('message-history');
    const sendMsgForm = document.getElementById('send-message-form');

    async function openMessageCenter() {
        if (!currentProspectForMsg) return;

        document.getElementById('msg-prospect-name').textContent = currentProspectForMsg.name || 'Unknown';
        document.getElementById('msg-prospect-email').textContent = currentProspectForMsg.email;
        document.getElementById('msg-prospect-avatar').textContent = (currentProspectForMsg.name || 'U').charAt(0).toUpperCase();

        msgModal.classList.add('active');
        fetchMessages();
    }

    async function fetchMessages() {
        if (!currentProspectForMsg) return;
        msgHistory.innerHTML = '<div class="text-center p-4">Loading messages...</div>';

        try {
            const res = await fetch(`/api/prospects/${currentProspectForMsg.id}/messages`);
            const messages = await res.json();

            msgHistory.innerHTML = '';
            if (messages.length === 0) {
                msgHistory.innerHTML = '<div class="text-center p-4 text-dim">No message history yet</div>';
            } else {
                messages.forEach(msg => {
                    const bubble = document.createElement('div');
                    // In this simple system, all logs in send_log are "sent" by us. 
                    // Real incoming messages would be fetched from IMAP in a more advanced version.
                    bubble.className = 'message-bubble sent';
                    bubble.innerHTML = `
                        <strong>${msg.subject}</strong>
                        <div class="message-meta">${new Date(msg.sent_at).toLocaleString()}</div>
                    `;
                    msgHistory.appendChild(bubble);
                });
            }
            msgHistory.scrollTop = msgHistory.scrollHeight;
        } catch (err) {
            msgHistory.innerHTML = '<div class="text-center p-4 text-danger">Failed to load messages</div>';
        }
    }

    if (sendMsgForm) {
        sendMsgForm.onsubmit = async (e) => {
            e.preventDefault();
            const subject = document.getElementById('custom-subject').value;
            const body = document.getElementById('custom-body').value;

            showNotification('Sending message...', 'info');

            try {
                const res = await fetch(`/api/prospects/${currentProspectForMsg.id}/send`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ subject, body })
                });

                if (res.ok) {
                    showNotification('Message sent!', 'success');
                    document.getElementById('custom-subject').value = '';
                    document.getElementById('custom-body').value = '';
                    fetchMessages();
                } else {
                    const err = await res.json();
                    showNotification(err.detail || 'Failed to send', 'error');
                }
            } catch (err) {
                showNotification('Error sending message', 'error');
            }
        };
    }

    // --- Team Management ---
    async function fetchUsers() {
        const res = await fetch('/api/users');
        if (!res.ok) return;
        const users = await res.json();
        const tableBody = document.getElementById('users-table-body');
        tableBody.innerHTML = '';
        users.forEach(u => {
            const row = document.createElement('tr');
            row.innerHTML = `
                <td>${u.username}</td>
                <td>${u.full_name || '-'}</td>
                <td><span class="badge ${u.role === 'admin' ? 'badge-primary' : 'badge-secondary'}">${u.role}</span></td>
                <td>${new Date(u.created_at).toLocaleDateString()}</td>
                <td>
                    <button class="btn btn-icon delete-user" data-id="${u.id}"><i data-lucide="trash-2"></i></button>
                </td>
            `;
            tableBody.appendChild(row);
        });
        lucide.createIcons();
    }

    const addUserModal = document.getElementById('add-user-modal');
    const addUserForm = document.getElementById('add-user-form');
    document.getElementById('add-user-btn').onclick = () => addUserModal.classList.add('active');

    addUserForm.onsubmit = async (e) => {
        e.preventDefault();
        const formData = new FormData(addUserForm);
        const data = Object.fromEntries(formData.entries());
        const res = await fetch('/api/users', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        if (res.ok) {
            showNotification('User added successfully', 'success');
            addUserModal.classList.remove('active');
            addUserForm.reset();
            fetchUsers();
        } else {
            const err = await res.json();
            showNotification(err.detail || 'Failed to add user', 'error');
        }
    };

    // Initial load
    fetchMe();
    fetchStats();
    fetchFiles();

    // Global helper for step updates
    window.updateStep = (index, field, value) => {
        sequenceSteps[index][field] = value;
    };

    window.removeStep = (index) => {
        if (!confirm('Remove this stage?')) return;
        sequenceSteps.splice(index, 1);
        renderSteps();
    };
});
