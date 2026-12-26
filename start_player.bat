@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================================
echo  U-8 サッカー戦術 理論×実例 比較プレイヤー ローカルサーバー起動
echo ============================================================
echo.
echo ブラウザで http://localhost:8000/tactics_study_player.html を開きます。
echo 終了するときはこのウィンドウを閉じてください (Ctrl+C)。
echo.
start "" "http://localhost:8000/tactics_study_player.html"
python -m http.server 8000
