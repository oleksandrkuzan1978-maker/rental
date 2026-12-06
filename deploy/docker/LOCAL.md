# Сначала Docker Desktop, затем AWS

## Локальный запуск на Windows

AWS пока не нужен: сборка и проверка выполняются на вашем компьютере.
Сохраняется одна конфигурация с тремя контейнерами: MySQL, Django и Nginx.

1. Откройте Docker Desktop и дождитесь запуска движка Linux containers.
2. Оставьте `rental` и `rental-frontend` соседними каталогами.
3. В PowerShell или терминале PyCharm перейдите в корень rental и выполните:

```powershell
cd D:\a_WEITERBILDUNG\ADVANSED\Django\rental
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy\docker\start.ps1
```

Скрипт проверит доступность Docker, создаст `.env.docker`, если его ещё нет,
соберёт образы, подготовит базу и статику, затем запустит три контейнера.
Существующий `.env.docker` не перезаписывается. Первый запуск скачивает образы
и зависимости и может занять несколько минут. Выполнение должно завершиться
без ошибок; иначе смотрите последнюю ошибку, а не запускайте следующую команду.

С настройками шаблона откройте:

- Сайт: http://localhost:8080/
- Swagger: http://localhost:8080/swagger/
- Админка: http://localhost:8080/admin/

Если `.env.docker` создан ранее, проверьте HTTP_BIND=127.0.0.1, HTTP_PORT=8080,
ALLOWED_HOSTS=localhost,127.0.0.1 и CSRF_TRUSTED_ORIGINS с этими адресами и портом.
Файл `.env` для обычного запуска Django не изменяется. Npm dev и runserver для
этого запуска не нужны: frontend уже собран в образе Nginx.

## Какая база используется

Контейнер создаёт отдельную базу в новом каталоге `rental/mysql`. Ваш MySQL,
работающий как служба Windows, не заменяется и не очищается. Имеющиеся `media`
и `data` подключаются из папки проекта. Сами объявления, пользователи и другие
записи не появятся в контейнерной базе только от наличия этих файлов.

Без импорта база сначала пустая, кроме служебных записей миграций и групп.
Можно создать администратора:

```powershell
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml exec web python manage.py createsuperuser
```

Для переноса существующих записей лучше **до первого запуска start.ps1** создать
SQL-дамп локального MySQL по инструкции DOCKER.md, запустить только контейнер db
и импортировать его. Здесь не нужны SSH/scp: файл backups/rental.sql уже локальный.

```powershell
python deploy/docker/configure_docker.py
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml up -d --wait db
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml cp backups/rental.sql db:/tmp/rental.sql
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" < /tmp/rental.sql'
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy\docker\start.ps1
```

Генератор configure_docker.py вызывайте только если `.env.docker` ещё не существует.
Не импортируйте полный дамп поверх базы, в которой уже появились нужные новые
данные. Учётные записи и изображения из текущего проекта сохранят связи, если
импортировать полный согласованный дамп и использовать соответствующий media.

## Проверки и остановка

Проверьте открытие сайта, вход, объявления и изображения. Для диагностики:

```powershell
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml ps
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml logs --tail=100 web nginx db
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml exec web python manage.py check
```

Cron из deploy/aws на Windows не устанавливается. Для проверки завершения и
просрочки броней выполните команду в контейнере:

```powershell
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml exec -T web python manage.py expire_bookings
```

Существующая задача Windows, запускающая Python вне Docker, продолжит работать
с прежней локальной базой. Для автоматической обработки именно контейнерной базы
нужно направить её на приведённую Docker-команду. На AWS это сделает cron.

Для остановки локальных контейнеров:

```powershell
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml stop
```

Для повторного запуска без пересборки:

```powershell
docker compose --project-directory . --env-file .env.docker -f deploy/docker/docker-compose.yml up -d --wait
```

После изменения кода повторно выполните start.ps1. Он пересоздаёт контейнеры,
но сохраняет mysql/media/data. Для резервной копии MySQL используйте SQL-дамп,
не копирование каталога работающего MySQL.

## Затем AWS

После успешной локальной проверки перенесём тот же код и конфигурацию,
свежий SQL-дамп контейнерной базы, media и data. Сам Docker Desktop переносить
не требуется. На EC2 образы можно собрать заново, затем выполнить
`bash deploy/aws/start.sh`. Пошаговая инструкция сервера — в [DOCKER.md](DOCKER.md).
Если серверный start.sh использован, cron устанавливается именно на EC2.
