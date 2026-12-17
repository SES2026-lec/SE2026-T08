"""ご近所けいじばん(プロトタイプ / Flask版)

準備:  pip install flask
起動:  python app.py
表示:  http://127.0.0.1:5000

データと会話の履歴は、同じフォルダの data.json に保存します(消すと初期化)。

チャットの返信は、決まった文のダミーです。
"""
import json
import math
import secrets
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template_string, request, session, url_for

app = Flask(__name__)
BASE = Path(__file__).resolve().parent
KEY_FILE = BASE / "secret.key"
if not KEY_FILE.exists():
    KEY_FILE.write_text(secrets.token_hex(32), encoding="utf-8")
app.secret_key = KEY_FILE.read_text(encoding="utf-8")  # 再起動後も同じ利用者と分かるようにする
DATA_FILE = BASE / "data.json"


HOBBIES = {"読書": "📚", "映画": "🎬", "料理": "🍳", "散歩": "🚶", "ゲーム": "🎮", "音楽": "🎵", "スポーツ": "⚽", "園芸": "🌱"}
QUESTIONS = [
    {"text": "誰かと会話するとき、どちらが好き？", "a": "複数人でワイワイ話す", "b": "少人数でじっくり話す"},
    {"text": "休日に予定がなくなったら？", "a": "自分から新しい予定を立てる", "b": "予定を入れず自由に過ごす"},
    {"text": "何かを決めるとき、どちらを重視する？", "a": "自分がやってみたいと思う気持ち", "b": "失敗しないか、事前の情報"},
    {"text": "物事に取り組むときは？", "a": "計画を立ててから進める", "b": "まず行動してから考える"},
    {"text": "食事をするなら？", "a": "新しいお店を開拓したい", "b": "お気に入りのお店に何度も行きたい"},
    {"text": "休日に誰かから遊びに誘われたら？", "a": "予定が合えば積極的に参加する", "b": "予定や気分を考えてから決める"},
    {"text": "友人との関係はどちらが理想？", "a": "頻繁に連絡を取り合う関係", "b": "必要なときに連絡を取り合う関係"},
    {"text": "休日の過ごし方はどちらが好き？", "a": "外に出かけて新しいことを楽しむ", "b": "家でゆっくり自分の時間を楽しむ"},
    {"text": "新しい趣味を始めるなら？", "a": "友人と一緒に始めたい", "b": "まずは一人で挑戦してみたい"},
]
# 各軸について、どの質問のどちらの回答を高い点数として扱うか
# 回答値は A=1、B=2
AXES = [
    ("社交性", [(0, 1), (6, 1), (8, 1)]),
    ("計画性", [(2, 2), (3, 1)]),
    ("チャレンジ", [(2, 1), (4, 1), (7, 1), (8, 2)]),
    ("行動力", [(1, 1), (3, 2), (5, 1), (7, 1)]),
    ("つながり", [(0, 1), (5, 1), (6, 1), (8, 1)]),
]
STARTERS = ["はじめまして!よろしくお願いします😊", "趣味が近そうでうれしいです!", "おすすめがあれば教えてください"]
# answers はサーバー内だけで使い、画面には出さない
RESIDENTS = {
    1: {"name": "さくら", "icon": "🌸", "color": "#ffe0ea", "hobbies": ["料理", "園芸", "読書"], "answers": [2, 2, 2, 1, 2, 2, 2, 2, 2], "bio": "ベランダで野菜を育てています。"},
    2: {"name": "けんた", "icon": "🏃", "color": "#dcecff", "hobbies": ["スポーツ", "ゲーム", "映画"], "answers": [1, 1, 1, 2, 1, 1, 1, 1, 1], "bio": "朝にランニングをしています。"},
    3: {"name": "みどり", "icon": "☕", "color": "#e1f3df", "hobbies": ["散歩", "音楽", "読書"], "answers": [2, 2, 2, 1, 2, 2, 2, 2, 2], "bio": "静かなカフェが好きです。"},
    4: {"name": "ゆうと", "icon": "🎧", "color": "#ece4ff", "hobbies": ["映画", "音楽", "料理"], "answers": [2, 1, 1, 2, 1, 1, 1, 1, 1], "bio": "映画の感想を話したいです。"},
}


def load_users():
    if not DATA_FILE.exists():
        return {}
    users = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    for u in users.values():
        u["chats"] = {int(k): v for k, v in u["chats"].items()}
        u["blocked"] = set(u["blocked"])
        if len(u["answers"]) != len(QUESTIONS):
            u["answers"] = []
    return users


USERS = load_users()  # セッションID -> 利用者の情報



LAYOUT = """<!DOCTYPE html>
<html lang="ja"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ご近所けいじばん</title>
<link rel="stylesheet" href="{{ url_for('static', filename='style.css') }}">
</head>
<body><div class="app">
<header>ご近所けいじばん<small>A/B性格診断で、気の合うご近所さんを見つけよう</small></header>
<main>
{% for m in get_flashed_messages() %}<p class="note" role="status">{{ m }}</p>{% endfor %}
__BODY__
</main>
<nav>{% for ep, label, icon in [("profile","わたし","🪪"),("quiz","アンケート","📝"),("match","ご近所さん","🏠"),("history","おはなし","✉️")] %}
<a href="{{ url_for(ep) }}" class="{{ 'on' if (request.endpoint == ep or (ep == 'quiz' and request.endpoint == 'result')) }} {{ 'off' if (ep == 'quiz' and not user.name) or (ep in ['match','history'] and not (user.name and user.answers)) }}"><span>{{ icon }}</span>{{ label }}</a>{% endfor %}</nav>
</div></body></html>"""

PROFILE = """
<div class="hero"><div>🏢🌳</div><h2>ご近所さんと、ゆるくつながろう</h2><p class="muted">登録は1分ほど。まずは呼ばれたい名前から。</p></div>
<p class="note">利用条件: 18歳以上のマンション住民のみ。複数アカウント、虚偽の情報、他人の写真、迷惑なメッセージや勧誘は禁止です。入力内容はマッチングとチャットにのみ利用します。</p>
<form method="post">
<label for="name">ニックネーム</label><input type="text" id="name" name="name" maxlength="20" required placeholder="例: はる" value="{{ user.name }}">
<label for="bio">ひとこと</label><textarea id="bio" name="bio" rows="3" maxlength="100">{{ user.bio }}</textarea>
<label>趣味(1つ以上)</label><div class="chips">
{% for h, icon in hobbies.items() %}<label><input type="checkbox" name="hobbies" value="{{ h }}" {{ 'checked' if h in user.hobbies }}><span class="chip">{{ icon }} {{ h }}</span></label>{% endfor %}
</div>
<label><input type="checkbox" name="agreed" required> 18歳以上で、利用条件に同意します</label>
<button class="btn">性格診断へ</button></form>
"""

QUIZ = """
<h2>あなたはどっち派？</h2>
<p class="muted"><span id="done">0</span> / {{ questions|length }} 問 回答済み<br>それぞれ、今の自分に近い方を選んでください。</p>
<div class="bar"><div id="fill" style="width:0"></div></div>
<form method="post" id="quiz-form">
{% for q in questions %}{% set i = loop.index0 %}
<div class="card question-card">
  <div class="question-number">QUESTION {{ '%02d' % loop.index }}</div>
  <strong class="question-text">{{ q.text }}</strong>
  <div class="ab-choices">
    <label class="ab-option">
      <input type="radio" name="q{{ i }}" value="1" required {{ 'checked' if user.answers and user.answers|length > i and user.answers[i] == 1 }}>
      <span class="ab-letter">A</span><span class="ab-copy">{{ q.a }}</span>
    </label>
    <label class="ab-option">
      <input type="radio" name="q{{ i }}" value="2" required {{ 'checked' if user.answers and user.answers|length > i and user.answers[i] == 2 }}>
      <span class="ab-letter">B</span><span class="ab-copy">{{ q.b }}</span>
    </label>
  </div>
</div>
{% endfor %}
<button class="btn">診断結果を見る</button>
</form>
<script>
function progress() {
  const done = document.querySelectorAll('.ab-choices input:checked').length;
  document.getElementById('done').textContent = done;
  document.getElementById('fill').style.width = (done / {{ questions|length }} * 100) + '%';
}
document.getElementById('quiz-form').addEventListener('change', progress);
progress();
</script>
"""

RESULT = """
<h2>{{ user.name }}さんの診断結果</h2><p class="muted">この結果は、あなたにだけ表示されます。</p>
<div class="card"><svg class="radar" viewBox="0 0 320 270" role="img" aria-label="A/B回答から算出した性格傾向の五角形グラフ">
{% for g in grids %}<polygon class="grid" points="{{ g }}"/>{% endfor %}
<polygon class="value" points="{{ value }}"/>
{% for name, x, y in labels %}<text x="{{ x }}" y="{{ y }}" text-anchor="middle">{{ name }}</text>{% endfor %}
</svg></div>
<div class="card"><table><tr><th>項目</th><th>傾向(5点満点)</th></tr>
{% for name, v in scores %}<tr><td>{{ name }}</td><td>{{ '%.1f' % v }}</td></tr>{% endfor %}</table></div>
<p class="note">性格診断は目安です。性格を決めつけるものではありません。</p>
<a class="btn" href="{{ url_for('match') }}">ご近所さんを見る</a>
"""

MATCH = """
<h2>{{ user.name }}さんと話が合いそうなご近所さん</h2>
<a class="btn sub" href="{{ url_for('result') }}">わたしの診断結果を見る</a>
<p class="note">性格診断は目安です。相性や人間関係の成立を保証するものではありません。</p>
{% for rid, r, score in matches %}<div class="card">
<div class="head"><div class="avatar" style="background:{{ r.color }}">{{ r.icon }}</div><div class="who">{{ r.name }}さん</div>
<div class="score">{{ score }}%<small>話が合う目安</small></div></div>
<p>{{ r.bio }}</p>
{% for h in r.hobbies %}<span class="tag {{ 'same' if h in user.hobbies }}">{{ hobbies[h] }} {{ h }}{{ '(共通)' if h in user.hobbies }}</span>{% endfor %}
<a class="btn" href="{{ url_for('chat', rid=rid) }}">✉️ あいさつする</a></div>
{% else %}<p>表示できる住民がいません。</p>{% endfor %}
"""

HISTORY = """
<h2>おはなしの履歴</h2>
{% for rid, r, last in talks %}<a class="card item" href="{{ url_for('chat', rid=rid) }}">
<div class="avatar" style="background:{{ r.color }}">{{ r.icon }}</div>
<div class="who"><strong>{{ r.name }}さん</strong><p>{{ last.text }}</p></div></a>
{% else %}<p class="muted">まだ履歴はありません。「ご近所さん」から話しかけてみましょう。</p>{% endfor %}
"""

CHAT = """
<a class="btn sub" href="{{ url_for('history') }}">← 履歴一覧へ</a>

<div class="head"><div class="avatar" style="background:{{ r.color }}">{{ r.icon }}</div><div class="who">{{ r.name }}さん</div></div>
<div class="row">
<form method="post" action="{{ url_for('report', rid=rid) }}"><button class="btn sub">通報</button></form>
<form method="post" action="{{ url_for('block', rid=rid) }}" onsubmit="return confirm('ブロックしますか?')"><button class="btn sub">ブロック</button></form>
</div>
{% for m in log %}<div class="msg {{ 'me' if m.me }}">{{ m.text }}<span class="time">{{ m.at }}</span></div>{% endfor %}
{% if not log %}<p class="muted">最初のひとことに迷ったら、タップして送れます</p>
<form method="post" class="chips">{% for t in starters %}<button class="chip" name="text" value="{{ t }}">{{ t }}</button>{% endfor %}</form>{% endif %}
<form method="post" class="send" onsubmit="const b=this.querySelector('button');b.disabled=true;b.textContent='返信中…'"><input type="text" name="text" maxlength="200" required placeholder="メッセージを入力"><button class="btn">送信</button></form>
"""


def current_user():
    sid = session.setdefault("sid", secrets.token_hex(16))
    return USERS.setdefault(sid, {"name": "", "bio": "", "hobbies": [], "answers": [], "chats": {}, "blocked": set()})


def save_users():
    data = {sid: {**u, "blocked": list(u["blocked"])} for sid, u in USERS.items()}
    tmp = DATA_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DATA_FILE)


@app.after_request
def persist(response):
    if request.method == "POST":
        save_users()
    return response


def page(body, **context):
    return render_template_string(LAYOUT.replace("__BODY__", body), user=current_user(), hobbies=HOBBIES, **context)


def score(user, resident):
    """相性 = 性格の近さ70% + 趣味の一致30%"""
    diff = sum(a != b for a, b in zip(resident["answers"], user["answers"]))
    personality = 1 - diff / len(QUESTIONS)
    shared = len(set(resident["hobbies"]) & set(user["hobbies"]))
    hobby = shared / min(len(resident["hobbies"]), len(user["hobbies"]))
    return int((personality * 0.7 + hobby * 0.3) * 100 + 0.5)


def ready(user):
    return bool(user["name"] and user["hobbies"] and user["answers"])


@app.route("/", methods=["GET", "POST"])
def profile():
    user = current_user()
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:20]
        chosen = [h for h in request.form.getlist("hobbies") if h in HOBBIES]
        if name and chosen and request.form.get("agreed"):
            user.update(name=name, bio=request.form.get("bio", "")[:100], hobbies=chosen)
            return redirect(url_for("quiz"))
        flash("ニックネーム、趣味、同意のチェックを確認してね")
    return page(PROFILE)


@app.route("/quiz", methods=["GET", "POST"])
def quiz():
    user = current_user()
    if not user["name"]:
        flash("まずはプロフィールを登録してね")
        return redirect(url_for("profile"))
    if request.method == "POST":
        answers = [request.form.get(f"q{i}", type=int) for i in range(len(QUESTIONS))]
        if all(a in (1, 2) for a in answers):
            user["answers"] = answers
            return redirect(url_for("result"))
        flash("まだ答えていない質問があるよ")
    return page(QUIZ, questions=QUESTIONS)


def point(i, radius):
    t = math.pi * 2 * i / 5 - math.pi / 2
    return round(160 + radius * math.cos(t), 1), round(140 + radius * math.sin(t), 1)


def polygon(radii):
    return " ".join("{},{}".format(*point(i, r)) for i, r in enumerate(radii))


@app.route("/result")
def result():
    user = current_user()
    if not ready(user):
        flash("プロフィール登録と性格診断を先に済ませてね")
        return redirect(url_for("profile"))
    a = user["answers"]
    scores = []
    for name, items in AXES:
        points = [5 if a[index] == preferred else 1 for index, preferred in items]
        scores.append((name, sum(points) / len(points)))
    labels = [(name, point(i, 122)[0], point(i, 122)[1] + 4) for i, (name, _) in enumerate(AXES)]
    return page(RESULT, scores=scores, labels=labels,
                grids=[polygon([n * 20] * 5) for n in range(1, 6)],
                value=polygon([v * 20 for _, v in scores]))


@app.route("/match")
def match():
    user = current_user()
    if not ready(user):
        flash("プロフィール登録と性格診断を先に済ませてね")
        return redirect(url_for("profile"))
    matches = [(rid, r, score(user, r)) for rid, r in RESIDENTS.items() if rid not in user["blocked"]]
    matches.sort(key=lambda m: m[2], reverse=True)
    return page(MATCH, matches=matches)


def resident_or_404(user, rid):
    if not ready(user) or rid not in RESIDENTS or rid in user["blocked"]:
        abort(404)
    return RESIDENTS[rid]


@app.route("/chat/<int:rid>", methods=["GET", "POST"])
def chat(rid):
    user = current_user()
    r = resident_or_404(user, rid)
    log = user["chats"].setdefault(rid, [])
    if request.method == "POST":
        text = request.form.get("text", "").strip()[:200]
        if text:
            now = datetime.now().strftime("%m/%d %H:%M")
            log.append({"me": True, "text": text, "at": now})
            log.append({"me": False, "text": "メッセージありがとうございます!(自動返信のダミーです)", "at": now})
        return redirect(url_for("chat", rid=rid))
    return page(CHAT, r=r, rid=rid, log=log, starters=STARTERS, )


@app.route("/history")
def history():
    user = current_user()
    talks = [(rid, RESIDENTS[rid], log[-1]) for rid, log in user["chats"].items() if log and rid not in user["blocked"]]
    talks.sort(key=lambda t: t[2]["at"], reverse=True)
    return page(HISTORY, talks=talks)


@app.post("/report/<int:rid>")
def report(rid):
    resident_or_404(current_user(), rid)
    flash("通報を受け付けました。運営が確認します(ダミー)")
    return redirect(url_for("chat", rid=rid))


@app.post("/block/<int:rid>")
def block(rid):
    user = current_user()
    resident_or_404(user, rid)
    user["blocked"].add(rid)
    return redirect(url_for("match"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
