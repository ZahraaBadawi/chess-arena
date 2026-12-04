# ♞ CHESS ARENA — منصة شطرنج احترافية (ويب + ديسكتوب + PWA)

**Learn, Play, Compete & Build.** مشروع عملي تعليمي لطلاب هندسة البرمجيات بإشراف **المهندس حسن حجار**.
Python Flask + HTML + CSS + JavaScript + Socket.IO + python-chess + Minimax/Alpha-Beta + Stockfish.

## ماذا يوجد في المشروع؟
| الميزة | التفاصيل |
|---|---|
| ضد الحاسوب | 5 مستويات، محركان (Minimax α-β تعليمي / Stockfish)، اختيار اللون، تلميح، تراجع، إيقاف وحفظ للاستكمال، تحليل بعد المباراة، PGN |
| لعب محلي | لاعبان على جهاز واحد، مؤقت اختياري، قلب تلقائي، يعمل دون إنترنت |
| أونلاين | بحث تلقائي بنافذة تصنيف، غرف خاصة برمز ورابط، تحدّي لاعب، تعادل/استسلام/ثأر، إعادة اتصال، محادثة منقّاة مع كتم وإبلاغ |
| قواعد كاملة | تحقق في الخادم بـ python-chess لكل حركة؛ تعادل تلقائي وبالمطالبة؛ FEN/PGN/SAN/UCI؛ استيراد وتصدير PGN |
| الوقت | 1+0، 2+1، 3+0، 5+0، 5+3، 10+0، 15+10، 30+0، مخصص، غير محدود — **الخادم هو المرجع** |
| التصنيف | ELO منفصل لـ Bullet/Blitz/Rapid/Classical، مصنّفة/ودية، ترتيب، رسوم بيانية، 9 إنجازات |
| الحسابات | تجزئة scrypt، صور شخصية آمنة، أصدقاء، حظر، بلاغات، إشعارات، أدوار Guest/Player/Moderator/Admin |
| الإدارة | إحصائيات ورسوم، مستخدمون، أدوار، إيقاف، بلاغات، سجل محادثات مبلَّغ عنها، إنجازات، سجل عمليات |
| الواجهة | 25+ صفحة، 4 أنماط (Luxury / Wooden / Emerald / Neon)، مجموعتا قطع SVG أصلية، ليلي/نهاري، RTL/LTR، سحب وإفلات ولمس ولوحة مفاتيح |
| المنصات | ويب، تطبيق Windows (pywebview + PyInstaller + Inno Setup)، PWA |
| API | REST `/api/v1` + OpenAPI + أحداث Socket.IO موثقة |

## التشغيل على Windows (الطريقة السهلة)
1. **ثبّت Python 3.12 أو أحدث (يدعم 3.14)** من python.org وفعّل خيار *Add python.exe to PATH*.
2. **فك ضغط** `Chess_Arena_FullStack_V1.0.zip`.
3. **انقر مرتين على `setup.bat`** (ينشئ بيئة افتراضية، يثبت المكتبات، ينشئ `.env` بمفتاح سري، يحمّل عميل Socket.IO، ينشئ قاعدة البيانات). يحتاج إنترنت مرة واحدة.
4. **انقر مرتين على `run.bat`** ثم افتح `http://127.0.0.1:5000`.
5. لتطبيق الديسكتوب: **`run_desktop.bat`**. ولبناء EXE: **`build_exe.bat`**.
6. لإنشاء حساب مدير: `flask --app run.py create-admin` (أنت تكتب كلمة المرور؛ لا توجد كلمة افتراضية).

## التشغيل اليدوي (Windows / Linux / macOS)
```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # Linux/macOS: cp .env.example .env   ثم ضع SECRET_KEY
python scripts/fetch_vendor.py    # عميل Socket.IO للعب الأونلاين
python run.py                     # http://127.0.0.1:5000
python -m pytest -v               # الاختبارات
```

## تجربة اللعب الجماعي
- **على نفس الجهاز:** افتح متصفحين مختلفين (أو نافذة عادية + نافذة خاصة)، سجّل حسابين، ثم «ابحث عن منافس» بنفس نظام الوقت في الاثنين، أو أنشئ غرفة خاصة وأرسل الرابط.
- **على جهازين في نفس الشبكة:** شغّل `set HOST=0.0.0.0` ثم `python run.py` وافتح `http://IP-الجهاز:5000` من الجهاز الآخر (للتجربة فقط).
- **من أماكن مختلفة:** يجب نشر الخادم فعلياً على الإنترنت — راجع [docs/DEPLOYMENT_GUIDE_AR.md](docs/DEPLOYMENT_GUIDE_AR.md).

## Stockfish (اختياري)
حمّل Stockfish من stockfishchess.org وضع `stockfish.exe` داخل مجلد `engines/` أو حدد `STOCKFISH_PATH` في `.env`. بدونه يعمل كل شيء بالمحرك التعليمي.

## الوثائق
| الملف | المحتوى |
|---|---|
| [docs/EDUCATIONAL_GUIDE_AR.md](docs/EDUCATIONAL_GUIDE_AR.md) | شرح كل المفاهيم بتشبيهات (المعمارية، Flask، REST، WebSocket، ORM، Minimax، Alpha-Beta، UCI، …) |
| [docs/STUDENT_LEARNING_GUIDE_AR.md](docs/STUDENT_LEARNING_GUIDE_AR.md) | ترتيب قراءة الملفات + 15 تمريناً + أسئلة مراجعة |
| [docs/DIAGRAMS.md](docs/DIAGRAMS.md) | 9 مخططات Mermaid (Use Case، Class، Sequence، Activity، ERD، Component، Deployment، Matchmaking، Validation) |
| [docs/DATABASE.md](docs/DATABASE.md) | قاموس البيانات للجداول الـ 18 |
| [docs/API.md](docs/API.md) | REST + أحداث Socket.IO |
| [docs/DEPLOYMENT_GUIDE_AR.md](docs/DEPLOYMENT_GUIDE_AR.md) | النشر على Ubuntu + Nginx + HTTPS + WebSocket + Docker |
| [docs/USER_GUIDE_AR.md](docs/USER_GUIDE_AR.md) | دليل الاستخدام |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | ما تم اختباره فعلياً وما لم يُشغَّل |
| [docs/ROADMAP_STATUS.md](docs/ROADMAP_STATUS.md) | حالة المراحل الثماني والقيود المعروفة |

## الترخيص
الكود: **GPL-3.0-or-later** (لأن المشروع يستخدم python-chess المرخّصة GPLv3). التفاصيل في `LICENSE` و`THIRD_PARTY_LICENSES.md`.

## إصدارات Python
- المشروع يدعم **Python 3.12 و3.13 و3.14**. ملف `requirements.txt` يحدد **حداً أدنى** لكل مكتبة، فيختار pip تلقائياً أحدث إصدار فيه نسخة جاهزة (wheel) لإصدار Python عندك.
- **تطبيق الديسكتوب على Windows** يعتمد على pywebview الذي يستخدم مكتبة pythonnet. إذا فشل `pip install -r requirements-desktop.txt` على Python 3.14، فابنِ نسخة الديسكتوب بأحدث إصدار تدعمه pythonnet (مثلاً `py -3.13 -m venv .venv-desktop`). منصة الويب نفسها لا تتأثر.
- مهم في VS Code: اختر مفسّر `.venv` (Ctrl+Shift+P ← Python: Select Interpreter) وإلا سيعمل زر ▶ بـ Python العام الذي لا يحتوي المكتبات.
