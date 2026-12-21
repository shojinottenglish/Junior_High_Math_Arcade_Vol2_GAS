@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
chcp 65001 >nul 2>nul

echo ====================================================================
echo   中学数学ゲームアーケード Vol.2（全10大ゲーム）GAS版
echo   自分のGoogleアカウントへ ワンクリック自動アップロード (clasp)
echo ====================================================================
echo.

where node >nul 2>nul
if errorlevel 1 (
  echo [INFO] Node.js が見つかりませんでした。
  set "INST_NODE="
  set /p INST_NODE="Node.js (LTS) を winget で自動インストールしますか？ [Y/n]: "
  if /i "!INST_NODE!"=="n" (
    echo https://nodejs.org/ から Node.js をインストールしてから再度実行してください。
    pause
    exit /b 1
  )
  winget install -e --id OpenJS.NodeJS.LTS --scope user --accept-package-agreements --accept-source-agreements
  echo.
  echo [完了] Node.js のインストール後、もう一度このファイルをダブルクリックしてください！
  pause
  exit /b 0
)

echo [手順 1/4] Google Apps Script API の有効化確認（初回のみ）
echo   まだオンにしていない場合は、ブラウザで次のページを開き
echo   「Google Apps Script API」を【オン】にしてください:
echo   https://script.google.com/home/usersettings
echo.
set "OPEN_SET="
set /p OPEN_SET="設定ページをブラウザで開きますか？ (初回は Y / 設定済みなら Enter) [y/N]: "
if /i "!OPEN_SET!"=="y" (
  start "" "https://script.google.com/home/usersettings"
  echo   → オンにしたら、この画面に戻って何かキーを押してください。
  pause
)

echo.
echo [手順 2/4] 自分の Google アカウントでログイン（初回のみブラウザが開きます）
if not exist "%USERPROFILE%\.clasprc.json" (
  call npx -y @google/clasp login
  if errorlevel 1 goto :ERR
) else (
  echo   既存の Google ログイン情報を使用します。
  set "RELOGIN="
  set /p RELOGIN="別の Google アカウントに切り替えたい場合は y を入力 [y/N]: "
  if /i "!RELOGIN!"=="y" (
    call npx -y @google/clasp login
    if errorlevel 1 goto :ERR
  )
)

echo.
echo [手順 3/4] 自分の Google ドライブにスプレッドシート＆GASプロジェクトを作成
if not exist ".clasp.json" (
  call npx -y @google/clasp create --type sheets --title "中学数学ゲームアーケード Vol.2（全10大ゲーム）GAS版" --rootDir gas
  if errorlevel 1 goto :ERR
) else (
  echo   既存の .clasp.json（作成済みGASプロジェクト）へ上書き更新します。
)

echo.
echo [手順 4/4] 全ファイル（Code.gs / HTML一式）を一括アップロード中...
call npx -y @google/clasp push --force
if errorlevel 1 goto :ERR

echo.
echo ====================================================================
echo   ✅ 自分のGoogleアカウントへのアップロードが完了しました！
echo ====================================================================
echo   これから Apps Script エディタをブラウザで開きます。
echo   あとは右上の青い【デプロイ】→【新しいデプロイ】→
echo     ・種類: ウェブアプリ
echo     ・次のユーザーとして実行: 自分
echo     ・アクセスできるユーザー: 全員
echo   を選んで【デプロイ】を押すだけでURLが発行されます！
echo ====================================================================
echo.
call npx -y @google/clasp open-script 2>nul || call npx -y @google/clasp open
pause
exit /b 0

:ERR
echo.
echo [ERROR] 途中でエラーが発生しました。上のメッセージを確認してください。
echo   ※「User has not enabled the Apps Script API」が出た場合は
echo     https://script.google.com/home/usersettings で API を【オン】にして
echo     もう一度実行してください。
pause
exit /b 1
