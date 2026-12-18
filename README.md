# hope-studio-autodm
Someone comments a keyword (DXY, FVG, CANDLE...) on one of our reels -> within about 5 to 15 minutes they get the free guide by DM
and a public reply "Sent! Check your DMs". Keywords live in the reels repo: explainer/guides/keywords.json.

Secrets: ENC_KEY (from `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`),
TOKEN_XAU, TOKEN_XAUHI (and TOKEN_DT, TOKEN_DTHI, TOKEN_WD, TOKEN_WDHI, TOKEN_MS when those pages join).
Variable PAGES = comma list of pages to run (default xau,xauhi). Tokens refresh themselves every 5 days.
Test: Actions > auto dm > Run workflow > dry_run 1.
