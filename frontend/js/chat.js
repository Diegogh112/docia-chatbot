/**
 * chat.js - Lógica del chat de usuario (interfaz principal).
 */

const Chat = (() => {
  // ── Estado ───────────────────────────────────────────────────────────────
  let sessionId = null;
  let isWaiting = false;

  // ── DOM ───────────────────────────────────────────────────────────────────
  const messagesContainer = document.getElementById('messages-container');
  const welcomeScreen = document.getElementById('welcome-screen');
  const questionInput = document.getElementById('question-input');
  const btnSend = document.getElementById('btn-send');
  const sessionLabel = document.getElementById('session-label');
  const systemStatus = document.getElementById('system-status');
  const toastEl = document.getElementById('toast-notification');
  const toastBody = document.getElementById('toast-body');
  let toastInstance = null;

  // ── Init ──────────────────────────────────────────────────────────────────
  function init() {
    toastInstance = new bootstrap.Toast(toastEl, { delay: 4000 });

    bindEvents();
    checkSystemStatus();

    // Restaurar sesión si existe
    const savedSession = sessionStorage.getItem('chat_session_id');
    if (savedSession) {
      sessionId = savedSession;
      sessionLabel.textContent = `Sesión activa`;
    }
  }

  function bindEvents() {
    btnSend.addEventListener('click', handleSend);

    questionInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    });

    // Auto-resize textarea
    questionInput.addEventListener('input', () => {
      questionInput.style.height = 'auto';
      questionInput.style.height = Math.min(questionInput.scrollHeight, 160) + 'px';
    });

    // Ejemplo chips de bienvenida
    document.querySelectorAll('.example-chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        const question = chip.dataset.question;
        questionInput.value = question;
        questionInput.dispatchEvent(new Event('input'));
        questionInput.focus();
      });
    });

    // Nueva conversación
    document.getElementById('btn-new-chat').addEventListener('click', startNewSession);

    // Sidebar mobile toggle
    const btnToggle = document.getElementById('btn-toggle-sidebar');
    if (btnToggle) {
      btnToggle.addEventListener('click', () => {
        document.querySelector('.sidebar').classList.toggle('open');
      });
    }
  }

  // ── Handlers ─────────────────────────────────────────────────────────────
  async function handleSend() {
    const question = questionInput.value.trim();
    if (!question || isWaiting) return;

    isWaiting = true;
    btnSend.disabled = true;
    questionInput.value = '';
    questionInput.style.height = 'auto';

    // Ocultar pantalla de bienvenida
    if (welcomeScreen) welcomeScreen.style.display = 'none';

    // Mostrar mensaje del usuario
    appendMessage('user', question);

    // Mostrar indicador de escritura
    const typingId = showTyping();

    try {
      const response = await Api.sendMessage(question, sessionId);

      // Guardar sesión
      sessionId = response.session_id;
      sessionStorage.setItem('chat_session_id', sessionId);
      sessionLabel.textContent = `Sesión activa`;

      // Remover typing indicator y mostrar respuesta
      removeTyping(typingId);
      appendMessage('assistant', response.answer, response.sources, response.processing_time, response.chunks_retrieved);

    } catch (error) {
      removeTyping(typingId);
      appendMessage(
        'assistant',
        `⚠️ Error al procesar tu consulta: ${error.message}`,
        [],
        null,
        0
      );
      showToast(`Error: ${error.message}`, 'danger');
    } finally {
      isWaiting = false;
      btnSend.disabled = false;
      questionInput.focus();
    }
  }

  function startNewSession() {
    sessionId = null;
    sessionStorage.removeItem('chat_session_id');
    sessionLabel.textContent = 'Nueva sesión';

    // Limpiar mensajes y mostrar bienvenida
    messagesContainer.innerHTML = '';
    if (welcomeScreen) {
      welcomeScreen.style.display = '';
      messagesContainer.appendChild(welcomeScreen);
    }
  }

  // ── Render ────────────────────────────────────────────────────────────────
  function appendMessage(role, content, sources = [], processingTime = null, chunksUsed = 0) {
    const message = document.createElement('div');
    message.className = `message ${role}`;

    const avatar = role === 'user' ? '👤' : '🤖';
    const bubbleContent = escapeHtml(content).replace(/\n/g, '<br>');

    let sourcesHtml = '';
    if (role === 'assistant' && sources && sources.length > 0) {
      const sourceItems = sources
        .map(
          (src) => `
          <div class="source-item">
            <i class="bi bi-file-earmark-text"></i>
            <span>${escapeHtml(src.filename)}</span>
            <span class="source-score">${src.relevance_score}%</span>
          </div>`
        )
        .join('');

      sourcesHtml = `
        <div class="message-sources">
          <div class="sources-label">
            <i class="bi bi-book"></i>
            Fuentes utilizadas
          </div>
          ${sourceItems}
        </div>`;
    }

    let metaHtml = '';
    if (role === 'assistant' && processingTime !== null) {
      metaHtml = `
        <div class="message-meta">
          <span><i class="bi bi-clock me-1"></i>${processingTime.toFixed(2)}s</span>
          ${chunksUsed > 0 ? `<span><i class="bi bi-layers me-1"></i>${chunksUsed} fragmentos</span>` : ''}
        </div>`;
    }

    message.innerHTML = `
      <div class="message-avatar">${avatar}</div>
      <div class="message-content">
        <div class="message-bubble">${bubbleContent}</div>
        ${sourcesHtml}
        ${metaHtml}
      </div>`;

    messagesContainer.appendChild(message);
    scrollToBottom();
  }

  function showTyping() {
    const id = 'typing-' + Date.now();
    const el = document.createElement('div');
    el.className = 'typing-indicator';
    el.id = id;
    el.innerHTML = `
      <div class="message-avatar">🤖</div>
      <div class="typing-dots">
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
        <div class="typing-dot"></div>
      </div>`;
    messagesContainer.appendChild(el);
    scrollToBottom();
    return id;
  }

  function removeTyping(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
  }

  function scrollToBottom() {
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
  }

  // ── System Status ─────────────────────────────────────────────────────────
  async function checkSystemStatus() {
    try {
      const health = await Api.healthCheck();
      const ok = health.status === 'ok';
      systemStatus.className = `status-badge ${ok ? 'ok' : 'error'}`;
      systemStatus.querySelector('.status-text').textContent = ok
        ? `${health.ai_provider?.configured?.toUpperCase() || 'IA'} conectado`
        : 'Sistema degradado';
    } catch (_) {
      systemStatus.className = 'status-badge error';
      systemStatus.querySelector('.status-text').textContent = 'Sin conexión';
    }
  }

  // ── Utils ─────────────────────────────────────────────────────────────────
  function escapeHtml(str) {
    const div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  function showToast(message, type = 'info') {
    toastEl.className = `toast align-items-center text-bg-${type} border-0`;
    toastBody.textContent = message;
    toastInstance.show();
  }

  // ── Start ─────────────────────────────────────────────────────────────────
  document.addEventListener('DOMContentLoaded', init);

  return { startNewSession };
})();
