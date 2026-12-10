# Сначала Docker Desktop, затем AWS

Для повседневной разработки по-прежнему используйте `python manage.py runserver`
и `npm.cmd run dev`. Команды ниже нужны для проверки контейнеров перед AWS.
Оба способа запуска используют один `.env` и `config/settings.py`.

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

Скрипт проверит Docker и наличие `.env`, соберёт образы, подготовит базу
и статику, затем запустит три контейнера. Он не создаёт и не перезаписывает
файл окружения. Первый запуск может занять несколько минут.
Перед запуском проверьте параметры базы и DB_ROOT_PASSWORD: они должны
соответствовать базе в локальном mysql, если она уже существует.
При ошибке не запускайте следующую команду.

С текущими настройками откройте:

- Сайт: http://localhost:8080/
- Swagger: http://localhost:8080/swagger/
- Админка: http://localhost:8080/admin/

Если `.env` создан ранее, проверьте HTTP_BIND=127.0.0.1, HTTP_PORT=8080,
ALLOWED_HOSTS=localhost,127.0.0.1 и CSRF_TRUSTED_ORIGINS с этими адресами и портом.
Обычный Django и Docker используют один `.env` и `config/settings.py`.
Docker переопределяет DB_HOST на db, порт на 3306 и DEBUG на False.
Для сохранения существующих локальных окружений в `.env` предусмотрены
DOCKER_DB_NAME, DOCKER_DB_USER, DOCKER_DB_PASSWORD, DOCKER_SECRET_KEY и
DOCKER_ALLOWED_HOSTS. Compose использует их при наличии, иначе берёт обычные
DB_NAME, DB_USER, DB_PASSWORD, SECRET_KEY и ALLOWED_HOSTS. Таким образом,
runserver сохраняет базу rental_db, а локальные контейнеры — прежнюю базу rental.
Одинаковые параметры дублировать не нужно. Сам `.env` не входит в Docker-образ.
Npm dev и runserver для этого запуска не нужны: frontend уже собран в образе Nginx.

## Какая база используется

Контейнер создаёт отдельную базу в новом каталоге `rental/mysql`. Ваш MySQL,
работающий как служба Windows, не заменяется и не очищается. Имеющиеся `media`
и `data` подключаются из папки проекта. Сами объявления, пользователи и другие
записи не появятся в контейнерной базе только от наличия этих файлов.

Без импорта база сначала пустая, кроме служебных записей миграций и групп.
Можно создать администратора:

```powershell
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml exec web python manage.py createsuperuser
```

Для переноса существующих записей лучше **до первого запуска start.ps1** создать
SQL-дамп локального MySQL по инструкции DOCKER.md, запустить только контейнер db
и импортировать его. Здесь не нужны SSH/scp: файл backups/rental.sql уже локальный.

```powershell
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml up -d --wait db
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml cp backups/rental.sql db:/tmp/rental.sql
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" < /tmp/rental.sql'
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy\docker\start.ps1
```

Не импортируйте полный дамп поверх базы, в которой уже появились нужные новые
данные. Учётные записи и изображения из текущего проекта сохранят связи, если
импортировать полный согласованный дамп и использовать соответствующий media.

## Переход только конфигурации

Перед переходом сохраните значения действующего Docker-окружения.
Если они отличаются от обычного локального .env, сохраните перечисленные выше
пять различающихся значений в переменных DOCKER_*. Не меняйте действующие
пароли и не переносите локальный `.env` поверх серверного.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\deploy\docker\start.ps1 -ConfigOnly
```

Режим пересоздаёт только web. Он не запускает миграции, MySQL или chown.
Для обычного запуска Django вне Docker ничего запускать не требуется.

## Проверки и остановка

После сборки проверьте сайт, вход, объявления и изображения:

- В `/swagger/` у списков заявок должны быть параметры `listing` и `search`.
- В `/admin/` списки моделей проекта показывают по 10 записей на страницу.
  При наличии хотя бы 11 записей проверьте переход на вторую страницу.
- Под активным суперпользователем в списке пользователей доступно действие
  **Revoke all refresh tokens for selected users**. Для проверки отзыва
  используйте тестовый аккаунт.

Для диагностики:

```powershell
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml ps
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml logs --tail=100 web nginx db
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml exec web python manage.py check
```

Cron из deploy/aws на Windows не устанавливается. Для проверки завершения и
просрочки броней выполните команду в контейнере:

```powershell
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml exec -T web python manage.py expire_bookings
```

Существующая задача Windows, запускающая Python вне Docker, продолжит работать
с прежней локальной базой. Для автоматической обработки именно контейнерной базы
нужно направить её на приведённую Docker-команду. На AWS это сделает cron.

Для остановки локальных контейнеров:

```powershell
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml stop
```

Для повторного запуска без пересборки:

```powershell
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml up -d --wait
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
