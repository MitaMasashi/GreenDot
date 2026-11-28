# GreenDot

Discord や Slack 等のステータスが離席中（Away / Idle）にならないよう維持する、Windows 向けの軽量システムトレイ常駐アプリです。

## 特徴
- **省リソース設計**: 外部依存は `pystray` と `pillow` のみ。OS 制御は `ctypes` で Win32 API を直接呼び出し、`Event.wait()` 待機により定常時 CPU 使用率ほぼ 0% で動作します。
- **ユーザー非干渉**: OS の無操作時間（`GetLastInputInfo`）とマウスボタン押下状態を監視し、操作中は一切介入しません。約55秒以上無操作時のみ `±1px` の微小往復移動を実行してカーソル位置を元に戻します。
- **スリープ・画面消灯抑止**: 稼働中はスリープおよびディスプレイ消灯を抑止します（トレイメニューから ON/OFF 切替可能）。
- **システムトレイ常駐・多重起動防止**: トレイアイコンの色で稼働／一時停止状態を一目で確認でき、二重起動を防止します。

## セットアップ

```powershell
# 依存パッケージのインストール・仮想環境作成
uv sync
```

## 起動方法

コンソールウィンドウを表示せずに起動します（いずれかの方法）。

```powershell
# pythonw.exe で起動
.\.venv\Scripts\pythonw.exe -m green_dot

# または gui-scripts ランチャーで起動
.\.venv\Scripts\green-dot.exe
```

## Windows ログイン時の自動起動

スタートアップフォルダにショートカットを登録します（管理者権限不要）。

```powershell
# 自動起動を登録（-StartNow を付けると今すぐ起動）
powershell -ExecutionPolicy Bypass -File .\scripts\register_autostart.ps1 -StartNow

# 自動起動を解除
powershell -ExecutionPolicy Bypass -File .\scripts\unregister_autostart.ps1
```

## テスト実行

```powershell
uv run pytest
```

## ログ出力先
通常動作時はディスクへのログ書き込みを行いません。警告・エラー発生時のみ以下に記録されます。

`%LOCALAPPDATA%\GreenDot\app.log`
