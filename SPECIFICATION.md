# GreenDot 実装仕様書

## 1. 概要・目的

Windows環境において、Discord や Slack 等のチャットツールが「離席中（Away / Idle）」ステータスへ自動遷移することを防ぐための軽量常駐アプリケーション **GreenDot** の実装仕様を定義する。

### 1.1 基本方針
- **開発言語・環境**: Python (`>=3.12`) / パッケージ管理 `uv`
- **常駐形態**: システムトレイ常駐（コンソールウィンドウ非表示）
- **省リソース**: 外部依存を最小化し、OS操作は `ctypes` による Win32 API 直接呼び出しを採用。ポーリングを行わずイベント待機により定常時 CPU 使用率 0% 付近・低メモリを維持する。
- **ユーザー非干渉**: OSの最終入力時刻を監視し、ユーザーが操作中（直近に操作あり／マウスボタン押下中）は一切介入しない。無操作時のみ視覚的・操作的影響のない極小マウス移動（`±1px` 往復）を実行する。
- **設定管理**: 設定ファイルを持たない最小構成とし、基本パラメータは定数で管理する。実行中の稼働切替・スリープ抑止切替はシステムトレイメニューから行う。
- **自動起動**: `uv` 仮想環境の `pythonw.exe`（または `[project.gui-scripts]` 生成ランチャー）を用い、ビルド不要で Windows ログイン時に自動起動する。

---

## 2. システム要件・動作環境

| 項目 | 要件 |
| :--- | :--- |
| 対応 OS | Windows 10 / Windows 11 (64-bit) |
| Python バージョン | Python 3.12 以上 |
| 環境管理ツール | `uv` |
| 実行権限 | 一般ユーザー権限（管理者権限不要） |
| 目標リソース消費 | 定常時 CPU: `< 0.1%`（実質 0.0%） / メモリ (Working Set): `30MB 以下` |

### 2.1 依存パッケージ
外部依存はシステムトレイ表示に必要な最小限の2パッケージのみとする（`pyautogui` / `pynput` 等は使用しない）。

- `pystray`: システムトレイアイコン・右クリックメニュー表示
- `pillow`: トレイアイコン画像の動的生成（外部 `.ico` / `.png` ファイルを不要化）

---

## 3. 機能仕様

### 3.1 離席防止機能（自動マウス操作）
- OS の最終入力時刻（マウス・キーボード双方の物理/論理入力）を `GetLastInputInfo` で取得し、無操作経過時間（アイドル時間）を算出する。
- **動的スリープ制御（非干渉ロジック）**:
  - 実行間隔定数 `ACTION_INTERVAL_SEC = 60`（秒）、無操作判定閾値 `IDLE_THRESHOLD_SEC = 55`（秒）とする。
  - ワーカーループは以下の手順で動作する：
    1. 現在のアイドル時間 `idle_sec` を取得する。
    2. `idle_sec < IDLE_THRESHOLD_SEC` の場合：
       - ユーザーが直近操作中とみなし、マウス操作を**スキップ**する。
       - 次の確認まで `max(MIN_WAIT_SEC, ACTION_INTERVAL_SEC - idle_sec)` 秒だけ `Event.wait()` でスリープする（`MIN_WAIT_SEC = 5`）。
    3. `idle_sec >= IDLE_THRESHOLD_SEC` の場合：
       - マウスボタン（左・右・中央）が押下中（ドラッグ中等）でないかを `GetAsyncKeyState` で確認する。押下中であればスキップし `MIN_WAIT_SEC` 秒待機する。
       - 押下中でなければ、微小マウス往復移動（3.2節）を実行し、`ACTION_INTERVAL_SEC` 秒だけ `Event.wait()` でスリープする。
- この制御により、ユーザーが操作している間は自動操作が発火せず、手が止まってから約60秒周期で確実に1回だけ入力イベントが発生する。

### 3.2 微小マウス往復移動の仕様
- `user32.SendInput`（`INPUT_MOUSE`, `MOUSEEVENTF_MOVE`）を使用し、相対移動で `+1px` 移動後、即座に `-1px` 戻すことでカーソル位置を不変に保つ。
- **画面端クランプ対策**:
  - カーソルが仮想スクリーン右端付近にある場合、`+1px` がクランプされて戻りの `-1px` でカーソルが左にずれる現象を防ぐ。
  - `GetCursorPos` と `GetSystemMetrics(SM_XVIRTUALSCREEN / SM_CXVIRTUALSCREEN)` を参照し、カーソルが右端にある場合は `-1px` → `+1px` の順で往復させる。
- **移動間隔**: 往路と復路の間に `10ms` の極短ウェイトを挟む（一部 Electron アプリやドライバで同一フレーム内の相殺によりイベントが破棄されるのを防ぐため）。

### 3.3 スリープ・ディスプレイ消灯抑止機能
- `kernel32.SetThreadExecutionState` を使用し、稼働中かつ「スリープ抑止 ON」の場合に以下フラグを設定する。
  - 抑止 ON: `ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED` (`0x80000003`)
  - 抑止 OFF / 一時停止中 / 終了時: `ES_CONTINUOUS` (`0x80000000`) により設定を必ず解除する。
- `SetThreadExecutionState` はスレッド単位で状態が保持されるため、設定および解除はすべて**同一のワーカースレッド内**から実行する。
- 起動時の初期値は **ON** とし、トレイメニューから実行時に ON/OFF を切り替え可能とする。

### 3.4 システムトレイ UI 仕様
- 起動後、Windows タスクトレイにアイコンを常駐させる。
- **アイコン表示**（コード内で `Pillow` により 64x64 RGBA 画像を動的生成）：
  - **稼働中**: 緑色の円アイコン（ツールチップ: `GreenDot - 稼働中`）
  - **一時停止中**: グレー色の円アイコン（ツールチップ: `GreenDot - 一時停止中`）
- **右クリックメニュー項目**:
  1. `状態: 稼働中` / `状態: 一時停止中`（表示専用・クリック無効）
  2. `一時停止` / `再開`（トグル実行。デフォルトアクションに設定し、左ダブルクリック等でも切替可能にする）
  3. `スリープ・画面消灯を抑止`（チェックマーク付きトグル。初期値: ON）
  4. *(セパレータ)*
  5. `終了`（電源設定を復元し、ワーカースレッドを安全停止してプロセス終了）

### 3.5 多重起動防止（シングルトン保証）
- アプリケーション起動時に `kernel32.CreateMutexW` で名前付きミューテックス `Local\GreenDot_SingleInstance_Mutex` を取得する。
- `GetLastError() == ERROR_ALREADY_EXISTS (183)` の場合は既に別インスタンスが起動済みと判断し、エラーダイアログ等を出さず終了コード `0` で静かに終了する。

---

## 4. アーキテクチャ・ディレクトリ構成

### 4.1 ディレクトリ構成

```text
GreenDot/
├── pyproject.toml                   # uv / プロジェクト設定・gui-scripts 定義
├── uv.lock                          # 依存ロックファイル
├── SPECIFICATION.md                 # 本実装仕様書
├── README.md                        # セットアップ・利用手順書
├── scripts/
│   ├── register_autostart.ps1       # ログイン時自動起動の登録スクリプト
│   └── unregister_autostart.ps1     # ログイン時自動起動の解除スクリプト
└── src/
    └── green_dot/
        ├── __init__.py
        ├── __main__.py              # エントリポイント（pythonw -m green_dot）
        ├── config.py                # 固定定数定義
        ├── win32_api.py             # ctypes による Win32 API ラッパー
        ├── keeper.py                # 離席防止・電源管理ワーカースレッド
        └── tray.py                  # システムトレイ UI（pystray / Pillow）
```

### 4.2 モジュール責務と主要インターフェース

#### `config.py`
アプリケーション定数を一元管理する（設定ファイルなし構成）。

| 定数名 | デフォルト値 | 説明 |
| :--- | :--- | :--- |
| `APP_NAME` | `"GreenDot"` | アプリ名称・ログフォルダ名・ツールチップ表記 |
| `MUTEX_NAME` | `"Local\\GreenDot_SingleInstance_Mutex"` | 多重起動防止用 Mutex 名 |
| `ACTION_INTERVAL_SEC` | `60.0` | 自動マウス操作の目標実行間隔（秒） |
| `IDLE_THRESHOLD_SEC` | `55.0` | 自動操作を実行する最小無操作時間（秒） |
| `MIN_WAIT_SEC` | `5.0` | ユーザー操作検知時の最小再確認待機時間（秒） |
| `JIGGLE_DELAY_SEC` | `0.01` | `+1px` と `-1px` の間の待機時間（秒） |
| `DEFAULT_PREVENT_SLEEP` | `True` | 起動時のスリープ・画面消灯抑止の初期状態 |
| `LOG_MAX_BYTES` | `262144` (256KB) | ログファイル上限サイズ |
| `LOG_BACKUP_COUNT` | `1` | ログ世代数 |

#### `win32_api.py`
`ctypes` 経由で以下の Win32 API を安全にラップする（64-bit Windows 対応のため `argtypes` / `restype` および構造体サイズを明示定義）。

- `acquire_single_instance_mutex(name: str) -> int | None`
  - `kernel32.CreateMutexW` を呼び出し、新規取得成功時はハンドルを返す。既存の場合はハンドルを閉じて `None` を返す。
- `release_mutex(handle: int | None) -> None`
  - `kernel32.CloseHandle` で解放する。
- `get_idle_seconds() -> float`
  - `user32.GetLastInputInfo` で `LASTINPUTINFO.dwTime` を取得し、`kernel32.GetTickCount64() & 0xFFFFFFFF` との符号なし32bit差分 `((now - dwTime) & 0xFFFFFFFF) / 1000.0` を返す（49.7日ラップアラウンド対応）。
- `is_mouse_button_pressed() -> bool`
  - `user32.GetAsyncKeyState` で `VK_LBUTTON (0x01)`, `VK_RBUTTON (0x02)`, `VK_MBUTTON (0x04)` の最上位ビット (`0x8000`) を確認し、いずれか押下中なら `True` を返す。
- `jiggle_mouse(delay_sec: float = 0.01) -> bool`
  - `user32.GetCursorPos` および仮想スクリーン右端座標（`SM_XVIRTUALSCREEN + SM_CXVIRTUALSCREEN - 1`）から移動方向 `dx`（`+1` または `-1`）を決定する。
  - `user32.SendInput` で `(dx, 0)` を送信 → `time.sleep(delay_sec)` → `(-dx, 0)` を送信する。
  - 送信成功時 `True`、ブロックまたはエラー時は `False` を返す。
- `set_prevent_sleep(enabled: bool) -> bool`
  - `enabled=True`: `kernel32.SetThreadExecutionState(0x80000003)`
  - `enabled=False`: `kernel32.SetThreadExecutionState(0x80000000)`

#### `keeper.py` (`ActivityKeeper` クラス)
ワーカースレッドとして離席防止と電源管理を実行する。

- **内部状態**:
  - `_paused: bool`（初期値 `False`）
  - `_prevent_sleep: bool`（初期値 `DEFAULT_PREVENT_SLEEP`）
  - `_stop_event: threading.Event`（終了通知用）
  - `_wakeup_event: threading.Event`（状態変更時の即時起床用）
  - `_lock: threading.Lock`（状態参照・更新の排他制御）
- **メソッド**:
  - `start() -> None`: デーモンではない通常スレッドとして起動（終了時に電源設定復元を確実に行うため）。
  - `stop() -> None`: `_stop_event` と `_wakeup_event` をセットし、スレッド終了を `join(timeout=3.0)` で待機する。
  - `set_paused(paused: bool) -> None`: 一時停止／再開を切り替え、`_wakeup_event.set()` でワーカースレッドを即時起床させ電源状態を同期する。
  - `set_prevent_sleep(enabled: bool) -> None`: スリープ抑止設定を切り替え、`_wakeup_event.set()` で即時反映する。
  - `is_paused: bool` / `prevent_sleep: bool`（プロパティ）

#### `tray.py` (`TrayApp` クラス)
`pystray.Icon` のライフサイクルとメニュー操作を管理する。

- 起動時（`run()`）に `ActivityKeeper.start()` を実行し、`icon.run()` でメインスレッドのイベントループに入る。
- メニューコールバック実行後、アイコン画像・ツールチップ・メニュー表示（`icon.update_menu()`）を即時更新する。
- 「終了」選択時は `keeper.stop()` を呼び出してから `icon.stop()` でアプリを終了する。

#### `__main__.py`
- ロガー初期化（`%LOCALAPPDATA%\GreenDot\app.log` へ `RotatingFileHandler`、レベル `WARNING` 以上）。
- `acquire_single_instance_mutex` で多重起動チェック。
- `TrayApp().run()` を `try ... finally` で実行し、終了時に必ず Mutex を解放する。
- 未捕捉例外はファイルログへトレースバックを記録して終了する。

---

## 5. 状態遷移・処理フロー

### 5.1 ワーカースレッド状態遷移

```mermaid
stateDiagram-v2
    [*] --> Active: アプリ起動 (prevent_sleep=ON)
    Active --> Paused: トレイ「一時停止」
    Paused --> Active: トレイ「再開」
    Active --> Stopping: トレイ「終了」
    Paused --> Stopping: トレイ「終了」
    Stopping --> [*]: 電源状態復元 (ES_CONTINUOUS) & 終了

    state Active {
        [*] --> SyncPowerOn: SetThreadExecutionState 同期
        SyncPowerOn --> CheckIdle: アイドル時間取得
        CheckIdle --> WaitRemaining: idle < 55s またはボタン押下中
        CheckIdle --> JiggleMouse: idle >= 55s かつボタン非押下
        JiggleMouse --> WaitInterval: ±1px 往復移動完了
        WaitRemaining --> SyncPowerOn: 待機完了 / 状態変更通知
        WaitInterval --> SyncPowerOn: 60s 経過 / 状態変更通知
    }

    state Paused {
        [*] --> ClearPower: SetThreadExecutionState(ES_CONTINUOUS)
        ClearPower --> WaitResume: wakeup_event.wait() 無期限待機
    }
```

---

## 6. パッケージング・Windowsログイン時自動起動仕様

### 6.1 `pyproject.toml` 設定
`[project.gui-scripts]` を定義することで、`uv sync` 実行時に `.venv\Scripts\green-dot.exe`（Windows GUI サブシステム実行ファイル）が生成される。また、`pythonw.exe -m green_dot` による直接起動にも対応する。

```toml
[project]
name = "green-dot"
version = "0.1.0"
description = "Lightweight Windows tray app to keep Discord/Slack status active"
requires-python = ">=3.12"
dependencies = [
    "pystray>=0.19.5",
    "pillow>=11.0.0",
]

[project.gui-scripts]
green-dot = "green_dot.__main__:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/green_dot"]
```

### 6.2 Windowsログイン時自動起動の登録方式
**推奨方式：スタートアップフォルダへのショートカット登録**（管理者権限不要・バッテリー駆動時の起動制限を受けない）

- **配置先**: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\GreenDot.lnk`
- **リンク先（TargetPath）**: `<プロジェクトパス>\.venv\Scripts\pythonw.exe`
- **引数（Arguments）**: `-m green_dot`
- **作業フォルダ（WorkingDirectory）**: `<プロジェクトパス>`
- **ウィンドウスタイル**: 最小化または通常（`pythonw.exe` のためウィンドウ非表示）

登録・解除は同梱の PowerShell スクリプトで行う：
- `scripts/register_autostart.ps1`: WScript.Shell COM オブジェクトを用いてショートカットを作成。
- `scripts/unregister_autostart.ps1`: 作成したショートカットを削除。

> **補足（タスクスケジューラを利用する場合の注意点）**:
> 遅延起動（例：ログオン30秒後）が必要でタスクスケジューラを使う場合は、「コンピューターを AC 電源で使用している場合のみタスクを開始する」および「コンピューターの電源をバッテリーに切り替える場合は停止する」のチェックを必ず OFF にすること。

---

## 7. 非機能要件・エラーハンドリング・既知の制約

### 7.1 パフォーマンス・省リソース対策
- **CPU**: `time.sleep` の短周期ループを禁止し、すべて `threading.Event.wait(timeout)` で待機する。一時停止中はタイムアウトなしの `wait()` で完全休止する。
- **メモリ**: トレイアイコン画像は起動時に2枚（稼働用・停止用、各64x64px）のみ生成してキャッシュし、更新ごとに再生成しない。
- **ディスク I/O**: 通常動作時はログ出力を行わない（`WARNING` 以上のみ記録）。

### 7.2 エラーハンドリング
- `SendInput` が `0` を返した場合（ロック画面や UAC 画面表示中など）：エラーでアプリを落とさず、デバッグ／軽微扱いとして次サイクルへ継続する（ロック中に毎分ログ肥大化させないよう、`SendInput` 失敗は連続ログ出力を抑制する）。
- `SetThreadExecutionState` が失敗した場合：`WARNING` ログを記録して継続する。
- 終了処理（`finally`）：例外発生時でも可能な限り `set_prevent_sleep(False)` と `release_mutex` を実行する。

### 7.3 既知の制約・注意事項
1. **手動画面ロック（`Win + L`）や UAC 画面表示中**: Windows のセキュリティ機構（セキュアデスクトップ）により、通常権限プロセスからの `SendInput` はブロックされる。ロック状態では離席扱いとなるのは OS 仕様上の正常動作とする。
2. **管理者権限で動作するアプリ（UIPI 制約）**: もし Discord や Slack を管理者権限で実行している場合、一般権限の GreenDot からの入力イベントが対象ウィンドウへ届かない場合がある。通常通り一般ユーザー権限で Discord / Slack を利用することを前提とする。
3. **ディスプレイ保護（焼き付き・省電力）**: 「スリープ・画面消灯を抑止」が ON の間はモニターが自動消灯しないため、長時間離席時や夜間はトレイメニューから「一時停止」または「スリープ・画面消灯を抑止」を OFF にすることを推奨する。

---

## 8. テスト・検証計画

### 8.1 単体テスト（`pytest`、開発依存のみ）
Win32 API (`win32_api.py`) をモック化し、`keeper.py` の制御ロジックを検証する。

| テスト項目 | 検証内容 |
| :--- | :--- |
| アイドル閾値未満時のスキップ | `idle_sec = 20.0` のとき `jiggle_mouse` が呼ばれず、待機時間が約 `40.0s` になること |
| アイドル閾値以上時の実行 | `idle_sec = 55.0` かつボタン非押下のとき `jiggle_mouse` が1回呼ばれ、次待機が `60.0s` になること |
| マウスボタン押下中の保護 | `idle_sec = 60.0` でも `is_mouse_button_pressed() == True` なら `jiggle_mouse` がスキップされること |
| 一時停止・再開 | 一時停止時に `set_prevent_sleep(False)` が呼ばれ、再開時に設定どおり復元されること |
| スリープ抑止トグル | 稼働中に `set_prevent_sleep(False/True)` を切り替えると即時反映されること |
| 32bit ラップアラウンド | `GetLastInputInfo` の `dwTime` が `0xFFFFFF00`、現在時刻が `0x00000100` のとき正しく `0.512s` と算出されること |
| 安全終了 | `stop()` 呼び出し後 1 秒以内にスレッドが終了し、`set_prevent_sleep(False)` が呼ばれること |

### 8.2 実機結合テスト（Windows 実環境）
1. **常駐・UI確認**: `.\.venv\Scripts\pythonw.exe -m green_dot`（または `.\.venv\Scripts\green-dot.exe`）でコンソールが表示されずトレイアイコンが出現すること。
2. **多重起動防止**: 2つ目を起動してもトレイアイコンが増えず即終了すること。
3. **非干渉性確認**: テキスト編集・ブラウザ操作・ドラッグ操作中にカーソル飛びや意図しない挙動が起きないこと。
4. **ステータス維持確認**: PC操作を止めて 15〜20 分放置し、Discord / Slack が離席中にならないこと、かつカーソル座標がずれていないこと（画面右端でも確認）。
5. **リソース計測**: タスクマネージャーまたは PowerShell (`Get-Process`) で、10分間放置後の CPU 使用率がほぼ `0%`、メモリ使用量が `30MB` 以下であること。
6. **自動起動確認**: `register_autostart.ps1` 実行後、Windows サインアウト→再サインインで自動常駐すること。
