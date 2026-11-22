# AGENTS.md

YouTube 字幕轉 Anki 句子卡的命令列工具。給 AI agent（Claude Code、Codex 等）看的專案說明，人類使用者請看 [README](README.md)。

## 常用指令

```bash
./run.sh "<YouTube 網址>"                 # 下載、建卡、同步 AnkiWeb，一次做完（macOS）
.venv/bin/python -m pytest -q             # 測試，不需要 Anki、MW 金鑰或網路
.venv/bin/python anki.py sync             # 同步 AnkiWeb，會等背景同步結束
```

- Python 一律用 `.venv/bin/python`。需要 Merriam-Webster 金鑰時，先 `set -a; . ./.env; set +a`。
- 執行期間 Anki 要開著，且裝了 AnkiConnect（`localhost:8765`）。

## 使用者貼來 YouTube 網址時

照 [.claude/skills/youtube-anki-audit/SKILL.md](.claude/skills/youtube-anki-audit/SKILL.md) 的流程：跑管線，再逐卡稽核。

## 邊界

- **刪卡前先問使用者**，列出要刪的字與理由。
- 自己寫的定義（字典查不到的）要在回報裡明講。
- `.env`（API 金鑰）與 `history/`（使用者的卡片內容）不進版控。
- 不要直接改 `README.zh-CN.md`，它是從 `README.md` 轉出來的，做法見 [開發指南](docs/development.md)。
- 改程式前先讀 [技術雷區](docs/pitfalls.md)，很多看似多餘的程式碼是為了繞過已知問題。

## 做完的標準

- 改程式：全部測試通過，新規則的測試在暫時拿掉那段判斷時會失敗。
- 稽核卡片：以 Anki 裡實際的卡片與音檔為準，不以管線的輸出為準。沒驗證的項目要說沒驗證。
