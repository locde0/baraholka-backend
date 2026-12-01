# Архітектура бекенду

## Структура проєкту

```
baraholka-backend/
├── config/                  # налаштування, кореневі urls, asgi/wsgi, celery.py
├── apps/
│   ├── common/              # спільна база для всіх застосунків
│   ├── users/               # користувачі, автентифікація, ролі
│   ├── catalog/             # категорії
│   ├── listings/            # оголошення, фото, обране, історія цін
│   ├── alerts/              # збережені пошуки, підписки на зниження ціни
│   ├── notifications/       # сповіщення на сайті та email
│   ├── chat/                # діалоги й повідомлення, WebSocket
│   ├── deals/               # угоди між покупцем і продавцем
│   ├── delivery/            # інтеграція з API «Нової пошти»
│   ├── reviews/             # відгуки та рейтинг
│   └── moderation/          # скарги, блокування, журнал дій
├── docs/
└── manage.py
```

У `apps.py` кожного застосунку вказуємо `name = 'apps.<назва>'`, а в `INSTALLED_APPS` записуємо `'apps.users'` тощо.

## Застосунки

| Застосунок | Відповідальний | Моделі | Що робить |
|---|---|---|---|
| `common` | B | `TimeStampedModel` (abstract) | Базова модель з `created_at`/`updated_at`, пагінація, обробник помилок, спільні permission-класи, тестові утиліти |
| `users` | A | `User` | Реєстрація, JWT, підтвердження email, відновлення пароля, профіль, ролі `user / moderator / admin` |
| `catalog` | B | `Category` | Дерево категорій, slug, іконка |
| `listings` | B | `Listing`, `ListingPhoto`, `Favorite`, `PriceHistory` | Оголошення та їхній життєвий цикл, фото, пошук і фільтри, обране, історія цін |
| `alerts` | B | `SavedSearch` | Збережені пошуки; пошук збігів для нових оголошень; підписка на зниження ціни |
| `notifications` | B | `Notification` | Єдина точка відправки сповіщень: `notify(user, kind, payload)` створює сповіщення на сайті й ставить email у чергу Celery |
| `chat` | A | `Conversation`, `Message` | Діалог у межах оголошення, історія (REST), реальний час (Channels consumer) |
| `deals` | A | `Deal` | `requested → confirmed → completed / cancelled`; бронює й продає оголошення |
| `delivery` | A | `Shipment` | Клієнт API НП (міста, відділення, вартість), доставка в угоді |
| `reviews` | A | `Review` | Відгук після завершеної угоди, середній рейтинг користувача |
| `moderation` | B | `Report`, `ModerationAction` | Скарги, приховування оголошень, тимчасові блокування, журнал дій |

## Як застосунки залежать один від одного

```mermaid
graph TD
    common --> users
    users --> listings
    catalog --> listings
    listings --> alerts
    listings --> chat
    listings --> deals
    listings --> moderation
    deals --> delivery
    deals --> reviews
    notifications -.->|notify| alerts
    notifications -.->|notify| chat
    notifications -.->|notify| deals
    notifications -.->|notify| moderation
```

Стрілка означає «залежить від». Пунктиром позначено виклик `notifications.services.notify()`.

## Правила

1. **Бізнес-логіка живе в `services.py`, а не у views чи serializers.** View лише перевіряє права, викликає сервіс і повертає відповідь. Так логіку легко тестувати й перевикористовувати.
2. **Інші застосунки працюють з чужими даними лише через їхні сервіси.** Наприклад, `deals` не змінює `listing.status` напряму, а викликає `listings.services.reserve_listing(listing)`. Тоді правила переходів статусів зберігаються в одному місці.
3. **Сигнали — лише для побічних ефектів** (наприклад, `post_save` оголошення запускає задачу `alerts`). Основний сценарій — явні виклики сервісів.
4. **Важкі або зовнішні дії виконуються в задачах Celery (`tasks.py`)**: email, перевірка збережених пошуків, запити до API НП.
5. **Тести лежать поруч із кодом:** `apps/<app>/tests/` з `factories.py`, `test_models.py`, `test_api.py`, `test_services.py`.

## Типова структура застосунку

```
apps/listings/
├── admin.py
├── apps.py
├── filters.py        # django-filter
├── models.py
├── permissions.py
├── serializers.py
├── services.py       # бізнес-логіка
├── tasks.py          # Celery
├── urls.py
├── views.py          # ViewSet-и
├── migrations/
└── tests/
    ├── factories.py
    ├── test_api.py
    └── test_services.py
```

## Карта API

Усі маршрути мають префікс `/api/v1/`.

| Префікс | Застосунок |
|---|---|
| `auth/` — register, token, token/refresh, logout, verify-email, password-reset | `users` |
| `users/me/`, `users/{id}/` | `users` |
| `categories/` | `catalog` |
| `listings/`, `listings/my/`, `listings/{id}/photos/`, `listings/{id}/favorite/`, `favorites/` | `listings` |
| `saved-searches/` | `alerts` |
| `notifications/`, `notifications/unread-count/` | `notifications` |
| `conversations/`, `conversations/{id}/messages/` + WebSocket `ws/chat/{id}/` | `chat` |
| `deals/`, `deals/{id}/confirm/`, `/complete/`, `/cancel/` | `deals` |
| `delivery/cities/`, `delivery/warehouses/`, `delivery/cost/` | `delivery` |
| `reviews/`, `users/{id}/reviews/` | `reviews` |
| `reports/`, `moderation/…` | `moderation` |
| `docs/`, `schema/`, `health/` | `config` |

## Інфраструктура

| Сервіс | Навіщо | Хто додає |
|---|---|---|
| PostgreSQL | основна БД | вже є |
| S3 | фото та аватари | вже є |
| Redis | брокер Celery, channel layer для WebSocket, кеш відповідей НП | B (INF-03) |
| Celery worker + beat | email, збережені пошуки, щоденний дайджест | B (INF-03) |
| ASGI-сервер (uvicorn) | HTTP + WebSocket замість gunicorn WSGI | A (CHAT-02) |
