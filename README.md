# CityHunt 導師面板 (Streamlit)

Leader panel for Game 4 (CityHunt). Leaders pick their group, tap the current spot,
tap **👁 到達！揭曉任務** to reveal the task, then **✔ 完成並確認** to unlock the next spot.
All leaders share one server, so progress is the same on every phone (tap 🔄 重新整理).

## Files
| File | Purpose |
|---|---|
| `app.py` | The app |
| `spots.json` | Default 10 locations + tasks (edit and commit to change the defaults) |
| `images/` | Optional permanent photos, e.g. `images/loc1.jpg` |
| `requirements.txt` | Python packages |
| `.streamlit/config.toml` | Theme and upload size |
| `.streamlit/secrets.toml.example` | Template for the setup-mode password |

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy (GitHub + Streamlit Community Cloud)
1. Create a GitHub repo and upload everything in this folder (keep the `.streamlit` folder).
2. Go to https://share.streamlit.io, sign in with GitHub, click **Create app**.
3. Pick the repo, branch `main`, main file `app.py`. Under **Advanced settings** choose Python 3.12.
4. In **Secrets**, paste: `admin_password = "your-password"`.
5. Deploy and send the app URL to the leaders.

## Photos
- Quick: upload in 設定模式. Stored in `data/state.json` on the server (see warning below).
- Permanent: put files in `images/` and set `"photo": "images/loc1.jpg"` (and `"wide"`) in `spots.json`, then commit.

## Important: storage on Streamlit Cloud
`data/state.json` lives on the server's disk. It is lost when the app restarts, redeploys,
or sleeps after inactivity. Before the game:
- Open the app a few minutes early so it is awake.
- After setup, use **匯出 JSON** to keep a backup; use **匯入 JSON** if data disappears.
- For anything that must survive, put it in `spots.json` / `images/` in GitHub.
