import re


GREETING = r"(?:привет(?:ик|ствую)?|здравствуй(?:те)?|здорово|доброе утро|добрый (?:день|вечер)|салам|ассалаумагалейкум|сәлем(?:етсіз бе)?|(?:hi|hello))"
GREETING_PREFIX = re.compile(rf"^{GREETING}(?=$|[\W_])[\W_]*", re.IGNORECASE)
HELP = re.compile(
    r"(?:а )?(?:кто ты|ты кто|как дела|что (?:ты )?(?:умеешь|можешь)|"
    r"(?:на )?какие вопросы (?:ты )?отвечаешь|"
    r"на (?:что|какие вопросы) (?:ты )?(?:умеешь |можешь )?отвеча(?:ть|ешь)|"
    r"чем (?:ты )?можешь помочь|как (?:ты )?работаешь|помощь|помоги)",
    re.IGNORECASE,
)
THANKS = re.compile(r"(?:спасибо(?: большое)?|благодарю|рахмет|рақмет)", re.IGNORECASE)
GOODBYE = re.compile(r"(?:пока|до свидания|до встречи)", re.IGNORECASE)
FOLLOW_UP = re.compile(
    r"^(?:а\s+(?:если|вот если|при|тогда|там|в случае|что если|почему|где|когда|сколько|"
    r"что насч[её]т|на каком расстоянии)\b|и\s+если\b|тогда\b|почему\s*[?.!]*$)|"
    r"\b(?:в этом случае|в таком случае|в той же ситуации|на (?:том же|этом) перекр[её]стке|"
    r"этот знак|эта ситуация|тот же знак|на этом знаке|в этой ситуации|можно ли так|можно ли это)\b",
    re.IGNORECASE,
)
CAPABILITIES = "Я помогаю разобраться с ПДД Казахстана по официальной базе ИПС «Әділет»."
EXAMPLES = "Спросите о дорожных знаках, перекрёстках, приоритете или другой дорожной ситуации."


def is_follow_up(question: str) -> bool:
    return bool(FOLLOW_UP.search(question.strip()) or re.search(
        r"^(?:а\s+(?:за|на|в|без|с)\s|(?:объясни(?:те)?\s+(?:проще|подробнее)|приведи(?:те)?\s+пример|"
        r"где\s+это\s+написано|можно\s+подробнее|почему\s+так)\b)",
        question.strip(), re.IGNORECASE,
    ))


def select_context(questions: tuple[str, ...]) -> tuple[str, ...]:
    previous = []
    for question in reversed(questions):
        clean, info = prepare_question(question)
        if info is not None or not clean:
            continue
        if not is_follow_up(clean):
            return (clean[:350], *reversed(previous[:2]))
        previous.append(clean[:350])
    return tuple(reversed(previous[:2]))


def prepare_question(question: str) -> tuple[str, tuple[str, str] | None]:
    normalized = " ".join(question.split())
    greeting = GREETING_PREFIX.match(normalized)
    remainder = normalized[greeting.end():] if greeting else normalized
    text = re.sub(r"[\W_]+$", "", remainder).strip().casefold().replace("ё", "е")
    if (greeting and not text) or HELP.fullmatch(text):
        intro = f"Привет! {CAPABILITIES}" if greeting else CAPABILITIES
        return remainder, (intro, EXAMPLES)
    if THANKS.fullmatch(text):
        return remainder, ("Пожалуйста!", EXAMPLES)
    if GOODBYE.fullmatch(text):
        return remainder, ("До встречи и удачи на экзамене!", "")
    return remainder or normalized, None
