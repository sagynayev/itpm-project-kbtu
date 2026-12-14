import { useEffect, useRef, useState } from "react";

import { getMaterials, getRoadSigns } from "./api";

export const AVATARS = [
  { id: "", emoji: "", label: "Инициалы" },
  { id: "learner", emoji: "🚗", label: "Учусь" },
  { id: "focused", emoji: "🎯", label: "Собрался" },
  { id: "thinking", emoji: "🤔", label: "Разбираюсь" },
  { id: "nervous", emoji: "😅", label: "Волнуюсь" },
  { id: "confident", emoji: "😎", label: "Готов к экзамену" },
  { id: "celebrating", emoji: "🎉", label: "Экзамен сдан" },
];

export function materialsLink(section, paragraph) {
  const params = new URLSearchParams();
  if (section) params.set("section", section);
  if (paragraph) params.set("paragraph", paragraph);
  return `#materials${params.size ? `?${params}` : ""}`;
}

function LoadError({ message, onRetry }) {
  return (
    <div className="study-error" role="alert">
      <p>{message}</p>
      <button type="button" className="study-action" onClick={onRetry}>Повторить</button>
    </div>
  );
}

export function Rulebook({ index, indexError, onRetry, target, onAsk }) {
  const [selected, setSelected] = useState(target.section || "");
  const [highlight, setHighlight] = useState(target.paragraph || "");
  const [chapter, setChapter] = useState(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const focusedClause = useRef(null);
  const section = selected || index?.sections[0] || "";

  useEffect(() => {
    if (!section) return undefined;
    const controller = new AbortController();
    getMaterials(section, { signal: controller.signal })
      .then(setChapter)
      .catch((requestError) => {
        if (!controller.signal.aborted) setError(requestError.message);
      });
    return () => controller.abort();
  }, [section, retry]);

  useEffect(() => {
    if (highlight && chapter?.title === section) focusedClause.current?.scrollIntoView({ block: "center" });
  }, [chapter, highlight, section]);

  function selectChapter(event) {
    setError("");
    setSelected(event.target.value);
    setHighlight("");
  }

  return (
    <section className="study-panel">
      <header className="study-header">
        <p className="eyebrow">Справочник</p>
        <h1>Правила дорожного движения</h1>
        <p>Официальный текст ПДД Казахстана по главам и приложениям.</p>
        {index?.last_updated && <p className="study-meta">Редакция базы от <time dateTime={index.last_updated}>{new Intl.DateTimeFormat("ru-KZ").format(new Date(`${index.last_updated}T00:00:00`))}</time> · <a href={index.source_url} target="_blank" rel="noreferrer">ИПС «Әділет» ↗</a></p>}
      </header>
      {indexError && <LoadError message={indexError} onRetry={onRetry} />}
      {!index && !indexError && <p role="status">Загружаем оглавление…</p>}
      {index?.sections.length === 0 && <p>В справочнике пока нет материалов.</p>}
      {index?.sections.length > 0 && <div className="book-layout">
        <nav className="book-index" aria-label="Оглавление ПДД">
          <label htmlFor="book-section">Выберите главу или приложение</label>
          <select id="book-section" value={section} onChange={selectChapter}>
            {section && !index.sections.includes(section) && <option value={section}>{section}</option>}
            {index.sections.map((title) => <option key={title} value={title}>{title}</option>)}
          </select>
          <ul>
            {index.sections.map((title) => <li key={title}>
              <button type="button" aria-current={title === section ? "true" : undefined} onClick={() => {
                setError("");
                setSelected(title);
                setHighlight("");
              }}>{title}</button>
            </li>)}
          </ul>
        </nav>
        <div className="book-content">
          {error ? <LoadError message={error} onRetry={() => { setError(""); setRetry((value) => value + 1); }} /> : chapter?.title === section ? <>
            <div className="book-chapter-head">
              <h2>{chapter.title}</h2>
              <button type="button" className="study-action" onClick={() => onAsk(`Объясни раздел «${chapter.title.replace(/^Глава \d+\. /, "")}».`)}>Спросить по теме</button>
            </div>
            {chapter.clauses.map((clause) => {
              const current = Boolean(highlight && clause.paragraph === highlight);
              return <div className={`book-clause${current ? " book-clause--current" : ""}`} key={clause.id} ref={current ? focusedClause : undefined}>
                <p>{clause.text}</p>
                {current && <a href={clause.source_url} target="_blank" rel="noreferrer">Этот фрагмент в «Әділет» ↗</a>}
              </div>;
            })}
          </> : <p role="status">Загружаем текст главы…</p>}
        </div>
      </div>}
    </section>
  );
}

function SignImage({ image, name }) {
  const [failed, setFailed] = useState(false);
  return failed ? <span className="sign-image-unavailable">{image.code} · изображение недоступно</span> : (
    <figure className="sign-figure">
      <img src={image.url} alt={`${image.code} ${name}`} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
      <figcaption>{image.code}</figcaption>
    </figure>
  );
}

export function RoadSigns({ onAsk }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    getRoadSigns({ signal: controller.signal }).then(setData).catch((requestError) => {
      if (!controller.signal.aborted) setError(requestError.message);
    });
    return () => controller.abort();
  }, [retry]);

  const categories = [...new Set(data?.signs.map((sign) => sign.category))];
  const term = query.trim().toLocaleLowerCase("ru").replaceAll("ё", "е");
  const inCategory = (data?.signs || []).filter((sign) => !category || sign.category === category);
  const exactSigns = inCategory.filter((sign) => sign.codes.includes(term));
  const signs = exactSigns.length ? exactSigns : inCategory.filter((sign) => (
    !term || [...sign.codes, sign.name, sign.description].some((value) => value.toLocaleLowerCase("ru").replaceAll("ё", "е").includes(term))
  ));

  return (
    <section className="study-panel">
      <header className="study-header">
        <p className="eyebrow">Приложение к ПДД</p>
        <h1>Дорожные знаки</h1>
        <p>Найдите знак по номеру или названию и прочитайте его официальное описание.</p>
        {data && <p className="study-meta"><a href={data.source_url} target="_blank" rel="noreferrer">Изображения в ИПС «Әділет» ↗</a></p>}
      </header>
      {error && <LoadError message={error} onRetry={() => { setError(""); setRetry((value) => value + 1); }} />}
      {!data && !error && <p role="status">Загружаем каталог…</p>}
      {data && <>
        <div className="sign-filters">
          <label>Поиск знака<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Например, 2.5 или «Уступите дорогу»" /></label>
          <label>Категория<select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">Все категории</option>
            {categories.map((value) => <option key={value} value={value}>{value}</option>)}
          </select></label>
        </div>
        <p className="sign-count" role="status">Найдено: {signs.length}</p>
        {signs.length === 0 && <p>По вашему запросу знаков нет.</p>}
        <div className="sign-grid">
          {signs.map((sign) => <article className="sign-card" key={`${sign.paragraph}-${sign.numbers}`}>
            {sign.images.length > 0 && <div className="sign-figures">
              {sign.images.map((image) => <SignImage key={image.code} image={image} name={sign.name} />)}
            </div>}
            <div className="sign-card-body">
              <span className="sign-code">{sign.numbers}</span>
              <h2>{sign.name}</h2>
              {sign.description && <p>{sign.description}</p>}
              <div className="sign-links">
                <a href={materialsLink(sign.section, sign.paragraph)}>Читать в ПДД</a>
                <button type="button" onClick={() => onAsk(`Что означает знак ${sign.codes[0]}?`)}>Спросить о знаке</button>
              </div>
            </div>
          </article>)}
        </div>
      </>}
    </section>
  );
}

export function QuestionRail({ questions, busy, onChoose }) {
  const track = useRef(null);
  const [paused, setPaused] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [keyboardFocus, setKeyboardFocus] = useState(false);
  const [touching, setTouching] = useState(false);
  const canScroll = questions.length > 1;

  useEffect(() => {
    if (!canScroll || paused || keyboardFocus || touching) return undefined;
    const element = track.current;
    const group = element.firstElementChild;
    const pixelsPerMillisecond = 0.05;
    let frameId;
    let previousTime;
    let remainder = 0;

    function scroll(time) {
      if (previousTime !== undefined) {
        remainder += Math.min(time - previousTime, 50) * pixelsPerMillisecond;
        const pixels = Math.floor(remainder);
        if (pixels && group.offsetWidth) {
          element.scrollLeft = (element.scrollLeft + pixels) % group.offsetWidth;
          remainder -= pixels;
        }
      }
      previousTime = time;
      frameId = requestAnimationFrame(scroll);
    }

    frameId = requestAnimationFrame(scroll);
    return () => cancelAnimationFrame(frameId);
  }, [canScroll, paused, keyboardFocus, touching]);

  function move(direction) {
    const element = track.current;
    const width = element.firstElementChild.offsetWidth;
    if (!width) return;
    const next = element.scrollLeft + direction * element.clientWidth * 0.75;
    element.scrollLeft = ((next % width) + width) % width;
  }

  if (!questions.length) return null;
  return (
    <section className={`question-rail${canScroll ? "" : " question-rail--single"}`} aria-label="Проверенные вопросы по ПДД">
      {canScroll && <button className="rail-control" type="button" aria-label="Предыдущие вопросы" onClick={() => move(-1)}>‹</button>}
      <div className="rail-track" ref={track}
        onFocus={(event) => setKeyboardFocus(event.target.matches(":focus-visible"))}
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) setKeyboardFocus(false);
        }}
        onTouchStart={() => setTouching(true)} onTouchEnd={() => setTouching(false)}
        onTouchCancel={() => setTouching(false)}>
        {(canScroll ? [0, 1] : [0]).map((copy) => (
          <div className="rail-group" key={copy} aria-hidden={copy ? true : undefined}
            onMouseDown={copy ? (event) => event.preventDefault() : undefined}>
            {questions.map((question) => (
              <button type="button" key={question} disabled={busy} tabIndex={copy ? -1 : undefined}
                onClick={() => onChoose(question)}>{question}</button>
            ))}
          </div>
        ))}
      </div>
      {canScroll && <>
        <button className="rail-control" type="button" aria-label="Следующие вопросы" onClick={() => move(1)}>›</button>
        <button className="rail-control rail-pause" type="button" aria-label={paused ? "Возобновить прокрутку" : "Приостановить прокрутку"} onClick={() => setPaused((value) => !value)}>{paused ? "▶" : "Ⅱ"}</button>
      </>}
    </section>
  );
}
