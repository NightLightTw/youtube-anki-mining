---
name: youtube-anki-audit
description: Runs the youtube-anki-mining pipeline on a YouTube URL, then audits every generated Anki card (definition sense, Chinese gloss, synonyms, example sentence, audio clip) and syncs. Use when the user pastes a YouTube link, or asks to mine, audit, check or fix cards. 使用者貼 YouTube 網址、或要求製卡、稽核、修卡時使用。
compatibility: Requires Anki desktop with AnkiConnect, Python 3.10+, ffmpeg, a Merriam-Webster key in .env (optional but recommended). A whisper environment is optional but needed to verify audio.
---

# 貼網址 → 製卡 → 逐卡稽核

管線對話類影片約一半的卡有缺陷，所以建完卡要逐張檢查。完整檢查清單在 `docs/card-audit.md`，已知雷區在 `docs/pitfalls.md`，這裡只放流程。

## 1. 跑管線

```bash
./run.sh "<網址>"
```

記下 log 裡的影片 ID 與「已用 json3 逐字時間戳校正 X/Y 句」。比例很低，或影片是中文語音、字幕是改寫版，整支都可能不能用，先告知使用者再繼續。

## 2. 取出這支影片的卡

AnkiConnect 用音檔檔名找：`findNotes` 查 `SentenceAudio:*ytm_<小寫影片ID>_*`，再 `notesInfo` 取欄位。查詢裡的 `_` 是單字元萬用字元，所以取回後要確認每張卡的音檔檔名真的以 `ytm_<小寫影片ID>_` 開頭，不是的剔除。

## 3. 逐張檢查

每張卡對照 Merriam-Webster 的**全部**義項（`mine._mw_get("learners", mine.MW_LEARNERS_KEY, 字)`），判斷例句用哪個意思。四類缺陷，細節與例子見 `docs/card-audit.md`：

- 同義字來自別的義項（最常見）：清空 Synonyms 欄。
- 定義選錯義項、或以 `: such as` 結尾：改選正確義項。
- 中文是字面直翻：改成符合句意的說法。
- 例句有 um、uh、重複字、拼壞的人名：修掉，**保留目標字的 `<b>…</b>`**。

字典真的沒有這個義項時才自己寫定義，並在回報裡標明。補上定義後移除 `no-definition` tag；`sense-uncertain`、`pos-uncertain` 修好後保留。

殘字、人名、還原錯誤的字不適合留，**先問使用者**再刪。

## 4. 驗證音檔

1. 用 whisper（small，有疑問再用 medium 複查）逐段轉寫，與例句比對。whisper 自己也會錯，專有名詞以字幕為準。
2. 音量：`ffmpeg -nostats -f mp3 -i <檔> -af ebur128 -f null -`，看 `I:`。作者經驗值是多數片段落在 −17 LUFS 上下，−14 到 −21 視為可接受。太大聲用 `loudnorm=I=-17:TP=-1.5:LRA=11` 重新正規化。
3. 結尾多字或少字時裁短或重切，方法見 `docs/card-audit.md` 的「重切音檔」。換音檔要先備份舊檔到不會被清掉的地方。

沒有 whisper 環境就跳過第 1 點，回報時明說音檔只量了音量、沒聽內容。

## 5. 收尾

1. 若 `.env` 有 `RECORD_HISTORY=1`：`.venv/bin/python history.py finalize <影片ID>`。
2. `.venv/bin/python anki.py sync`。不要直接 `invoke("sync")`，它一送出就回傳，同步還在背景跑。
3. 回報，表格放最前面：建幾張、刪幾張、改幾張、各自改了什麼。再列自己寫的定義，以及不確定的地方（例如人名拼法、聽不清的字）。
