# Clan Warden — Clash of Clans Telegram Bot

[![CI](https://github.com/SeredaVitaliy/ClanWarden/actions/workflows/ci.yml/badge.svg)](https://github.com/SeredaVitaliy/ClanWarden/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

**[English](#english)** · **[Русский](#русский)**

Self-hosted Telegram bot for Clash of Clans clans: clan war & CWL tracking, attack reminders with mentions.
Self-hosted Telegram-бот для кланов Clash of Clans: войны, ЛВК, напоминания об атаках с упоминаниями.

---

## English

A self-hosted **Telegram bot for Clash of Clans** clans. Clan Warden tracks your **clan wars** and **Clan War League (CWL)** through the official Clash of Clans API. It posts to your clan's Telegram group when a war starts, sends a reminder with the list of players who haven't attacked yet (with clickable mentions), and posts the results. It can also remind each player privately.

You run it on your own server with a single command: `docker compose up -d`.

### Features

- **Group notifications:** opponent found → war started (with your clan rules) → "N hours left, these players haven't attacked: …" → results.
- **Mentions:** players link their game account to Telegram, so the bot pings exactly the people who still have attacks left.
- **Personal reminders:** if your account still has an attack, the bot messages you privately.
- **Clan War League:** the current round with the correct opponent, plus group standings with the +10 stars war-win bonus.
- **Player stats:** stars and destruction of each attack, missed attacks for every player over recent wars or a CWL season — plus each player's own war history. The game API has no per-player war history, so stats are collected from the moment the bot is connected.
- **One group:** the first group that connects a clan is the only one the bot serves, so strangers can't add it elsewhere and see your players. The group can also have a reserve clan.
- **Forum topics:** the bot can be limited to one topic so it doesn't get in the way of other conversations.
- **Account verification:** nobody can claim someone else's tag; ownership is proven with the API token from the game settings.
- **Reliable:** delivered notifications are journaled in the database, so a restart never duplicates "The war has started!" and never misses a reminder.
- **Clear errors:** a private war log, a wrong API key IP, or game maintenance — people see what happened and what to do.
- **English and Russian:** plus Ukrainian, the default in this fork; each group and each user can switch with `/language`.

### What it looks like

<p align="center">
  <img src="docs/images/preview-en.png" width="420" alt="Clan Warden messages: war reminder with mentions, CWL round, CWL standings, player stats and group settings">
</p>

<sub>Rendered from the bot's real message templates with demo data by <code>scripts/render_previews.py</code>.</sub>

### Installation

You need a server with a static IP (the cheapest VPS is enough) and Docker.

#### 1. Telegram bot token

Message [@BotFather](https://t.me/BotFather) → `/newbot` → save the token.

#### 2. Clash of Clans API key

1. Find your server's public IP: `curl -4 ifconfig.me`.
2. Sign up at [developer.clashofclans.com](https://developer.clashofclans.com) → *My Account* → *Create New Key*.
3. Put the server's IP in *Allowed IP addresses*.

> A key only works from the IPs listed in it. This is the most common reason the bot "can't see" a war.

#### 3. Run

```bash
git clone https://github.com/SeredaVitaliy/ClanWarden.git
cd ClanWarden
cp .env.example .env
nano .env          # set TELEGRAM_BOT_TOKEN and COC_API_TOKEN

docker compose run --rm bot python -m clanwarden check   # verify the tokens
docker compose up -d
docker compose logs -f                                   # logs
```

#### 4. Connect your clan

1. Add the bot to your clan's Telegram group.
2. A group admin sends `/setclan #CLAN_TAG`. The bot speaks Ukrainian; change the language any time with `/language`.
3. If the group uses topics, send `/settopic` in the topic the bot should use.
4. Players link their accounts with `/link #PLAYER_TAG`. To get personal reminders, they also send `/start` to the bot in private.

The clan's **war log must be public** (Clan → Edit), otherwise the API doesn't return war data.

#### Updating

```bash
git pull && docker compose up -d --build
```

#### Without Docker

Requires Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill it in
python -m clanwarden
```

For a long-running setup, wrap it in a systemd service.

### Commands

| Command | Where | What it does |
|---|---|---|
| `/osnova` · `/rezerv` | anywhere | war of the group's main / reserve clan (`CLAN_TAG` / `EXTRA_CLAN_TAG`) |
| `/warlog` | anywhere | results of past wars; `/warlog 10` |
| `/war` | anywhere | current war or CWL round: score, attacks, time left |
| `/targets` | anywhere | enemy bases that are not at 3⭐ yet; posted to the group 3 hours before the end |
| `/missed` | anywhere | who hasn't used their attacks yet |
| `/raid` | anywhere | Clan Capital raid weekend: who has attacks left; the group gets one reminder on Sunday evening |
| `/lvk` · `/lvktab` | anywhere | CWL round · group standings |
| `/stats` | anywhere | player stats of the last war, with a button for the last 10; `/stats 20`, `/stats cwl` (current CWL season), `/stats #TAG` (one player) |
| `/checklinks` | anywhere | who has linked an account and who hasn't; tap a tag to copy it |
| `/link #TAG [TOKEN]` | anywhere | link an account (with a token, verified) |
| `/unlink [#TAG]` | anywhere | unlink an account; an admin of the clan's group can undo a mistaken link |
| `/notify` | anywhere | personal reminders on/off |
| `/timezone` | anywhere | your own time zone for personal reminders, on buttons with the difference from Kyiv (default); any other city: `/timezone Tokyo` |
| `/language` | anywhere | bot language (for a group: admins only) |
| `/rules` | group or member DM | clan rules |
| `/menu` | anywhere | everything above as buttons |
| `/setclan #TAG` | group, admin | connect a clan to the group |
| `/settopic` · `/unsettopic` | group, admin | work only in this topic / in the whole chat |
| `/settings` | group, admin | which notifications to send, reminder timing, mentions, delete commands immediately (default on), separate reply timer. Short confirmations disappear after 5 seconds |
| `/rollcall` | group, admin | show a persistent check-in keyboard. Requires permission to delete messages. Replies and confirmations are removed immediately; the invitation stays |
| `/auditadd` | private, admin | one Telegram name \| game nickname per line. Roll call merges unambiguous matches for audit only. Review other matches in /audit. /auditdrop 3 removes manual entry 3 only. |
| `/audit` | group, admin | private roster check for known members only. Make the bot an admin and start it in private. |
| `/health` | group, admin | why the bot is silent: war log, last successful poll, who gets personal reminders |
| `/setrules text` | group, admin | clan rules shown when a war starts and by `/rules`; `/setrules -` clears them |
| `/kick NAME reason` · `/kicked` | group, admin | remember a kicked player and warn when they get into a war again; the list |

Private clan pages require current group membership or a linked player in either clan. A free tag works without proof of ownership. Guests can manage links, language and time zone and read brief help.

In private chat, `/war`, `/missed` and `/lvk` use the clan of your linked account, or pass a tag: `/war #TAG`.

### Configuration

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | — | token from @BotFather, **required** |
| `COC_API_TOKEN` | — | key from developer.clashofclans.com, **required** |
| `POLL_INTERVAL_SECONDS` | `120` | how often to poll the API (minimum 30) |
| `DATABASE_PATH` | `data/clanwarden.db` | SQLite database path |
| `LOG_LEVEL` | `INFO` | log level |
| `COC_API_BASE_URL` | `https://api.clashofclans.com/v1` | point to a proxy if your server has no static IP |
| `CLAN_TAG`, `GROUP_CHAT_ID`, `GROUP_THREAD_ID` | — | single-clan quick setup without `/setclan` |
| `BACKUP_CHAT_ID` | — | your Telegram ID: the bot sends you database copies privately |

### Troubleshooting

**"the key doesn't allow this server's IP"** — the key was created for a different IP. Run `python -m clanwarden check`: the API response includes the IP the request came from. Create a key for that IP.

**"The clan's war log is private"** — a leader or co-leader makes it public in the clan settings.

**The bot doesn't message me privately** — Telegram doesn't let bots start a conversation. Send `/start` to the bot once.

**The bot doesn't reply in the group** — it may be bound to another topic; `/settings` shows where it works.

### Backup and restore

The bot copies the database to `data/backups` once a day and keeps the last 7 copies. With `BACKUP_CHAT_ID` it also sends the copy to you when links change, at most once a day, and at least weekly. To restore (put a file from Telegram into `data/backups` first):

```bash
docker compose stop bot
sudo mkdir -p data/broken && sudo cp data/clanwarden.db* data/broken/
sudo rm -f data/clanwarden.db-wal data/clanwarden.db-shm
sudo cp data/backups/clanwarden-YYYY-MM-DD.db data/clanwarden.db
sudo chown 1000:1000 data/clanwarden.db
docker compose up -d
```

### Migrating from the old single-file version

The old version stored links in `links.db`. To import them:

```bash
python scripts/import_legacy.py links.db data/clanwarden.db
```

The group and clan from the old `.env` (`CLAN_TAG`, `GROUP_CHAT_ID`, `GROUP_THREAD_ID`) are picked up automatically on first start.

### Development

```bash
pip install -r requirements-dev.txt
pytest            # tests
ruff check .      # linter
ruff format .     # formatter
python scripts/render_previews.py   # regenerate README images (needs playwright)
```

How the project is built and why: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

#### Adding a language

Copy `clanwarden/i18n/en.py` to e.g. `de.py`, translate the values, and register it in `clanwarden/i18n/__init__.py`. A test checks that every catalog has the same keys and placeholders as English.

### License

[MIT](LICENSE). This project is not affiliated with, endorsed, sponsored, or specifically approved by Supercell. Clash of Clans is a trademark of Supercell.

---

## Русский

Self-hosted **Telegram-бот для кланов Clash of Clans** (тг бот для клеш оф кленс). Clan Warden следит за **клановыми войнами (КВ)** и **Лигой войн кланов (ЛВК)** через официальный API игры. Он присылает в Telegram-группу клана старт войны, напоминание со списком тех, кто ещё не атаковал (с кликабельными упоминаниями), и итоги. Каждому игроку может напоминать лично.

Бот ставится на свой сервер одной командой: `docker compose up -d`.

### Возможности

- **Уведомления в группу:** соперник найден → война началась (с правилами клана) → «до конца N часов, не атаковали: …» → итоги.
- **Упоминания:** игроки привязывают аккаунт игры к Telegram, и бот зовёт именно тех, у кого остались атаки.
- **Личные напоминания:** если у твоего аккаунта осталась атака, бот напишет в личку.
- **ЛВК:** текущий раунд с правильным соперником и таблица группы с бонусом +10 звёзд за победу.
- **Статистика игроков:** звёзды и разрушение каждой атаки, пропущенные атаки каждого игрока за последние войны или сезон ЛВК, плюс личная история войн игрока. API игры не отдаёт историю атак по игрокам, поэтому статистика копится с момента подключения бота.
- **Одна группа:** бот обслуживает только группу, которая первой подключила клан, чтобы посторонние не могли добавить его к себе и видеть ваших игроков. У группы может быть и резервный клан.
- **Темы (форумы):** бот работает только в выбранной теме и не мешает остальной переписке.
- **Подтверждение аккаунта:** чужой тег нельзя «занять», владение подтверждается API-токеном из настроек игры.
- **Надёжность:** журнал отправленных уведомлений хранится в базе, поэтому после перезапуска бот не дублирует «Война началась!» и не пропускает напоминание.
- **Понятные ошибки:** закрытый журнал войн, неверный IP ключа, техобслуживание — человек видит, что случилось и что делать.
- **Русский и английский:** плюс украинский, он в этом форке по умолчанию; группа и каждый пользователь могут сменить язык через `/language`.

### Как это выглядит

<p align="center">
  <img src="docs/images/preview-ru.png" width="420" alt="Сообщения Clan Warden: напоминание с упоминаниями, раунд ЛВК, таблица ЛВК, статистика игроков и настройки группы">
</p>

<sub>Картинка собрана из настоящих шаблонов сообщений бота на демо-данных скриптом <code>scripts/render_previews.py</code>.</sub>

### Установка

Понадобится сервер с постоянным IP (подойдёт самый дешёвый VPS) и Docker.

#### 1. Токен Telegram-бота

Напишите [@BotFather](https://t.me/BotFather) → `/newbot` → сохраните токен.

#### 2. Ключ Clash of Clans API

1. Узнайте внешний IP сервера: `curl -4 ifconfig.me`.
2. Зарегистрируйтесь на [developer.clashofclans.com](https://developer.clashofclans.com) → *My Account* → *Create New Key*.
3. В поле *Allowed IP addresses* укажите IP сервера.

> Ключ работает только с указанных в нём IP. Это самая частая причина, почему бот «не видит» войну.

#### 3. Запуск

```bash
git clone https://github.com/SeredaVitaliy/ClanWarden.git
cd ClanWarden
cp .env.example .env
nano .env          # вставьте TELEGRAM_BOT_TOKEN и COC_API_TOKEN

docker compose run --rm bot python -m clanwarden check   # проверка токенов
docker compose up -d
docker compose logs -f                                   # логи
```

#### 4. Подключение к клану

1. Добавьте бота в Telegram-группу клана.
2. Админ группы пишет `/setclan #ТЕГ_КЛАНА`. Бот говорит по-украински, сменить язык можно в любой момент через `/language`.
3. Если в группе включены темы, напишите `/settopic` в теме, где должен работать бот.
4. Игроки привязывают аккаунты: `/link #ТЕГ_ИГРОКА`. Чтобы получать личные напоминания, нужно ещё один раз написать боту `/start` в личку.

Журнал войн клана должен быть **открыт** (клан → Настройки), иначе API не отдаёт данные о войне.

#### Обновление

```bash
git pull && docker compose up -d --build
```

#### Без Docker

Нужен Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # заполнить
python -m clanwarden
```

Для постоянной работы оформите запуск как systemd-сервис.

### Команды

| Команда | Где | Что делает |
|---|---|---|
| `/osnova` · `/rezerv` | везде | война основного / резервного клана группы (`CLAN_TAG` / `EXTRA_CLAN_TAG`) |
| `/warlog` | везде | итоги прошлых войн; `/warlog 10` |
| `/war` | везде | текущая война или раунд ЛВК: счёт, атаки, оставшееся время |
| `/targets` | везде | базы противника, которые ещё не на 3⭐; за 3 часа до конца бот сам присылает список в группу |
| `/missed` | везде | кто ещё не провёл атаки |
| `/raid` | везде | рейды Столицы: у кого остались атаки; в воскресенье вечером группе приходит одно напоминание |
| `/lvk` · `/lvktab` | везде | раунд ЛВК · таблица группы |
| `/stats` | везде | статистика игроков за последнюю войну, кнопкой — за 10; `/stats 20`, `/stats cwl` (текущий сезон ЛВК), `/stats #ТЕГ` (один игрок) |
| `/checklinks` | везде | кто привязал аккаунт, а кто нет; тег копируется нажатием |
| `/link #ТЕГ [ТОКЕН]` | везде | привязать аккаунт (с токеном — подтверждённо) |
| `/unlink [#ТЕГ]` | везде | отвязать аккаунт; админ группы клана может снять ошибочную привязку |
| `/notify` | везде | личные напоминания вкл/выкл |
| `/timezone` | везде | свой часовой пояс для личных напоминаний кнопками, с разницей от Киева (он по умолчанию); любой другой город: `/timezone Tokyo` |
| `/language` | везде | язык бота (в группе — только админы) |
| `/rules` | группа или личка участника | правила клана |
| `/menu` | везде | всё то же самое кнопками |
| `/setclan #ТЕГ` | группа, админ | привязать клан к группе |
| `/settopic` · `/unsettopic` | группа, админ | работать только в этой теме / во всём чате |
| `/settings` | группа, админ | какие уведомления слать, за сколько часов напоминать, упоминания, удаление команд сразу (по умолчанию включено), отдельный таймер ответов. Короткие подтверждения исчезают через 5 секунд |
| `/rollcall` | группа, админ | кнопка «Я в групі» внизу чата до нажатия. Бот удаляет команду, ответы и подтверждения, оставляет приглашение. Требуется право удаления сообщений |
| `/auditadd` | личка, админ | по строке «имя Telegram \| игровой ник». После переклички однозначные совпадения объединяются автоматически, остальные можно проверить в /audit. Игровая привязка не меняется. /auditdrop 3 удалит только ручную запись №3. |
| `/audit` | группа, админ | сверка известных участников в личку. Боту нужны права админа и Start в личке. Сохраняются ID участников из сообщений, кнопок и событий членства. |
| `/health` | группа, админ | почему бот молчит: журнал войн, последнее обновление, кто получает личные напоминания |
| `/setrules текст` | группа, админ | правила клана, бот покажет их в начале войны и по `/rules`; `/setrules -` стирает их |
| `/kick НИК причина` · `/kicked` | группа, админ | запомнить выгнанного игрока и предупредить, если он снова попал в войну; список |

В личке данные доступны участникам группы или владельцам привязки к игроку из любого из двух кланов. Свободный тег можно привязать без подтверждения владения. Гостям доступны управление привязкой, язык, часовой пояс и краткая справка.

В личке `/war`, `/missed` и `/lvk` работают для клана вашего привязанного аккаунта, либо укажите тег: `/war #ТЕГ`.

### Переменные окружения

| Переменная | По умолчанию | Описание |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | — | токен от @BotFather, **обязательно** |
| `COC_API_TOKEN` | — | ключ с developer.clashofclans.com, **обязательно** |
| `POLL_INTERVAL_SECONDS` | `120` | как часто опрашивать API (минимум 30) |
| `DATABASE_PATH` | `data/clanwarden.db` | путь к SQLite-базе |
| `LOG_LEVEL` | `INFO` | уровень логов |
| `COC_API_BASE_URL` | `https://api.clashofclans.com/v1` | можно указать прокси, если у сервера нет постоянного IP |
| `CLAN_TAG`, `GROUP_CHAT_ID`, `GROUP_THREAD_ID` | — | быстрая настройка одного клана без `/setclan` |
| `BACKUP_CHAT_ID` | — | ваш Telegram ID: бот присылает копии базы в личку |

### Частые проблемы

**«ключ не разрешён для IP этого сервера»** — ключ создан для другого IP. Запустите `python -m clanwarden check`: в ответе API будет IP, с которого пришёл запрос. Создайте ключ для этого IP.

**«Журнал войн клана закрыт»** — глава или соруководитель открывает его в настройках клана.

**Бот не пишет в личку** — Telegram не разрешает ботам писать первыми. Нужно один раз отправить боту `/start`.

**Бот не отвечает в группе** — возможно, он привязан к другой теме; `/settings` покажет, где он работает.

### Резервная копия и восстановление

Бот раз в день копирует базу в `data/backups` и хранит 7 последних копий. С `BACKUP_CHAT_ID` он ещё присылает копию вам: при изменении привязок, не чаще раза в день, и не реже раза в неделю. Восстановление (файл из Telegram сначала положите в `data/backups`):

```bash
docker compose stop bot
sudo mkdir -p data/broken && sudo cp data/clanwarden.db* data/broken/
sudo rm -f data/clanwarden.db-wal data/clanwarden.db-shm
sudo cp data/backups/clanwarden-YYYY-MM-DD.db data/clanwarden.db
sudo chown 1000:1000 data/clanwarden.db
docker compose up -d
```

### Переход со старой однофайловой версии

Старая версия хранила привязки в `links.db`. Перенести их:

```bash
python scripts/import_legacy.py links.db data/clanwarden.db
```

Группу и клан из старого `.env` (`CLAN_TAG`, `GROUP_CHAT_ID`, `GROUP_THREAD_ID`) новая версия подхватит сама при первом запуске.

### Разработка

```bash
pip install -r requirements-dev.txt
pytest            # тесты
ruff check .      # линтер
ruff format .     # форматирование
python scripts/render_previews.py   # перегенерировать картинки README (нужен playwright)
```

Как устроен проект и почему именно так: [docs/ARCHITECTURE.ru.md](docs/ARCHITECTURE.ru.md).

#### Добавить язык

Скопируйте `clanwarden/i18n/en.py`, например в `de.py`, переведите значения и зарегистрируйте файл в `clanwarden/i18n/__init__.py`. Тест проверит, что у всех каталогов одинаковые ключи и плейсхолдеры.

### Лицензия

[MIT](LICENSE). Проект не связан с Supercell, не одобрен и не спонсируется ею. Clash of Clans — торговая марка Supercell.
