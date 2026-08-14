/**
 * admin.js - Lógica del panel de administración.
 */

const Admin = (() => {
  // ── Estado ────────────────────────────────────────────────────────────────
  let currentPage = 1;
  let totalPages = 1;
  let pendingDeleteId = null;
  let pendingAction = null;
  let selectedFile = null;

  // ── DOM ───────────────────────────────────────────────────────────────────
  const loginScreen   = document.getElementById('login-screen');
  const dashboard     = document.getElementById('admin-dashboard');
  const loginForm     = document.getElementById('login-form');
  const loginError    = document.getElementById('login-error');
  const loginSpinner  = document.getElementById('login-spinner');
  const adminUsername = document.getElementById('admin-username');
  const toastEl       = document.getElementById('toast-admin');
  const toastBody     = document.getElementById('toast-admin-body');
  let toastInstance   = null;
  let confirmModal    = null;

  // ── Init ──────────────────────────────────────────────────────────────────
  function init() {
    toastInstance = new bootstrap.Toast(toastEl, { delay: 4000 });
    confirmModal  = new bootstrap.Modal(document.getElementById('confirm-modal'));

    if (Api.isAuthenticated()) {
      showDashboard();
    }

    bindLoginEvents();
    bindNavEvents();
    bindDocumentEvents();
    bindUploadEvents();
    bindConfigEvents();
    bindStatusEvents();
    bindConnectionEvents();
  }

  // ── Login ─────────────────────────────────────────────────────────────────
  function bindLoginEvents() {
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const username = document.getElementById('login-username').value.trim();
      const password = document.getElementById('login-password').value;

      if (!username || !password) return;

      setLoginLoading(true);
      loginError.classList.add('d-none');

      try {
        await Api.login(username, password);
        showDashboard();
      } catch (err) {
        loginError.textContent = err.message || 'Credenciales incorrectas.';
        loginError.classList.remove('d-none');
      } finally {
        setLoginLoading(false);
      }
    });

    // Toggle contraseña visible
    document.getElementById('btn-toggle-pass').addEventListener('click', () => {
      const input = document.getElementById('login-password');
      input.type = input.type === 'password' ? 'text' : 'password';
    });
  }

  function setLoginLoading(loading) {
    loginSpinner.classList.toggle('d-none', !loading);
    document.getElementById('btn-login').disabled = loading;
  }

  async function showDashboard() {
    loginScreen.classList.add('d-none');
    dashboard.classList.remove('d-none');

    try {
      const me = await Api.getMe();
      adminUsername.textContent = me.username;
    } catch (_) {}

    navigateTo('documents');
  }

  document.getElementById('btn-logout').addEventListener('click', () => {
    Api.logout();
    dashboard.classList.add('d-none');
    loginScreen.classList.remove('d-none');
    document.getElementById('login-password').value = '';
  });

  // ── Navigation ────────────────────────────────────────────────────────────
  function bindNavEvents() {
    document.querySelectorAll('.nav-item').forEach((item) => {
      item.addEventListener('click', (e) => {
        e.preventDefault();
        navigateTo(item.dataset.section);

        // Mobile: cerrar sidebar
        document.querySelector('.admin-sidebar').classList.remove('open');
      });
    });

    const btnToggle = document.getElementById('btn-toggle-admin-sidebar');
    if (btnToggle) {
      btnToggle.addEventListener('click', () => {
        document.querySelector('.admin-sidebar').classList.toggle('open');
      });
    }
  }

  const pageTitles = {
    documents:  'Gestión de Documentos',
    upload:     'Subir Documento',
    config:     'Configuración',
    status:     'Estado del Sistema',
    connection: 'Conexión Backend',
  };

  function navigateTo(section) {
    document.querySelectorAll('.admin-section').forEach((s) => s.classList.remove('active'));
    document.querySelectorAll('.nav-item').forEach((i) => i.classList.remove('active'));

    const sectionEl = document.getElementById(`section-${section}`);
    if (sectionEl) sectionEl.classList.add('active');

    const navItem = document.querySelector(`.nav-item[data-section="${section}"]`);
    if (navItem) navItem.classList.add('active');

    document.getElementById('page-title').textContent = pageTitles[section] || section;

    // Cargar datos de la sección
    if (section === 'documents') loadDocuments();
    if (section === 'config') loadConfig();
    if (section === 'status') loadStatus();
  }

  // ── Documents ─────────────────────────────────────────────────────────────
  function bindDocumentEvents() {
    document.getElementById('btn-refresh-docs').addEventListener('click', () => loadDocuments());

    let searchTimeout;
    document.getElementById('search-docs').addEventListener('input', (e) => {
      clearTimeout(searchTimeout);
      searchTimeout = setTimeout(() => { currentPage = 1; loadDocuments(); }, 400);
    });

    document.getElementById('filter-status').addEventListener('change', () => {
      currentPage = 1;
      loadDocuments();
    });

    document.getElementById('btn-reindex-all').addEventListener('click', () => {
      openConfirm(
        'Reindexar todos los documentos',
        '¿Deseas regenerar los embeddings de TODOS los documentos? Esta operación puede tardar varios minutos.',
        async () => {
          showToast('Reindexación iniciada…', 'info');
          try {
            const result = await Api.reindexAll();
            showToast(`${result.message}`, 'success');
            loadDocuments();
          } catch (err) {
            showToast(`Error: ${err.message}`, 'danger');
          }
        }
      );
    });

    // Delegación de eventos para acciones en tabla
    document.getElementById('docs-table-body').addEventListener('click', async (e) => {
      const btn = e.target.closest('[data-action]');
      if (!btn) return;

      const action = btn.dataset.action;
      const docId = btn.dataset.id;
      const docName = btn.dataset.name;

      if (action === 'delete') {
        openConfirm(
          'Eliminar documento',
          `¿Deseas eliminar permanentemente "<strong>${escapeHtml(docName)}</strong>"? Se eliminará el archivo, los embeddings y toda la información indexada.`,
          async () => {
            try {
              await Api.deleteDocument(docId);
              showToast('Documento eliminado.', 'success');
              loadDocuments();
            } catch (err) {
              showToast(`Error al eliminar: ${err.message}`, 'danger');
            }
          }
        );
      }

      if (action === 'reindex') {
        try {
          btn.disabled = true;
          await Api.reindexDocument(docId);
          showToast('Reindexación iniciada.', 'info');
          setTimeout(loadDocuments, 2000);
        } catch (err) {
          showToast(`Error: ${err.message}`, 'danger');
          btn.disabled = false;
        }
      }
    });
  }

  async function loadDocuments() {
    const search = document.getElementById('search-docs').value.trim();
    const status = document.getElementById('filter-status').value;

    try {
      const [data, stats] = await Promise.all([
        Api.listDocuments({ search, status, page: currentPage }),
        Api.getDocumentStats(),
      ]);

      renderDocumentsTable(data.documents);
      renderStats(stats);
      renderPagination(data.page, data.pages, data.total);

    } catch (err) {
      document.getElementById('docs-table-body').innerHTML = `
        <tr><td colspan="7" class="text-center text-danger py-4">
          Error cargando documentos: ${escapeHtml(err.message)}
        </td></tr>`;
    }
  }

  function renderDocumentsTable(docs) {
    const tbody = document.getElementById('docs-table-body');
    if (!docs || docs.length === 0) {
      tbody.innerHTML = `
        <tr><td colspan="7" class="text-center text-muted py-5">
          <i class="bi bi-inbox fs-3 d-block mb-2"></i>No hay documentos cargados.
        </td></tr>`;
      return;
    }

    tbody.innerHTML = docs.map((doc) => {
      const statusHtml = renderStatusPill(doc.status);
      const size = formatBytes(doc.file_size);
      const date = formatDate(doc.uploaded_at);
      const typeIcon = doc.file_type === 'pdf' ? '📕' : '📘';

      return `
        <tr>
          <td>
            <div class="d-flex align-items-center gap-2">
              <span>${typeIcon}</span>
              <span class="text-truncate" style="max-width:220px" title="${escapeHtml(doc.original_filename)}">
                ${escapeHtml(doc.original_filename)}
              </span>
            </div>
          </td>
          <td><span class="text-uppercase text-muted small">${escapeHtml(doc.file_type)}</span></td>
          <td>${size}</td>
          <td>${statusHtml}</td>
          <td>${doc.chunk_count > 0 ? doc.chunk_count : '–'}</td>
          <td>${date}</td>
          <td class="text-end">
            <button class="btn btn-sm btn-outline-secondary me-1"
              data-action="reindex" data-id="${doc.id}" data-name="${escapeHtml(doc.original_filename)}"
              title="Reindexar">
              <i class="bi bi-arrow-repeat"></i>
            </button>
            <button class="btn btn-sm btn-outline-danger"
              data-action="delete" data-id="${doc.id}" data-name="${escapeHtml(doc.original_filename)}"
              title="Eliminar">
              <i class="bi bi-trash"></i>
            </button>
          </td>
        </tr>`;
    }).join('');
  }

  function renderStatusPill(status) {
    const labels = {
      indexed: '<i class="bi bi-check-circle-fill"></i> Indexado',
      processing: '<i class="bi bi-hourglass-split"></i> Procesando',
      pending: '<i class="bi bi-clock"></i> Pendiente',
      error: '<i class="bi bi-exclamation-circle-fill"></i> Error',
    };
    return `<span class="status-pill ${status}">${labels[status] || status}</span>`;
  }

  function renderStats(stats) {
    document.getElementById('stat-total').textContent = stats.total_documents ?? '–';
    document.getElementById('stat-indexed').textContent = stats.indexed_documents ?? '–';
    document.getElementById('stat-chunks').textContent = stats.total_chunks ?? '–';
    document.getElementById('stat-size').textContent = formatBytes(stats.total_size_bytes || 0);
  }

  function renderPagination(page, pages, total) {
    totalPages = pages;
    const pagination = document.getElementById('docs-pagination');
    const list = document.getElementById('pagination-list');

    if (pages <= 1) { pagination.classList.add('d-none'); return; }
    pagination.classList.remove('d-none');

    const items = [];
    // Prev
    items.push(`<li class="page-item ${page === 1 ? 'disabled' : ''}">
      <a class="page-link" href="#" data-page="${page - 1}">‹</a></li>`);
    // Pages
    for (let i = Math.max(1, page - 2); i <= Math.min(pages, page + 2); i++) {
      items.push(`<li class="page-item ${i === page ? 'active' : ''}">
        <a class="page-link" href="#" data-page="${i}">${i}</a></li>`);
    }
    // Next
    items.push(`<li class="page-item ${page === pages ? 'disabled' : ''}">
      <a class="page-link" href="#" data-page="${page + 1}">›</a></li>`);

    list.innerHTML = items.join('');
    list.querySelectorAll('[data-page]').forEach((a) => {
      a.addEventListener('click', (e) => {
        e.preventDefault();
        const p = parseInt(a.dataset.page);
        if (p >= 1 && p <= totalPages) {
          currentPage = p;
          loadDocuments();
        }
      });
    });
  }

  // ── Upload ────────────────────────────────────────────────────────────────
  function bindUploadEvents() {
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file-input');
    const btnSelect = document.getElementById('btn-select-file');
    const btnClear  = document.getElementById('btn-clear-file');
    const btnUpload = document.getElementById('btn-upload');

    btnSelect.addEventListener('click', () => fileInput.click());
    dropZone.addEventListener('click', (e) => {
      if (!e.target.closest('button')) fileInput.click();
    });

    fileInput.addEventListener('change', () => {
      if (fileInput.files[0]) setSelectedFile(fileInput.files[0]);
    });

    btnClear.addEventListener('click', () => {
      selectedFile = null;
      fileInput.value = '';
      document.getElementById('file-preview').classList.add('d-none');
      document.getElementById('drop-zone').classList.remove('d-none');
      btnUpload.disabled = true;
      document.getElementById('upload-result').classList.add('d-none');
    });

    // Drag and drop
    dropZone.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropZone.classList.add('dragover');
    });
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
    dropZone.addEventListener('drop', (e) => {
      e.preventDefault();
      dropZone.classList.remove('dragover');
      const file = e.dataTransfer.files[0];
      if (file) setSelectedFile(file);
    });

    btnUpload.addEventListener('click', handleUpload);
  }

  function setSelectedFile(file) {
    const allowedExts = ['.pdf', '.docx'];
    const ext = '.' + file.name.split('.').pop().toLowerCase();

    if (!allowedExts.includes(ext)) {
      showToast('Tipo de archivo no permitido. Use PDF o DOCX.', 'warning');
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      showToast('El archivo supera el límite de 50 MB.', 'warning');
      return;
    }

    selectedFile = file;
    document.getElementById('drop-zone').classList.add('d-none');
    document.getElementById('file-preview').classList.remove('d-none');
    document.getElementById('preview-icon').textContent = ext === '.pdf' ? '📕' : '📘';
    document.getElementById('preview-name').textContent = file.name;
    document.getElementById('preview-size').textContent = formatBytes(file.size);
    document.getElementById('btn-upload').disabled = false;
    document.getElementById('upload-result').classList.add('d-none');
  }

  async function handleUpload() {
    if (!selectedFile) return;

    const btnUpload = document.getElementById('btn-upload');
    const progressDiv = document.getElementById('upload-progress');
    const progressBar = document.getElementById('progress-bar');
    const statusText  = document.getElementById('upload-status-text');
    const percentText = document.getElementById('upload-percent');
    const resultDiv   = document.getElementById('upload-result');

    btnUpload.disabled = true;
    progressDiv.classList.remove('d-none');
    resultDiv.classList.add('d-none');

    try {
      statusText.textContent = 'Subiendo archivo…';
      const result = await Api.uploadDocument(selectedFile, (pct) => {
        progressBar.style.width = pct + '%';
        percentText.textContent = pct + '%';
        if (pct === 100) statusText.textContent = 'Indexando…';
      });

      progressBar.style.width = '100%';
      resultDiv.className = 'mt-3 alert alert-success';
      resultDiv.innerHTML = `
        <i class="bi bi-check-circle-fill me-2"></i>
        <strong>${escapeHtml(result.document.original_filename)}</strong> subido correctamente.
        Indexación en progreso…`;
      resultDiv.classList.remove('d-none');
      showToast('Documento subido. Indexación en progreso.', 'success');

      // Limpiar selección después de un momento
      setTimeout(() => {
        document.getElementById('btn-clear-file').click();
        progressDiv.classList.add('d-none');
      }, 2000);

    } catch (err) {
      resultDiv.className = 'mt-3 alert alert-danger';
      resultDiv.innerHTML = `<i class="bi bi-exclamation-triangle me-2"></i>${escapeHtml(err.message)}`;
      resultDiv.classList.remove('d-none');
      showToast(`Error: ${err.message}`, 'danger');
      btnUpload.disabled = false;
    } finally {
      progressDiv.classList.add('d-none');
    }
  }

  // ── Config ────────────────────────────────────────────────────────────────
  function bindConfigEvents() {
    document.getElementById('btn-save-config').addEventListener('click', saveConfig);
    document.getElementById('btn-reload-config').addEventListener('click', loadConfig);

    document.getElementById('btn-toggle-key').addEventListener('click', () => {
      const input = document.getElementById('cfg-groq-key');
      input.type = input.type === 'password' ? 'text' : 'password';
    });

    document.getElementById('btn-load-models').addEventListener('click', async () => {
      try {
        const data = await Api.getOllamaModels();
        const container = document.getElementById('available-models-list');
        if (data.models && data.models.length > 0) {
          container.innerHTML = data.models
            .map((m) => `<span class="model-chip" data-model="${escapeHtml(m)}">${escapeHtml(m)}</span>`)
            .join('');
          container.querySelectorAll('.model-chip').forEach((chip) => {
            chip.addEventListener('click', () => {
              document.getElementById('cfg-ollama-model').value = chip.dataset.model;
            });
          });
        } else {
          container.innerHTML = '<small class="text-muted">No se encontraron modelos.</small>';
        }
      } catch (err) {
        showToast(`Error cargando modelos: ${err.message}`, 'warning');
      }
    });
  }

  async function loadConfig() {
    try {
      const cfg = await Api.getConfig();
      document.getElementById('cfg-ai-provider').value = cfg.ai_provider || 'ollama';
      document.getElementById('cfg-ollama-model').value = cfg.ollama?.model || '';
      document.getElementById('cfg-groq-model').value = cfg.groq?.model || '';
      document.getElementById('cfg-groq-key').value = '';  // No mostrar key
      document.getElementById('cfg-top-k').value = cfg.rag?.top_k ?? 5;
      document.getElementById('cfg-temperature').value = cfg.rag?.temperature ?? 0.1;
      document.getElementById('cfg-max-tokens').value = cfg.rag?.max_tokens ?? 2048;
    } catch (err) {
      showToast(`Error cargando configuración: ${err.message}`, 'danger');
    }
  }

  async function saveConfig() {
    const msgEl = document.getElementById('config-message');
    msgEl.innerHTML = '';

    const payload = {
      ai_provider: document.getElementById('cfg-ai-provider').value,
      ollama_model: document.getElementById('cfg-ollama-model').value.trim() || null,
      groq_model: document.getElementById('cfg-groq-model').value.trim() || null,
      top_k: parseInt(document.getElementById('cfg-top-k').value) || null,
      temperature: parseFloat(document.getElementById('cfg-temperature').value) || null,
      max_tokens: parseInt(document.getElementById('cfg-max-tokens').value) || null,
    };

    const groqKey = document.getElementById('cfg-groq-key').value.trim();
    if (groqKey) payload.groq_api_key = groqKey;

    // Limpiar nulos
    Object.keys(payload).forEach((k) => { if (payload[k] === null) delete payload[k]; });

    try {
      await Api.updateConfig(payload);
      msgEl.innerHTML = '<div class="alert alert-success"><i class="bi bi-check-circle me-2"></i>Configuración guardada correctamente.</div>';
      showToast('Configuración guardada.', 'success');
    } catch (err) {
      msgEl.innerHTML = `<div class="alert alert-danger"><i class="bi bi-exclamation-triangle me-2"></i>${escapeHtml(err.message)}</div>`;
      showToast(`Error: ${err.message}`, 'danger');
    }
  }

  // ── Status ────────────────────────────────────────────────────────────────
  function bindStatusEvents() {
    document.getElementById('btn-refresh-status').addEventListener('click', loadStatus);
  }

  // ── Connection ────────────────────────────────────────────────────────────
  function bindConnectionEvents() {
    const input   = document.getElementById('backend-url-input');
    const testBtn = document.getElementById('btn-test-backend');
    const saveBtn = document.getElementById('btn-save-backend-url');
    const clearBtn= document.getElementById('btn-clear-backend-url');
    const resultEl= document.getElementById('backend-test-result');
    const msgEl   = document.getElementById('connection-status-msg');

    // Cargar URL guardada
    input.value = Api.getBackendUrl();
    document.getElementById('current-api-url').textContent = Api.getApiBase();

    testBtn.addEventListener('click', async () => {
      const url = input.value.trim();
      if (!url) { showToast('Ingresa una URL primero.', 'warning'); return; }

      testBtn.disabled = true;
      resultEl.className = 'col-12';
      resultEl.innerHTML = '<div class="d-flex align-items-center gap-2"><div class="spinner-border spinner-border-sm"></div><span>Probando conexión…</span></div>';

      try {
        const resp = await fetch(url.replace(/\/$/, '') + '/api/health');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        resultEl.innerHTML = `<div class="alert alert-success mb-0">
          <i class="bi bi-check-circle-fill me-2"></i>
          Conexión exitosa. Estado: <strong>${data.status}</strong> · 
          Proveedor IA: <strong>${data.ai_provider?.configured || '–'}</strong>
        </div>`;
      } catch (err) {
        resultEl.innerHTML = `<div class="alert alert-danger mb-0">
          <i class="bi bi-x-circle-fill me-2"></i>
          No se pudo conectar: ${escapeHtml(err.message)}
        </div>`;
      } finally {
        testBtn.disabled = false;
      }
    });

    saveBtn.addEventListener('click', () => {
      const url = input.value.trim();
      Api.setBackendUrl(url);
      document.getElementById('current-api-url').textContent = Api.getApiBase();
      msgEl.innerHTML = '<div class="alert alert-success">URL guardada. Recarga la página para aplicar.</div>';
      showToast('URL del backend guardada.', 'success');
    });

    clearBtn.addEventListener('click', () => {
      input.value = '';
      Api.setBackendUrl('');
      document.getElementById('current-api-url').textContent = Api.getApiBase();
      msgEl.innerHTML = '<div class="alert alert-info">Usando modo local (mismo origen).</div>';
    });
  }

  async function loadStatus() {
    try {
      const [health, sysInfo] = await Promise.all([
        Api.healthCheck(),
        Api.getSystemInfo().catch(() => null),
      ]);

      renderAIStatus(health);
      renderVectorStatus(health);
      renderSystemInfo(sysInfo);
    } catch (err) {
      document.getElementById('ai-status-detail').innerHTML =
        `<div class="text-danger">${escapeHtml(err.message)}</div>`;
    }
  }

  function renderAIStatus(health) {
    const ai = health.ai_provider || {};
    const ok = ai.status === 'ok';
    const el = document.getElementById('ai-status-detail');
    el.innerHTML = `
      <div class="status-detail-row">
        <span class="status-detail-label">Estado</span>
        <span class="status-detail-value ${ok ? 'text-success' : 'text-danger'}">
          <i class="bi bi-${ok ? 'check-circle-fill' : 'x-circle-fill'} me-1"></i>
          ${ok ? 'Conectado' : 'Sin conexión'}
        </span>
      </div>
      <div class="status-detail-row">
        <span class="status-detail-label">Proveedor activo</span>
        <span class="status-detail-value">${escapeHtml(ai.configured || '–')}</span>
      </div>
      <div class="status-detail-row">
        <span class="status-detail-label">Modelo</span>
        <span class="status-detail-value">${escapeHtml(ai.model || '–')}</span>
      </div>
      ${ai.error ? `<div class="status-detail-row"><span class="text-danger small">${escapeHtml(ai.error)}</span></div>` : ''}`;
  }

  function renderVectorStatus(health) {
    const vs = health.vector_store || {};
    const ok = vs.status === 'connected';
    const el = document.getElementById('vector-status-detail');
    el.innerHTML = `
      <div class="status-detail-row">
        <span class="status-detail-label">Estado</span>
        <span class="status-detail-value ${ok ? 'text-success' : 'text-danger'}">
          <i class="bi bi-${ok ? 'check-circle-fill' : 'x-circle-fill'} me-1"></i>
          ${ok ? 'Conectado' : 'Sin conexión'}
        </span>
      </div>
      <div class="status-detail-row">
        <span class="status-detail-label">Chunks indexados</span>
        <span class="status-detail-value">${vs.total_chunks ?? '–'}</span>
      </div>
      ${vs.error ? `<div class="status-detail-row"><span class="text-danger small">${escapeHtml(vs.error)}</span></div>` : ''}`;
  }

  function renderSystemInfo(info) {
    const el = document.getElementById('system-status-detail');
    if (!info || !info.system || info.system.note) {
      el.innerHTML = '<p class="text-muted small">Información del sistema no disponible.</p>';
      return;
    }
    const s = info.system;
    el.innerHTML = `
      <div class="row g-3">
        <div class="col-md-4">
          <div class="stat-card">
            <div class="stat-icon text-primary"><i class="bi bi-cpu"></i></div>
            <div class="stat-value">${s.cpu_percent}%</div>
            <div class="stat-label">CPU</div>
          </div>
        </div>
        <div class="col-md-4">
          <div class="stat-card">
            <div class="stat-icon text-info"><i class="bi bi-memory"></i></div>
            <div class="stat-value">${s.memory_percent}%</div>
            <div class="stat-label">Memoria (${s.memory_used_gb} / ${s.memory_total_gb} GB)</div>
          </div>
        </div>
        <div class="col-md-4">
          <div class="stat-card">
            <div class="stat-icon text-warning"><i class="bi bi-hdd"></i></div>
            <div class="stat-value">${s.disk_percent}%</div>
            <div class="stat-label">Disco (${s.disk_used_gb} / ${s.disk_total_gb} GB)</div>
          </div>
        </div>
      </div>`;
  }

  // ── Confirm Modal ─────────────────────────────────────────────────────────
  function openConfirm(title, body, onConfirm) {
    document.getElementById('modal-title').textContent = title;
    document.getElementById('modal-body').innerHTML = body;
    pendingAction = onConfirm;
    confirmModal.show();
  }

  document.getElementById('modal-confirm-btn').addEventListener('click', async () => {
    confirmModal.hide();
    if (pendingAction) {
      await pendingAction();
      pendingAction = null;
    }
  });

  // ── Utils ─────────────────────────────────────────────────────────────────
  function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  function formatBytes(bytes) {
    if (!bytes || bytes === 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(1024));
    return `${(bytes / Math.pow(1024, i)).toFixed(1)} ${units[i]}`;
  }

  function formatDate(isoStr) {
    if (!isoStr) return '–';
    const d = new Date(isoStr);
    return d.toLocaleDateString('es', { day: '2-digit', month: '2-digit', year: 'numeric' }) +
      ' ' + d.toLocaleTimeString('es', { hour: '2-digit', minute: '2-digit' });
  }

  function showToast(message, type = 'secondary') {
    const typeMap = { success: 'success', danger: 'danger', warning: 'warning', info: 'info' };
    toastEl.className = `toast align-items-center text-bg-${typeMap[type] || 'secondary'} border-0`;
    toastBody.textContent = message;
    toastInstance.show();
  }

  // ── Start ─────────────────────────────────────────────────────────────────
  document.addEventListener('DOMContentLoaded', init);
})();
