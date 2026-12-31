# ruff: noqa: E501
"""Ukrainian strings (default language of this fork)."""

STRINGS: dict[str, str] = {
    "language_name": "🇺🇦 Українська",
    # --- war states and results ---
    "state_preparation": "🛡 День підготовки",
    "state_in_war": "⚔️ День битви",
    "state_ended": "🏁 Війну завершено",
    "state_not_in_war": "😴 Не у війні",
    "result_win": "🏆 Перемога!",
    "result_lose": "💀 Поразка",
    "result_tie": "🤝 Нічия",
    # --- durations ---
    "dur_hm": "{h} год {m} хв",
    "dur_h": "{h} год",
    "dur_m": "{m} хв",
    # --- war summary ---
    "kind_war": "Війна",
    "kind_cwl": "ЛВК",
    "kind_cwl_round": "ЛВК, раунд {n}",
    "until_start": "⏳ День битви почнеться через: <b>{time}</b>",
    "until_end": "⏳ Війна закінчиться через: <b>{time}</b>",
    "score_attacks": "🗡 Атаки",
    "clan_attacks_left": "Атак лишилось у клані: <b>{n}</b>",
    "member_left": " — лишилось {n}",
    "all_attacked": "🎉 Усі атаки використано!",
    "missed_title": "❗ Ще не атакували:",
    "missed_title_ended": "❗ Пропустили атаки:",
    "missed_unlinked": "<i>Не прив'язано до Telegram: {n}. Прив'язати: /link #TAG</i>",
    "prep_no_attacks": "Зараз день підготовки — атаки ще не відкриті.",
    # --- notifications ---
    "notify_prep": "🔎 <b>Суперника знайдено!</b>\n{title}\n{timing}\n\nЧас перевірити базу та військо в Замку клану.",
    "notify_start": "🔥 <b>Війна почалася!</b>\n{title}\n{timing}",
    "notify_rules": "\n\n📌 <b>Правила клану:</b>\n{rules}",
    "notify_remind": "⏰ <b>До кінця війни лишилось {time}!</b>\n{title}\n\n{missed}",
    "notify_end_missed": "\n\n❗ Пропустили атаки: {names}",
    "dm_remind_one": "⏰ <b>{name}</b>, у тебе лишилась {n} атака!",
    "dm_remind_many": "⏰ <b>{name}</b>, у тебе лишилось атак: {n}!",
    "dm_remind_body": "{title}\nВійна закінчиться через: <b>{time}</b>\n\n<i>Вимкнути особисті нагадування: /notify</i>",
    # --- CWL ---
    "cwl_header": "🏆 <b>Ліга військових кланів (ЛВК)</b> · сезон {season} · раунд {n}/{total}",
    "cwl_table_title": "📊 <b>Таблиця ЛВК</b> · сезон {season}",
    "cwl_table_note": "<i>Зірки враховують +10 за кожну перемогу у війні. Руйнування — сума за всі війни.</i>",
    # --- accounts ---
    "accounts_none": "У тебе ще немає прив'язаних акаунтів.\n\nПрив'язати: <code>/link #TAG</code>\nТег є в профілі гравця в грі, під ніком.",
    "accounts_title": "👤 <b>Твої акаунти</b>",
    "acc_not_in_war": "    немає в поточній війні",
    "acc_no_attacks": "    атак ще немає · лишилось {n}",
    "acc_left": "    лишилось атак: {n}",
    "acc_unverified_hint": "<i>▫️ — не підтверджено. Щоб довести, що акаунт твій: /link #TAG ТОКЕН (токен є в грі: Налаштування → Ще налаштування → API-токен).</i>",
    # --- help ---
    "help_group": (
        "<b>Clan Warden</b> стежить за клановими війнами та нагадує гравцям атакувати.\n\n"
        "<b>Війна</b>\n"
        "/war — поточна війна або раунд ЛВК\n"
        "/основа · /резерв — війна основи / резерву\n"
        "/missed — хто ще не атакував\n"
        "/cwl — раунд ЛВК · /cwltable — таблиця групи\n"
        "/stats — статистика гравців за останні війни (/stats cwl, /stats #TAG)\n\n"
        "<b>Акаунти</b>\n"
        "/link #TAG — прив'язати акаунт гри\n"
        "/unlink #TAG — відв'язати\n"
        "/me — мої акаунти та атаки\n"
        "/notify — особисті нагадування увімк./вимк.\n\n"
        "<b>Адміни групи</b>\n"
        "/setclan #TAG — підключити клан до групи\n"
        "/settopic — працювати лише в цій темі\n"
        "/settings — сповіщення та нагадування\n"
        "/setrules текст — правила клану, що показуються на початку війни\n"
        "/checklinks — учасники клану без прив'язаного акаунта\n"
        "/language — мова бота\n\n"
        "/menu — те саме, але кнопками"
    ),
    "help_private": (
        "👋 <b>Привіт! Я Clan Warden.</b>\n\n"
        "Я стежу за війнами Clash of Clans для твого клану: пишу в групу клану, коли починається війна, нагадую всім за кілька годин до кінця зі списком тих, хто ще не атакував, і публікую результати. Можу також нагадувати особисто.\n\n"
        "<b>Як почати:</b>\n"
        "1. Додай мене в групу свого клану.\n"
        "2. Адмін групи надсилає <code>/setclan #ТЕГ_КЛАНУ</code>.\n"
        "3. Кожен гравець надсилає <code>/link #ТЕГ_ГРАВЦЯ</code>, щоб я міг згадувати його в нагадуваннях.\n\n"
        "У приваті /war, /missed і /cwl використовують клан твого прив'язаного акаунта (або вкажи тег: <code>/war #TAG</code>).\n\n"
        "/help — усі команди · /language — змінити мову"
    ),
    "group_welcome": (
        "👋 Привіт усім! Я стежитиму за клановими війнами.\n\n"
        "<b>Адмін групи:</b> підключи клан командою <code>/setclan #ТЕГ_КЛАНУ</code>.\n"
        "Якщо в групі є теми, надішли /settopic у темі, де я маю працювати.\n\n"
        "<b>Гравці:</b> прив'яжіть акаунти командою <code>/link #ТЕГ</code>, щоб я міг нагадувати, коли лишаються атаки.\n\n"
        "Усі команди: /help"
    ),
    "menu_prompt": "Що показати?",
    "private_fallback": "Не знаю такої команди. Спробуй /menu або /help.",
    # --- settings ---
    "settings_title": "⚙️ <b>Налаштування групи</b>",
    "settings_clan": "Клан: {clan}",
    "settings_clan_none": "не підключено (/setclan)",
    "settings_where": "Де я працюю: {where}",
    "settings_topic": "тема #{id}",
    "settings_whole_chat": "весь чат",
    "opt_prep": "Знайдено суперника",
    "opt_start": "Початок війни",
    "opt_remind": "Нагадування за {h} год до кінця",
    "opt_end": "Результати війни",
    "opt_mentions": "Згадувати гравців у нагадуваннях",
    "settings_autodelete": "🧹 Автовидалення відповідей: {value}",
    "autodelete_off": "вимкнено",
    "autodelete_after": "через {n} хв",
    "settings_rules": "📌 Правила: {value}",
    "rules_set": "встановлено",
    "rules_none": "немає",
    "settings_language": "🌐 Мова: {value}",
    # --- buttons ---
    "btn_war": "⚔️ Війна",
    "btn_missed": "❗ Хто не атакував",
    "btn_cwl": "🏆 ЛВК",
    "btn_cwl_table": "📊 Таблиця ЛВК",
    "btn_me": "👤 Мої акаунти",
    "btn_stats": "📈 Статистика",
    "btn_settings": "⚙️ Налаштування",
    "btn_help": "❓ Допомога",
    "btn_refresh": "🔄 Оновити",
    "btn_menu": "« Меню",
    "btn_opt_remind": "Нагадування",
    "btn_remind_hours": "⏰ за {h} год",
    "btn_mentions": "Згадки гравців",
    "btn_autodelete": "🧹 Автовидалення: {value}",
    "btn_language": "🌐 Мова",
    "btn_unlink": "❌ {name} ({tag})",
    # --- errors ---
    "err_invalid_ip": "⚠️ Бот не може звернутися до API гри: ключ API не дозволяє IP цього сервера. Повідомте власника бота.",
    "err_private_log": "🔒 Журнал воєн клану приватний. Лідер або співлідер може відкрити його: Клан → Редагувати → Журнал воєн: Публічний.",
    "err_not_found": "🤷 Клан або гравця не знайдено. Перевір тег.",
    "err_maintenance": "🛠 Clash of Clans на технічному обслуговуванні. Спробуй пізніше.",
    "err_rate_limited": "🐢 Забагато запитів до API гри. Спробуй через хвилину.",
    "err_api": "😵 API гри не відповідає. Спробуй пізніше.",
    "err_bad_clan_tag": "Некоректний тег клану. Приклад: <code>/war #2PP</code>",
    "err_no_reserve": "До цієї групи не підключено резервний клан.",
    "err_no_clan": "До цієї групи ще не підключено клан. Адмін може зробити це командою: /setclan #TAG",
    "err_which_clan": "Не зрозуміло, який клан ти маєш на увазі. Прив'яжи акаунт (/link #TAG) або вкажи тег клану: <code>/war #TAG</code>",
    # --- views ---
    "not_in_war_long": "😴 Клан зараз не у війні. Щойно почнеться підготовка, він з'явиться тут.",
    "not_in_war": "😴 Клан зараз не у війні.",
    "not_in_cwl": "🏆 Клан зараз не бере участі в Лізі військових кланів.",
    "menu_outdated": "Це меню застаріло, надішли /menu",
    "loading": "Завантаження…",
    "settings_admins_only": "Змінювати налаштування можуть лише адміни групи",
    # --- linking ---
    "link_usage": (
        "Використання: <code>/link #TAG</code>\n"
        "Тег є в профілі гравця в грі, під ніком.\n\n"
        "Щоб довести, що акаунт твій: <code>/link #TAG ТОКЕН</code>. Токен є в грі: "
        "Налаштування → Ще налаштування → API-токен. Краще надішли токен мені в приват."
    ),
    "link_bad_tag": "Тег схожий на некоректний. У тегах використовуються лише символи 0289PYLQGRJCUV.",
    "player_not_found": "Гравця <code>{tag}</code> не знайдено.",
    "token_invalid": "❌ Токен не спрацював. Токени діють лише кілька хвилин — візьми новий у грі.",
    "link_taken": "<b>{name}</b> вже прив'язано до іншого користувача.\nЯкщо це твій акаунт, підтверди: <code>/link #TAG ТОКЕН</code> (в приваті).",
    "link_limit": "Можна прив'язати не більше {n} акаунтів.",
    "link_done": "🔗 <b>{name}</b> (TH{th}){clan} {status}.",
    "link_from_clan": " з клану {clan}",
    "link_status_verified": "прив'язано і ✅ підтверджено",
    "link_status_linked": "прив'язано",
    "link_dm_hint": "\n\nЩоб отримувати особисті нагадування, надішли мені /start у приваті.",
    "unlink_done": "🗑 <code>{tag}</code> відв'язано.",
    "unlink_not_yours": "Цей тег не прив'язаний до тебе.",
    "no_links": "У тебе немає прив'язаних акаунтів.",
    "unlink_choose": "Який акаунт відв'язати?",
    "not_your_account": "Це не твій акаунт",
    "unlinked_toast": "Відв'язано",
    "notify_on": "🔔 Особисті нагадування увімкнено. Напишу тобі, якщо до кінця війни в тебе ще лишаться атаки.",
    "notify_on_group_hint": "\nНе забудь надіслати мені /start у приваті — Telegram не дозволяє боту писати першим.",
    "notify_off": "🔕 Особисті нагадування вимкнено.",
    # --- admin ---
    "group_only": "Ця команда працює в групі клану.",
    "admins_only": "Цю команду можуть використовувати лише адміни групи.",
    "setclan_usage": "Використання: <code>/setclan #TAG_КЛАНУ</code>",
    "setclan_done": (
        "✅ Групу підключено до клану <b>{name}</b> <code>{tag}</code> ({members} учасників).\n\n"
        "Тут я публікуватиму початок війни, нагадування та результати. Налаштування: /settings\n"
        "Гравці — прив'язати акаунти: <code>/link #TAG</code>"
    ),
    "setclan_private_log": "\n\n⚠️ Журнал воєн клану приватний, тому я не бачу війн. Відкрий його в налаштуваннях клану.",
    "settopic_need_topic": "Надішли цю команду всередині теми, де бот має працювати.",
    "settopic_done": "✅ Відтепер я відповідатиму і публікуватиму сповіщення лише в цій темі.",
    "unsettopic_done": "✅ Тепер я працюю в усьому чаті.",
    "rules_cleared": "Правила очищено.\nВстанови нові: <code>/setrules Перша атака — дзеркало…</code> (можна кілька рядків)",
    "rules_too_long": "Занадто довго — максимум {n} символів.",
    "rules_saved": "✅ Правила збережено, покажу їх на початку війни:\n\n{rules}",
    "checklinks_need_clan": "Спочатку підключи клан: /setclan #TAG",
    "checklinks_title": "🔗 <b>Прив'язані акаунти в {clan}</b>",
    "checklinks_count": "Прив'язано: {linked} з {total}",
    "checklinks_missing": "\nНе прив'язано:",
    "checklinks_hint": "\nКожен може прив'язати себе сам: <code>/link #TAG</code>",
    "checklinks_all": "\n🎉 Усі учасники прив'язали свої акаунти.",
    # --- language ---
    "language_choose": "Обери мову бота:",
    "language_set": "✅ Мова: {name}",
    # --- stats ---
    "stats_title": "📈 <b>{clan}</b> · враховано воєн: {n}",
    "stats_title_cwl": "📈 <b>{clan}</b> · сезон ЛВК {season}",
    "stats_record": "Результат: <b>{wins}</b> перемог · {losses} поразок · {ties} нічиїх",
    "stats_legend": "<i>⭐ зірки · ★ за атаку в середньому · 💥 середнє руйнування · ❗ пропущено</i>",
    "stats_missed_title": "❗ <b>Пропущені атаки</b>",
    "stats_all_attacked": "🎉 Ніхто не пропустив атаку.",
    "stats_empty": "📈 Завершених воєн ще немає. Статистика збирається з моменту підключення бота до клану.",
    "stats_cwl_empty": "📈 Воєн ЛВК ще немає.",
    "stats_player_title": "📈 <b>{name}</b> <code>{tag}</code> · враховано воєн: {n}",
    "stats_player_totals": "⭐ {stars} · {avg} ★ за атаку · 💥 {destruction}% · 🔥 {triples} потрійних · ❗ {missed} пропущено",
    "stats_player_empty": "📈 Для <code>{tag}</code> ще немає записаних воєн.",
    "stats_vs": "проти {name}",
    "stats_attacks": "атак {used}/{allowed}",
    # --- bot command descriptions ---
    "cmd_menu": "Меню",
    "cmd_me": "Мої акаунти та атаки",
    "cmd_war": "Поточна війна",
    "cmd_missed": "Хто не атакував",
    "cmd_cwl": "Раунд ЛВК",
    "cmd_cwltable": "Таблиця ЛВК",
    "cmd_link": "Прив'язати акаунт: /link #TAG",
    "cmd_unlink": "Відв'язати акаунт",
    "cmd_notify": "Особисті нагадування увімк./вимк.",
    "cmd_settings": "Налаштування (адміни)",
    "cmd_language": "Мова",
    "cmd_stats": "Статистика гравців за останні війни",
    "cmd_help": "Допомога",
}
