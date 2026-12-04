# دليل النشر على خادم Linux (Ubuntu VPS)

> **مهم:** اللعب الأونلاين بين أماكن مختلفة يحتاج أن يكون الخادم المركزي **منشوراً فعلاً** على الإنترنت. هذا الدليل يشرح كيف.
> **التشبيه:** حتى الآن المطعم في بيتك (127.0.0.1). الآن سنستأجر محلاً في شارع رئيسي (VPS)، ونعلّق لافتة (Domain)، ونضع باباً آمناً (HTTPS).

## الخطوة 0 — ما تحتاجه
- خادم VPS بنظام Ubuntu 22.04 أو 24.04 (1 GB RAM يكفي للبداية).
- اسم نطاق (Domain) أو نطاق فرعي مثل `chess.example.com` يشير سجل **A** فيه إلى IP الخادم (من لوحة مزوّد النطاق).

## الخطوة 1 — تجهيز الخادم
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git nginx postgresql redis-server stockfish certbot python3-certbot-nginx
sudo adduser --system --group --home /opt/chess-arena chess
```

## الخطوة 2 — قاعدة البيانات PostgreSQL
```bash
sudo -u postgres psql -c "CREATE USER chess WITH PASSWORD 'ضع_كلمة_مرور_قوية';"
sudo -u postgres psql -c "CREATE DATABASE chess_arena OWNER chess;"
```

## الخطوة 3 — رفع الكود والبيئة الافتراضية
```bash
sudo -u chess git clone https://github.com/<you>/chess-arena.git /opt/chess-arena
cd /opt/chess-arena
sudo -u chess python3 -m venv .venv
sudo -u chess .venv/bin/pip install -r requirements-prod.txt
sudo -u chess .venv/bin/python scripts/fetch_vendor.py
```

## الخطوة 4 — متغيرات البيئة
```bash
sudo -u chess cp deployment/.env.production.example .env
sudo -u chess nano .env
```
- `SECRET_KEY`: ولّده بـ `python3 -c "import secrets; print(secrets.token_hex(32))"`.
- `DATABASE_URL`: `postgresql://chess:PASSWORD@localhost:5432/chess_arena`
- `CORS_ALLOWED_ORIGINS=https://chess.example.com`
- لا ترفع ملف `.env` إلى GitHub أبداً.

## الخطوة 5 — إنشاء الجداول وحساب المدير
```bash
cd /opt/chess-arena
sudo -u chess bash -c 'set -a; source .env; set +a; .venv/bin/flask --app wsgi.py db migrate -m "initial schema"; .venv/bin/flask --app wsgi.py db upgrade'
sudo -u chess bash -c 'set -a; source .env; set +a; .venv/bin/flask --app wsgi.py create-admin'
```
(لا يوجد مدير بكلمة مرور افتراضية: أنت تكتب كلمة المرور بنفسك.)

## الخطوة 6 — تشغيل التطبيق كخدمة systemd
```bash
sudo cp deployment/chess-arena.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now chess-arena
sudo systemctl status chess-arena
curl http://127.0.0.1:8000/health      # يجب أن يرد {"status":"ok"}
```
**لماذا Gunicorn بعملية واحدة (`-w 1 --threads 100`)؟** لأن غرف Socket.IO وخرائط الاتصالات موجودة في ذاكرة العملية. عملية واحدة بعدة Threads تكفي لمئات اللاعبين. لا نستخدم خادم التطوير `flask run` في الإنتاج.

## الخطوة 7 — Nginx و WebSocket
```bash
sudo cp deployment/nginx.conf /etc/nginx/sites-available/chess-arena
sudo sed -i 's/chess.example.com/نطاقك/g' /etc/nginx/sites-available/chess-arena
sudo ln -s /etc/nginx/sites-available/chess-arena /etc/nginx/sites-enabled/
```
النقطة الأهم في الملف هي قسم `/socket.io/`:
```nginx
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;     # ترقية الاتصال إلى WebSocket
proxy_set_header Connection "upgrade";
proxy_read_timeout 3600s;                   # المباراة قد تطول
```

## الخطوة 8 — HTTPS مجاني (Let's Encrypt)
```bash
sudo certbot --nginx -d chess.example.com
sudo nginx -t && sudo systemctl reload nginx
```
بعدها يصبح الاتصال `https://` و `wss://` تلقائياً، وتُفعّل الكوكيز الآمنة (`SESSION_COOKIE_SECURE`) في إعداد الإنتاج. التجديد تلقائي عبر certbot.

## الخطوة 9 — النسخ الاحتياطي والسجلات
```bash
sudo crontab -u postgres -e
# أضف السطر:
0 3 * * * /opt/chess-arena/deployment/backup.sh
journalctl -u chess-arena -f             # سجل الخدمة
tail -f /opt/chess-arena/instance/logs/chess_arena.log
```

## الخطوة 10 — ربط تطبيق الديسكتوب بالخادم
في تطبيق Windows: القائمة ← **Server settings / إعدادات الخادم** ← اكتب `https://chess.example.com` ← ثم **Online mode**.
الآن لاعب من المتصفح ولاعب من تطبيق الديسكتوب يلعبان معاً لأنهما متصلان بنفس الخادم.

## بديل سريع: Docker Compose
```bash
cp .env.example .env     # عدّل SECRET_KEY و POSTGRES_PASSWORD
docker compose up -d --build
```
يشغّل: التطبيق + PostgreSQL + Redis + Nginx. أضف HTTPS أمامه (certbot على المضيف أو Traefik).

## التوسع لأكثر من عملية أو خادم
**التشبيه:** إذا فتحت فرعين للمطعم، يحتاج الطبّاخون "لوح إعلانات مشترك" ليعرف كل فرع طلبات الآخر — هذا هو Redis.
1. ضع `SOCKETIO_MESSAGE_QUEUE=redis://localhost:6379/0` و `RATELIMIT_STORAGE_URI=redis://localhost:6379/1`.
2. شغّل عدة نسخ Gunicorn (كل نسخة `-w 1`) على منافذ مختلفة.
3. في Nginx استخدم `ip_hash;` داخل `upstream` (**Sticky Sessions**) لأن Socket.IO يحتاج أن يبقى العميل على نفس العملية أثناء المصافحة.
4. حالة المباريات محفوظة في PostgreSQL أصلاً، لذلك أي عملية تستطيع خدمة أي مباراة.
5. ملاحظة: الأقفال الحالية (`threading.Lock`) تحمي داخل العملية الواحدة؛ بين العمليات يحمي **Optimistic Locking** (عمود `version`) من التعارض.

## قائمة فحص الأمان قبل الإطلاق
- [ ] `APP_ENV=production` و `SECRET_KEY` عشوائي طويل.
- [ ] HTTPS يعمل و `http://` يعيد التوجيه.
- [ ] جدار ناري: `sudo ufw allow OpenSSH && sudo ufw allow 'Nginx Full' && sudo ufw enable` (المنفذ 8000 غير مفتوح للخارج).
- [ ] حساب المدير بكلمة مرور قوية خاصة.
- [ ] النسخ الاحتياطي يعمل.
