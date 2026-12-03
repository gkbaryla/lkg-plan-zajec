# LKG – automatyczny plan zajęć

Codziennie (czas polski):
- **06:00** – plakat z rozkładówką całego dnia + opis z linkami
- **1 h przed** każdą sesją – przypomnienie (grafika + 1 link)
- **5 min przed** – „startujemy” (grafika + 1 link)

Dni bez zajęć – nic nie jest wysyłane.

## Zmiana grafiku
Edytuj `schedule.json`:
- `weekly` – stały plan tygodnia (godziny PL),
- `overrides` – wyjątki na konkretny dzień, np.
  `"2026-12-24": []` (brak zajęć) albo `"2026-12-10": [["19:00","gold"]]`.

## Ustawienia (Settings → Secrets and variables → Actions)
- Secret `TELEGRAM_BOT_TOKEN` – token bota z @BotFather
- Variable `TELEGRAM_CHAT_ID` = `-1003962638772`
- Variable `TELEGRAM_THREAD_ID` = `7` (temat 🗓️ GRAFIK ZAJĘĆ)

Bot musi być adminem grupy LKG ACADEMY z prawem wysyłania wiadomości.

## Test ręczny
Actions → „LKG plan zajęć” → Run workflow → wpisz datę (np. 2026-12-06).
