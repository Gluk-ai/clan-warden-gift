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
    "cwl_table_incomplete": "⚠️ Incomplete: wars not loaded: {n}. Places may change, try again later.",
    # --- accounts ---
    # --- help ---
    "admin_help": (
        "🔧 <b>Admins</b>\n"
        "/settings — settings on buttons\n"
        "/health — why the bot is silent: checks the clan and the game API\n"
        "/kick — add a player to the blacklist (it explains how)\n"
        "/kicked — the blacklist\n"
        "<code>/unlink #TAG</code> — undo somebody's mistaken link\n"
        "<code>/setrules text</code> — clan rules shown when a war starts\n"
        "<code>/setclan #TAG</code> — connect a clan\n"
        "/settopic — post only in this topic, /unsettopic — in the whole group\n"
        "\n"
    ),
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
        "⚔️ <b>War</b>\n"
        "/war — current war\n"
        "/missed — who hasn't attacked yet\n"
        "/raid — who has attacks left in the Capital raids\n"
        "/targets — which bases are not at 3⭐ yet\n"
        "/rules — clan rules\n"
        "\n"
        "🏆 <b>CWL</b>\n"
        "/lvk — current round\n"
        "/lvktab — group standings\n"
        "\n"
        "📈 <b>Stats</b>\n"
        "/stats — the last war or 10 wars\n"
        "/warlog — results of past wars\n"
        "\n"
        "Buttons under an answer switch between the main and reserve clans.\n"
        "\n"
        "👤 <b>Your settings</b>\n"
        "/checklinks — who has linked an account and who hasn't\n"
        "<code>/link #TAG</code> — link an account\n"
        "/unlink — your accounts, unlink\n"
        "/notify — personal reminders: off or on\n"
        "/timezone — your time zone, if you are not in Ukraine\n"
        "/language — bot language\n"
        "\n"
        "🤖 <b>The bot posts to the group itself</b> when:\n"
        "• an opponent is found\n"
        "• the war starts\n"
        "• it's time to finish attacks (except 22:00–08:00 Kyiv time)\n"
        "• the war ends\n"
        "\n"
        "{admin_help}"
        "<i>This material is unofficial and is not endorsed by Supercell. For more information see Supercell's Fan Content Policy: www.supercell.com/fan-content-policy</i>"
    ),
    "cmd_language": "Language",
    "guest_denied": "Only group or clan members can open the menu. Send your player tag in private.",
    "guest_help": "👋 Welcome to Clan Warden!\n\nCopied your player tag from the group table? Paste it here and send it.\n\nNot in the group? Open your in-game profile, copy the player tag under your name and send it here. Include the #. No /link command needed.\n\nNo token required.\n/link · /unlink · /language · /timezone · /info",
    "help_private": "👋 Welcome to Clan Warden!\n\nCopied your player tag from the group table? Paste it here and send it.\n\nNot in the group? Open your in-game profile, copy the player tag under your name and send it here. Include the #. No /link command needed.\n\nMultiple accounts? Send each tag separately.",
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
    "btn_stats": "📈 Stats",
    "btn_links": "🔗 Linked accounts",
    "btn_settings": "⚙️ Settings",
    "btn_rules": "📌 Rules",
    "btn_help": "❓ How to use",
    "btn_refresh": "🔄 Refresh",
    "btn_menu": "« Menu",
    "btn_opt_remind": "Reminder",
    "btn_remind_hours": "⏰ {h}h before",
    "btn_mentions": "Player mentions",
    "opt_delete_commands": "🧹 Delete commands",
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
    "link_group_usage": "🔗 <b>Link your account</b>\n\n1. Open /checklinks in the group and tap your tag in the table to copy it.\n2. Tap the bot’s name → Message or use the button below.\n3. Tap Start in private if shown.\n4. Paste and send the tag. No /link command needed.",
    "link_usage": "Copied your player tag from the group table? Paste it here and send it.\n\nNot in the group? Open your in-game profile, copy the player tag under your name and send it here. Include the #. No /link command needed.",
    "link_bad_tag": "That doesn't look like a tag. Open your in-game profile, tap the tag under your name, copy it and send it to me.",
    "player_not_found": "Player <code>{tag}</code> not found.",
    "token_invalid": "❌ That token didn't work. Tokens expire after a few minutes — grab a new one in the game.",
    "member_tag_hint": "Members can also copy their tag from /checklinks.",
    "link_taken": "<b>{name}</b> is already linked by someone else.\nIf it's your account, confirm it: send me the tag and the token in private chat, separated by a space.\n<code>#TAG TOKEN</code>\n\n<b>Tag:</b> in your player profile under your name. The Supercell ID tag won't work.\n<b>Token:</b> in the game open Settings → More Settings, scroll down to the API token and copy it. It works for a few minutes.",
    "link_limit": "You can link at most {n} accounts.",
    "link_done": "🔗 <b>{name}</b> (TH{th}){clan} {status}.",
    "link_from_clan": " from {clan}",
    "link_status_verified": "linked and ✅ verified",
    "link_status_linked": "linked",
    "link_dm_hint": "\n\n🔔 One step left: open me in private chat and press Start, so I can remind you personally.",
    "unlink_done": "🗑 <code>{tag}</code> unlinked.",
    "unlink_not_yours": "That tag isn't linked to you. An admin can remove somebody else's link in the clan's group, unless it was verified with a token.",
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
    "rules_empty": "📌 No rules yet. A group admin can add them: <code>/setrules text</code>",
    "btn_message_bot": "💬 Message the bot",
    "btn_private": "🔔 Remind me personally",
    "start_linked": "✅ All set! I'll remind you about attacks: <b>{names}</b>\n\nHave another account? Send me its tag. Turn reminders off: /notify",
    "rules_usage": "Change: <code>/setrules new text</code> (multiple lines are fine)\nClear: <code>/setrules -</code>",
    "rules_cleared": "Rules cleared.\nAdd new ones: <code>/setrules text</code>",
    "rules_too_long": "Too long — {n} characters max.",
    "rules_saved": "✅ Rules saved, I'll show them when a war starts:\n\n{rules}",
    "checklinks_title": "🔗 <b>Linked accounts · {clan}</b>",
    "checklinks_count": "✅ linked: {linked} · ❌ not linked: {missing}",
    "checklinks_hint": "Tap your tag in the table, paste it here and send it.",
    "checklinks_group": "1. Tap your tag in the table to copy it.<br>2. Tap “💬 Message the bot” below.<br>3. Tap Start in private if shown.<br>4. Paste and send your tag.",
    "col_tag": "Tag",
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
    "cmd_rules": "Clan rules",
    "cmd_missed": "Who hasn't attacked yet",
    "cmd_link": "Link your account",
    "cmd_notify": "Personal reminders: off / on",
    "cmd_stats": "Player stats",
    "cmd_info": "How to use",
    "cmd_lvk": "Current CWL round",
    "cmd_lvktab": "CWL standings",
    "cmd_warlog": "Past wars",
    "cmd_timezone": "Your time zone for reminders",
    "cmd_unlink": "Unlink an account",
    "cmd_kick": "Blacklist a player",
    "cmd_kicked": "Blacklist",
    "cmd_checklinks": "Who has linked an account and who hasn't",
    "cmd_settings": "Group settings",
    "warlog_title": "📜 <b>{clan}</b> · last wars: {n}",
    "warlog_empty": "📜 No past wars.",
    "warlog_note": "<i>Who attacked how: the “📈 Stats” button in the menu</i>",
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
    "timezone_set": "✅ Your time: <b>{zone}</b>, it's {time} now ({kyiv}).\nNo personal reminders from 22:00 to 08:00 your time. The group stays on Kyiv time.",
    "timezone_current": "🕒 Your time: <b>{zone}</b>, it's {time} now ({kyiv}).\n\nNo personal reminders from 22:00 to 08:00 your time. The group stays on Kyiv time.\n\nChoose where you live. The number is the difference from Kyiv in hours. Not on the list? Send a big city: <code>/timezone Tokyo</code>",
    "timezone_unknown": "I don't know that city. Use a button or send the nearest big city: <code>/timezone Tokyo</code>",
    "timezone_saved": "✅ {zone}\nIt's {time} for you now ({kyiv})",
    "tz_same": "same as Kyiv",
    "tz_difference": "{n} h from Kyiv",
    "btn_timezone": "🕒 Time zone",
    "tz_kyiv": "🇺🇦 Kyiv",
    "tz_europe": "🇪🇺 Europe: Warsaw, Prague, Berlin",
    "tz_london": "🇬🇧 London",
    "tz_toronto": "🇨🇦 Toronto, New York",
    "tz_chicago": "🇺🇸 Chicago",
    "tz_edmonton": "🇨🇦 Calgary, Edmonton",
    "tz_vancouver": "🇨🇦 Vancouver",
    "tz_los_angeles": "🇺🇸 Los Angeles",
    # --- kicked players ---
    "kicked_in_war": "⛔ <b>Kicked before, now in this war:</b> {names}",
    "kicked_next_round": "⛔ <b>Kicked before, now in the next CWL round:</b> {names}",
    "kick_usage": "⛔ <b>Remember a kicked player</b>\nWrite the player's name and why they were kicked, for example:\n<code>/kick Bob skips attacks</code>\nA tag works instead of a name: <code>/kick #2PP skips attacks</code>\n\nThe list is only for those who attack badly or skip attacks. I will ask about them myself when they leave the clan.\n\nThe reason is optional. If the player comes back and gets into a war, I will mark them ⛔ on preparation day.\nList: /kicked\n\nThere may be buttons below with players who skipped attacks.",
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
    "war_lost": "❓ The war result is unknown so far.\n{title}\n\nI didn't see how it ended, and the game doesn't show it now. Nobody gets missed attacks for it. If the result turns up, I will add the war to the stats.",
    "kicked_is_back": "⛔ <b>{name}</b> from the blacklist is back in the clan.\nListed since {date}.{reason}\n\nIf that's agreed, an admin can take them off the list with the button.",
    "kicked_reason": "\nReason: {reason}",
    "roll_rights": "Give the bot permission to delete group messages before starting roll call.",
    "roll_button": "✅ I’m here",
    "roll_prompt": "Tap once to be counted in the group check. This does not link a game account.",
    "roll_done": "You’re on the list.",
    "manual_unknown": "❓ Ask for a nickname, no Telegram ID · {n}",
    "manual_similar": "🟡 Name match, no Telegram ID · {n}",
    "hint_usage": "Send /auditadd in private followed by name | nickname on a new line. Remove with /auditdrop 3.",
    "hint_added": "Entries added: {n}. Run /audit in the group.",
    "hint_removed": "Entry removed.",
    "hint_confirm": "Merge records? Tap only confirmed matches. No game account is linked. Undo with /auditdrop and the entry number.",
    "hint_merged": "Merged. Run /audit again.",
    "hint_stale": "Outdated check. Run /audit again.",
    "btn_audit": "🔍 Check group",
    "audit_count": "People checked: {n}<br>Group size including bots: {total}",
    "audit_errors": "Telegram errors: {errors}",
    "audit_partial": "Partial list. Some members may not be visible to the bot.",
    "audit_missing": "⚠️ Tags outside the clans · {n}",
    "audit_unknown": "❓ Ask for a nickname · {n}",
    "audit_similar": "🟡 Name match only · {n}",
    "audit_linked": "✅ Matched by tag · {n}",
    "audit_label": "Label",
    "audit_sent": "Report sent privately to the admin.",
    "audit_dm": "Could not send report. Press Start in private and retry from group settings.",
    "audit_admin": "Check that the bot is a group administrator.",
    "btn_health": "🩺 Check",
    "health_title": "🩺 <b>Bot check</b>",
    "health_log_open": "✅ The war log is public",
    "health_links": "🔗 Linked: {linked} of {total}, personal reminders reach: {dm}",
    "health_polled": "🔄 Last successful update: {time} ago",
    "health_not_polled": "🔄 No successful update since the start yet. Wait a few minutes and check again.",
    "btn_targets": "🎯 Targets",
    "targets_title": "🎯 <b>Bases still open: {n}</b>",
    "targets_none": "🎉 Every enemy base is already at 3⭐!",
    "col_townhall": "TH",
    "col_taken": "Taken",
    "targets_hint": "The list is a few minutes behind. Check the war map in the game before attacking.",
    "cmd_targets": "Which bases are not at 3⭐ yet",
    "btn_raid": "🏰 Capital raids",
    "cmd_raid": "Capital raids: who has attacks left",
    "opt_raid": "Capital raid reminder",
    "raid_title": "🏰 <b>Capital raids</b> · {clan}",
    "raid_until": "⏳ Raids end in: <b>{time}</b>",
    "raid_over": "No raids right now. The last weekend:",
    "raid_looted": "💰 Gold looted: <b>{n}</b>",
    "raid_left_title": "❗ Attacks left:",
    "raid_hint": "5 attacks, and a sixth for finishing a district. Players who have already raided in another clan can't attack here.",
    "raid_none": "🏰 This clan hasn't raided the Capital yet.",
    "raid_remind": "🏰 <b>Capital raids end in {time}!</b>\n{clan}\n\n❗ Attacks left:\n{names}",
    "col_attacks": "Attacks",
    "col_looted": "Gold",
}
