# Информационная система автосервиса
## Запуск с нуля

1. Установите Docker Desktop и запустите его.
2. Создайте `.env` на основе шаблона:
   ```powershell
   Copy-Item .env.example .env
   ```
3. Откройте `.env` и задайте собственные пароли для `DB_ADMIN_PASSWORD` и `DB_APP_PASSWORD`.
4. Запустите контейнеры:
   ```powershell
   docker compose up --build -d
   ```
5. Откройте:
   - Приложение: http://localhost:8000
   - Swagger: http://localhost:8000/api/docs/
   - Django Admin: http://localhost:8000/admin/

## Запуск тестов

После создания `.env` тесты можно запустить одной командой — Docker Compose поднимет PostgreSQL, дождётся его готовности и выполнит тестовый набор в отдельной тестовой БД:

```powershell
docker compose --profile test run --rm test
```

Для запуска приложения и затем тестов:

```powershell
docker compose up --build -d
docker compose --profile test run --rm test
```