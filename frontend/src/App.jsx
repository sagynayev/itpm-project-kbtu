import { useEffect, useMemo, useState } from "react";

import {
  askQuestion,
  getHistory,
  getProfile,
  getPublicStats,
  login,
  register,
  sendFeedback,
  updateProfile,
} from "./api";

const SUGGESTIONS = [
  "Кому уступать на перекрёстке равнозначных дорог?",
  "На каком расстоянии от перекрёстка запрещена остановка?",
  "Что означает красный сигнал светофора?",
  "Нужно ли уступать пешеходу на нерегулируемом переходе?",
];

function Logo({ inverse = false }) {
  return (
    <a className={`brand ${inverse ? "brand--inverse" : ""}`} href="#top" aria-label="PDD Check — на главную">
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
          <div className="nav-links"><a href="#platform">Возможности</a><a href="#how">Как работает</a><a href="#source">Источник</a></div>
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
            <article><span className="feature-icon"><BookIcon /></span><div><h3>Проверяемый источник</h3><p>У каждого ответа есть точный текст, дата редакции и ссылка на ИПС «Әділет».</p></div><b>02</b></article>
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
  const originLabels = { generated: "AI по источнику", exact_cache: "точный cache hit", semantic_cache: "семантический cache hit", extractive: "официальный текст" };
  async function rate(helpful) { setRated(helpful); try { await sendFeedback(token, answer.id, helpful); } catch { setRated(null); } }

  if (answer.status === "no_source") return <article className="empty-result"><span className="empty-icon">?</span><p className="eyebrow">Источник не найден</p><h2>{question}</h2><p>{answer.explanation}</p><small>Добавьте дорожный объект, манёвр и участников ситуации.</small></article>;
  if (answer.status === "blocked") return <article className="empty-result empty-result--danger"><span className="empty-icon">!</span><p className="eyebrow">Ответ остановлен guardrail</p><h2>{question}</h2><p>{answer.explanation}</p></article>;

  return (
    <article className="answer-view">
      <div className="answer-topline"><span><ShieldIcon /> Проверено официальным источником</span><b>{originLabels[answer.response_origin] || "официальный ответ"} · совпадение {Math.round(answer.retrieval_score * 100)}%</b></div>
      <div className="question-card"><small>Ваш вопрос</small><h2>{question}</h2></div>
      <section className="answer-card"><div className="answer-card-head"><span className="ai-mark"><SparkIcon /></span><div><small>Ответ по официальному пункту</small><b>PDD Check</b></div></div><h3>{answer.short_answer}</h3><p>{answer.explanation}</p></section>
      <button className="source-toggle" type="button" onClick={() => setSourceOpen(!sourceOpen)}><div><small>Официальный источник</small><strong>Пункт {answer.official_clause.article_number} · {answer.official_clause.title}</strong></div><span>{sourceOpen ? "−" : "+"}</span></button>
      {sourceOpen && <div className="source-detail"><p>{answer.official_clause.text}</p><div><small>Редакция: {answer.official_clause.last_updated}</small><a href={answer.official_clause.source_url} target="_blank" rel="noreferrer">Открыть в ИПС «Әділет»</a></div></div>}
      <div className="answer-feedback"><span>Ответ помог разобраться?</span><button className={rated === true ? "active" : ""} onClick={() => rate(true)}>Да</button><button className={rated === false ? "active" : ""} onClick={() => rate(false)}>Нет</button></div>
    </article>
  );
}

function ProfilePanel({ profile, onSave }) {
  const [draft, setDraft] = useState(profile);
  const [saved, setSaved] = useState(false);
  useEffect(() => setDraft(profile), [profile]);
  async function submit(event) { event.preventDefault(); await onSave(draft); setSaved(true); setTimeout(() => setSaved(false), 1800); }
  return (
    <section className="profile-panel"><p className="eyebrow">Личный кабинет</p><h1>Профиль водителя</h1><p>Настройте уровень подготовки. Официальный текст ответа при этом не меняется.</p><form onSubmit={submit}><div className="profile-grid"><label>Как к вам обращаться<input value={draft.display_name || ""} onChange={(event) => setDraft({ ...draft, display_name: event.target.value })} placeholder="Имя" /></label><label>Логин<input value={draft.username || ""} disabled /></label></div><div className="profile-grid"><label>Опыт<select value={draft.experience_level || "novice"} onChange={(event) => setDraft({ ...draft, experience_level: event.target.value })}><option value="novice">Начинающий</option><option value="intermediate">Продолжающий</option><option value="experienced">Опытный водитель</option></select></label><label>Дата экзамена<input type="date" value={draft.exam_date || ""} onChange={(event) => setDraft({ ...draft, exam_date: event.target.value || null })} /></label></div><button className="primary-button">{saved ? "Сохранено" : "Сохранить профиль"}</button></form></section>
  );
}

function Workspace({ session, onLogout }) {
  const [view, setView] = useState("chat");
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState([]);
  const [activeItem, setActiveItem] = useState(null);
  const [profile, setProfile] = useState({ username: session.username, experience_level: "novice" });
  const [stats, setStats] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([getHistory(session.token), getProfile(session.token), getPublicStats()]).then(([items, userProfile, publicStats]) => {
      setHistory(items); setProfile(userProfile); setStats(publicStats);
      if (items[0]?.answer) setActiveItem({ question: items[0].text, answer: items[0].answer });
    }).catch((loadError) => setError(loadError.message));
  }, [session.token]);

  const name = profile.display_name || profile.username || session.username;
  const initials = useMemo(() => name.slice(0, 2).toUpperCase(), [name]);

  async function submit(event) {
    event?.preventDefault();
    const current = question.trim();
    if (!current || busy) return;
    setBusy(true); setError(""); setView("chat");
    try {
      const answer = await askQuestion(session.token, current);
      const item = { question: current, answer };
      setActiveItem(item);
      setHistory((items) => [{ id: Date.now(), text: current, answer, created_at: new Date().toISOString() }, ...items]);
      setQuestion("");
    } catch (requestError) { setError(requestError.message); } finally { setBusy(false); }
  }

  function useSuggestion(value) { setQuestion(value); setTimeout(() => document.querySelector(".question-composer textarea")?.focus(), 0); }
  async function saveProfile(nextProfile) { setProfile(await updateProfile(session.token, nextProfile)); }
  function newQuestion() { setView("chat"); setActiveItem(null); setQuestion(""); }

  return (
    <div className="app-shell">
      <header className="app-topbar"><Logo inverse /><div className="database-status"><span /> База ПДД <b>{stats?.last_updated || "подключается"}</b></div><button className="top-profile" onClick={() => setView("profile")}><span>{initials}</span><b>{name}</b></button></header>
      <div className="app-layout">
        <aside className="app-sidebar"><button className="new-question" onClick={newQuestion}><span>＋</span> Новый разбор</button><div className="history-list"><small>История</small>{history.slice(0, 10).map((item) => <button key={item.id} onClick={() => { setView("chat"); setActiveItem({ question: item.text, answer: item.answer }); }}><i className={item.answer?.status === "answered" ? "ok" : ""} />{item.text}</button>)}{!history.length && <p>Здесь появятся ваши вопросы.</p>}</div><div className="sidebar-footer"><button onClick={() => setView("profile")}>Настройки профиля</button><a href={stats?.source_url || "https://old.adilet.zan.kz/rus/docs/V2300033003"} target="_blank" rel="noreferrer">Официальный источник</a><button onClick={onLogout}>Выйти</button></div></aside>

        <main className="app-main">
          {view === "profile" ? <ProfilePanel profile={profile} onSave={saveProfile} /> : <div className="question-workspace">
            {!activeItem && <section className="question-welcome"><div className="welcome-label"><RoadIcon /> Категория B · разбор ПДД</div><h1>Какая ситуация<br />на дороге?</h1><p>Опишите её обычными словами. Мы сначала найдём официальный пункт, затем сформируем понятный ответ.</p><div className="suggestion-list">{SUGGESTIONS.map((item, index) => <button key={item} onClick={() => useSuggestion(item)}><span>{index + 1}</span>{item}<i>+</i></button>)}</div></section>}
            {activeItem && <AnswerView item={activeItem} token={session.token} />}
            {error && <p className="workspace-error">{error}</p>}
            <form className="question-composer" onSubmit={submit}><div><small>Ваш вопрос</small><textarea rows="2" required value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); submit(); } }} placeholder="Например: где можно остановиться возле перекрёстка?" /></div><button disabled={busy || !question.trim()}>{busy ? <span className="spinner" /> : "Разобрать"}</button><p><ShieldIcon /> Ответ строится только по официальному источнику</p></form>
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
  function logout() { localStorage.removeItem("pdd-token"); localStorage.removeItem("pdd-username"); setSession(null); }
  return <>{session ? <Workspace session={session} onLogout={logout} /> : <Landing onAuth={setAuthMode} />}{authMode && !session && <AuthModal initialMode={authMode} onClose={() => setAuthMode(null)} onAuthenticated={(payload) => { setSession(payload); setAuthMode(null); }} />}</>;
}
