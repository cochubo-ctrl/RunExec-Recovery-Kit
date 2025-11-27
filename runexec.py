from flask import Flask, request, jsonify
from flask_cors import CORS
import os, subprocess, time
import pwd

app = Flask(__name__)
CORS(app) # CORSを有効化

# 画面(セッション)の名前
SESSION_NAME = "gemini-console"
# ログファイルの名前
LOG_FILE = "gemini_console.log"

@app.get("/")
def health():
    return jsonify(ok=True)

def get_user_xauthority():
    try:
        user_home = pwd.getpwnam('cochubo').pw_dir
    except KeyError:
        user_home = os.path.expanduser('~')
    path = os.path.join(user_home, '.Xauthority')
    if os.path.exists(path): return path
    path_fallback = f"/run/user/{os.getuid()}/gdm/Xauthority"
    if os.path.exists(path_fallback): return path_fallback
    return os.path.join(user_home, '.Xauthority')

def is_screen_running():
    """指定した名前のscreenセッションが起動しているか確認"""
    try:
        # screen -ls の結果に SESSION_NAME が含まれているかチェック
        res = subprocess.run(["screen", "-ls"], capture_output=True, text=True)
        return SESSION_NAME in res.stdout
    except Exception:
        return False

@app.post("/exec")
def exec_cmd():
    data = request.json
    cmd = data.get("cmd", "echo no-cmd")
    
    # 環境設定
    env = os.environ.copy()
    env["DISPLAY"] = ":0"
    env["XAUTHORITY"] = get_user_xauthority()
    env["HOME"] = "/home/cochubo"
    project_root = "/home/cochubo/runexec"
    venv_bin = os.path.join(project_root, "venv", "bin")

    try:
        # 1. セッションがまだなければ、新しい端末でscreenを起動
        if not is_screen_running():
            print(f"[runexec] Starting new session: {SESSION_NAME}")
            
            # v1.7: ウィンドウタイトルを設定 (--title オプション)
            screen_cmd = [
                "gnome-terminal", 
                "--title", f"screen -x {SESSION_NAME}",  # 👈 ここを追加
                "--", 
                "screen", 
                "-L", "-Logfile", LOG_FILE, 
                "-h", "10000", 
                "-S", SESSION_NAME, 
                "-s", "bash"
            ]
            
            subprocess.Popen(
                screen_cmd,
                env=env,
                cwd=project_root
            )
            # 起動待ち
            for _ in range(20):
                if is_screen_running():
                    time.sleep(0.5) 
                    # 初回起動時にvenvを有効化
                    setup_cmd = f"export PATH={venv_bin}:$PATH; clear; echo '=== Gemini Console Started (Logging to {LOG_FILE}) ==='"
                    subprocess.run(["screen", "-S", SESSION_NAME, "-p", "0", "-X", "stuff", f"{setup_cmd}\n"], env=env)
                    break
                time.sleep(0.2)

        # 2. 既存のセッションにコマンドを送信
        print(f"[runexec] Sending command to {SESSION_NAME}: {cmd}")
        subprocess.run(["screen", "-S", SESSION_NAME, "-p", "0", "-X", "stuff", f"{cmd}\n"], env=env)

        return jsonify(ok=True, launched=cmd, mode="single-terminal-logging")

    except Exception as e:
        print(f"[runexec] ❌ ERROR: {e}")
        return jsonify(ok=False, error=str(e)), 500

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8765)
