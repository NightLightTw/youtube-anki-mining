"""anki.sync() 的回歸測試：新版 AnkiConnect 的 sync 送出就回傳，要等背景同步結束。"""
import pathlib
import urllib.error

import pytest

import anki

BUSY = "AnkiConnect 錯誤（deckNames）：Collection lifecycle operation is active."


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(anki.time, "monotonic", fake.monotonic)
    monkeypatch.setattr(anki.time, "sleep", fake.sleep)
    return fake


MAX_POLLS = 100


def _fake_invoke(monkeypatch, busy_polls, poll_error=BUSY):
    """sync 之後的前 busy_polls 次 deckNames 回忙碌錯誤，之後成功。

    輪詢超過 MAX_POLLS 次直接判失敗：拿掉逾時判斷時，測試要立刻失敗而不是空轉。
    """
    calls = []

    def fake(action, **params):
        calls.append(action)
        if action == "sync":
            return None
        assert action == "deckNames"
        polls = len(calls) - 1
        assert polls <= MAX_POLLS, "輪詢沒有在逾時後停下"
        if polls <= busy_polls:
            raise RuntimeError(poll_error)
        return ["YouTube Mining"]

    monkeypatch.setattr(anki, "invoke", fake)
    return calls


def test_waits_until_background_sync_finishes(monkeypatch, clock):
    calls = _fake_invoke(monkeypatch, busy_polls=3)
    anki.sync(poll=0.5)
    assert calls == ["sync"] + ["deckNames"] * 4
    assert clock.sleeps == [0.5, 0.5, 0.5]


def test_returns_at_once_when_sync_already_finished(monkeypatch, clock):
    # 舊版 AnkiConnect 跑完同步才回傳，第一次輪詢就成功
    calls = _fake_invoke(monkeypatch, busy_polls=0)
    anki.sync()
    assert calls == ["sync", "deckNames"]
    assert clock.sleeps == []


def test_other_errors_are_not_mistaken_for_busy(monkeypatch, clock):
    _fake_invoke(monkeypatch, busy_polls=1, poll_error="連不上 AnkiConnect")
    with pytest.raises(RuntimeError, match="連不上 AnkiConnect"):
        anki.sync()
    assert clock.sleeps == []


def test_gives_up_after_timeout(monkeypatch, clock):
    calls = _fake_invoke(monkeypatch, busy_polls=MAX_POLLS)
    with pytest.raises(RuntimeError, match="超過 5 秒"):
        anki.sync(timeout=5, poll=1)
    assert calls.count("sync") == 1
    assert clock.now == 5


def test_failed_sync_request_is_not_polled(monkeypatch, clock):
    calls = []

    def fake(action, **params):
        calls.append(action)
        raise RuntimeError("AnkiConnect 錯誤（sync）：sync: auth not configured")

    monkeypatch.setattr(anki, "invoke", fake)
    with pytest.raises(RuntimeError, match="auth not configured"):
        anki.sync()
    assert calls == ["sync"]


# ---------- 一般使用者的負擔：不該看到跟自己無關的訊息 ----------

import io
import json
import runpy
import subprocess
import sys
import textwrap


def make_collection(tmp_path, mod, ls, name="profile"):
    """在 tmp_path 底下造一個長得像 Anki profile 的資料夾：collection.anki2 + collection.media。"""
    import sqlite3
    base = tmp_path / name
    (base / "collection.media").mkdir(parents=True)
    db = sqlite3.connect(base / "collection.anki2")
    db.execute("create table col (mod integer, ls integer)")
    db.execute("insert into col values (?, ?)", (mod, ls))
    db.commit()
    db.close()
    return base


def _cli(monkeypatch, capsys, responses, media_dir="/nonexistent/collection.media", on_sync=None):
    """用假的 AnkiConnect 回應執行 `python anki.py sync`，回傳 (結束碼, stdout, stderr)。
    responses：依序回傳的 JSON，或要丟出的例外。getMediaDirPath（找資料庫用）另外回答。"""
    queue = list(responses)

    class Resp:
        def __init__(self, body): self.body = body
        def read(self): return json.dumps(self.body).encode()

    def fake_urlopen(req, *a, **k):
        action = json.loads(req.data)["action"]
        if action == "getMediaDirPath":
            return Resp({"result": str(media_dir), "error": None})
        if action == "sync" and on_sync:
            on_sync()                                   # 模擬背景同步完成後，Anki 把時間寫進資料庫
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return Resp(item)

    monkeypatch.setattr(sys, "argv", ["anki.py", "sync"])
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("time.sleep", lambda s: None)          # 重試不要真的等
    with pytest.raises(SystemExit) as ex:
        runpy.run_path(str(pathlib.Path(anki.__file__)), run_name="__main__")
    out = capsys.readouterr()
    return ex.value.code, out.out, out.err


def test_cli_without_ankiweb_login_exits_zero_with_one_quiet_line(monkeypatch, capsys):
    """只用桌面版 Anki、沒有 AnkiWeb 帳號的人：不是出錯，也不該被叫去「按同步」。"""
    code, out, err = _cli(monkeypatch, capsys,
                          [{"result": None, "error": "sync: auth not configured"}])
    assert code == 0 and err == ""
    assert out.strip() == "（未登入 AnkiWeb，略過同步；卡片已保存在本機）"


def test_cli_says_only_sent_when_it_cannot_verify(monkeypatch, capsys):
    """讀不到 Anki 資料庫時：不亂說「已同步」，也不亂說失敗。"""
    code, out, err = _cli(monkeypatch, capsys, [{"result": None, "error": None},
                                                  {"result": ["YouTube Mining"], "error": None}])
    assert code == 0 and err == ""
    assert "已送出 AnkiWeb 同步" in out and "無法確認結果" in out and "✓ 已同步" not in out


def _set_times(base, mod, ls):
    import sqlite3
    db = sqlite3.connect(base / "collection.anki2")
    db.execute("update col set mod=?, ls=?", (mod, ls))
    db.commit()
    db.close()


def test_cli_confirms_success_only_when_the_last_sync_time_moved_forward(monkeypatch, capsys, tmp_path):
    base = make_collection(tmp_path, mod=8000, ls=7000)          # 同步前：有變更還沒同步
    code, out, err = _cli(monkeypatch, capsys, [{"result": None, "error": None}, {"result": ["d"], "error": None}],
                          media_dir=base / "collection.media", on_sync=lambda: _set_times(base, 9000, 9000))
    assert code == 0 and err == "" and out.strip() == anki.SYNCED_MESSAGE


def test_cli_warns_when_the_sync_did_not_move_the_last_sync_time(monkeypatch, capsys, tmp_path):
    """有變更、同步指令回來了、上次同步時間卻沒動：例如 AnkiWeb 要求確認信箱而失敗。"""
    base = make_collection(tmp_path, mod=3000, ls=2000)
    code, out, err = _cli(monkeypatch, capsys, [{"result": None, "error": None}, {"result": ["d"], "error": None}],
                          media_dir=base / "collection.media")
    assert code == 1 and out == "" and "同步可能沒有成功" in err and "確認信箱" in err


def test_cli_does_not_claim_success_when_there_was_nothing_to_sync(monkeypatch, capsys, tmp_path):
    """沒有變更時，同步成功或失敗兩個時間都不會變：只能說不需要同步，不能說成功。"""
    base = make_collection(tmp_path, mod=2000, ls=2000)
    code, out, err = _cli(monkeypatch, capsys, [{"result": None, "error": None}, {"result": ["d"], "error": None}],
                          media_dir=base / "collection.media")
    assert code == 0 and err == "" and out.strip() == anki.NOTHING_TO_SYNC_MESSAGE
    assert "已同步" not in out


def test_cli_failure_goes_to_stderr_without_a_traceback(monkeypatch, capsys):
    code, out, err = _cli(monkeypatch, capsys, [urllib.error.URLError("refused")])
    assert code == 1 and out == ""
    assert "Traceback" not in err and "AnkiWeb 同步沒有確認完成" in err and "按右上角" in err


@pytest.mark.parametrize("error", [
    "authenticationRequired: invalid credentials",      # 帳密過期：是真的失敗，不能當成「沒登入」略過
    "sync: auth failed",
    "AnkiConnect error",
])
def test_other_failures_are_never_mistaken_for_no_login(monkeypatch, capsys, error):
    code, out, err = _cli(monkeypatch, capsys, [{"result": None, "error": error}])
    assert code == 1 and "按右上角" in err and "略過同步" not in out + err


def test_cli_wires_up_the_long_wait_reminder_once_and_flushes_it(monkeypatch, capsys, clock):
    """整個 CLI 跑一次：同步卡在忙碌狀態 100 秒。提醒要印一次、要 flush（否則使用者看不到）。"""
    class Resp:
        def __init__(self, body): self.body = body
        def read(self): return json.dumps(self.body).encode()

    def fake_urlopen(req, *a, **k):
        action = json.loads(req.data)["action"]
        if action == "getMediaDirPath":
            return Resp({"result": "/nonexistent/collection.media", "error": None})
        if action == "sync":
            return Resp({"result": None, "error": None})
        if clock.now < 100:
            return Resp({"result": None, "error": "Collection lifecycle operation is active."})
        return Resp({"result": ["YouTube Mining"], "error": None})

    printed = []
    real_print = print

    def spy_print(*args, **kw):
        printed.append((args, kw.get("flush", False)))
        real_print(*args, **kw)

    monkeypatch.setattr(sys, "argv", ["anki.py", "sync"])
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("time.monotonic", clock.monotonic)
    monkeypatch.setattr("time.sleep", clock.sleep)
    monkeypatch.setattr("builtins.print", spy_print)
    with pytest.raises(SystemExit) as ex:
        runpy.run_path(str(pathlib.Path(anki.__file__)), run_name="__main__")
    out = capsys.readouterr().out
    assert ex.value.code == 0 and out.count("上傳或下載") == 1 and "已送出 AnkiWeb 同步" in out
    reminder = [flush for args, flush in printed if "上傳或下載" in args[0]]
    assert reminder == [True]                                    # 印出去的當下就要看得到


def test_long_wait_prints_one_reminder_about_the_choice_dialog(monkeypatch, clock):
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: None if action == "sync" else
                        (_ for _ in ()).throw(RuntimeError(BUSY)) if clock.now < 100 else ["d"])
    notices = []
    anki.sync(poll=1, notice_after=30, on_notice=lambda: notices.append(clock.now))
    assert len(notices) == 1 and 30 <= notices[0] < 40          # 只提醒一次，而且是等了一陣子才提醒


def test_fast_sync_never_prints_the_reminder(monkeypatch, clock):
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: None if action == "sync" else ["d"])
    notices = []
    anki.sync(on_notice=lambda: notices.append(1))
    assert notices == []


# ---------- 怎麼判斷「同步成功」 ----------

def test_sync_times_are_read_from_a_copy_and_the_original_is_untouched(monkeypatch, tmp_path):
    base = make_collection(tmp_path, mod=5000, ls=4000)
    col = base / "collection.anki2"
    before = (col.read_bytes(), col.stat().st_mtime_ns)
    opened = []
    real_connect = anki.sqlite3.connect
    monkeypatch.setattr(anki.sqlite3, "connect", lambda target, **kw: opened.append(target) or real_connect(target, **kw))
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: str(base / "collection.media"))
    assert anki.sync_times_ms() == (5000, 4000)
    assert opened and str(col) not in opened[0]                 # 讀的是複製品，不是 Anki 正在用的檔案
    assert (col.read_bytes(), col.stat().st_mtime_ns) == before


def test_changes_that_only_exist_in_the_wal_file_are_seen(monkeypatch, tmp_path):
    """Anki 開著時，最新的變更常常還在 WAL 檔裡、還沒寫回主檔：只複製主檔會讀到舊值。"""
    import sqlite3
    base = make_collection(tmp_path, mod=1000, ls=1000)
    live = sqlite3.connect(base / "collection.anki2")           # 模擬 Anki：連線一直開著
    live.execute("pragma journal_mode=wal")
    live.execute("update col set mod=5000, ls=5000")
    live.commit()
    assert (base / "collection.anki2-wal").exists()
    main_only = sqlite3.connect(f"file:{base / 'collection.anki2'}?mode=ro&immutable=1", uri=True)
    assert main_only.execute("select mod, ls from col").fetchone() == (1000, 1000)    # 前提：主檔確實是舊的
    main_only.close()
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: str(base / "collection.media"))
    try:
        assert anki.sync_times_ms() == (5000, 5000)
    finally:
        live.close()


def test_unusual_characters_in_the_temp_path_do_not_break_the_uri(monkeypatch, tmp_path):
    base = make_collection(tmp_path, mod=2, ls=1)
    odd = tmp_path / "we ird#dir?x%20y"
    odd.mkdir()

    class OddTemp:
        def __enter__(self): return str(odd)
        def __exit__(self, *a): return False

    monkeypatch.setattr(anki.tempfile, "TemporaryDirectory", lambda: OddTemp())
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: str(base / "collection.media"))
    assert anki.sync_times_ms() == (2, 1)


def test_the_size_cap_counts_the_wal_file_too(monkeypatch, tmp_path):
    base = make_collection(tmp_path, mod=2, ls=1)
    wal = base / "collection.anki2-wal"
    wal.write_bytes(b"x" * 5000)
    db_size = (base / "collection.anki2").stat().st_size
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: str(base / "collection.media"))
    monkeypatch.setattr(anki, "MAX_COPY_BYTES", db_size + 100)        # 主檔放得下，加上 WAL 就超過
    copied = []
    monkeypatch.setattr(anki.shutil, "copy2", lambda *a, **k: copied.append(a))
    assert anki.sync_times_ms() is None and copied == []


def test_huge_collections_are_not_copied(monkeypatch, tmp_path):
    base = make_collection(tmp_path, mod=2, ls=1)
    monkeypatch.setattr(anki, "invoke", lambda action, **kw: str(base / "collection.media"))
    monkeypatch.setattr(anki, "MAX_COPY_BYTES", 10)
    copied = []
    monkeypatch.setattr(anki.shutil, "copy2", lambda *a, **k: copied.append(a))
    assert anki.sync_times_ms() is None and copied == []


@pytest.mark.parametrize("failure", ["no_file", "corrupt", "no_table", "no_column", "null_values",
                                     "ankiconnect_down", "bad_path_type"])
def test_unreadable_collection_returns_none_instead_of_crashing(monkeypatch, tmp_path, failure):
    import sqlite3
    base = tmp_path / "p"
    (base / "collection.media").mkdir(parents=True)
    if failure == "corrupt":
        (base / "collection.anki2").write_bytes(b"not a database")
    elif failure in ("no_table", "no_column", "null_values"):
        db = sqlite3.connect(base / "collection.anki2")
        if failure == "no_column":
            db.execute("create table col (mod integer)")
            db.execute("insert into col values (1)")
        elif failure == "null_values":
            db.execute("create table col (mod integer, ls integer)")
            db.execute("insert into col values (null, null)")
        db.commit()
        db.close()

    def fake(action, **kw):
        if failure == "ankiconnect_down":
            raise RuntimeError("連不上 AnkiConnect")
        return ["not", "a", "path"] if failure == "bad_path_type" else str(base / "collection.media")
    monkeypatch.setattr(anki, "invoke", fake)
    assert anki.sync_times_ms() is None


def test_ctrl_c_is_never_swallowed_while_reading_the_collection(monkeypatch):
    def interrupted(action, **kw):
        raise KeyboardInterrupt
    monkeypatch.setattr(anki, "invoke", interrupted)
    with pytest.raises(KeyboardInterrupt):
        anki.sync_times_ms()


class Times:
    """sync_times_ms 的假版本：依序回傳 reads，用完就一直回傳最後一個；記下被呼叫幾次。"""
    def __init__(self, *reads): self.reads, self.calls = list(reads), 0

    def __call__(self):
        self.calls += 1
        return self.reads.pop(0) if len(self.reads) > 1 else self.reads[0]


def _sync_with(monkeypatch, *reads):
    times = Times(*reads)
    events = []
    monkeypatch.setattr(anki, "sync", lambda **kw: events.append("sync"))
    monkeypatch.setattr(anki, "sync_times_ms", lambda: events.append("read") or times())
    return times, events


def test_success_needs_pending_changes_before_and_a_newer_sync_time_after(monkeypatch):
    times, events = _sync_with(monkeypatch, (3000, 2000), (4000, 4000))
    assert anki.sync_message() == (0, anki.SYNCED_MESSAGE)
    assert events == ["read", "sync", "read"]                    # 同步「前」要先讀


def test_nothing_pending_is_never_reported_as_a_success(monkeypatch):
    """沒有變更時成功與失敗都看不出差別：只能說不需要同步，而且不必再讀第二次。"""
    times, _ = _sync_with(monkeypatch, (2000, 2000))
    assert anki.sync_message() == (0, anki.NOTHING_TO_SYNC_MESSAGE) and times.calls == 1
    times, _ = _sync_with(monkeypatch, (1000, 5000))             # 上次同步比最後修改更晚
    assert anki.sync_message() == (0, anki.NOTHING_TO_SYNC_MESSAGE)


def test_a_stale_after_read_is_not_taken_as_a_success(monkeypatch, clock):
    """只涵蓋「同步後」那次讀到舊值的情況（同步前讀到舊值是已知的限制，見 sync_message 的說明）。
    同步前有變更、同步後讀到的「上次同步時間」沒往前走，就不說成功。"""
    times, _ = _sync_with(monkeypatch, (3000, 2000), (2000, 2000))   # 讀到更舊的快照：兩個時間相等
    code, message = anki.sync_message()
    assert (code, message) == (1, anki.NOT_SYNCED_MESSAGE)


def test_pending_changes_that_never_synced_are_reported_after_exactly_five_reads(monkeypatch, clock):
    times, _ = _sync_with(monkeypatch, (3000, 2000))
    assert anki.sync_message(checks=5, wait=1) == (1, anki.NOT_SYNCED_MESSAGE)
    assert times.calls == 1 + 5 and clock.sleeps == [1, 1, 1, 1]


def test_database_update_that_lags_a_moment_is_still_success(monkeypatch, clock):
    times, _ = _sync_with(monkeypatch, (3000, 2000), (3000, 2000), (3000, 2000), (4000, 4000))
    assert anki.sync_message() == (0, anki.SYNCED_MESSAGE)
    assert times.calls == 4 and clock.sleeps == [1.0, 1.0]


def test_writes_after_a_successful_sync_do_not_turn_it_into_a_failure(monkeypatch):
    """同步成功（上次同步時間往前走了）之後，使用者又改了卡片（修改時間又比較新）：仍然是成功。"""
    _sync_with(monkeypatch, (3000, 2000), (4500, 4000))
    assert anki.sync_message() == (0, anki.SYNCED_MESSAGE)


def test_unverifiable_result_is_neither_success_nor_failure(monkeypatch, clock):
    times, _ = _sync_with(monkeypatch, None)
    assert anki.sync_message() == (0, anki.UNVERIFIED_MESSAGE) and times.calls == 1
    times, _ = _sync_with(monkeypatch, (3000, 2000), None)       # 同步後才讀不到
    assert anki.sync_message() == (0, anki.UNVERIFIED_MESSAGE) and clock.sleeps == []


def test_messages_state_evidence_not_certainty():
    """做法本身無法證明同步成功（複製的資料庫可能是舊的、也分不出是誰觸發的同步），措辭要誠實。"""
    assert "應該" in anki.SYNCED_MESSAGE and "音檔" in anki.SYNCED_MESSAGE and "無法確認" in anki.SYNCED_MESSAGE
    assert "記錄顯示" in anki.NOTHING_TO_SYNC_MESSAGE and "無法確認" in anki.NOTHING_TO_SYNC_MESSAGE
    assert "不需要同步" not in anki.NOTHING_TO_SYNC_MESSAGE         # 不把「看起來沒有變更」說成事實


def test_a_background_failure_with_nothing_pending_gets_the_hedged_message(monkeypatch):
    """同步前本來就沒有變更，這次同步在背景失敗：時間不會變，我們看不出來，所以不能說成功。"""
    _sync_with(monkeypatch, (2000, 2000), (2000, 2000))
    code, message = anki.sync_message()
    assert code == 0 and message == anki.NOTHING_TO_SYNC_MESSAGE
    assert "已同步" not in message and "成功" not in message


def test_the_sync_request_is_always_sent_whatever_the_baseline_says(monkeypatch):
    for baseline in (None, (2000, 2000), (3000, 2000)):
        _, events = _sync_with(monkeypatch, baseline, (4000, 4000))
        anki.sync_message()
        assert events.count("sync") == 1, baseline


# ---------- 實際執行 run.sh 裡的 shell 片段 ----------

RUN_SH = (pathlib.Path(__file__).resolve().parent.parent / "run.sh").read_text()


def _bash(script, cwd, env=None):
    p = subprocess.run(["bash", "-c", script], cwd=cwd, capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", **(env or {})}, timeout=30)
    return p.returncode, p.stdout, p.stderr


def _monkeytype_block():
    start = RUN_SH.index("if grep -qx 'SYNC_MONKEYTYPE=1' .env")
    return RUN_SH[start:RUN_SH.index('echo ""\necho "✓ 完成', start)]


def _run_monkeytype(tmp_path, dotenv, with_script=True, with_project=True, stub_exit=0):
    """PY 換成會把收到的參數記下來的假指令，才能證明 sync_monkeytype.py 真的被呼叫。"""
    work = tmp_path / "w"
    work.mkdir(parents=True)
    if dotenv is not None:
        (work / ".env").write_text(dotenv)
    if with_script:
        (work / "sync_monkeytype.py").write_text("")
    if with_project:
        (tmp_path / "monkeytype").mkdir()
    stub = tmp_path / "stub.sh"
    stub.write_text(f'#!/bin/bash\necho "$@" >> "{tmp_path}/calls.log"\nexit {stub_exit}\n')
    stub.chmod(0o755)
    script = f'set -euo pipefail\nstep() {{ echo "== $1 =="; }}\nPY="{stub}"\n' + _monkeytype_block()
    return _bash(script, work)


def _calls(tmp_path):
    log = tmp_path / "calls.log"
    return log.read_text().split("\n")[:-1] if log.exists() else []


@pytest.mark.parametrize("dotenv", [None, "", "MW_LEARNERS_KEY=x\n", "SYNC_MONKEYTYPE=0\n",
                                    "SYNC_MONKEYTYPE=\n", "# SYNC_MONKEYTYPE=1\n"])
def test_monkeytype_prints_nothing_at_all_unless_enabled(tmp_path, dotenv):
    code, out, err = _run_monkeytype(tmp_path, dotenv)
    assert code == 0 and out == "" and err == ""                # 沒有標題、沒有「略過」
    assert _calls(tmp_path) == []                               # 也沒有真的去執行


def test_monkeytype_runs_and_reports_when_enabled(tmp_path):
    code, out, err = _run_monkeytype(tmp_path, "SYNC_MONKEYTYPE=1\n")
    assert code == 0 and "== 同步到 monkeytype ==" in out and "打字練習內容已更新" in out
    assert _calls(tmp_path) == ["sync_monkeytype.py"]           # 真的呼叫了


def test_monkeytype_failure_only_warns_and_never_aborts_the_run(tmp_path):
    code, out, err = _run_monkeytype(tmp_path, "SYNC_MONKEYTYPE=1\n", stub_exit=1)
    assert code == 0 and "monkeytype 同步失敗" in err and "打字練習內容已更新" not in out
    assert _calls(tmp_path) == ["sync_monkeytype.py"]


def test_monkeytype_is_not_run_when_a_prerequisite_is_missing(tmp_path):
    _run_monkeytype(tmp_path / "a", "SYNC_MONKEYTYPE=1\n", with_script=False)
    _run_monkeytype(tmp_path / "b", "SYNC_MONKEYTYPE=1\n", with_project=False)
    assert _calls(tmp_path / "a") == [] and _calls(tmp_path / "b") == []


def test_monkeytype_names_the_missing_prerequisite(tmp_path):
    _, out, _ = _run_monkeytype(tmp_path / "a", "SYNC_MONKEYTYPE=1\n", with_script=False)
    assert "找不到 sync_monkeytype.py" in out
    _, out, _ = _run_monkeytype(tmp_path / "b", "SYNC_MONKEYTYPE=1\n", with_project=False)
    assert "找不到 ../monkeytype 專案" in out


def _pot_hint(step, missing):
    start = RUN_SH.index("pot_hint() {")
    fn = RUN_SH[start:RUN_SH.index("\non_error() {", start)]
    return _bash(f'set -euo pipefail\nLAST_STEP="{step}"\nPOT_MISSING={missing}\n{fn}\npot_hint', ".")


def _step_names():
    import re
    return re.findall(r'^\s*step "([^"]+)"', RUN_SH, flags=re.M)


def test_pot_hint_appears_only_for_download_steps_when_the_server_is_missing():
    steps = _step_names()
    assert "下載字幕" in steps and "全自動製卡" in steps          # 抓到的是 run.sh 真正的步驟名稱
    shown = {s for s in steps if "PO Token server" in _pot_hint(s, 1)[2]}
    assert {"取得影片標題", "下載字幕", "下載影片 (360p)", "解析影片網址"} <= shown
    assert not shown & {"全自動製卡", "同步到 AnkiWeb", "檢查環境", "確認 Anki / AnkiConnect"}


def test_pot_hint_is_silent_when_the_server_is_installed():
    for s in _step_names():
        assert _pot_hint(s, 0) == (0, "", "")


def test_subtitle_failure_path_shows_the_hint_even_though_it_exits_directly():
    """字幕下載失敗是直接 exit 1，不會走 ERR trap，所以要明確呼叫。"""
    start = RUN_SH.index('echo "✗ 沒有取得可用的英文字幕')
    failure = RUN_SH[start:RUN_SH.index("exit 1", start)]
    assert "pot_hint" in failure


def test_error_handler_survives_set_u_before_the_pot_check_has_run():
    """run.sh 開著 set -u：如果 POT_MISSING 還沒定義就出錯（例如前置檢查失敗），
    錯誤處理器自己會再炸一次，把真正的錯誤訊息蓋掉。這裡用 run.sh 開頭真正的宣告與函式來跑。"""
    head = RUN_SH[RUN_SH.index("set -euo pipefail"):RUN_SH.index('step "切換到專案目錄"')]
    code, out, err = _bash(head + '\nLAST_STEP="檢查環境"\nfalse\n', ".")
    assert "unbound variable" not in err and "執行失敗：在「檢查環境」這一步中斷" in err


def _run_download(tmp_path, failures):
    """YTDLP 換成前 failures 次都失敗的假指令，前面接 run.sh 真正的錯誤處理器。
    回傳 (結束碼, 依序做了什麼, stdout, stderr)。"""
    stub = tmp_path / "ytdlp.sh"
    stub.write_text('#!/bin/bash\ncase "$*" in *player_client=android*) echo android;; *) echo default;; esac >> calls.log\n'
                    f'[ "$(grep -c -v sleep calls.log)" -gt {failures} ]\n')
    stub.chmod(0o755)
    head = RUN_SH[RUN_SH.index("set -euo pipefail"):RUN_SH.index('step "切換到專案目錄"')]
    block = RUN_SH[RUN_SH.index('step "下載影片 (360p)"'):RUN_SH.index("# 6) 全自動挑字製卡")]
    script = (head + f'sleep() {{ echo "sleep $1" >> calls.log; }}\nURL=u\nYTDLP="{stub}"\n'
              + block + 'echo NEXT\n')
    code, out, err = _bash(script, tmp_path, env={"LC_ALL": "en_US.UTF-8"})
    return code, (tmp_path / "calls.log").read_text().splitlines(), out, err


@pytest.mark.parametrize("failures, calls", [
    (0, ["default"]),
    (1, ["default", "android"]),
    (3, ["default", "android", "sleep 30", "default", "android"]),
])
def test_video_download_retries_until_it_succeeds(tmp_path, failures, calls):
    code, done, out, _ = _run_download(tmp_path, failures)
    assert (code, done) == (0, calls) and "NEXT" in out


def test_video_download_gives_up_after_three_rounds_and_says_where(tmp_path):
    code, done, out, err = _run_download(tmp_path, 99)
    assert code != 0 and "NEXT" not in out
    assert done == ["default", "android", "sleep 30"] * 2 + ["default", "android"]
    assert "執行失敗：在「下載影片 (360p)」這一步中斷" in err   # bash 3.2 + UTF-8 也要印得出來


def test_run_sh_braces_variables_that_touch_non_ascii_text():
    """macOS 的 bash 3.2 會把緊接著的全形字第一個 byte 當成變數名的一部分，set -u 下直接崩潰。"""
    import re
    assert not re.findall(r"\$[A-Za-z_]\w*(?=[^\x00-\x7f])", RUN_SH)


def test_run_sh_waits_for_sync_before_monkeytype():
    code = "\n".join(l for l in RUN_SH.splitlines() if not l.lstrip().startswith("#"))
    assert '"$PY" anki.py sync || true' in code               # 沒確認完成只警告，不能中斷後面的步驟
    assert code.index("anki.py sync") < code.index("sync_monkeytype.py")
