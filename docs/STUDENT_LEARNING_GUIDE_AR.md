# دليل الطالب — كيف تدرس مشروع Chess Arena

> المشروع كبير، فلا تقرأه كله دفعة واحدة. **التشبيه:** مثل تعلّم مدينة جديدة — ابدأ بالشارع الرئيسي، ثم الأحياء، ثم الأزقة.

## الخطوة 1 — شغّل المشروع أولاً
1. **ثبّت Python 3.12 أو أحدث (يدعم 3.14)** (مع خيار Add to PATH).
2. **شغّل `setup.bat`** مرة واحدة (أو الأوامر اليدوية في README_AR.md).
3. **شغّل `run.bat`** وافتح `http://127.0.0.1:5000`.
4. **العب مباراة ضد الحاسوب** ومباراة محلية، وسجّل حسابين في متصفحين مختلفين (مثلاً Chrome وFirefox) والعب بينهما أونلاين.

## الخطوة 2 — ترتيب قراءة الملفات

| # | الملف | ماذا ستتعلم |
|---|---|---|
| 1 | `README_AR.md` ثم `docs/EDUCATIONAL_GUIDE_AR.md` | الصورة الكبيرة |
| 2 | `docs/DIAGRAMS.md` | المخططات: من يتكلم مع من |
| 3 | `app/config.py` ثم `app/extensions.py` ثم `app/__init__.py` | Application Factory والإعدادات |
| 4 | `app/models/*.py` + `docs/DATABASE.md` | الجداول والعلاقات |
| 5 | `app/routes/auth.py` + `app/services/user_service.py` | التسجيل وتجزئة كلمات المرور |
| 6 | `app/chess_engine/move_validator.py` ثم `game_rules.py` ثم `board_manager.py` | قواعد الشطرنج في الخادم |
| 7 | `app/chess_engine/evaluation.py` ثم `minimax_engine.py` | **الذكاء الاصطناعي** |
| 8 | `app/services/clock.py` + `app/services/elo.py` | منطق بحت سهل الاختبار |
| 9 | `app/services/game_service.py` | **قلب اللعب الأونلاين** |
| 10 | `app/sockets/*.py` | الأحداث اللحظية |
| 11 | `app/api/*.py` + `docs/API.md` | REST API |
| 12 | `app/static/js/chess-core.js` ثم `board.js` ثم `play-online.js` | الواجهة الأمامية |
| 13 | `desktop/desktop_launcher.py` | تحويل الويب إلى Desktop |
| 14 | `tests/` | كيف نثبت أن الكود يعمل |

## الخطوة 3 — تجارب صغيرة أثناء القراءة
- غيّر قيمة `PIECE_VALUE[chess.KNIGHT]` في `evaluation.py` إلى 400 ولاحظ تغيّر أسلوب لعب الحاسوب.
- اطبع `engine.nodes` بعد البحث بعمق 3 مع وبدون `order_moves` (انظر اختبار alpha-beta).
- أضف `print()` داخل `on_make_move` وراقب الطرفية أثناء مباراة أونلاين.
- شغّل `python -m pytest tests/test_pure_logic.py -v` ثم أفسد سطراً في `elo.py` عمداً وشاهد الاختبار يفشل.

## الخطوة 4 — تمارين ومهام للتطوير (من الأسهل إلى الأصعب)

### مستوى 1 (واجهة وترجمة)
1. أضف Theme خامس (مثلاً "Ocean Blue") في `main.css` وفي إعدادات المستخدم و`THEMES`.
2. أضف لغة ثالثة (فرنسية) بملف `app/translations/fr/messages.json` وعدّل `LANGUAGES`.
3. أضف صوتاً جديداً عند "الترقية" في `scripts/generate_assets.py` و`Sound.forMove`.

### مستوى 2 (Back-End)
4. أضف إنجازاً جديداً "فاز 3 مرات متتالية" (`condition_type = streak`) في `achievement_service.py`.
5. أضف Endpoint جديداً: `GET /api/v1/users/<username>/games` مع Pagination.
6. أضف نظام وقت جديداً "3+2" في `TIME_CONTROLS` واكتب له اختباراً.
7. أضف حقل "تاريخ الميلاد" للملف الشخصي مع Migration: `flask db migrate` ثم `flask db upgrade`.

### مستوى 3 (ذكاء اصطناعي)
8. أضف **Transposition Table** (قاموس بمفتاح `board._transposition_key()`) إلى `MinimaxEngine` وقِس تحسن السرعة.
9. أضف **Killer Moves** إلى `order_moves`.
10. أضف مكافأة "البيدق الحر Passed Pawn" إلى `evaluation.py` مع اختبار.
11. اكتب صفحة "ألغاز الشطرنج Puzzles" تعرض وضعيات FEN ويجب إيجاد كش مات بحركة.

### مستوى 4 (أنظمة)
12. فعّل Redis كـ `SOCKETIO_MESSAGE_QUEUE` وشغّل خادمين خلف Nginx مع `ip_hash` (راجع دليل النشر).
13. أضف وضع **المشاهدة Spectator** (حالياً فقط اللاعبون يدخلون المباراة) مع غرفة `spectate:<id>`.
14. اكتب اختبارات Playwright تفتح متصفحين وتلعب مباراة كاملة.
15. أضف تطبيق Flutter يستخدم `/api/v1/auth/token` و Socket.IO.

## الخطوة 5 — أسئلة مراجعة (للمناقشة الشفهية)
1. لماذا لا نثق بمؤقت JavaScript لتحديد الخاسر بالوقت؟
2. ما الفرق بين تعادل *تلقائي* وتعادل *بالمطالبة*؟ أعطِ مثالين لكل منهما.
3. كيف يمنع النظام تسجيل الحركة نفسها مرتين إذا ضغط اللاعب مرتين بسرعة؟
4. ماذا يحدث لو أُغلق المتصفح أثناء المباراة؟ تتبّع الكود من `on_disconnect` إلى `abandon`.
5. لماذا نعيد ترميز الصورة الشخصية بـ Pillow بدل حفظها كما هي؟
6. ما فائدة `version_id_col` في جدول `games`؟
7. لماذا Alpha-Beta يعطي **نفس** نتيجة Minimax لكن أسرع؟
8. لماذا لا يستطيع تطبيق PWA تشغيل محرك Python دون إنترنت؟
