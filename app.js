const DATA_URLS = [
  'data/source-questions/NEW-CEH-312-50v13-Q740.json',
  'data/source-questions/NEW-312-50V13-1112Q.json',
];
const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];
const LAST_QUESTION_KEY = 'ceh-last-question';
const MARKED_KEY = 'ceh-marked-questions';
const MARKED_HISTORY_KEY = 'ceh-marked-questions-history';
const PRACTICE_MODE_KEY = 'ceh-practice-mode';
const RANDOM_SESSION_KEY = 'ceh-random-session';
const BACKUP_APP = 'ceh-mobile-practice';
const BACKUP_KIND = 'marked-questions';
const BACKUP_VERSION = 1;
const BACKUP_HISTORY_SIZE = 5;
const SOURCE_LABELS = {
  'NEW-CEH-312-50v13-Q740.pdf': 'CEH Q740',
  'NEW-312-50V13-1112Q.pdf': 'CEH 1112Q',
};

let questions = [];
let sourceGroups = [];
let questionById = new Map();
let randomOrder = [];
let currentIndex = 0;
let answerVisible = false;
let darkMode = localStorage.getItem('ceh-theme') === 'dark';
let markedIds = loadMarkedIds();
let practiceMode = loadPracticeMode();

function loadPracticeMode() {
  const stored = localStorage.getItem(PRACTICE_MODE_KEY);
  return stored === 'marked' || stored === 'random' ? stored : 'all';
}

function normalizeIds(values) {
  if (!Array.isArray(values)) return [];
  return [...new Set(
    values.map(Number).filter(id => Number.isInteger(id) && id > 0),
  )].sort((a, b) => a - b);
}

function loadMarkedHistory() {
  try {
    const stored = JSON.parse(localStorage.getItem(MARKED_HISTORY_KEY) || '[]');
    if (!Array.isArray(stored)) return [];
    return stored.filter(entry => entry && Array.isArray(entry.ids));
  } catch {
    return [];
  }
}

function loadMarkedIds() {
  const raw = localStorage.getItem(MARKED_KEY);
  if (raw !== null) {
    try {
      const stored = JSON.parse(raw);
      if (Array.isArray(stored)) return new Set(normalizeIds(stored));
    } catch {
      // 主資料壞掉時，往下改用最近的快照
    }
  }
  const history = loadMarkedHistory();
  const newest = history[history.length - 1];
  const ids = newest ? normalizeIds(newest.ids) : [];
  if (ids.length) {
    try {
      localStorage.setItem(MARKED_KEY, JSON.stringify(ids));
    } catch {
      // 修復失敗也不影響這次載入
    }
  }
  return new Set(ids);
}

function saveMarkedIds() {
  const ids = normalizeIds([...markedIds]);
  localStorage.setItem(MARKED_KEY, JSON.stringify(ids));
  try {
    const history = loadMarkedHistory();
    const last = history[history.length - 1];
    const unchanged = last
      && last.ids.length === ids.length
      && last.ids.every((id, index) => id === ids[index]);
    if (!unchanged) {
      history.push({ at: new Date().toISOString(), ids });
      localStorage.setItem(MARKED_HISTORY_KEY, JSON.stringify(history.slice(-BACKUP_HISTORY_SIZE)));
    }
  } catch {
    // 快照只是額外保險，寫不進去也不影響主要資料
  }
}

function shuffleIds(ids) {
  const shuffled = [...ids];
  for (let index = shuffled.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(Math.random() * (index + 1));
    [shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]];
  }
  return shuffled;
}

function shuffledQuestionIds(avoidFirstId = null) {
  const order = shuffleIds(questions.map(question => question.id));
  if (order.length > 1 && avoidFirstId !== null && order[0] === avoidFirstId) {
    const swapIndex = 1 + Math.floor(Math.random() * (order.length - 1));
    [order[0], order[swapIndex]] = [order[swapIndex], order[0]];
  }
  return order;
}

function isValidRandomOrder(order) {
  if (!Array.isArray(order) || order.length !== questions.length) return false;
  const seen = new Set();
  for (const id of order) {
    if (!questionById.has(id) || seen.has(id)) return false;
    seen.add(id);
  }
  return true;
}

function loadRandomSession() {
  try {
    const stored = JSON.parse(localStorage.getItem(RANDOM_SESSION_KEY) || 'null');
    if (!stored || !Array.isArray(stored.order) || !Number.isInteger(stored.index)) return null;
    return stored;
  } catch {
    return null;
  }
}

function saveRandomSession() {
  if (practiceMode !== 'random' || !randomOrder.length) return;
  try {
    localStorage.setItem(RANDOM_SESSION_KEY, JSON.stringify({
      order: randomOrder,
      index: currentIndex,
    }));
  } catch {
    // 亂序進度寫不進去時，仍可繼續操作
  }
}

function clearRandomSession() {
  try {
    localStorage.removeItem(RANDOM_SESSION_KEY);
  } catch {
    // 清除失敗不影響目前操作
  }
}

function activeQuestions() {
  if (practiceMode === 'marked') {
    return questions.filter(question => markedIds.has(question.id));
  }
  if (practiceMode === 'random') {
    return randomOrder.map(id => questionById.get(id)).filter(Boolean);
  }
  return questions;
}

function rememberQuestion(question) {
  localStorage.setItem(LAST_QUESTION_KEY, String(question.id));
}

function rememberCurrentQuestion() {
  const question = activeQuestions()[currentIndex];
  if (question) rememberQuestion(question);
}

function syncQuestion(question) {
  rememberQuestion(question);
  const url = new URL(window.location.href);
  url.searchParams.set('q', question.id);
  history.replaceState(null, '', url);
  saveRandomSession();
}

function applyTheme() {
  document.documentElement.dataset.theme = darkMode ? 'dark' : 'light';
  document.querySelector('meta[name="theme-color"]')?.setAttribute(
    'content',
    darkMode ? '#101820' : '#edf0e9',
  );
}

function escapeHtml(value = '') {
  return value.replace(/[&<>"']/g, character => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  })[character]);
}

function headerMarkup() {
  const inMarkedMode = practiceMode === 'marked';
  const inRandomMode = practiceMode === 'random';
  return `
    <header class="site-header">
      <div class="site-header-inner">
        <a class="brand" href="./" aria-label="回到第一題">
          <span class="brand-kicker">CEH v13</span>
          <strong>Exam Reader</strong>
        </a>
        <div class="header-status"><span></span>Source verified</div>
        <button type="button" class="header-mode-toggle ${inMarkedMode ? 'is-active' : ''}" data-mode-toggle aria-pressed="${inMarkedMode}" title="${inMarkedMode ? '回到全部題庫' : '只刷標註的難題'}">
          <span class="toggle-label-long">${inMarkedMode ? '← 全部題庫' : `刷難題 (${markedIds.size})`}</span>
          <span class="toggle-label-short">${inMarkedMode ? '← 全部' : `難題 ${markedIds.size}`}</span>
        </button>
        <button type="button" class="header-mode-toggle header-random-toggle ${inRandomMode ? 'is-active' : ''}" data-random-toggle aria-pressed="${inRandomMode}" title="${inRandomMode ? '回到全部題庫原本的順序' : '把全部題庫打亂順序，一直刷下去'}">
          ${inRandomMode ? '← 順序' : '隨機'}
        </button>
        <button type="button" class="sync-toggle" data-sync-open aria-haspopup="dialog" title="備份與還原難題">
          <span class="sync-toggle-icon" aria-hidden="true">⇅</span>
          <span class="sync-toggle-label">備份</span>
        </button>
        <button type="button" class="theme-toggle" data-theme-toggle aria-label="切換深色模式" title="切換深色模式">
          <span aria-hidden="true">☾</span>
        </button>
      </div>
    </header>
  `;
}

function bindThemeToggle() {
  document.querySelector('[data-theme-toggle]')?.addEventListener('click', () => {
    darkMode = !darkMode;
    localStorage.setItem('ceh-theme', darkMode ? 'dark' : 'light');
    applyTheme();
    renderQuestion();
  });
}

function bindSyncToggle() {
  document.querySelectorAll('[data-sync-open]').forEach(button => {
    button.addEventListener('click', openSyncDialog);
  });
}

function backupFileName() {
  const now = new Date();
  const pad = value => String(value).padStart(2, '0');
  return `ceh-marked-${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}.json`;
}

function buildBackupPayload() {
  return {
    app: BACKUP_APP,
    kind: BACKUP_KIND,
    version: BACKUP_VERSION,
    exportedAt: new Date().toISOString(),
    questionBank: sourceGroups[0]?.source || '',
    totalQuestions: questions.length,
    markedCount: markedIds.size,
    markedIds: normalizeIds([...markedIds]),
  };
}

function downloadBackup() {
  const payload = buildBackupPayload();
  const blob = new Blob([`${JSON.stringify(payload, null, 2)}\n`], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = backupFileName();
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return payload.markedIds.length;
}

function parseBackup(text) {
  const raw = String(text || '').trim();
  if (!raw) throw new Error('沒有可以匯入的內容');
  let data;
  try {
    data = JSON.parse(raw);
  } catch {
    throw new Error('這不是有效的備份內容，請確認是下載的 JSON 檔或一串題號');
  }
  const values = Array.isArray(data)
    ? data
    : Array.isArray(data?.markedIds)
      ? data.markedIds
      : null;
  if (!values) throw new Error('備份內容裡找不到難題清單');
  const ids = normalizeIds(values);
  if (!ids.length) throw new Error('備份內容裡沒有有效的題號');
  return { ids, skipped: values.length - ids.length };
}

function importBackup(text, mode) {
  const { ids, skipped } = parseBackup(text);
  const usable = questions.length ? ids.filter(id => id <= questions.length) : ids;
  const dropped = ids.length - usable.length;
  if (!usable.length) throw new Error('備份的題號都不在目前題庫範圍內');

  const previous = new Set(markedIds);
  const added = usable.filter(id => !previous.has(id)).length;
  markedIds = mode === 'replace' ? new Set(usable) : new Set([...previous, ...usable]);
  saveMarkedIds();

  if (!markedIds.size) practiceMode = 'all';
  localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
  answerVisible = false;
  currentIndex = 0;
  if (practiceMode === 'random') saveRandomSession();
  renderQuestion();

  return { added, total: markedIds.size, skipped: skipped + dropped };
}

function setSyncStatus(message, isError) {
  const status = document.querySelector('[data-sync-status]');
  if (!status) return;
  status.textContent = message;
  status.classList.toggle('is-error', Boolean(isError));
}

function runSyncImport(dialog, text, mode, prefix = '') {
  try {
    const result = importBackup(text, mode);
    const parts = [];
    if (prefix) parts.push(prefix);
    parts.push(mode === 'replace'
      ? `已取代為 ${result.total} 題`
      : `新增 ${result.added} 題，目前共 ${result.total} 題`);
    if (result.skipped > 0) parts.push(`略過 ${result.skipped} 個重複或無效題號`);
    setSyncStatus(`${parts.join('，')}。`, false);
    dialog.querySelector('[data-sync-count]').textContent = String(markedIds.size);
    dialog.querySelector('[data-sync-text]').value = '';
  } catch (error) {
    setSyncStatus(error.message || '匯入失敗', true);
  }
}

function syncDialogMarkup() {
  return `
    <dialog class="sync-dialog" data-sync-dialog aria-labelledby="sync-title">
      <div class="sync-sheet">
        <header class="sync-head">
          <div>
            <h2 id="sync-title">備份與還原</h2>
            <p>難題清單只存在這台裝置的瀏覽器，Chrome 的同步功能不會備份它。</p>
          </div>
          <button type="button" class="sync-close" data-sync-close aria-label="關閉">×</button>
        </header>
        <div class="sync-body">
          <section class="sync-block">
            <p class="sync-summary">
              已標註 <strong data-sync-count>${markedIds.size}</strong> 題 / 題庫共 ${questions.length} 題
            </p>
            <button type="button" class="action-button is-primary" data-sync-download>下載備份檔</button>
            <p class="sync-hint">下載後建議存到 OneDrive 或其他雲端資料夾，另一台電腦就能用還原。</p>
          </section>

          <section class="sync-block">
            <h3>從備份還原</h3>
            <label class="action-button sync-file-label">
              <span>選擇備份檔</span>
              <input type="file" class="sync-file-input" accept=".json,.txt,application/json,text/plain" data-sync-file />
            </label>
            <p class="sync-hint">或把備份內容貼在下面，下載的 JSON 檔或一串題號都可以。</p>
            <textarea class="sync-textarea" data-sync-text rows="3" placeholder="[329, 331, 333 ...]"></textarea>
            <div class="sync-actions">
              <button type="button" class="action-button" data-sync-merge>合併匯入</button>
              <button type="button" class="action-button is-danger" data-sync-replace>用備份取代</button>
            </div>
          </section>

          <p class="sync-status" data-sync-status role="status"></p>
        </div>
      </div>
    </dialog>
  `;
}

function openSyncDialog() {
  const existing = document.querySelector('[data-sync-dialog]');
  if (existing) {
    if (!existing.open) existing.showModal();
    return;
  }

  document.body.insertAdjacentHTML('beforeend', syncDialogMarkup());
  const dialog = document.querySelector('[data-sync-dialog]');
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', () => dialog.remove());

  dialog.querySelector('[data-sync-close]').addEventListener('click', () => dialog.close());

  dialog.querySelector('[data-sync-download]').addEventListener('click', () => {
    const count = downloadBackup();
    setSyncStatus(`已下載 ${count} 題的備份檔。`, false);
  });

  dialog.querySelector('[data-sync-file]').addEventListener('change', async event => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      runSyncImport(dialog, text, 'merge', `已讀取 ${file.name}`);
    } catch (error) {
      setSyncStatus(error.message || '讀取檔案失敗', true);
    } finally {
      event.target.value = '';
    }
  });

  dialog.querySelector('[data-sync-merge]').addEventListener('click', () => {
    runSyncImport(dialog, dialog.querySelector('[data-sync-text]').value, 'merge');
  });

  dialog.querySelector('[data-sync-replace]').addEventListener('click', () => {
    const text = dialog.querySelector('[data-sync-text]').value;
    if (!String(text).trim()) {
      setSyncStatus('請先貼上備份內容，或改用「選擇備份檔」。', true);
      return;
    }
    if (!window.confirm('要用這份備份完全取代目前的難題清單嗎？這個動作無法復原。')) return;
    runSyncImport(dialog, text, 'replace');
  });

  dialog.showModal();
}

function scrollToQuestion() {
  window.scrollTo({ top: 0, behavior: 'smooth' });
  document.querySelector('#question-title')?.focus({ preventScroll: true });
}

function renderQuestion() {
  const list = activeQuestions();
  if (!list.length) {
    renderMarkedEmpty();
    return;
  }

  currentIndex = Math.min(currentIndex, list.length - 1);
  const question = list[currentIndex];
  const answerIndex = question.correctIndex;
  const progress = ((currentIndex + 1) / list.length) * 100;
  const inMarkedMode = practiceMode === 'marked';
  const inRandomMode = practiceMode === 'random';
  const isMarked = markedIds.has(question.id);
  const isLastQuestion = currentIndex === list.length - 1;
  const nextLabel = inRandomMode && isLastQuestion ? '下一輪' : '下一題';
  const nextDisabled = !inRandomMode && isLastQuestion;
  const jumpLabel = inRandomMode ? '跳至本輪序號' : inMarkedMode ? '跳至難題序號' : '跳至題號';
  const sourceOptions = sourceGroups.map(group => `
    <option value="${escapeHtml(group.source)}" ${group.source === question.source ? 'selected' : ''}>
      ${escapeHtml(SOURCE_LABELS[group.source] || group.source)} (${group.count})
    </option>
  `).join('');

  document.querySelector('#app').innerHTML = `
    ${headerMarkup()}

    <main class="reader-shell">
      <aside class="reader-sidebar">
        <div class="question-index">
          <span>${inRandomMode ? 'RANDOM' : inMarkedMode ? 'MARKED' : 'QUESTION'}</span>
          <strong>${String(currentIndex + 1).padStart(3, '0')}</strong>
          <small>of ${list.length}</small>
        </div>
        <form class="question-jump" data-question-jump>
          <label for="desktop-question-number">${jumpLabel}</label>
          <div>
            <input id="desktop-question-number" name="questionNumber" type="number" min="1" max="${list.length}" value="${currentIndex + 1}" inputmode="numeric" />
            <button type="submit" aria-label="${jumpLabel}">→</button>
          </div>
        </form>
        <div class="progress-track" aria-label="題庫進度"><span style="width:${progress}%"></span></div>
        <dl class="source-details">
          <div><dt>TOPIC</dt><dd>${escapeHtml(question.topic || 'General CEH')}</dd></div>
          <div>
            <dt>SOURCE</dt>
            <dd>
              <select class="source-select" data-source-select aria-label="切換題目來源">${sourceOptions}</select>
              <span class="source-question-number">Question #${question.sourceQuestionId}</span>
            </dd>
          </div>
        </dl>
      </aside>

      <article class="question-page">
        <div class="mobile-meta">
          <span>${inRandomMode ? '亂序' : inMarkedMode ? '難題' : 'Question'} ${currentIndex + 1} / ${list.length}</span>
          <span>${escapeHtml(question.topic || 'General CEH')}</span>
        </div>
        <form class="question-jump mobile-question-jump" data-question-jump>
          <label for="mobile-question-number">${jumpLabel}</label>
          <div>
            <input id="mobile-question-number" name="questionNumber" type="number" min="1" max="${list.length}" value="${currentIndex + 1}" inputmode="numeric" />
            <button type="submit" aria-label="${jumpLabel}">→</button>
          </div>
        </form>
        <div class="mobile-source">
          <label for="mobile-source-select">題目來源</label>
          <select id="mobile-source-select" class="source-select" data-source-select>${sourceOptions}</select>
        </div>

        <div class="question-actions">
          <button type="button" class="action-button mark-toggle ${isMarked ? 'is-marked' : ''}" data-mark-toggle aria-pressed="${isMarked}" title="快捷鍵 M">
            <span aria-hidden="true">${isMarked ? '★' : '☆'}</span>
            ${isMarked ? '已標註難題' : '標註為難題'}
          </button>
          ${inRandomMode ? `
            <button type="button" class="action-button reshuffle-toggle" data-random-reshuffle title="重新洗牌，從新的一輪開始">
              <span aria-hidden="true">↻</span>
              重新洗牌
            </button>
          ` : ''}
        </div>

        <h1 id="question-title" tabindex="-1">${escapeHtml(question.question)}</h1>

        <ol class="options" aria-label="選項">
          ${question.options.map((option, index) => `
            <li class="option ${answerVisible && index === answerIndex ? 'is-answer' : ''}">
              <span class="option-letter">${LETTERS[index]}</span>
              <span class="option-text">${escapeHtml(option)}</span>
              ${answerVisible && index === answerIndex ? '<span class="answer-check" aria-label="正確答案">✓</span>' : ''}
            </li>
          `).join('')}
        </ol>

        <nav class="desktop-nav" aria-label="題目導覽">
          <button type="button" data-direction="previous" ${currentIndex === 0 ? 'disabled' : ''}>← 上一題</button>
          <button type="button" class="next" data-direction="next" ${nextDisabled ? 'disabled' : ''}>${nextLabel} →</button>
          <button type="button" class="answer-toggle" data-answer-toggle aria-expanded="${answerVisible}">
            ${answerVisible ? '隱藏答案' : '顯示答案'}
          </button>
        </nav>

      </article>

      <nav class="mobile-nav" aria-label="題目導覽">
        <button type="button" data-direction="previous" ${currentIndex === 0 ? 'disabled' : ''}>
          <span aria-hidden="true">←</span> 上一題
        </button>
        <button type="button" class="next" data-direction="next" ${nextDisabled ? 'disabled' : ''}>
          ${nextLabel} <span aria-hidden="true">→</span>
        </button>
        <button type="button" class="answer-toggle" data-answer-toggle aria-expanded="${answerVisible}">
          ${answerVisible ? '隱藏答案' : '顯示答案'}
        </button>
      </nav>
    </main>
  `;

  document.querySelectorAll('[data-direction]').forEach(button => {
    button.addEventListener('click', () => moveQuestion(button.dataset.direction));
  });
  document.querySelectorAll('[data-answer-toggle]').forEach(button => {
    button.addEventListener('click', () => {
      answerVisible = !answerVisible;
      renderQuestion();
    });
  });
  bindThemeToggle();
  bindSyncToggle();
  document.querySelectorAll('[data-question-jump]').forEach(form => {
    form.addEventListener('submit', event => {
      event.preventDefault();
      jumpToQuestion(form.elements.questionNumber.value);
    });
  });
  document.querySelectorAll('[data-source-select]').forEach(select => {
    select.addEventListener('change', () => moveToSource(select.value));
  });
  document.querySelector('[data-mark-toggle]').addEventListener('click', toggleMark);
  document.querySelector('[data-random-reshuffle]')?.addEventListener('click', reshuffleRandom);
  document.querySelectorAll('[data-mode-toggle]').forEach(button => {
    button.addEventListener('click', togglePracticeMode);
  });
  document.querySelectorAll('[data-random-toggle]').forEach(button => {
    button.addEventListener('click', toggleRandomMode);
  });
}

function renderMarkedEmpty() {
  document.querySelector('#app').innerHTML = `
    ${headerMarkup()}

    <main class="state-message">
      <strong>還沒有標註任何難題</strong>
      <p>看到不熟的題目時，按題目上方的「☆ 標註為難題」。之後回到這裡，就能只刷你標註的題目。</p>
      <button type="button" class="empty-action" data-mode-toggle>回到全部題庫</button>
    </main>
  `;
  bindThemeToggle();
  bindSyncToggle();
  document.querySelectorAll('[data-mode-toggle]').forEach(button => {
    button.addEventListener('click', togglePracticeMode);
  });
  document.querySelectorAll('[data-random-toggle]').forEach(button => {
    button.addEventListener('click', toggleRandomMode);
  });
}

function toggleMark() {
  const list = activeQuestions();
  const question = list[currentIndex];
  if (!question) return;

  const wasMarked = markedIds.has(question.id);
  if (wasMarked) markedIds.delete(question.id);
  else markedIds.add(question.id);
  saveMarkedIds();

  if (practiceMode === 'marked') {
    const nextList = activeQuestions();
    if (!nextList.length) {
      currentIndex = 0;
      answerVisible = false;
      renderQuestion();
      return;
    }
    currentIndex = Math.min(currentIndex, nextList.length - 1);
    syncQuestion(nextList[currentIndex]);
  }
  renderQuestion();
}

function togglePracticeMode() {
  const current = activeQuestions()[currentIndex];
  practiceMode = practiceMode === 'marked' ? 'all' : 'marked';
  clearRandomSession();
  localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
  answerVisible = false;

  const list = activeQuestions();
  if (!list.length) {
    currentIndex = 0;
    renderQuestion();
    return;
  }

  const nextIndex = current ? list.findIndex(question => question.id === current.id) : -1;
  currentIndex = nextIndex >= 0 ? nextIndex : 0;
  syncQuestion(list[currentIndex]);
  renderQuestion();
  scrollToQuestion();
}

function toggleRandomMode() {
  const current = activeQuestions()[currentIndex];
  answerVisible = false;

  if (practiceMode === 'random') {
    practiceMode = 'all';
    localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
    clearRandomSession();

    const list = activeQuestions();
    const nextIndex = current ? list.findIndex(question => question.id === current.id) : -1;
    currentIndex = nextIndex >= 0 ? nextIndex : 0;
    syncQuestion(list[currentIndex]);
    renderQuestion();
    scrollToQuestion();
    return;
  }

  practiceMode = 'random';
  localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
  randomOrder = shuffledQuestionIds(current ? current.id : null);
  currentIndex = 0;

  const list = activeQuestions();
  syncQuestion(list[currentIndex]);
  renderQuestion();
  scrollToQuestion();
}

function reshuffleRandom() {
  if (practiceMode !== 'random') return;
  const current = activeQuestions()[currentIndex];
  randomOrder = shuffledQuestionIds(current ? current.id : null);
  currentIndex = 0;
  answerVisible = false;

  const list = activeQuestions();
  if (!list.length) return;
  syncQuestion(list[0]);
  renderQuestion();
  scrollToQuestion();
}

function jumpToQuestion(value) {
  const list = activeQuestions();
  const questionNumber = Number(value);
  if (!Number.isInteger(questionNumber) || questionNumber < 1 || questionNumber > list.length) return;
  if (questionNumber - 1 === currentIndex) return;

  currentIndex = questionNumber - 1;
  answerVisible = false;
  syncQuestion(list[currentIndex]);
  renderQuestion();
  scrollToQuestion();
}

function moveQuestion(direction) {
  const list = activeQuestions();
  if (!list.length) return;

  if (practiceMode === 'random' && direction === 'next' && currentIndex === list.length - 1) {
    const lastQuestion = list[currentIndex];
    randomOrder = shuffledQuestionIds(lastQuestion ? lastQuestion.id : null);
    currentIndex = 0;
    answerVisible = false;

    const nextList = activeQuestions();
    syncQuestion(nextList[0]);
    renderQuestion();
    scrollToQuestion();
    return;
  }

  const offset = direction === 'next' ? 1 : -1;
  const nextIndex = Math.min(list.length - 1, Math.max(0, currentIndex + offset));
  if (nextIndex === currentIndex) return;

  currentIndex = nextIndex;
  answerVisible = false;
  syncQuestion(list[currentIndex]);
  renderQuestion();
  scrollToQuestion();
}

function moveToSource(source) {
  const list = activeQuestions();
  if (!list.length) return;

  let nextIndex = -1;
  if (practiceMode === 'random') {
    for (let offset = 1; offset <= list.length; offset += 1) {
      const index = (currentIndex + offset) % list.length;
      if (list[index].source === source) {
        nextIndex = index;
        break;
      }
    }
  } else {
    nextIndex = list.findIndex(question => question.source === source);
  }

  if (nextIndex < 0 || nextIndex === currentIndex) return;
  currentIndex = nextIndex;
  answerVisible = false;
  syncQuestion(list[currentIndex]);
  renderQuestion();
  scrollToQuestion();
}

function renderError() {
  document.querySelector('#app').innerHTML = `
    <main class="state-message">
      <strong>題庫載入失敗</strong>
      <p>請確認你是透過本機 HTTP server 開啟網站，再重新整理頁面。</p>
    </main>
  `;
}

async function boot() {
  try {
    const responses = await Promise.all(DATA_URLS.map(url => fetch(url)));
    const failedResponse = responses.find(response => !response.ok);
    if (failedResponse) throw new Error(`HTTP ${failedResponse.status}`);
    const questionBanks = await Promise.all(responses.map(response => response.json()));
    sourceGroups = questionBanks.map(bank => ({
      source: bank[0].source,
      count: bank.length,
    }));
    questions = questionBanks.flat().sort((a, b) => a.id - b.id);
    if (!questions.length) throw new Error('Empty question bank');
    questionById = new Map(questions.map(question => [question.id, question]));

    if (practiceMode === 'marked' && !markedIds.size) {
      practiceMode = 'all';
      localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
    }

    let resumeRandomIndex = 0;
    if (practiceMode === 'random') {
      const session = loadRandomSession();
      if (session && isValidRandomOrder(session.order)) {
        randomOrder = session.order;
        resumeRandomIndex = Math.min(Math.max(session.index, 0), randomOrder.length - 1);
      } else {
        randomOrder = shuffledQuestionIds();
        resumeRandomIndex = 0;
      }
    } else {
      clearRandomSession();
    }

    const requestedQuestion = Number(new URLSearchParams(location.search).get('q'));
    const savedQuestion = Number(localStorage.getItem(LAST_QUESTION_KEY));
    const questionToRestore = requestedQuestion || savedQuestion;

    let list = activeQuestions();
    let requestedIndex = list.findIndex(question => question.id === questionToRestore);
    if (requestedIndex < 0 && practiceMode === 'marked') {
      practiceMode = 'all';
      localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
      list = activeQuestions();
      requestedIndex = list.findIndex(question => question.id === questionToRestore);
    }

    currentIndex = requestedIndex >= 0
      ? requestedIndex
      : practiceMode === 'random' ? resumeRandomIndex : 0;
    list = activeQuestions();
    syncQuestion(list[currentIndex]);
    renderQuestion();
  } catch (error) {
    console.error(error);
    renderError();
  }

  if ('serviceWorker' in navigator) {
    const localHosts = new Set(['localhost', '127.0.0.1', '[::1]']);
    if (localHosts.has(location.hostname)) {
      const registrations = await navigator.serviceWorker.getRegistrations();
      await Promise.all(registrations.map(registration => registration.unregister()));
      const keys = await caches.keys();
      await Promise.all(keys.map(key => caches.delete(key)));
    } else {
      navigator.serviceWorker.register('sw.js').catch(() => {});
    }
  }
}

applyTheme();

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') rememberCurrentQuestion();
});
window.addEventListener('pagehide', rememberCurrentQuestion);

document.addEventListener('keydown', event => {
  if (document.querySelector('[data-sync-dialog]')) return;
  const target = event.target;
  const isFormControl = target instanceof HTMLElement && (
    ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(target.tagName)
    || target.isContentEditable
  );
  if (isFormControl || event.repeat) return;

  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault();
    moveQuestion(event.key === 'ArrowLeft' ? 'previous' : 'next');
  }
  if (event.code === 'Space') {
    event.preventDefault();
    answerVisible = !answerVisible;
    renderQuestion();
  }
  if (event.key === 'm' || event.key === 'M') {
    if (!activeQuestions().length) return;
    event.preventDefault();
    toggleMark();
  }
});

boot();
