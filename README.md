# YouTube → Anki 英文單字挖掘系統

**繁體中文** | [简体中文](README.zh-CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Platform](https://img.shields.io/badge/一鍵流程-macOS-lightgrey)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**貼一個 YouTube 網址，自動把影片字幕變成帶真人發音的 Anki 單字卡。**（完成一次性安裝後，日常使用就是一行指令）

![成品卡片示範](docs/card-demo.png)

*↑ 實際成品：例句標色目標字、Merriam-Webster 英英定義、繁中釋義、同反義字、從影片剪出的句子發音、可回看的時間戳連結——全部自動生成。*

<details>
<summary><b>🌐 English TL;DR</b> (for non-Chinese readers)</summary>

- **What it does**: Paste a YouTube URL → automatically mines Anki sentence cards from the video's English subtitles: target word, highlighted example sentence, Merriam-Webster definition, Chinese gloss, sentence audio clipped from the actual video, and a timestamped link back to the source.
- **Who it's for**: Chinese-speaking English learners who use Anki — the cards carry Chinese glosses, and the docs are written in Chinese.
- **Requirements**: macOS for the one-command flow (the Python pipeline itself has no OS-specific code but is untested elsewhere), Anki desktop + AnkiConnect, Python 3.10+, ffmpeg. Optional: free Merriam-Webster API keys for definitions/synonyms. Mobile review works via AnkiWeb sync (AnkiMobile on iOS is a paid app; AnkiDroid on Android is free).
- **Limitations**: word picking and sense selection are rule-based (frequency + heuristics, no LLM yet) — expect to prune a few off-target cards after each run. See the Roadmap for planned LLM-assisted disambiguation.

</details>

## ✨ 核心特色

- **一鍵全自動**：`./run.sh "YouTube網址"`，下載字幕影片 → 挑生字 → 製卡 → 同步 AnkiWeb 一次跑完
- **聰明挑字**：自動排除你 Anki 牌組裡已有的字，用詞頻鎖定「該學但還不會」的區間，只挑語境乾淨的例句
- **內容齊全**：權威字典定義、繁中釋義、同反義字、真人發音 mp3，不是裸字直翻
- **可手動精修**：也支援自己挑句子挑單字的手動模式

## 目錄

- [這是什麼？](#what-is-this)
- [你需要準備什麼](#prerequisites)
- [安裝](#install)
- [快速開始](#quick-start)
- [使用方式](#usage)
- [YouTube 擋下載時：PO Token Server](#po-token-server)
- [疑難排解](#troubleshooting)
- [已知限制](#known-limitations)
- [Roadmap / Future Work](#roadmap)
- [進階：架構與專案檔案](#advanced)
- [貢獻與回報問題](#contributing)
- [授權](#license)

---

<a id="what-is-this"></a>
## 這是什麼？

**[Anki](https://apps.ankiweb.net)** 是一款免費開源的記憶卡軟體，靠「間隔重複」演算法安排複習時機——快忘記的卡多出現、記熟的卡少出現，是語言學習圈公認最有效的背單字工具之一。桌面版免費，另有手機 App 可透過免費的 AnkiWeb 帳號跨裝置同步（iOS 版 AnkiMobile 需在 App Store 購買，詳情見該 App 說明；Android 版 AnkiDroid 免費）。

本專案則是一套餵料給 Anki 的 **sentence mining（句子挖掘）** 工具：與其背單字表，不如從你真正看的影片裡收集「含生字的完整句子」來學——有語境、有聲音、有畫面來源，記憶效果遠比孤立單字好。

挑字遵循 **i+1 原則**（輸入內容只比現有程度難一點點）：每張卡的例句**只鎖定一個目標生字**——排除你 Anki 牌組裡已有的字後，整句剛好只含一個落在學習頻率帶內的新字，語境負擔最小。

適合對象：用 Anki 背單字、常看英文 YouTube（需有英文 CC 字幕）、想把「看過的影片」變成「複習素材」的中文使用者。

> 在 macOS（Apple Silicon）上開發與測試。一鍵腳本 `run.sh` 依賴 macOS 指令（如 `open -a Anki`）；核心 Python 管線理論上跨平台，但未在 Windows/Linux 驗證。

---

<a id="prerequisites"></a>
## 你需要準備什麼

**必需**（缺一不可）：

| 項目 | 說明 |
|---|---|
| [Anki 桌面版](https://apps.ankiweb.net)（免費） | 製卡與同步的核心，執行期間需保持開啟 |
| AnkiConnect add-on（免費） | 讓腳本能對 Anki 送卡，安裝見下方 |
| Python 3.10+ | 執行管線 |
| Git（macOS 通常已內建） | 下載本專案；不想裝也可從 GitHub 頁面「Code → Download ZIP」取得 |
| ffmpeg（`brew install ffmpeg`） | 從影片切出句子音檔 |

**建議**（沒有也能跑，但卡片品質差很多）：

| 項目 | 說明 |
|---|---|
| [Merriam-Webster API 金鑰](https://dictionaryapi.com)（免費） | 英英定義與同反義字的來源；沒設定則這兩欄留空 |

**條件式**（遇到才需要）：

| 項目 | 說明 |
|---|---|
| PO Token Server | YouTube 擋下載時的解法，見[專門章節](#po-token-server) |
| 手機版 Anki | 想在手機複習才需要：iPhone 用 [AnkiMobile](https://apps.apple.com/app/ankimobile-flashcards/id373493387)（需在 App Store 購買，詳情見該 App 說明）、Android 用 [AnkiDroid](https://play.google.com/store/apps/details?id=com.ichi2.anki)（免費），透過免費的 AnkiWeb 帳號同步 |

---

<a id="install"></a>
## 安裝

### 1. 安裝 AnkiConnect

在 Anki 裡：`Tools → Add-ons → Get Add-ons`，貼上代碼 **`2055492159`**（這是 AnkiConnect 在 AnkiWeb 官方外掛商店的識別編號，可到[官方頁面](https://ankiweb.net/shared/info/2055492159)核對），重啟 Anki。

預設設定（監聽 `127.0.0.1:8765`）即可直接使用，不需改 Config。驗證：
```bash
curl localhost:8765 -X POST -d '{"action":"version","version":6}'
```
預期回應：`{"result": 6, "error": null}`

### 2. 安裝本專案

```bash
git clone https://github.com/NightLightTw/youtube-anki-mining.git
cd youtube-anki-mining
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 3. 建立 deck 與 note type（Anki 需開著）

```bash
.venv/bin/python setup_anki.py
```
會建立 deck `YouTube Mining` 與 note type `YT Mining EN`（11 欄位 + 模板 + CSS），可重複執行；重跑會自動為既有 note type 補上新欄位。

> 沒有 AnkiConnect 也想先拿到 note type？跑 `.venv/bin/python make_apkg.py` 產出 `YT_Mining_EN.apkg` 匯入即可——但注意這只是 note type 備援，**自動製卡本身仍需要 AnkiConnect**。

### 4.（建議）設定 Merriam-Webster 金鑰

到 <https://dictionaryapi.com> 註冊（免費非商用、每把 key 每日 1000 次），申請兩把 key：**Learner's Dictionary** 與 **Collegiate Thesaurus**。在專案根目錄建 `.env`（已被 `.gitignore` 排除，勿進版控）：

```
MW_LEARNERS_KEY=你的-learners-key
MW_THESAURUS_KEY=你的-thesaurus-key
```

有 MW 定義時，繁中釋義也會以英文定義當語境提示去翻譯，比裸字直翻準確。

---

<a id="quick-start"></a>
## 快速開始

> **執行前你該知道的資料流**——這個工具會：
> 1. **讀取**你本機 Anki 所有牌組的單字，用來排除已有的字（只讀不改，不會動你既有的卡片）
> 2. **下載**該影片的英文字幕與 360p 影片檔到專案的 `media/` 目錄
> 3. **送出**目標單字到 Merriam-Webster API（若有設金鑰）與 Google 翻譯非官方端點查定義與翻譯
> 4. 製卡完成後**自動同步** AnkiWeb（等同你手動按 Anki 的同步鈕；沒登入 AnkiWeb 的話會自動略過，不影響製卡）

```bash
./run.sh "https://youtu.be/xxxxxxxxxxx"
```

就這樣。腳本依序：檢查環境 → 確認/啟動 PO Token Server（若已安裝）→ 解析網址 → 確認 Anki/AnkiConnect → 下載字幕與影片 → 全自動挑字製卡 → 同步 AnkiWeb。

**跑完你會得到**：

- 預設最多 **20 張**新卡，放進 Anki 的 **`YouTube Mining`** 牌組
- 每張卡含：目標字、例句（生字標色）、繁中釋義、句子發音 mp3、影片時間戳連結；有設 MW 金鑰時再加上英英定義與同反義字（沒設則這兩欄留空，屬正常現象）
- 有登入 AnkiWeb 的話，卡片會同步上去（沒登入就略過，卡片仍在本機）；手機端開 Anki App 手動「同步」一次即可開始複習
- 任一步失敗會清楚指出中斷位置，已完成的下載/卡片不會遺失，修正後直接重跑同一指令即可

---

<a id="usage"></a>
## 使用方式

### 一鍵全自動（推薦）

```bash
./run.sh "https://youtu.be/xxxxxxxxxxx"
./run.sh "https://youtu.be/xxxxxxxxxxx" --max-cards 15   # 額外參數原封傳給 mine.py --auto
./run.sh "https://youtu.be/xxxxxxxxxxx" --with-image      # 附影片截圖（預設不留存）
```

### 自動挑字的邏輯

1. **已知字庫** — 從你現有 Anki 牌組撈所有單字（含已挖過的），這些不再做卡
2. **頻率過濾** — 用 `wordfreq` 的 Zipf 值，只留 `--min-zipf`（預設 2.5）到 `--max-zipf`（預設 4.2）之間的字：太常見＝已會、太罕見＝沒用
3. **i+1** — 只挑「整句剛好一個生字」的句子，確保語境好懂
4. 同一個字只留最短的一句；**進階字優先**（頻率帶內由難到易），取前 `--max-cards`（預設 20）個

```bash
# 先看會挑哪些字（不建卡）
.venv/bin/python mine.py --auto --dry-run -- "$ID"

# 確認後批次製卡
.venv/bin/python mine.py --auto --max-cards 15 --title "影片標題" -- "$ID"
```

> `$ID` 放最後、前面加 `--`：YouTube 影片 ID 偶爾以 `-` 開頭（如 `-JJ4OE0rZJo`），放在其他選項之前會被誤判成未知旗標而報錯；`--` 之後的內容一律當成位置參數。

調參方向：`--max-zipf` 調高 → 收更多較基礎的字；調低 → 只收進階字。`Word` 欄存原形（lemma），例句裡標色的是原始字形。

> 自動挑字品質不會比手動好——它靠頻率＋已知字庫猜，建完在 Anki 裡掃一遍、刪掉不要的即可。詳見「[已知限制](#known-limitations)」。

### 手動模式（自己挑句子/單字）

```bash
ID=iDG0rwm9GaQ   # 換成你的影片 ID

# 1) 下載英文字幕 + 低畫質影片（音檔來源）
.venv/bin/yt-dlp --write-subs --write-auto-subs --sub-lang 'en(?:-(?:orig|GB|UK|US|CA|AU|NZ|IE|IN|ZA|SG|PH|HK)(?:-[A-Za-z0-9]+)*)?' --sub-format srt --convert-subs srt \
  --skip-download -o "media/%(id)s.%(ext)s" "https://youtu.be/$ID"
# 若抓到的是 en-GB 等地區變體檔名，改名成 mine.py 預期的 .en.srt（run.sh 會自動做，這裡要手動）
[ -s "media/$ID.en.srt" ] || mv "$(ls "media/$ID".en*.srt | head -1)" "media/$ID.en.srt"
.venv/bin/yt-dlp -f "best[height<=360]" --merge-output-format mp4 \
  -o "media/%(id)s.%(ext)s" "https://youtu.be/$ID"

# 2) 列出候選句（索引 / 時間 / 字數）
.venv/bin/python mine.py --list -- "$ID"

# 3) 挑一句建卡
.venv/bin/python mine.py --index 28 --word indispensable \
  --collocation "be indispensable <b>to</b> sb/sth" \
  --title "影片標題" -- "$ID"
```

### 同步到手機

1. `run.sh` 跑完會自動把 Mac 端的卡推上 **AnkiWeb**（要先在 Anki 登入 AnkiWeb；沒登入就略過。手動模式則自己按 Anki 右上角「同步」）
2. 手機端（AnkiMobile / AnkiDroid）開 App **手動同步一次**，`YouTube Mining` 牌組就會出現
3. 同步是兩段式、非即時：每挖一批，兩端各同步一次。音檔為 mp3，行動端可直接播放

---

<a id="po-token-server"></a>
## YouTube 擋下載時：PO Token Server

**先直接跑跑看**——部分影片不裝這個也能下載。但 2026 年中起 YouTube 大幅收緊反爬蟲，`yt-dlp` 很常遇到：

- `Sign in to confirm you're not a bot`
- `Requested format is not available`（畫質清單只剩 storyboard 縮圖）

遇到以上錯誤，就需要裝一個本機的 **PO Token 提供者**（[bgutil-ytdlp-pot-provider](https://github.com/Brainicism/bgutil-ytdlp-pot-provider)）幫 yt-dlp 生成驗證 token。**裝好一次**之後 `run.sh` 每次執行都會自動偵測並啟動它，不需再手動管理。

<details>
<summary><b>安裝步驟（點開展開）</b></summary>

前置需求：Node.js ≥ 20、git。

```bash
# 1) 下載並編譯 server
cd ~
git clone --single-branch --branch 1.3.1 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git
cd bgutil-ytdlp-pot-provider/server/
npm ci
npx tsc

# 2) 裝 yt-dlp 端的 plugin（在本專案的 venv 裡）
cd /path/to/youtube-anki-mining
.venv/bin/pip install -U bgutil-ytdlp-pot-provider
```

裝完後，`run.sh` 的「確認 PO Token Server」步驟會自動偵測 `~/bgutil-ytdlp-pot-provider/server/build`：存在就自動啟動（監聽 `127.0.0.1:4416`）、已在跑就直接沿用；找不到就只印一行說明、不中斷腳本（沒有它多數影片也能下載；下載被 YouTube 擋下時才會提示你安裝）。

</details>

> 這是 yt-dlp 社群方案，不保證長期有效——YouTube 與反爬蟲工具是持續拉鋸的攻防。未來若失效，到 [yt-dlp GitHub issues](https://github.com/yt-dlp/yt-dlp/issues) 搜尋最新對策。

---

<a id="troubleshooting"></a>
## 疑難排解

| 症狀 | 原因 / 解法 |
|---|---|
| `curl localhost:8765` 無回應 | Anki 沒開，或 AnkiConnect 沒裝。執行期間 Anki 必須開著。 |
| `yt-dlp` 出現 `Sign in to confirm you're not a bot` 或 `Requested format is not available` | YouTube 反爬蟲收緊。裝 [PO Token Server](#po-token-server)。 |
| 影片下載 `HTTP Error 403` | YouTube 暫時擋特定 player client。`run.sh` 會自動改用 android client，整組最多試 3 輪（每輪隔 30 秒）。仍失敗就過幾分鐘再重跑同一指令（最後一行常是 `Requested format is not available`，只要前面有 403 就屬於這一類）。 |
| 找不到英文字幕檔 | 該影片沒有英文字幕（人工或自動皆無），無法製卡。腳本已能處理 `en-GB` 等地區變體標籤。 |
| 定義/同義字留空 | `.env` 沒設 Merriam-Webster 金鑰，或當日超過 1000 次額度。 |
| **繁中釋義整批留空**，畫面出現 `中文翻譯失敗：HTTP Error 429` | 中文靠的是 Google 翻譯網頁版的內部端點（非官方、沒有保證），Google 隨時可能收緊某個存取管道。**這通常與你的網路或 IP 無關**——換 VPN 多半沒用。管線內建了備援管道會自動輪替；若全部失效，可先照常建卡再手動補中文欄。 |
| 卡片跑進「預設」牌組 | 某些版本 AnkiConnect 的 `addNote` 忽略 `deckName`；`mine.py` 已用 `changeDeck` 處理。 |
| iPhone 上斷圖／斷音 | 媒體檔名大小寫不一致（iOS 區分大小寫）。`mine.py` 已把檔名一律小寫。 |
| 句子破碎/不完整 | 該影片只有自動字幕，品質有限；可換索引或用手動模式修句。 |
| 製卡中途失敗後，媒體庫多出沒被引用的音檔 | 音檔先上傳、note 後建立，中途失敗會留下孤兒媒體。無害；在 Anki `工具 → 檢查媒體` 可一鍵清除未使用的媒體檔。 |

---

<a id="known-limitations"></a>
## 已知限制

目前的挑字與釋義管線是**純規則式**（頻率統計 + 詞形還原 + 詞性啟發式），沒有語意理解能力，因此有幾類已知的天花板：

1. **詞義消歧不完美** — 一個字在字典常有多個詞條/義項，管線靠詞性猜測＋內容重疊評分挑義項，遇到歧義結構或字典缺少該詞性詞條時會選錯，卡片會顯示與句意不符的定義。
   管線挑不出依據時會**在卡片打上 tag**（卡面不變，複習時看不到），你可以在 Anki 搜尋列篩出來複查：
   - `tag:pos-uncertain` — 字典裡有多種詞性，但句子看不出是哪一種，只能用排第一的。整條定義的詞性都可能不對，**這類最值得優先看**。
   - `tag:sense-uncertain` — 詞性對了，但同一詞性下的幾個意思沒有一個對得上例句。噪音較多。
   - `tag:no-definition` — 字典查不到這個字，Definition 欄是空的。
   - `tag:definition-lookup-failed` — 查詢當下失敗了（網路、逾時、額度用盡），不是字典沒收。重跑同一支影片就會補上。
   注意**沒被標記不代表就是對的**：管線「有把握地選錯」的情況抓不到（實測樣本裡約每 3 個錯誤會漏掉 1 個）。
2. **詞形還原有錯漏** — `simplemma` 會把部分詞形變化還原壞，目前靠覆寫表逐字修補。
3. **字典收錄有缺口** — Merriam-Webster 學習者字典查不到部分現代口語/慣用義（如 *dupe*=仿冒品、*chill*=放鬆的），英式拼法需備援轉換，少數字完全沒有詞條（實測牌組裡約 3%，多是 *influencer*、*microbiome*、*binge-watch* 這類較新的詞）。
   衍生詞（*humbly*、*vulnerability* 這類）字典是掛在母詞底下、不給獨立定義的，管線會改用母詞的定義並標明來源，例如「adverb（humble 的衍生詞）…」——這種情況下定義文字描述的是母詞，讀的時候要自己轉換。
   母詞定義套過去會讀錯的兩種情況會直接留空（打 `no-definition`）而不勉強套用：母詞是動詞、衍生詞不是（*enjoy* 的「to take pleasure in」掛在 *enjoyable* 上不成句），以及指人的衍生詞（*psychotherapist* 會拿到 *psychotherapy* 的「用談話治療心理疾病」，那是療法不是人）。
   英式／異體拼法（*axe*、*grey*、*colour*、*plough*）在 MW 這本美式辭典裡 headword 對不上，或只對到一個沒有釋義的同名轉指詞條，先前都讓定義留空。管線會改用 MW 自己標的 `cxs`（「chiefly British spelling of gray」）與 `meta.stems` 找到本體，且只在同一份已取得的回應裡找，不多打 API。這條路徑刻意收得很窄——只認「查詢字 = headword 加上 e／s／es」，因為 `meta.stems` 比看起來寬鬆得多（*influence* 的 stems 收了 *influencer*、*multi-* 的 stems 收了所有 multi 開頭的字），放寬會讓 *influencer* 拿到動詞 *influence* 的定義。
4. **繁中釋義偶爾對不上英文定義** — Google 翻譯即使有英文定義當語境提示，仍可能給出字面直翻或語域錯誤的翻譯。
5. **自動字幕品質限制** — 口吃斷詞、連字號黏字、拼寫數字已有過濾器擋掉常見型態，但無法窮舉；完全沒有標點的自動字幕無法斷句，目前不支援。
6. **人工字幕影片的音檔切點可能不準** — 見下一節。

實務緩解：建卡後在 Anki 掃一遍，刪掉或修正不對的卡；上面那兩個 tag 可以當作優先檢查的名單。

### 交給 AI agent 代跑

作者自己就是這樣用的：在這個資料夾開 [Claude Code](https://claude.com/claude-code) 或 [Codex](https://github.com/openai/codex) 這類能執行指令的 agent，貼一支 YouTube 網址，它會跑管線、逐張卡對照字典全部義項檢查、用 whisper 驗證音檔、同步 AnkiWeb，最後回報改了什麼。流程寫在 [`AGENTS.md`](AGENTS.md) 與 [`.claude/skills/youtube-anki-audit/SKILL.md`](.claude/skills/youtube-anki-audit/SKILL.md)，檢查清單見[逐卡稽核](docs/card-audit.md)。

- 一般的 ChatGPT 或 Claude 網頁聊天**不適合**：它們碰不到你電腦上的檔案，也不能執行 `run.sh` 或連線本機的 AnkiConnect。
- 音檔驗證要自備 whisper 環境，沒有的話 agent 會跳過那一步並說明。
- 每支影片要逐張比對、轉寫音檔，花的時間與 token 不少。
- 手冊要求 agent 刪卡前先問你、自己寫的定義要標註，但這是指示，不是程式強制的保證。
- 不同模型的抓錯能力不同，不能當成一定正確，仍建議自己在 Anki 掃一遍。

### 音檔可能漏掉句首的幾個字

如果某張卡的音檔聽起來像從半句開始，多半是這個原因。

管線要知道「這句話在影片的第幾秒到第幾秒」才能切音檔。YouTube 自動聽打的字幕會附每個字的精確時間，直接用就很準；但**頻道自己上傳的人工字幕沒有逐字時間**，只能拿整段字幕的時間去推算。上字幕的人若習慣性地晚標幾格，整支影片的切點就跟著偏，音檔開頭就會少掉一兩個字。

實測四支 BBC podcast，句首偏移的中位數從 −0.12 秒（安全）到 +0.24 秒（會漏字）都有，**同一個頻道的不同節目差異就很大**。

自動字幕影片的切點準得多，但**不是完全免疫**：管線原本會在算出時間後再做一次「靜音吸附」（把邊界對齊到最近的停頓），實測那一步反而會把已經夠準的邊界推移零點幾秒，正好是一到三個字的長度。現在有逐字時間的句子已改為跳過這一步；如果你的素材反而變糟，可以退回舊行為：

```bash
python mine.py VIDEO_ID --auto --legacy-snap
```

遇到時可以：

- **換一句**——同一個字通常在影片裡出現不只一次，用 `--list` 找別的索引重做
- **用手動模式微調**——`mine.py --index N --word WORD` 自己挑句子
- 如果偏移**很大**（幾秒等級，整份字幕明顯錯位），可以先用 [ffsubsync](https://github.com/smacke/ffsubsync) 之類的字幕同步工具修好 SRT 再製卡。但要注意它是為「秒」等級的錯位設計的，實測對本專案這種零點幾秒的偏移**反而會改壞**，不要拿來處理細微偏移

> 這個現象調查過一輪，結論是目前沒有划算的自動解法：現成的字幕同步工具解析度不夠，強制對齊類的工具（torchaudio、WhisperX、NeMo）準確但都要裝 PyTorch。細節與量測數據見 [issue #1](https://github.com/NightLightTw/youtube-anki-mining/issues/1)；`tools/asr_timing.py` 是給進階使用者的選用工具（需自備 whisper 環境）。

---

<a id="roadmap"></a>
## 🗺 Roadmap / Future Work

### LLM 輔助挑字與釋義修正

上述限制多數本質上是**語意問題**，規則式管線再怎麼修補都有天花板；接一個 LLM 進管線可以系統性解決：

- **詞義消歧**：把整句 + 字典候選義項丟給 LLM 挑最符合句意的一個
- **挑字品質**：讓 LLM 判斷候選字在該句中是否值得學
- **釋義補洞**：字典查無時，讓 LLM 直接產生該句境下的英英定義 + 繁中釋義
- **中譯校對**：讓 LLM 核對翻譯結果與英文定義是否一致，不一致時重寫

實作上會設計成**選用層**（如 `--llm-assist` 旗標 + API 金鑰），沒設定時退回現行純規則管線，維持零額外成本可用。此流程目前由作者以 AI 協作方式人工執行（跑完管線後逐卡審查修正），已驗證有效，待內建進 `mine.py`。

### 互動逐句挖（asbplayer + Yomitan）

**未實作、未驗證**的另一條路線：邊看影片邊用 Yomitan 查詞、asbplayer 即時截取句子/音檔做卡，取代批次全自動模式。優點是即時互動、可自選定義來源；缺點是需裝瀏覽器擴充、逐句手動操作。`add_cors.py` 已寫好備用，其餘設定未實測；有興趣的人可參考 [`youtube-anki-mining-spec.md`](youtube-anki-mining-spec.md)。

---

<a id="advanced"></a>
## 進階：架構與專案檔案

<details>
<summary><b>管線架構（點開展開）</b></summary>

```
Python 管線 (yt-dlp + ffmpeg) → AnkiConnect(:8765) → Anki 桌面 → AnkiWeb → 手機 Anki App
```

- **句子重建** — YouTube 自動字幕是重疊的滾動片段，`mine.py` 串成完整句並回推起訖時間；有逐字時間戳（json3）時切點更精準
- **音檔／截圖** — ffmpeg 依句子時間切 mp3（行動端相容）＋取中點該幀截圖（選用）
- **定義 / 同反義字** — Merriam-Webster Learner's（學習者導向定義）與 Collegiate Thesaurus，需金鑰；沒金鑰則留空
- **中文釋義** — Google 翻譯（非官方端點，原生繁體 zh-TW；有 MW 英文定義時當語境提示）
- **送卡** — `storeMediaFile` + `addNote`，再 `changeDeck` 歸位

</details>

<details>
<summary><b>專案檔案導覽（點開展開）</b></summary>

| 檔案 | 用途 |
|---|---|
| `run.sh` | 一鍵流程：環境檢查 → PO Token Server → 下載 → 製卡 → 同步 |
| `anki.py` | AnkiConnect 呼叫工具 + note type 定義（欄位/模板/CSS 的單一事實來源） |
| `setup_anki.py` | 建立/更新 deck 與 note type（idempotent） |
| `mine.py` | 自動管線：字幕 → 句子重建 → ffmpeg → 送卡（含 `--auto` 全自動挑字）|
| `autopick.py` | 全自動挑字：已知字庫擷取 + 頻率過濾 + i+1 選字 |
| `sync_monkeytype.py` | 選配整合：把卡片單字庫與例句庫寫進相鄰的 monkeytype 打字練習專案，並改寫其短句白名單。**預設關閉**——需在 `.env` 加 `SYNC_MONKEYTYPE=1` 且相鄰目錄 `../monkeytype` 存在，`run.sh` 才會執行它（因為會修改另一個專案的檔案，不該是隱含副作用） |
| `make_apkg.py` | 產出 `YT_Mining_EN.apkg`（note type 備援） |
| `add_cors.py` | 把瀏覽器擴充 origin 加進 AnkiConnect CORS 白名單（asbplayer 路線用） |
| `tests/` | pytest 回歸測試：案例來自實際處理影片時修過的坑（挑字過濾、詞形覆寫、拼法備援、字幕句子重建），CI 每次提交都會跑 |
| `tools/bench_cut.py` | 量測音檔切點誤差的工具（開發用）。拿有逐字時間戳的影片當標準答案，量出「只能靠推算」那條路徑的誤差，用來驗證參數調整有沒有效 |
| `tools/asr_timing.py` | 選用：用本機語音辨識產生逐字時間戳，給人工字幕影片用。需自備 whisper 環境，一般使用者不需要 |
| `scripts/gen_readme_zh_cn.py` | 從繁體 README 自動生成簡體版（OpenCC tw2sp），CI 強制兩版同步 |
| `docs/` | 開發文件：[開發指南](docs/development.md)、[技術雷區](docs/pitfalls.md)、[逐卡稽核](docs/card-audit.md)，以及 README 用到的圖 |
| `youtube-anki-mining-spec.md` | 原始設計規格 |

</details>

---

<a id="contributing"></a>
## 貢獻與回報問題

歡迎開 [Issue](https://github.com/NightLightTw/youtube-anki-mining/issues) 回報問題或提出想法。回報下載類問題時請附上：影片網址、錯誤訊息全文、`yt-dlp` 版本。

想改程式的話，先看[開發指南](docs/development.md)：怎麼跑測試、改 README 後要做什麼，以及已知的技術雷區。

請理解：本工具依賴 YouTube（非官方存取）與第三方 API，上游隨時可能變動，不保證能立即修復所有失效情況。

<a id="license"></a>
## 授權

[MIT](LICENSE)
