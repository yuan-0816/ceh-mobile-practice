const DATA_URLS = [
  'data/source-questions/NEW-CEH-312-50v13-Q740.json',
];
const LETTERS = ['A', 'B', 'C', 'D', 'E', 'F'];
const LAST_QUESTION_KEY = 'ceh-last-question';
const MARKED_KEY = 'ceh-marked-questions';
const PRACTICE_MODE_KEY = 'ceh-practice-mode';
const SOURCE_LABELS = {
  'NEW-CEH-312-50v13-Q740.pdf': 'CEH Q740',
};

let questions = [];
let sourceGroups = [];
let currentIndex = 0;
let answerVisible = false;
let darkMode = localStorage.getItem('ceh-theme') === 'dark';
let markedIds = loadMarkedIds();
let practiceMode = localStorage.getItem(PRACTICE_MODE_KEY) === 'marked' ? 'marked' : 'all';

function loadMarkedIds() {
  try {
    const stored = JSON.parse(localStorage.getItem(MARKED_KEY) || '[]');
    if (!Array.isArray(stored)) return new Set();
    return new Set(stored.map(Number).filter(Number.isInteger));
  } catch {
    return new Set();
  }
}

function saveMarkedIds() {
  localStorage.setItem(MARKED_KEY, JSON.stringify([...markedIds].sort((a, b) => a - b)));
}

function activeQuestions() {
  return practiceMode === 'marked'
    ? questions.filter(question => markedIds.has(question.id))
    : questions;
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
  return `
    <header class="site-header">
      <div class="site-header-inner">
        <a class="brand" href="./" aria-label="回到第一題">
          <span class="brand-kicker">CEH v13</span>
          <strong>Exam Reader</strong>
        </a>
        <div class="header-status"><span></span>Source verified</div>
        <button type="button" class="header-mode-toggle ${inMarkedMode ? 'is-active' : ''}" data-mode-toggle aria-pressed="${inMarkedMode}" title="${inMarkedMode ? '回到全部題庫' : '只刷標註的難題'}">
          ${inMarkedMode ? '← 全部題庫' : `刷難題 (${markedIds.size})`}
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
  const isMarked = markedIds.has(question.id);
  const jumpLabel = inMarkedMode ? '跳至難題序號' : '跳至題號';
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
          <span>${inMarkedMode ? 'MARKED' : 'QUESTION'}</span>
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
          <span>${inMarkedMode ? '難題' : 'Question'} ${currentIndex + 1} / ${list.length}</span>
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
          <button type="button" class="next" data-direction="next" ${currentIndex === list.length - 1 ? 'disabled' : ''}>下一題 →</button>
          <button type="button" class="answer-toggle" data-answer-toggle aria-expanded="${answerVisible}">
            ${answerVisible ? '隱藏答案' : '顯示答案'}
          </button>
        </nav>

      </article>

      <nav class="mobile-nav" aria-label="題目導覽">
        <button type="button" data-direction="previous" ${currentIndex === 0 ? 'disabled' : ''}>
          <span aria-hidden="true">←</span> 上一題
        </button>
        <button type="button" class="next" data-direction="next" ${currentIndex === list.length - 1 ? 'disabled' : ''}>
          下一題 <span aria-hidden="true">→</span>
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
  document.querySelectorAll('[data-mode-toggle]').forEach(button => {
    button.addEventListener('click', togglePracticeMode);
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
  document.querySelectorAll('[data-mode-toggle]').forEach(button => {
    button.addEventListener('click', togglePracticeMode);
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
  const nextIndex = list.findIndex(question => question.source === source);
  if (nextIndex < 0) return;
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

    if (practiceMode === 'marked' && !markedIds.size) {
      practiceMode = 'all';
      localStorage.setItem(PRACTICE_MODE_KEY, practiceMode);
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

    currentIndex = requestedIndex >= 0 ? requestedIndex : 0;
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
