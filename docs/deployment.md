# Бесплатный деплой

Production-схема состоит из одного Render Web Service и одной базы Neon PostgreSQL. React и Django работают на одном домене, поэтому отдельный CORS и второй сервер не нужны.

**Рабочий production:** [https://pdd-check-kbtu.onrender.com](https://pdd-check-kbtu.onrender.com)

## 1. Создать базу Neon

1. Открыть [Neon Console](https://console.neon.tech/) и создать бесплатный проект `pdd-check`.
2. Выбрать ближайший европейский регион.
3. В блоке **Connection details** включить **Pooled connection**.
4. Скопировать строку подключения. Она должна начинаться с `postgresql://` и содержать `sslmode=require`.

## 2. Запустить Render Blueprint

Нажать кнопку ниже и войти в Render:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/sagynayev/itpm-project-kbtu)

При создании Blueprint Render попросит только секрет `DATABASE_URL`. Вставить туда pooled connection string из Neon и подтвердить создание бесплатного сервиса.

Render автоматически:

- соберёт React;
- установит Django;
- применит миграции;
- импортирует фрагменты ПДД из `data/pdd_official_ru.jsonl`;
- запустит Gunicorn;
- включит HTTPS и последующие автодеплои из `main`.

## 3. Подключить OpenAI

В Render открыть сервис **pdd-check-kbtu** → **Environment** и добавить секрет:

```text
OPENAI_API_KEY=ваш_ключ
```

Нажать **Save Changes**. Render автоматически запустит новый deploy; дополнительных настроек не требуется. Модель по умолчанию — `gpt-6-luna`. При необходимости её можно заменить отдельной переменной `OPENAI_MODEL`, но для обычного запуска это не нужно.

При первом deploy backend автоматически создаст расширение `pgvector`, HNSW-индексы и embeddings для всех активных фрагментов. Используется `text-embedding-3-small`, 768 измерений. При следующих deploy пересчитываются только новые или изменённые пункты, поэтому повторных расходов на всю базу нет.

Не вставлять ключ в `.env.example`, код, GitHub или клиентский React-код. Без ключа сайт остаётся рабочим и использует безопасный детерминированный fallback по найденному официальному пункту.

## 4. Проверить

После статуса **Live** открыть выданный адрес `https://...onrender.com`.

- интерфейс: `/`;
- health check: `/api/health/` → `{"status":"ok"}`;
- состояние базы: `/api/public/stats/` → количество пунктов, векторов и попаданий в кэш. Поле `generation_model` показывает выбранную модель, если задан ключ;
- админ-панель: `/admin/`.

Для создания администратора открыть Render Shell и выполнить:

```bash
python manage.py createsuperuser
```

## Ограничения бесплатного тарифа

Render останавливает неактивный бесплатный сервис, поэтому первый запрос после паузы может запускаться около минуты. Neon также засыпает при простое и автоматически просыпается при подключении. Для учебной демонстрации откройте сайт за 1–2 минуты до выступления.

Актуальные условия: [Render Free](https://render.com/docs/free), [Neon Free Plan](https://neon.com/pricing).
