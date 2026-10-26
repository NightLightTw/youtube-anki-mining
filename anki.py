"""AnkiConnect 共用小工具：invoke() 呼叫 + 常數定義。"""
import json
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ANKI_URL = "http://127.0.0.1:8765"
DECK_NAME = "YouTube Mining"
MODEL_NAME = "YT Mining EN"

FIELDS = [
    "Word", "Sentence", "Definition", "Chinese", "Collocation", "Synonyms",
    "SentenceAudio", "WordAudio", "Image", "Source", "URL",
]

FRONT = """<div class="sentence">{{Sentence}}</div>
<div class="audio">{{SentenceAudio}}</div>"""

BACK = """{{FrontSide}}
<hr id=answer>
<div class="word">{{Word}}</div>
{{#Chinese}}<div class="zh">{{Chinese}}</div>{{/Chinese}}
<div class="definition">{{Definition}}</div>
{{#Collocation}}<div class="colloc">\U0001f517 {{Collocation}}</div>{{/Collocation}}
{{#Synonyms}}<div class="syn">{{Synonyms}}</div>{{/Synonyms}}
<div class="word-audio">{{WordAudio}}</div>
{{#Image}}<div class="image">{{Image}}</div>{{/Image}}
<div class="source">{{Source}} · {{URL}}</div>"""

CSS = """.card {
  font-family: -apple-system, "Helvetica Neue", sans-serif;
  font-size: 20px;
  text-align: center;
  color: #1a1a1a;
  background: #fafafa;
}
.sentence { font-size: 22px; line-height: 1.6; margin: 16px 0; }
.sentence b, .target { color: #2962ff; font-weight: 700; }
/* 視覺階層：字(大) → 中文(中,主錨點) → 英定義(小灰) → 同義字(更小淡) */
.word { font-size: 28px; font-weight: 700; margin-top: 12px; }
.zh { font-size: 21px; color: #1a1a1a; margin: 6px 0 12px; }
.definition { font-size: 15px; color: #888; margin: 6px 0; line-height: 1.45; }
.colloc { font-size: 15px; color: #00796b; margin: 6px 0; }
.syn { font-size: 13px; color: #9575cd; margin: 6px 0; line-height: 1.5; }
.syn .ant { color: #e57373; }
.image img { max-width: 62%; border-radius: 8px; margin: 12px 0; }
.source { font-size: 12px; color: #bbb; margin-top: 14px; }
hr#answer { border: none; border-top: 1px solid #ddd; margin: 14px 0; }
@media (prefers-color-scheme: dark) {
  .card { color: #e0e0e0; background: #1e1e1e; }
  .zh { color: #f0f0f0; }
  .definition { color: #999; }
}"""


def invoke(action, **params):
    payload = json.dumps({"action": action, "version": 6, "params": params}).encode()
    req = urllib.request.Request(ANKI_URL, payload)
    try:
        raw = urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.URLError as ex:
        raise RuntimeError(
            f"連不上 AnkiConnect ({ANKI_URL})：請先開啟 Anki 桌面並確認已安裝 "
            f"AnkiConnect add-on。原始錯誤：{ex}"
        ) from None
    try:
        resp = json.loads(raw)
    except json.JSONDecodeError as ex:
        raise RuntimeError(f"AnkiConnect 回應非 JSON（{action}）：{raw[:200]!r}") from ex
    if not isinstance(resp, dict) or "result" not in resp:
        raise RuntimeError(f"AnkiConnect 回應格式異常（{action}）：{resp!r}")
    if resp.get("error") is not None:
        raise RuntimeError(f"AnkiConnect 錯誤（{action}）：{resp['error']}")
    return resp["result"]


# 背景同步含媒體上傳，遇到「要上傳還是下載整個牌組」的對話框也會一直等使用者，
# 所以上限放寬；逾時只代表這裡不再等，背景同步仍會繼續
SYNC_TIMEOUT = 600
_BUSY_MESSAGE = "Collection lifecycle operation is active"


NOTICE_AFTER = 30


MAX_COPY_BYTES = 300 * 1024 * 1024       # 超過就不讀：只為了兩個數字，不值得複製一個巨大的檔案


def sync_times_ms():
    """(最後修改時間, 上次同步時間)，毫秒；任何原因讀不到都回傳 None。

    AnkiConnect 不會告訴我們背景同步成不成功，所以改看 Anki 自己記的兩個時間。
    Anki 開著時資料庫被鎖住，所以複製一份來讀，不動原檔；資料庫在媒體資料夾的上一層，
    用 AnkiConnect 問出來，不寫死 profile 名稱與路徑。

    注意：資料庫與 WAL 是先後兩次複製，不保證是同一個瞬間的快照，讀到的可能是舊的值。
    所以呼叫端只能拿它當作「上次同步時間似乎往前走了」的證據（舊的值不太可能讓時間變新），
    不能拿它斷定「沒有待同步的變更」。"""
    try:
        col = Path(invoke("getMediaDirPath")).parent / "collection.anki2"
        wal = col.with_name(col.name + "-wal")
        # 這只是複製前的預估：讀取當下 WAL 還可能繼續長大，所以不是嚴格的上限
        size = col.stat().st_size + (wal.stat().st_size if wal.exists() else 0)
        if size > MAX_COPY_BYTES:
            return None
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / col.name
            shutil.copy2(col, copy)
            if wal.exists():
                shutil.copy2(wal, copy.with_name(copy.name + "-wal"))
            db = sqlite3.connect(copy.as_uri() + "?mode=ro", uri=True)       # as_uri 會處理特殊字元
            try:
                mod, ls = db.execute("select mod, ls from col").fetchone()
                return int(mod), int(ls)
            finally:
                db.close()
    except Exception:                                  # noqa: BLE001
        return None


def sync(timeout=SYNC_TIMEOUT, poll=0.5, notice_after=NOTICE_AFTER, on_notice=None):
    """觸發 AnkiWeb 同步，等它結束才回傳。

    新版 AnkiConnect 的 sync 一送出就回傳（實測 0.06 秒），同步在背景進行，
    期間任何碰到牌組的呼叫都會被拒並回 "Collection lifecycle operation is active"。
    直接接著跑 sync_monkeytype.py 就是這樣失敗的。舊版是跑完才回傳，這裡第一次輪詢就會成功。

    只等得到「同步結束」，等不到同步成功與否：舊版 API 不回報背景同步的結果。
    """
    invoke("sync")
    started = time.monotonic()
    deadline = started + timeout
    noticed = False
    while True:
        try:
            invoke("deckNames")
            return
        except RuntimeError as ex:
            if _BUSY_MESSAGE not in str(ex):
                raise
        if on_notice and not noticed and time.monotonic() - started >= notice_after:
            noticed = True                  # 等很久才提醒一次，正常很快結束的人完全看不到
            on_notice()
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"AnkiWeb 同步超過 {timeout} 秒還沒結束，請看 Anki 視窗是否在等你選擇或卡住")
        time.sleep(poll)


SYNCED_MESSAGE = "✓ 卡片應該已同步到 AnkiWeb（Anki 記錄的上次同步時間已更新；音檔結果無法確認）"
NOTHING_TO_SYNC_MESSAGE = "（Anki 記錄顯示沒有新的變更需要同步；無法確認這次同步的結果）"
UNVERIFIED_MESSAGE = "✓ 已送出 AnkiWeb 同步（無法確認結果；若手機沒看到新卡，請在 Anki 按一次同步）"
NOT_SYNCED_MESSAGE = ("⚠️ 同步可能沒有成功：讀到的記錄顯示本機有變更，但沒有看到上次同步時間更新（卡片已做完不受影響）。\n"
                      "   請看 Anki 視窗有沒有錯誤訊息（例如要求確認信箱），處理後再按一次「同步」")


def sync_message(timeout=SYNC_TIMEOUT, on_notice=None, checks=5, wait=1.0):
    """給 run.sh 用：回傳 (結束碼, 訊息)。

    - 沒登入 AnkiWeb（只用桌面版）不是出錯，也不該被叫去「按同步」——他們根本沒有帳號。
    - 外掛不會告訴我們背景同步成不成功，所以同步前後各看一次 Anki 記的時間（sync_times_ms）：
        同步前有待同步的變更（最後修改時間 > 上次同步時間），同步後看到「上次同步時間」往前走了，
        才說「應該已同步」。同步前本來就沒有變更時，兩個時間不管成功失敗都不會變，所以只說「不需要同步」，
        不說成功。讀不到時退回「已送出」，不亂說成功或失敗。
    - 音檔是同步的另一個階段，從這兩個時間看不出來，訊息裡明說。

    已知的限制（做法本身的，不是漏洞）：兩次讀取都是複製出來的資料庫，不保證是同一瞬間的快照，
    也分不出「這次的同步」和「使用者／Anki 自己剛好在同一段時間觸發的同步」。所以所有訊息都只
    陳述我們看到的證據（「應該」「記錄顯示」），不宣稱確認；要百分之百確定，看 Anki 視窗或手機。"""
    before = sync_times_ms()
    try:
        sync(timeout=timeout, on_notice=on_notice)
    except RuntimeError as ex:
        # 只認外掛在「沒設定帳號」時的那一句；其他跟驗證有關的失敗（例如帳密過期）要當成失敗回報
        if "sync: auth not configured" in str(ex):
            return 0, "（未登入 AnkiWeb，略過同步；卡片已保存在本機）"
        return 1, f"⚠️ AnkiWeb 同步沒有確認完成（卡片已做完不受影響）：{ex}\n   請在 Anki 按右上角「同步」確認"
    if before is None:
        return 0, UNVERIFIED_MESSAGE
    modified, synced = before
    if modified <= synced:
        return 0, NOTHING_TO_SYNC_MESSAGE
    for i in range(checks):                            # 資料庫的更新可能晚一點點，多看幾次
        after = sync_times_ms()
        if after is None:
            return 0, UNVERIFIED_MESSAGE
        if after[1] > synced:
            return 0, SYNCED_MESSAGE
        if i < checks - 1:
            time.sleep(wait)
    return 1, NOT_SYNCED_MESSAGE


def _notice():
    print("  同步還沒結束…若 Anki 跳出「上傳或下載」的選擇視窗，需要你選一個，同步才會繼續。",
          flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["sync"]:
        sys.exit("用法：python anki.py sync")
    code, message = sync_message(on_notice=_notice)
    print(message, file=sys.stderr if code else sys.stdout)
    sys.exit(code)
