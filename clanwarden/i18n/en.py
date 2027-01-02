# ruff: noqa: E501
"""English strings (default language)."""

STRINGS: dict[str, str] = {
    "language_name": "🇬🇧 English",
    # --- war states and results ---
    "state_preparation": "🛡 Preparation day",
    "state_in_war": "⚔️ Battle day",
    "state_ended": "🏁 War ended",
    "state_not_in_war": "😴 Not in war",
    "result_win": "🏆 Victory!",
    "result_lose": "💀 Defeat",
    "result_tie": "🤝 Draw",
    # --- durations ---
    "dur_hm": "{h}h {m}m",
    "dur_h": "{h}h",
    "dur_m": "{m}m",
    # --- war summary ---
    "kind_war": "War",
    "kind_cwl": "CWL",
    "until_start": "⏳ Battle day starts in: <b>{time}</b>",
    "until_end": "⏳ War ends in: <b>{time}</b>",
    "war_stars": "⭐ Stars",
    "war_destruction": "💥 Destruction",
    "col_clan": "Clan",
    "col_opponent": "Opponent",
    "col_left": "Left",
    "col_missed": "Missed",
    "col_date": "Date",
    "score_attacks": "🗡 Attacks",
    "clan_attacks_left": "Attacks left in the clan: <b>{n}</b>",
    "member_left": " — {n} left",
    "all_attacked": "🎉 All attacks used!",
    "missed_title": "❗ Haven't attacked yet:",
    "missed_title_ended": "❗ Missed their attacks:",
    "missed_unlinked": "<i>Without a linked account: {n}. How to link: /info</i>",
    "prep_no_attacks": "It's preparation day — attacks aren't open yet.",
    # --- notifications ---
    "notify_prep": "🔎 <b>Opponent found!</b>\n{title}\n{timing}\n\nTime to check your war base and Clan Castle troops.",
    "notify_start": "🔥 <b>The war has started!</b>\n{title}\n{timing}",
    "notify_rules": "\n\n📌 <b>Clan rules:</b>\n{rules}",
    "notify_remind": "⏰ <b>{time} left in the war!</b>\n{title}\n\n{missed}",
    "notify_end_missed": "\n\n❗ Missed their attacks: {names}",
    "dm_remind_one": "⏰ <b>{name}</b>, you still have {n} attack!",
    "dm_remind_many": "⏰ <b>{name}</b>, you still have {n} attacks!",
    "dm_remind_body": "{title}\nWar ends in: <b>{time}</b>\n\n<i>Turn off personal reminders: /notify</i>",
    # --- CWL ---
    "cwl_header": "🏆 <b>CWL</b> · season {season} · round {n}/{total}",
    "cwl_table_title": "📊 <b>CWL standings</b> · season {season}",
    "cwl_table_note": "<i>Stars include +10 for each war win. Destruction is the total over all wars.</i>",
    # --- accounts ---
    "accounts_none": "I don't know your account yet.\n\nSend me your in-game tag in private chat, or write here: <code>/link #TAG</code>\nThe tag is in your profile, under your name.",
    "accounts_title": "👤 <b>Your accounts</b>",
    "acc_left": "attack left",
    "acc_missed": "attack missed",
    "acc_prep": "preparation day",
    "acc_none": "not in the current war",
    "acc_once": "one attack in CWL",
    "acc_unknown": "the game didn't answer, try later",
    "acc_unverified_hint": "<i>✅ — verified account, ▫️ — regular. Reminders work for both.</i>",
    # --- help ---
    "help_group": (
        "❓ <b>How to use the bot</b>\n"
        "\n"
        "The easiest way is /menu: everything is on buttons.\n"
        "\n"
        "🔔 <b>To get reminders about your attacks</b>\n"
        "1. Open the bot in private chat and press Start.\n"
        "2. Send your in-game tag (it's under your name in the profile).\n"
        "Done!\n"
        "\n"
        "⚔️ <b>Commands</b>\n"
        "/war — current war; buttons under the answer switch between main and reserve\n"
        "/missed — who hasn't attacked yet\n"
        "/me — my attacks\n"
        "/stats — player stats\n"
        "/warlog — results of past wars\n"
        "/lvk — CWL round, /lvktab — CWL standings\n"
        "/notify — turn personal reminders off or on\n"
        "<code>/timezone Toronto</code> — your time zone for personal reminders\n"
        "/language — bot language\n"
        "\n"
        "Use the Main and Reserve buttons under an answer to switch clans.\n"
        "\n"
        "🤖 <b>The bot posts to the group itself</b> when an opponent is found, the war starts, it's time to finish attacks, and the war ends. No attack reminders from 22:00 to 08:00 Kyiv time.\n"
        "\n"
        "🔧 <b>Admins</b>\n"
        "/settings — settings on buttons\n"
        "<code>/setrules text</code> — clan rules shown when a war starts\n"
        "/checklinks — who hasn't linked an account (reserve clan: <code>/checklinks rezerv</code>)\n"
        "<code>/kick name reason</code> — remember a kicked player, /kicked — the list\n"
        "\n"
        "<i>This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy: www.supercell.com/fan-content-policy</i>"
    ),
    "help_private": (
        "👋 <b>Hi! I'm Clan Warden, I watch your clan's wars.</b>\n"
        "\n"
        "Send me your in-game tag, e.g. <code>#2PP</code>, and I'll remind you if you forget to attack. The tag is in your profile, under your name.\n"
        "\n"
        "Several accounts, even in different clans? Send each tag as a separate message.\n"
        "\n"
        "Use the buttons below to see the war. Turn reminders off: /notify"
    ),
    "group_welcome": (
        "👋 Hi everyone! I'll keep an eye on your clan wars.\n\n"
        "<b>Group admin:</b> connect your clan with <code>/setclan #CLAN_TAG</code>.\n"
        "If this group has topics, send /settopic in the topic I should use.\n\n"
        "<b>Players:</b> link your accounts with <code>/link #TAG</code> so I can ping you when you have attacks left.\n\n"
        "All commands: /info"
    ),
    "menu_prompt": "What would you like to see? Tap a button 👇",
    "private_fallback": "I didn't get that 🤔 Tap /menu or send your in-game tag, e.g. <code>#2PP</code>.",
    # --- settings ---
    "settings_title": "⚙️ <b>Group settings</b>",
    "settings_clan": "Clan: {clan}",
    "settings_clan_none": "not connected (/setclan)",
    "settings_where": "Where I work: {where}",
    "settings_topic": "topic #{id}",
    "settings_whole_chat": "the whole chat",
    "opt_prep": "Opponent found",
    "opt_start": "War start",
    "opt_remind": "Reminder {h}h before the end",
    "opt_end": "War results",
    "opt_mentions": "Mention players in reminders",
    "settings_autodelete": "🧹 Auto-delete replies: {value}",
    "autodelete_off": "off",
    "autodelete_after": "after {n} min",
    "settings_rules": "📌 Rules: {value}",
    "rules_set": "set",
    "rules_none": "none",
    "settings_language": "🌐 Language: {value}",
    # --- buttons ---
    "btn_war": "⚔️ War",
    "btn_missed": "❗ Who hasn't attacked",
    "btn_cwl": "🏆 CWL",
    "btn_cwl_table": "📊 CWL standings",
    "btn_me": "👤 My attacks",
    "btn_stats": "📈 Stats",
    "btn_settings": "⚙️ Settings",
    "btn_help": "❓ How to use",
    "btn_refresh": "🔄 Refresh",
    "btn_menu": "« Menu",
    "btn_opt_remind": "Reminder",
    "btn_remind_hours": "⏰ {h}h before",
    "btn_mentions": "Player mentions",
    "btn_autodelete": "🧹 Auto-delete: {value}",
    "btn_language": "🌐 Language",
    "btn_unlink": "❌ {name} ({tag})",
    # --- errors ---
    "err_telegram": "⚠️ Telegram didn't accept this reply. Try again or send the command in the chat.",
    "err_invalid_ip": "⚠️ The bot can't reach the game API: its API key doesn't allow this server's IP. Please tell the bot owner.",
    "err_private_log": "🔒 The clan's war log is private. A leader or co-leader can make it public: Clan → Edit → War log: Public.",
    "err_not_found": "🤷 Clan or player not found. Please check the tag.",
    "err_maintenance": "🛠 Clash of Clans is under maintenance. Please try again later.",
    "err_rate_limited": "🐢 Too many requests to the game API. Please try again in a minute.",
    "err_api": "😵 The game API isn't responding. Please try again later.",
    "err_bad_clan_tag": "I didn't get which clan. Add <code>osnova</code> or <code>rezerv</code> after the command, or open /menu",
    "err_no_reserve": "No reserve clan is connected to this group. An admin can add one in the setup.",
    "err_no_clan": "No clan is connected to this group yet. An admin can do it: /setclan #TAG",
    "err_which_clan": "I don't know which clan to show. Send me your in-game tag, e.g. <code>#2PP</code>.",
    # --- views ---
    "not_in_war_long": "😴 The clan isn't in a war right now. As soon as matchmaking or preparation starts, it'll show up here.",
    "not_in_war": "😴 The clan isn't in a war right now.",
    "not_in_cwl": "🏆 The clan isn't in CWL right now.",
    "menu_outdated": "This menu is outdated, send /menu",
    "loading": "Loading…",
    "settings_admins_only": "Only group admins can change settings",
    # --- linking ---
    "link_usage": "Send the command together with your tag:\n<code>/link #TAG</code>\n\nThe tag is in your profile, under your name. In private chat the tag alone is enough.",
    "link_bad_tag": "That doesn't look like a tag. Open your in-game profile, tap the tag under your name, copy it and send it to me.",
    "player_not_found": "Player <code>{tag}</code> not found.",
    "token_invalid": "❌ That token didn't work. Tokens expire after a few minutes — grab a new one in the game.",
    "link_taken": "<b>{name}</b> is already linked by someone else.\nIf it's your account, send me the tag and the API token in private chat:\n<code>#TAG TOKEN</code>\nThe token is in the game: Settings → More Settings → API Token.",
    "link_limit": "You can link at most {n} accounts.",
    "link_done": "🔗 <b>{name}</b> (TH{th}){clan} {status}.",
    "link_from_clan": " from {clan}",
    "link_status_verified": "linked and ✅ verified",
    "link_status_linked": "linked",
    "link_dm_hint": "\n\n🔔 One step left: open me in private chat and press Start, so I can remind you personally.",
    "unlink_done": "🗑 <code>{tag}</code> unlinked.",
    "unlink_not_yours": "That tag isn't linked to you.",
    "no_links": "You don't have any linked accounts.",
    "unlink_choose": "Which account do you want to unlink?",
    "not_your_account": "That's not your account",
    "unlinked_toast": "Unlinked",
    "notify_on": "🔔 Personal reminders are on. I'll message you if you have attacks left near the end of a war.",
    "notify_off": "🔕 Personal reminders are off. Turn them back on: /notify",
    # --- admin ---
    "group_only": "This command works in the clan group.",
    "admins_only": "Only group admins can use this command.",
    "setclan_usage": "Usage: <code>/setclan #CLAN_TAG</code>",
    "setclan_done": (
        "✅ This group is now connected to <b>{name}</b> <code>{tag}</code> ({members} members).\n\n"
        "I'll post war start, reminders and results here. Configure: /settings\n"
        "Players — link your accounts: <code>/link #TAG</code>"
    ),
    "setclan_private_log": "\n\n⚠️ The clan's war log is private, so I can't see wars. Make it public in the clan settings.",
    "settopic_need_topic": "Send this command inside the topic where the bot should work.",
    "settopic_done": "✅ From now on I'll reply and post notifications only in this topic.",
    "unsettopic_done": "✅ I'll work in the whole chat now.",
    "rules_cleared": "Rules cleared.\nSet them: <code>/setrules First attack — mirror…</code> (multiple lines are fine)",
    "rules_too_long": "Too long — {n} characters max.",
    "rules_saved": "✅ Rules saved, I'll show them when a war starts:\n\n{rules}",
    "checklinks_need_clan": "Connect a clan first: /setclan #TAG",
    "checklinks_title": "🔗 <b>Linked accounts in {clan}</b>",
    "checklinks_count": "Linked: {linked} of {total}",
    "checklinks_missing": "\nNot linked:",
    "checklinks_hint": "\nEveryone can link themselves: <code>/link #TAG</code>",
    "checklinks_all": "\n🎉 Every member has linked their account.",
    # --- language ---
    "language_choose": "Choose the bot language:",
    "language_set": "✅ Language: {name}",
    # --- stats ---
    "stats_title": "📈 <b>{clan}</b> · wars counted: {n}",
    "stats_title_last": "📈 <b>{clan}</b> vs <b>{opponent}</b> · {date}",
    "stats_title_cwl": "📈 <b>{clan}</b> · CWL season {season}",
    "stats_record": "Record: <b>{wins}W</b> · {losses}L · {ties}D",
    "stats_legend": "Total stars · average destruction",
    "stats_legend_target": "№ is the place on the war map, → is the number of the attacked opponent",
    "stats_col_attack": "Attack {n}",
    "stats_col_total": "All attacks",
    "stats_col_player": "Player",
    "stats_perfect": "🏆 <b>Perfect, every attack 3⭐: {n}</b>",
    "stats_uphill": "💪 Attacked 3+ places up, 2⭐ or more: {n}",
    "stats_great": "🔥 Great attacks, 3⭐: {n}",
    "stats_cleanup": "🧹 Cleaned up after others: {n}",
    "stats_weak": "📚 Needs practice, 2⭐ below 70%: {n}",
    "stats_awful": "💀 Awful attacks, 0–1⭐: {n}",
    "stats_missed_title": "❗ Missed attacks in recent wars: {n}",
    "stats_missed_legend": "🟢 ⚪ 🟡 🟠 🔴 from the first miss to a candidate for removal<br>−1, −2 attacks missed · ✅ all attacks made · dot: did not take part",
    "stats_more": "More players: {n}",
    "stats_all_attacked": "🎉 Nobody missed an attack.",
    "stats_empty": "📈 No finished wars recorded yet: stats appear after the first war I see to the end. Results of older wars: /warlog",
    "stats_cwl_empty": "📈 No CWL wars recorded yet.",
    "stats_player_title": "📈 <b>{name}</b> <code>{tag}</code> · wars counted: {n}",
    "stats_player_totals": "⭐ {stars} · 💥 {destruction}% · 🔥 {triples} triples · ❗ {missed} missed",
    "stats_player_empty": "📈 No recorded wars for <code>{tag}</code> yet.",
    "stats_vs": "vs {name}",
    # --- bot command descriptions ---
    "cmd_menu": "Everything on buttons",
    "cmd_me": "My attacks",
    "cmd_missed": "Who hasn't attacked yet",
    "cmd_link": "Link your account",
    "cmd_notify": "Personal reminders: off / on",
    "cmd_stats": "Player stats",
    "cmd_info": "How to use",
    "warlog_title": "📜 <b>{clan}</b> · last wars: {n}",
    "warlog_empty": "📜 No past wars.",
    "warlog_note": "<i>Who attacked how: /stats</i>",
    # --- two clans, simpler player flow ---
    "clan_main": "🏰 <b>MAIN CLAN</b>",
    "clan_reserve": "🛡 <b>RESERVE CLAN</b>",
    "btn_main": "🏰 Main",
    "btn_reserve": "🛡 Reserve",
    "btn_stats_1": "⚔️ Last war",
    "btn_stats_10": "📊 10 wars",
    "btn_warlog": "📜 Past wars",
    "link_ready": "\n\n🔔 Done! I'll remind you personally if you have attacks left near the end of a war.",
    "notify_need_start": "First open me in private chat and press Start: Telegram won't let a bot message you first. Reminders will turn on by themselves.",
    "notify_need_link": "\n\nI don't know your account yet. Send me your in-game tag in private chat, e.g. <code>#2PP</code>.",
    "err_bad_player_tag": "I didn't get that. Examples:\n<code>/stats</code> — main clan\n<code>/stats rezerv</code> — reserve clan\n<code>/stats 10</code> — the last 10 wars\n<code>/stats #TAG</code> — one player",
    "cmd_war": "War: main and reserve clans",
    "backup_caption": "💾 Bot database backup, {date}. Keep this file: players' links can be restored from it. Don't forward it, it contains players' Telegram IDs.",
    "timezone_set": "✅ Your time zone: <b>{zone}</b>, it's {time} for you now.\nNo personal reminders from 22:00 to 08:00 your time. The group stays on Kyiv time.",
    "timezone_current": "🕒 Your time zone: <b>{zone}</b>, it's {time} now.\nChange it: <code>/timezone Toronto</code>",
    "timezone_unknown": "I don't know that city. Send the nearest big city in English, for example <code>/timezone Toronto</code> or <code>/timezone Warsaw</code>.",
    # --- kicked players ---
    "kicked_in_war": "⛔ <b>Kicked before, now in this war:</b> {names}",
    "kicked_next_round": "⛔ <b>Kicked before, now in the next CWL round:</b> {names}",
    "kick_usage": "⛔ <b>Remember a kicked player</b>\n<code>/kick name reason</code> or <code>/kick #TAG reason</code>\n\nThe list is only for those who attack badly or skip attacks. I will ask about them myself when they leave the clan.\n\nThe reason is optional. If the player comes back and gets into a war, I will mark them ⛔ on preparation day.\nList: /kicked\n\nThere may be buttons below with players who skipped attacks.",
    "kick_choose": "Who exactly?",
    "kick_unknown": "I couldn't find that player. Send a part of the name or the tag: <code>/kick #TAG reason</code>",
    "kick_done": "⛔ Remembered: <b>{name}</b>. If they get into a war, I will mark them on preparation day.\nI don't kick anybody in the game itself, clan leaders do.\nList: /kicked",
    "kick_no_reason": "Add or change the reason: <code>/kick {tag} reason</code>",
    "kicked_title": "⛔ <b>Kicked players: {n}</b>",
    "kicked_hint": "The ↩️ button removes a player from the list. Find someone: <code>/kicked name</code>",
    "kicked_not_found": "Nobody like that on the list. The whole list: /kicked",
    "kicked_empty": "⛔ Nobody is on the list. Add a player: /kick",
    "left_question": "🚪 <b>{name}</b> is no longer in the clan.\nLast wars: {reason}.\n\nPut them on the blacklist? If they come back and get into a war, I will mark them ⛔. Admins decide.",
    "left_missed": "missed attacks: {n}",
    "left_weak": "0–1⭐ attacks: {n}",
    "left_added": "⛔ Blacklisted: <b>{name}</b>\nReason: {reason}\nList: /kicked",
    "left_skipped": "👌 <b>{name}</b> stays off the blacklist.",
    "btn_left_add": "⛔ Add",
    "btn_left_skip": "No",
    "col_reason": "Reason",
}
