# Rental: один EC2 для проверки и короткой демонстрации

Сначала локально проверьте контейнеры по [LOCAL.md](LOCAL.md), затем переходите к AWS.

## Что запускается

На одном Amazon Linux 2023 запускаются только три контейнера:

- `db`: MySQL 8.4;
- `web`: Django через Gunicorn, два рабочих процесса;
- `nginx`: собранный React, проксирование API, выдача static и media.

Команду `expire_bookings` раз в минуту вызывает cron самого EC2.
Миграции и collectstatic выполняет `deploy/aws/start.sh` при первом запуске
или обновлении кода. Отдельных initialize/scheduler/Certbot-контейнеров нет.

Все команды выполняются из корня `rental`. Нужны соседние каталоги:

```text
/home/ec2-user/
  rental/
  rental-frontend/
```

Docker-файлы находятся в `deploy/docker`, файлы AWS — в `deploy/aws`.
Существующий `deploy/rental.cron` относится к прежнему запуску без Docker:
для этого развёртывания устанавливается только `deploy/aws/rental.cron`.

## Где сохраняются данные

По умолчанию `.env` содержит `RENTAL_STORAGE_ROOT=.`:

| Каталог EC2 | Содержимое |
|---|---|
| `/home/ec2-user/rental/mysql` | Данные MySQL |
| `/home/ec2-user/rental/media` | Изображения объявлений |
| `/home/ec2-user/rental/data` | XLSX/ZIP справочников |
| `/home/ec2-user/rental/backups` | Ваши SQL-дампы и архивы перед переносом |

Это папки на EBS-диске EC2, подключённые через bind mounts. Обновление кода,
пересборка образов, удаление контейнеров и `docker compose down` эти папки
не удаляют. Изменения моделей могут менять таблицы через миграции: перед
изменением схемы делайте SQL-дамп. Не удаляйте сами каталоги и не переносите
поверх них пустую папку проекта с удалением отсутствующих файлов.

Для вашей короткой демонстрации отдельный EBS data volume, RDS, балансировщик,
постоянный Elastic IP и покупка домена не требуются. Достаточно EBS root volume
самого EC2. При Stop его данные сохраняются. При Terminate сохранность зависит
от Delete on termination: у диска с данными установите No.

## 1. Создание EC2 и установка Docker

В AWS создайте один EC2 с Amazon Linux 2023 и EBS root volume. Выбирайте небольшой
тип, доступный вашему плану; для сборки и MySQL удобнее иметь хотя бы 2 GiB RAM.
Стоимость проверьте для выбранного региона и типа до запуска. Не создавайте
RDS, NAT Gateway, ALB и Elastic IP для этого сценария.

В Security Group откройте только SSH 22 с вашего текущего IP. HTTP-порт по
умолчанию доступен лишь самому серверу; посетительская демонстрация идёт через
SSH-туннель, поэтому покупать домен и настраивать TLS-сертификаты не нужно.

`deploy/aws/aws_bootstrap.sh` можно вставить в EC2 User data или загрузить по SSH
и выполнить `sudo bash deploy/aws/aws_bootstrap.sh`. Он устанавливает Docker,
Compose, Buildx и cron. После выполнения переподключитесь по SSH.

Скопируйте исходники обоих проектов в указанные соседние каталоги. Не копируйте
`.venv`, `node_modules`, локальный каталог файлов работающего MySQL и старый `.env`.

```bash
cd /home/ec2-user/rental
# Prepare the server .env with its existing database credentials.
```

Используется один `.env` и `config/settings.py`. Для существующего сервера
перенесите действующие значения из прежнего файла окружения в `.env`,
сохранив SECRET_KEY, DB_NAME, DB_USER, DB_PASSWORD, DB_ROOT_PASSWORD,
RENTAL_STORAGE_ROOT, параметры сайта и почты. Не заменяйте их локальными
значениями и не создавайте новые секреты. Не отправляйте `.env` в Git.
Для нового сервера задайте собственные секреты и DB_ROOT_PASSWORD.
Проверяйте эти параметры:

```ini
HTTP_BIND=127.0.0.1
HTTP_PORT=8080
ALLOWED_HOSTS=localhost,127.0.0.1
RENTAL_STORAGE_ROOT=.
```

Если файл был создан предыдущей версией конфигурации, приведите HTTP_BIND и
HTTP_PORT к этим значениям. Не заменяйте уже действующие пароли базы случайными
значениями: переменные MYSQL_PASSWORD не меняют пароль существующего MySQL.

## Переход существующего сервера только на единые настройки

Сначала сравните существующие файлы окружения и сохраните их резервные копии
в защищённом месте. Подготовьте серверный .env с действующими значениями.
Проверьте фактические bind mounts работающих db, web и nginx: пути к mysql,
media и data должны сохраниться. Не меняйте имя Compose-проекта rental.
Таблица rental_cache уже должна существовать от прежнего запуска.
На сервере обычно достаточно обычных DB_NAME, DB_USER, DB_PASSWORD,
SECRET_KEY и ALLOWED_HOSTS. Не переносите туда локальные DOCKER_*:
если эти переменные уже есть, Compose использует их вместо обычных значений.
Все эффективные значения должны соответствовать работающему серверу.

Из корня проекта выполните:

```bash
bash deploy/aws/start.sh --config-only
```

Этот режим пересобирает и пересоздаёт только web и обновляет установленный cron.
Он не запускает MySQL, миграции, импорт, createcachetable, collectstatic или chown.
Не используйте обычный start.sh для этого перехода: обычный режим по-прежнему
подготавливает базу и статику при первоначальном развёртывании/обновлении.
Старый файл окружения удаляйте только после проверки входа, API и изображений.
Данные приложения и планировщик после запуска продолжают обычную работу.

## 2. Перенос вашей существующей базы с Windows

Импорт выполняется в пустую базу контейнера **до первого запуска start.sh**.
Сначала остановите локальное приложение, чтобы во время экспорта никто не
менял записи и изображения. Локальный MySQL при этом оставьте работающим.

В PowerShell из корня локального rental создайте каталог и экспортируйте базу:

```powershell
New-Item -ItemType Directory -Force backups
& "C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe" --host=127.0.0.1 --port=3306 --user=YOUR_DB_USER --password --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF --default-character-set=utf8mb4 --result-file="$PWD\backups\rental.sql" YOUR_DB_NAME
if ($LASTEXITCODE -ne 0) { throw "Database export failed." }
tar -czf backups/rental-files.tar.gz media data
```

Замените YOUR_DB_USER и YOUR_DB_NAME значениями DB_USER и DB_NAME из локального
`.env`. Если порт отличается, замените 3306. Пароль вводится в приглашении,
а не записывается в команду. `--result-file` исключает перекодировку SQL при
перенаправлении вывода старым PowerShell. Дамп содержит и таблицы, и данные,
включая пользователей, хеши паролей и историю миграций. Не добавляйте `--databases`:
дамп не должен переключать импорт на другую базу через CREATE DATABASE/USE.

Передайте файлы на EC2, заменив путь ключа и PUBLIC_IP:

```powershell
ssh -i "C:\keys\rental.pem" ec2-user@PUBLIC_IP "mkdir -p /home/ec2-user/rental/backups"
scp -i "C:\keys\rental.pem" backups/rental.sql backups/rental-files.tar.gz ec2-user@PUBLIC_IP:/home/ec2-user/rental/backups/
```

На EC2 восстановите файлы и SQL:

```bash
cd /home/ec2-user/rental
tar -xzf backups/rental-files.tar.gz -C .
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml up -d --wait db
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml cp backups/rental.sql db:/tmp/rental.sql
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" < /tmp/rental.sql'
bash deploy/aws/start.sh
```

start.sh пересоздаёт контейнеры, но не удаляет mysql/media/data; импортированная
база сохраняется и к ней применяются только отсутствующие миграции. Не импортируйте
полный дамп в уже используемую базу без отдельного плана восстановления.
Пароли импортированных пользователей продолжают работать, старые JWT после
смены SECRET_KEY нужно получить заново обычным входом.

Если база должна быть новой пустой, пропустите импорт и выполните start.sh,
затем createsuperuser и существующие import_cities/import_districts. Seed_demo
самостоятельно не запускается. После смены XLSX/ZIP импорт нужно вызвать снова:
замена файла сама по себе таблицы не меняет.

## 3. Открытие сайта на вашем компьютере

В PowerShell запустите туннель и оставьте терминал открытым:

```powershell
ssh -i "C:\keys\rental.pem" -N -L 8080:127.0.0.1:8080 ec2-user@PUBLIC_IP
```

Откройте `http://localhost:8080/`, Swagger — `http://localhost:8080/swagger/`,
админку — `http://localhost:8080/admin/`. Приложение и MySQL работают на AWS;
localhost в браузере — вход в зашифрованный SSH-туннель. Для демонстрации со
своего компьютера/показа экрана этого достаточно. Преподавателю без туннеля
сам по себе такой localhost недоступен.

Если нужна независимая публичная ссылка, это другой способ доступа. Можно
установить HTTP_BIND=0.0.0.0, HTTP_PORT=80, добавить текущий публичный IP в
ALLOWED_HOSTS и http://IP в CSRF_TRUSTED_ORIGINS, затем перезапустить nginx/web.
Откройте 80 в Security Group только нужным адресам. Такой HTTP не шифрует
соединение: не используйте его для настоящих паролей и персональных данных.
Для общедоступного сайта с настоящими аккаунтами нужен HTTPS.

Для реальных писем заполните SMTP_* и SMTP_ENABLED=True. Пока False, письма
попадают в логи контейнера web; сохранение бронирований от почты не зависит.

## 4. Остановка между демонстрациями и повторный запуск

В AWS EC2 выберите ваш instance → Instance state → **Stop instance**.
Дождитесь состояния stopped. Одного закрытия SSH или остановки контейнеров
недостаточно для остановки тарификации вычислений EC2. Не выбирайте Terminate.

После Stop сохраняются база и файлы на EBS. За вычисления остановленного EC2
плата не идёт, но за оставленный EBS, snapshots и некоторые другие ресурсы
расходы продолжаются. Кредит в 120 долларов не является безлимитным тарифом:
следите за остатком и датой истечения в Billing. Точную стоимость без региона,
размера диска и типа EC2 нельзя посчитать. Для двух коротких показов не нужно
оставлять сервер работающим несколько дней.

Для следующего показа выберите **Start instance**. Docker и cron запускаются
службами ОС; контейнеры имеют restart: unless-stopped. Это предполагает, что
до Stop вы отдельно не останавливали контейнеры через docker compose stop/down.
Подождите запуска MySQL и приложения. Автоматический публичный IPv4 обычно
изменится: подставьте новый адрес в SSH-команду. При доступе через localhost
настройки Django менять не нужно. Если контейнеры были остановлены вручную:

```bash
cd /home/ec2-user/rental
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml up -d --wait
```

После демонстрации снова Stop instance. Когда сервер больше не нужен, сначала
скачайте свежий дамп и media/data, затем удалите ненужные ресурсы AWS осознанно.

## Обновление и диагностика

### Обновление только бэкенда

Для изменений Swagger, админки или API без миграций и изменений статики
достаточно обновить сервис `web`. Если на EC2 нет Git, создайте архив
из проверенного локального коммита. Для обновления Swagger и админки нужны
`apps`, `config` и `pagination.py`. Проверьте, что новые файлы, включая
`apps/base/swagger.py`, вошли в выбранный коммит.

В PowerShell из корня локального `rental`:

```powershell
$archive = Join-Path $env:TEMP 'rental-backend.tar'
git archive --format=tar --output=$archive HEAD apps config pagination.py
if ($LASTEXITCODE -eq 0) {
    scp -i 'C:\keys\rental.pem' $archive 'ec2-user@PUBLIC_IP:~/'
}
```

Подставьте путь к своему SSH-ключу и адрес EC2. Этот архив подходит,
если остальные файлы серверного проекта соответствуют базовой версии
обновления. Сохраните серверный `.env` и каталоги данных.

На EC2 в Bash:

```bash
cd /home/ec2-user/rental
compose=(docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml)
tar -czf "$HOME/rental-backend-before-$(date +%Y%m%d-%H%M%S).tar.gz" apps config pagination.py &&
tar -xf "$HOME/rental-backend.tar" &&
"${compose[@]}" config --quiet &&
"${compose[@]}" build web &&
"${compose[@]}" run --rm --no-deps web python manage.py check &&
"${compose[@]}" run --rm --no-deps web python manage.py migrate --check &&
"${compose[@]}" up -d --no-deps --wait web &&
"${compose[@]}" exec -T nginx nginx -s reload
```

Проверьте открытие `/swagger/` и `/admin/` через обычный адрес сайта.
В Swagger у списка заявок должны быть параметры `listing` и `search`.
Убедитесь, что после переключения `web` появилась свежая запись об успешном
запуске `rental-bookings` в журнале. Пересоздание `web` может вызвать
краткий перерыв. Расписание cron сохраняется.

### Обновление с миграциями

Для выпуска, который меняет схему базы или требует подготовки статики,
используйте `bash deploy/aws/start.sh` после обновления исходников.
Перед миграциями сохраните дамп. На EC2 его можно получить без вывода пароля:

```bash
mkdir -p backups
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysqldump --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF -u "$MYSQL_USER" "$MYSQL_DATABASE"' > backups/rental-server.sql
```

Не полагайтесь только на копию на том же диске: скачайте её и media/data на свой
компьютер. Для согласованного переноса не допускайте изменений записей/файлов
во время создания копий. Никогда не копируйте файлы работающего MySQL вместо дампа.

```bash
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml ps
docker compose --project-directory . --env-file .env -f deploy/docker/docker-compose.yml logs --tail=100 web nginx db
journalctl -t rental-bookings --since today
```

Gunicorn принимает forwarded headers от Nginx через закрытую Docker-сеть.
`--forwarded-allow-ips=*` допустим здесь только потому, что 8000 не опубликован,
а сеть приложения состоит из доверенных контейнеров. Nginx заменяет клиентские
X-Forwarded-For/Proto. Не публикуйте 8000 и 3306 наружу.

Исходники: [остановка EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/how-ec2-instance-stop-start-works.html),
[состояния и оплата](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html),
[условия Free plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html).

## Готовые образы из Docker Desktop

Если образы rental-web, rental-nginx и mysql:8.4 перенесены через docker save / docker load,
на EC2 выполните `bash deploy/aws/start.sh --no-build`. Скрипт проверяет наличие
образов до остановки контейнеров и не запускает сборку. Архитектура EC2 должна
совпадать с архитектурой образов, например Linux amd64 на Amazon Linux x86_64.
SQL-дамп и media/data переносятся отдельно: Docker-образы их не содержат.
