import { useEffect, useRef, useState } from "react";

import {
  askQuestion,
  getHistory,
  getMaterials,
  getProfile,
  getPublicStats,
  getThread,
  login,
  register,
  sendFeedback,
  updateProfile,
} from "./api";
import { AVATARS, QuestionRail, RoadSigns, Rulebook, materialsLink } from "./Materials";

const SUGGESTIONS = [
  "Кому уступать на перекрёстке равнозначных дорог?",
  "На каком расстоянии от перекрёстка запрещена остановка?",
  "Что означает красный сигнал светофора?",
  "Нужно ли уступать пешеходу на нерегулируемом переходе?",
];

function Logo({ inverse = false, onClick }) {
  return (
    <a className={`brand ${inverse ? "brand--inverse" : ""}`} href="#top" onClick={onClick} aria-label="PDD Check — на главную">
      <span className="brand-sign" aria-hidden="true"><i /><i /><i /></span>
      <span className="brand-word">PDD<small>CHECK</small></span>
    </a>
  );
}

function ShieldIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 4.5 6v5.4c0 4.8 3.1 8.3 7.5 9.6 4.4-1.3 7.5-4.8 7.5-9.6V6L12 3Z" /><path d="m8.5 12 2.2 2.2 4.9-5" /></svg>;
}

function BookIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16ZM20 5.5A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" /></svg>;
}

function SparkIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 2 1.5 6.5L20 10l-6.5 1.5L12 18l-1.5-6.5L4 10l6.5-1.5L12 2Z" /><path d="m19 16 .7 2.3L22 19l-2.3.7L19 22l-.7-2.3L16 19l2.3-.7L19 16Z" /></svg>;
}

function RoadIcon() {
  return <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8.5 3h7l3 18h-13l3-18Z" /><path d="M12 5v3M12 11v3M12 17v2" /></svg>;
}

function HeroTicket() {
  return (
    <div className="hero-ticket" aria-label="Пример разбора дорожной ситуации">
      <div className="ticket-toolbar"><span>Разбор ситуации</span><b>RU</b></div>
      <div className="ticket-progress"><span /><span /><span /><span /></div>
      <div className="ticket-body">
        <p className="ticket-label">Вопрос водителя</p>
        <h3>Нужно ли уступать пешеходу на нерегулируемом переходе?</h3>
        <div className="ticket-answer">
          <div className="verified-badge"><ShieldIcon /> Источник подтверждён</div>
          <strong>Да. Водитель обязан уступить дорогу пешеходу.</strong>
          <p>Понятное объяснение строится только по найденному официальному пункту ПДД.</p>
        </div>
        <div className="ticket-source"><span>ПДД РК</span><div><small>Официальный пункт</small><b>ИПС «Әділет»</b></div><em>106</em></div>
      </div>
    </div>
  );
}

function AuthModal({ initialMode = "register", onClose, onAuthenticated }) {
  const [mode, setMode] = useState(initialMode);
  const [form, setForm] = useState({ username: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const closeOnEscape = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const payload = await (mode === "login" ? login : register)(form);
      localStorage.setItem("pdd-token", payload.token);
      localStorage.setItem("pdd-username", payload.username);
      onAuthenticated(payload);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="auth-modal" role="dialog" aria-modal="true" aria-labelledby="auth-title">
        <button className="modal-close" type="button" onClick={onClose} aria-label="Закрыть">×</button>
        <div className="auth-icon"><RoadIcon /></div>
        <p className="eyebrow">Личный кабинет</p>
        <h2 id="auth-title">{mode === "login" ? "Вход в PDD Check" : "Создайте аккаунт"}</h2>
        <p className="auth-copy">Сохраняйте разборы, официальные пункты и историю подготовки.</p>
        <form onSubmit={submit}>
          <label>Логин<input autoFocus required autoComplete="username" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} /></label>
          {mode === "register" && <label>Email<input required type="email" autoComplete="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label>}
          <label>Пароль<input required minLength="8" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /></label>
          {error && <p className="form-error">{error}</p>}
          <button className="primary-button primary-button--wide" disabled={busy}>{busy ? "Подключаем…" : mode === "login" ? "Войти" : "Создать аккаунт"}</button>
        </form>
        <button className="auth-switch" type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}>
          {mode === "login" ? "Нет аккаунта? Зарегистрироваться" : "Уже есть аккаунт? Войти"}
        </button>
      </section>
    </div>
  );
}

function Landing({ onAuth }) {
  const [stats, setStats] = useState(null);
  useEffect(() => { getPublicStats().then(setStats).catch(() => null); }, []);
  const formattedDate = stats?.last_updated
    ? new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" }).format(new Date(`${stats.last_updated}T00:00:00`))
    : "актуальная редакция";

  return (
    <div className="landing" id="top">
      <header className="hero-shell">
        <nav className="main-nav">
          <Logo inverse />
          <div className="nav-links"><a href="#materials">Материалы ПДД</a><a href="#signs">Дорожные знаки</a><a href="#how">Как работает</a></div>
          <div className="nav-actions"><span className="language-chip">RU</span><button className="nav-login" onClick={() => onAuth("login")}>Войти</button></div>
        </nav>

        <section className="hero">
          <div className="hero-content">
            <div className="hero-badge"><span /> ПДД Казахстана · официальный источник</div>
            <h1>Понятный ответ.<br /><em>Точный пункт</em> ПДД.</h1>
            <p>Опишите дорожную ситуацию своими словами. PDD Check найдёт официальный фрагмент и объяснит его без лишней теории.</p>
            <div className="hero-actions"><button className="light-button" onClick={() => onAuth("register")}>Попробовать бесплатно</button><a href="#platform">Посмотреть возможности</a></div>
            <div className="hero-stats"><div><strong>{stats?.clauses ?? "—"}</strong><span>официальных фрагментов</span></div><div><strong>AI</strong><span>объяснение по источнику</span></div><div><strong>24/7</strong><span>доступ с любого устройства</span></div></div>
          </div>
          <div className="hero-visual"><div className="route-line route-line--one" /><div className="route-line route-line--two" /><div className="speed-limit">40<small>км/ч</small></div><HeroTicket /></div>
        </section>
      </header>

      <main>
        <section className="platform-section" id="platform">
          <div className="section-intro"><p className="eyebrow">Платформа</p><h2>Всё нужное для разбора<br />дорожной ситуации.</h2><p>Не заменяем официальный текст — сокращаем путь от вопроса до нужного правила.</p></div>
          <div className="feature-grid">
            <article><span className="feature-icon"><SparkIcon /></span><div><h3>Умный разбор</h3><p>GPT формулирует короткое объяснение только после поиска подходящего официального пункта.</p></div><b>01</b></article>
            <article><span className="feature-icon"><BookIcon /></span><div><h3>Материалы ПДД</h3><p>Читайте <a className="feature-link" href="#materials">официальный справочник</a> по главам и сверяйтесь с <a className="feature-link" href="#signs">каталогом дорожных знаков</a>.</p></div><b>02</b></article>
            <article><span className="feature-icon"><ShieldIcon /></span><div><h3>Защита от догадок</h3><p>Если источник не найден или ответ не проходит проверку, сервис честно сообщает об этом.</p></div><b>03</b></article>
          </div>
        </section>

        <section className="demo-section">
          <div className="demo-copy"><p className="eyebrow eyebrow--light">Пример вопроса</p><h2>Спросите так,<br />как сказали бы инструктору.</h2><p>Не нужно знать номер главы или юридическую формулировку.</p><button className="light-button" onClick={() => onAuth("register")}>Задать свой вопрос</button></div>
          <div className="demo-list">{SUGGESTIONS.map((item, index) => <button key={item} onClick={() => onAuth("register")}><span>{String(index + 1).padStart(2, "0")}</span>{item}<i>+</i></button>)}</div>
        </section>

        <section className="how-section" id="how">
          <div className="section-intro section-intro--compact"><p className="eyebrow">Как это работает</p><h2>Три шага до ответа.</h2></div>
          <div className="process-grid"><article><b>1</b><h3>Опишите ситуацию</h3><p>Укажите участников, манёвр и дорожный объект.</p></article><article><b>2</b><h3>Сверяем с ПДД</h3><p>Retrieval выбирает подходящий официальный фрагмент.</p></article><article><b>3</b><h3>Получите разбор</h3><p>Короткий ответ, понятный контекст и полный текст источника.</p></article></div>
        </section>

        <section className="source-section" id="source">
          <div className="source-sign"><ShieldIcon /><span>OFFICIAL<br />SOURCE</span></div>
          <div><p className="eyebrow">Основа ответа</p><h2>Правила из ИПС «Әділет».</h2><p>База собрана из действующей редакции Правил дорожного движения РК. Каждый фрагмент хранит URL, дату обновления и контрольный hash.</p></div>
          <dl><div><dt>Фрагментов</dt><dd>{stats?.clauses ?? "—"}</dd></div><div><dt>Редакция базы</dt><dd>{formattedDate}</dd></div><div><dt>Режим</dt><dd>Official source only</dd></div></dl>
        </section>

        <section className="final-cta"><div><p className="eyebrow eyebrow--light">Готовы проверить ситуацию?</p><h2>Начните с одного вопроса.</h2></div><button className="light-button" onClick={() => onAuth("register")}>Открыть PDD Check</button></section>
      </main>

      <footer><Logo inverse /><p>Учебный помощник по ПДД РК. Не является юридической консультацией.</p><a href="https://old.adilet.zan.kz/rus/docs/V2300033003" target="_blank" rel="noreferrer">Официальные ПДД</a></footer>
    </div>
  );
}

function AnswerView({ item, token }) {
  const [sourceOpen, setSourceOpen] = useState(false);
  const [rated, setRated] = useState(null);
  const { answer, question } = item;
  async function rate(helpful) { setRated(helpful); try { await sendFeedback(token, answer.id, helpful); } catch { setRated(null); } }

  if (answer.status === "info" || answer.status === "clarification") return (
    <article className="answer-view">
      <div className="question-card"><small>Ваше сообщение</small><h2>{question}</h2></div>
      <section className="answer-card">
        {answer.status === "clarification" && <small>Уточнение к вопросу</small>}
        <h3>{answer.short_answer}</h3>
        {answer.explanation && <p>{answer.explanation}</p>}
        <a className="study-action" href="#materials">Открыть материалы ПДД</a>
      </section>
    </article>
  );
  if (answer.status === "study") return (
    <article className="answer-view">
      <div className="question-card"><small>Ваш вопрос</small><h2>{question}</h2></div>
      <section className="answer-card">
        <div className="answer-card-head"><span className="ai-mark"><SparkIcon /></span><b>По материалам ПДД</b></div>
        <h3>{answer.short_answer}</h3>
        {answer.explanation && <p>{answer.explanation}</p>}
        <a className="study-action" href="#materials">Оглавление ПДД</a>
      </section>
    </article>
  );
  if (answer.status === "no_source") return <article className="empty-result"><span className="empty-icon">?</span><p className="eyebrow">Источник не найден</p><h2>{question}</h2><p>{answer.explanation}</p><a className="study-action" href="#materials">Открыть материалы ПДД</a></article>;
  if (!answer.official_clause || answer.status !== "answered") return <article className="empty-result empty-result--danger"><span className="empty-icon">!</span><p className="eyebrow">Ответ не подтверждён</p><h2>{question}</h2><p>{answer.explanation || "Попробуйте уточнить дорожную ситуацию."}</p></article>;
  const clause = answer.official_clause;
  const originLabel = {
    generated: "Объяснение GPT",
    exact_cache: "Сохранённый ответ",
    semantic_cache: "Сохранённый ответ",
  }[answer.response_origin] || "Ответ из базы ПДД";

  return (
    <article className="answer-view">
      <div className="answer-topline"><span><ShieldIcon /> Ответ по официальному источнику</span></div>
      <div className="question-card"><small>Ваш вопрос</small><h2>{question}</h2></div>
      <section className="answer-card"><div className="answer-card-head"><span className="ai-mark"><SparkIcon /></span><div><small>{originLabel}</small><b>PDD Check</b></div></div><h3>{answer.short_answer}</h3><p>{answer.explanation}</p></section>
      <button className="source-toggle" type="button" aria-expanded={sourceOpen} onClick={() => setSourceOpen(!sourceOpen)}><div><small>Официальный источник</small><strong>{clause.title}</strong></div><span>{sourceOpen ? "−" : "+"}</span></button>
      {sourceOpen && <div className="source-detail"><p>{clause.text}</p><div><small>Редакция: {clause.last_updated}</small><a href={clause.source_url} target="_blank" rel="noreferrer">Открыть в ИПС «Әділет»</a></div></div>}
      <a className="study-action answer-materials" href={materialsLink(clause.title, clause.paragraph)}>Читать этот фрагмент в ПДД</a>
      <div className="answer-feedback"><span>Ответ помог разобраться?</span><button className={rated === true ? "active" : ""} onClick={() => rate(true)}>Да</button><button className={rated === false ? "active" : ""} onClick={() => rate(false)}>Нет</button></div>
    </article>
  );
}

function ProfilePanel({ profile, onSave }) {
  const [draft, setDraft] = useState(profile);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => setDraft(profile), [profile]);

  function change(field, value) {
    setSaved(false);
    setDraft((previous) => ({ ...previous, [field]: value }));
  }

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await onSave(draft);
      setSaved(true);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="profile-panel">
      <h1>Профиль водителя</h1>
      <form onSubmit={submit}>
        <fieldset className="avatar-picker" disabled={saving}>
          <legend>Аватар</legend>
          <div>
            {AVATARS.map(({ id, emoji, label }) => <label className="avatar-choice" key={id}>
              <input type="radio" name="avatar" value={id} checked={(draft.avatar || "") === id} onChange={() => change("avatar", id)} />
              <span className="avatar-emoji" aria-hidden="true">{emoji || (draft.display_name || draft.username || "?").slice(0, 2).toUpperCase()}</span>
              <span>{label}</span>
            </label>)}
          </div>
        </fieldset>
        <div className="profile-grid">
          <label>Как к вам обращаться<input value={draft.display_name || ""} onChange={(event) => change("display_name", event.target.value)} placeholder="Имя" /></label>
          <label>Логин<input value={draft.username || ""} disabled /></label>
        </div>
        <div className="profile-grid">
          <label>Опыт<select value={draft.experience_level || "novice"} onChange={(event) => change("experience_level", event.target.value)}>
            <option value="novice">Начинающий</option><option value="intermediate">Продолжающий</option><option value="experienced">Опытный водитель</option>
          </select></label>
          <label>Дата экзамена<input type="date" value={draft.exam_date || ""} onChange={(event) => change("exam_date", event.target.value || null)} /></label>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="primary-button" disabled={saving}>{saving ? "Сохраняем…" : saved ? "Сохранено" : "Сохранить профиль"}</button>
      </form>
    </section>
  );
}

function StudyView({ route, materials, onAsk }) {
  if (route.view === "signs") return <RoadSigns onAsk={onAsk} />;
  return <Rulebook key={route.hash} index={materials.index} indexError={materials.error}
    onRetry={materials.reload} target={route} onAsk={onAsk} />;
}

function Workspace({ session, onLogout, route, navigate, materials, initialQuestion }) {
  const [view, setView] = useState("chat");
  const [question, setQuestion] = useState(initialQuestion);
  const [history, setHistory] = useState([]);
  const [thread, setThread] = useState(null);
  const [loadingThread, setLoadingThread] = useState(!initialQuestion);
  const [profile, setProfile] = useState({ username: session.username, experience_level: "novice" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const composer = useRef(null);
  const latestMessage = useRef(null);

  useEffect(() => {
    let active = true;
    getHistory(session.token).then(async (items) => {
      if (!active) return;
      setHistory((current) => [...current, ...items.filter((item) => !current.some((entry) => entry.answer?.id === item.answer?.id))]);
      if (!initialQuestion && items[0]) {
        const id = items[0].id;
        const messages = await getThread(session.token, id);
        if (active) setThread({ id, messages });
      }
    }).catch((loadError) => { if (active) setError(loadError.message); })
      .finally(() => { if (active) setLoadingThread(false); });
    getProfile(session.token).then((userProfile) => {
      if (active) setProfile(userProfile);
    }).catch((loadError) => { if (active) setError(loadError.message); });
    return () => { active = false; };
  }, [session.token, initialQuestion]);

  const name = profile.display_name || profile.username || session.username;
  const avatar = AVATARS.find((item) => item.id === profile.avatar)?.emoji;
  const currentView = route.view || view;
  const featured = materials.index?.featured || [];

  useEffect(() => {
    if (thread && currentView === "chat") latestMessage.current?.scrollIntoView({ block: "end" });
  }, [thread, currentView]);

  function showView(next) {
    setView(next);
    if (route.view) navigate("#top");
  }

  async function submitQuestion(value) {
    const current = value.trim();
    if (!current.length || busy || loadingThread) return;
    setBusy(true);
    setError("");
    showView("chat");
    try {
      const answer = await askQuestion(session.token, current, thread?.id);
      const message = { id: answer.question_id, text: current, answer };
      setThread({ id: answer.thread_id, messages: [...(thread?.messages || []), message] });
      setHistory((items) => {
        const entry = items.find((item) => item.id === answer.thread_id) || message;
        return [entry, ...items.filter((item) => item.id !== answer.thread_id)];
      });
      setQuestion((draft) => draft.trim() === current ? "" : draft);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  function useSuggestion(value) {
    showView("chat");
    setQuestion(value);
    requestAnimationFrame(() => composer.current?.focus());
  }

  async function saveProfile(nextProfile) {
    setProfile(await updateProfile(session.token, nextProfile));
  }

  function newQuestion() {
    showView("chat");
    setThread(null);
    setQuestion("");
    setError("");
    requestAnimationFrame(() => composer.current?.focus());
  }

  async function openThread(id) {
    showView("chat");
    if (thread?.id === id) return;
    setLoadingThread(true);
    setError("");
    try {
      const messages = await getThread(session.token, id);
      setThread({ id, messages });
      setQuestion("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoadingThread(false);
    }
  }

  return (
    <div className="app-shell" id="top">
      <header className="app-topbar">
        <Logo inverse onClick={() => showView("chat")} />
        <QuestionRail questions={featured} busy={busy || loadingThread} onChoose={submitQuestion} />
        <button className="top-profile" type="button" aria-label="Открыть профиль" onClick={() => showView("profile")}>
          <span className={avatar ? "top-avatar" : ""}>{avatar || name.slice(0, 2).toUpperCase()}</span><b>{name}</b>
        </button>
      </header>
      <div className="app-layout">
        <aside className="app-sidebar">
          <button className="new-question" type="button" disabled={busy || loadingThread} onClick={newQuestion}><span>＋</span> Новый разбор</button>
          <nav className="study-nav" aria-label="Подготовка к экзамену">
            <a href="#materials" aria-current={currentView === "materials" ? "page" : undefined}><BookIcon /> Материалы ПДД</a>
            <a href="#signs" aria-current={currentView === "signs" ? "page" : undefined}><RoadIcon /> Дорожные знаки</a>
          </nav>
          <div className="history-list"><small>История диалогов</small>
            {history.slice(0, 10).map((item) => <button key={item.id} type="button" disabled={busy || loadingThread}
              aria-current={thread?.id === item.id && currentView === "chat" ? "true" : undefined}
              onClick={() => openThread(item.id)}><i className={item.answer?.status === "answered" ? "ok" : ""} />{item.text}</button>)}
            {!history.length && <p>Здесь появятся ваши вопросы.</p>}
          </div>
          <div className="sidebar-footer">
            <button type="button" onClick={() => showView("profile")}>Настройки профиля</button>
            <button type="button" onClick={onLogout}>Выйти</button>
          </div>
        </aside>
        <main className="app-main">
          {route.view ? <StudyView route={route} materials={materials} onAsk={useSuggestion} />
            : view === "profile" ? <ProfilePanel profile={profile} onSave={saveProfile} />
            : <div className="question-workspace">
              {!thread && <section className="question-welcome">
                <div className="welcome-label"><RoadIcon /> Категория B · разбор ПДД</div>
                <h1>Что хотите узнать о ПДД?</h1>
                <p>Спросите, как начать подготовку, или опишите дорожную ситуацию своими словами.</p>
                <div className="suggestion-list">{SUGGESTIONS.map((item) => <button type="button" key={item} onClick={() => useSuggestion(item)}>{item}<i>+</i></button>)}</div>
              </section>}
              {thread && <section className="conversation-messages" aria-label="Сообщения диалога">
                {thread.messages.map(({ id, text, answer }) => answer && (
                  <AnswerView key={id} item={{ question: text, answer }} token={session.token} />
                ))}
                <div ref={latestMessage} className="conversation-end" />
              </section>}
              {loadingThread && <p className="conversation-loading" role="status">Загружаем диалог…</p>}
              {error && <p className="workspace-error" role="alert">{error}</p>}
              <form className="question-composer" onSubmit={(event) => { event.preventDefault(); submitQuestion(question); }}>
                <div><label htmlFor="question-input">Ваш вопрос</label>
                  <textarea id="question-input" ref={composer} rows="2" required minLength={1} maxLength={2000}
                    value={question} onChange={(event) => setQuestion(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                        event.preventDefault();
                        submitQuestion(question);
                      }
                    }} placeholder={thread ? "Задайте уточняющий вопрос…" : "Например: что означает знак 2.5?"} />
                </div>
                <button disabled={busy || loadingThread || !question.trim().length}>{busy ? "Ищем…" : "Разобрать"}</button>
                <p><ShieldIcon /> Ответ строится по официальному источнику</p>
              </form>
            </div>}
        </main>
      </div>
    </div>
  );
}

export default function App() {
  const token = localStorage.getItem("pdd-token");
  const [session, setSession] = useState(token ? { token, username: localStorage.getItem("pdd-username") || "Пользователь" } : null);
  const [authMode, setAuthMode] = useState(null);
  const [initialQuestion, setInitialQuestion] = useState("");
  const [hash, setHash] = useState(window.location.hash);
  const [index, setIndex] = useState(null);
  const [indexError, setIndexError] = useState("");
  const [retry, setRetry] = useState(0);
  const [page, params] = hash.slice(1).split("?");
  const view = page === "materials" || page === "signs" ? page : "";
  const search = new URLSearchParams(params);
  const route = { view, hash, section: search.get("section"), paragraph: search.get("paragraph") };
  const needsIndex = Boolean(session || view === "materials");

  useEffect(() => {
    const syncHash = () => setHash(window.location.hash);
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  useEffect(() => {
    if (!needsIndex || index) return undefined;
    const controller = new AbortController();
    getMaterials(null, { signal: controller.signal }).then(setIndex).catch((error) => {
      if (!controller.signal.aborted) setIndexError(error.message);
    });
    return () => controller.abort();
  }, [needsIndex, index, retry]);

  const materials = { index, error: indexError, reload: () => { setIndexError(""); setRetry((value) => value + 1); } };

  function navigate(nextHash) {
    setHash(nextHash);
    window.location.hash = nextHash;
  }

  function logout() {
    localStorage.removeItem("pdd-token");
    localStorage.removeItem("pdd-username");
    setInitialQuestion("");
    setSession(null);
  }

  function askFromStudy(question) {
    setInitialQuestion(question);
    setAuthMode("register");
  }

  return <>
    {session ? <Workspace session={session} onLogout={logout} route={route} navigate={navigate} materials={materials} initialQuestion={initialQuestion} />
      : view ? <div id="top" className="public-study">
        <header className="public-study-bar">
          <Logo inverse />
          <nav aria-label="Подготовка к экзамену">
            <a href="#materials" aria-current={view === "materials" ? "page" : undefined}>Материалы ПДД</a>
            <a href="#signs" aria-current={view === "signs" ? "page" : undefined}>Дорожные знаки</a>
          </nav>
          <button type="button" className="nav-login" onClick={() => setAuthMode("login")}>Войти</button>
        </header>
        <main><StudyView route={route} materials={materials} onAsk={askFromStudy} /></main>
      </div> : <Landing onAuth={setAuthMode} />}
    {authMode && !session && <AuthModal initialMode={authMode} onClose={() => { setAuthMode(null); setInitialQuestion(""); }} onAuthenticated={(payload) => {
      setSession(payload);
      setAuthMode(null);
      if (initialQuestion) navigate("#top");
    }} />}
  </>;
}
