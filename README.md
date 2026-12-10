# MailGuard

Локальный API для проверки писем на спам. Работает отдельно или через скрипт Tampermonkey в Gmail.

## Эндпоинты

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/health` | Состояние сервиса |
| POST | `/v1/predict` | Проверка одного сообщения |
| POST | `/v1/predict/batch` | Проверка до 100 сообщений |
| GET | `/gmail.user.js` | Скрипт для Gmail |

[Swagger UI](http://127.0.0.1:8001/docs)

## Пример на Python

```bash
pip install requests
```

```python
import requests

api = "http://127.0.0.1:8001"

response = requests.post(
    f"{api}/v1/predict",
    json={"message": "Claim your free prize now!"},
    timeout=10,
)
response.raise_for_status()
print(response.json())
```

Ответ:

```json
{
  "label": "SPAM",
  "spam_probability": 0.9826219963591337,
  "threshold": 0.22
}
```

Оценка спама составила 98,3 % при пороге 22 %, поэтому письмо получило метку `SPAM`. Для обычных писем используется метка `HAM`.

## Пакетная проверка

```python
import requests

messages = ["See you tomorrow", "Claim your free prize now!"]

response = requests.post(
    "http://127.0.0.1:8001/v1/predict/batch",
    json={"messages": messages},
    timeout=10,
)
response.raise_for_status()

for result in response.json():
    print(f"{result['label']}: {result['spam_probability']:.1%}")
```

```text
HAM: 0.9%
SPAM: 98.3%
```

## Расширение для Gmail

1. Установите [Tampermonkey](https://www.tampermonkey.net/) и запустите MailGuard через `start.cmd`.
2. Откройте [скрипт для Gmail](http://127.0.0.1:8001/gmail.user.js) и подтвердите установку.
3. Обновите Gmail, откройте письмо и нажмите **Проверить на спам**.

По нажатию кнопки скрипт отправляет тему и текст письма в локальный API. Результат появляется прямо в Gmail. Скрипт не перемещает и не удаляет письма.
