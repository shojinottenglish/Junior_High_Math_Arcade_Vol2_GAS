#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "===================================================================="
echo "  中学数学ゲームアーケード Vol.2（全10大ゲーム）GAS版"
echo "  自分のGoogleアカウントへ ワンクリック自動アップロード (clasp)"
echo "===================================================================="
echo ""

if ! command -v node >/dev/null 2>&1; then
  echo "[ERROR] Node.js が見つかりません。"
  echo "https://nodejs.org/ から Node.js (LTS) をインストールしてから再度実行してください。"
  exit 1
fi

echo "[手順 1/4] 初回のみ Google Apps Script API をオンにしてください:"
echo "  https://script.google.com/home/usersettings"
read -r -p "設定ページをブラウザで開きますか？ (初回は y / 設定済みなら Enter) [y/N]: " OPEN_SET
if [[ "$OPEN_SET" =~ ^[Yy]$ ]]; then
  open "https://script.google.com/home/usersettings" 2>/dev/null || true
  read -r -p "オンにしたら Enter を押してください..." _
fi

echo ""
echo "[手順 2/4] 自分の Google アカウントでログイン"
if [ ! -f "$HOME/.clasprc.json" ]; then
  npx -y @google/clasp login
else
  read -r -p "既存のGoogleログインを使用します。別アカウントに変えますか？ [y/N]: " RELOGIN
  if [[ "$RELOGIN" =~ ^[Yy]$ ]]; then
    npx -y @google/clasp login
  fi
fi

echo ""
echo "[手順 3/4] 自分の Google ドライブにスプレッドシート＆GASプロジェクトを作成"
if [ ! -f ".clasp.json" ]; then
  npx -y @google/clasp create --type sheets --title "中学数学ゲームアーケード Vol.2（全10大ゲーム）GAS版" --rootDir gas
else
  echo "既存の .clasp.json へ上書き更新します。"
fi

echo ""
echo "[手順 4/4] 全ファイル（Code.gs / HTML一式）を一括アップロード中..."
npx -y @google/clasp push --force

echo ""
echo "===================================================================="
echo "  ✅ 自分のGoogleアカウントへのアップロードが完了しました！"
echo "  これから Apps Script エディタを開きます。"
echo "  右上の【デプロイ】→【新しいデプロイ】→【ウェブアプリ】→"
echo "  アクセスできるユーザー【全員】を選んでURLを発行してください！"
echo "===================================================================="
npx -y @google/clasp open-script 2>/dev/null || npx -y @google/clasp open
