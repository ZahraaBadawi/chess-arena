# Chess Arena — المخططات الهندسية (Mermaid)

> تُعرض هذه المخططات تلقائياً على GitHub وفي VS Code (إضافة Markdown Preview Mermaid).

## 1. Use Case Diagram — حالات الاستخدام

```mermaid
flowchart LR
    Guest([زائر Guest])
    Player([لاعب Player])
    Mod([مشرف Moderator])
    Admin([مدير Administrator])

    subgraph Chess Arena
        UC1[اللعب ضد الحاسوب]
        UC2[اللعب المحلي]
        UC3[تعلّم القواعد]
        UC4[إنشاء حساب / تسجيل دخول]
        UC5[البحث عن منافس]
        UC6[غرفة خاصة + رابط دعوة]
        UC7[تحدّي صديق]
        UC8[المحادثة أثناء المباراة]
        UC9[الأصدقاء والحظر والإبلاغ]
        UC10[التصنيف والإحصائيات والإنجازات]
        UC11[تحليل المباريات]
        UC12[معالجة البلاغات وإيقاف الحسابات]
        UC13[إدارة الصلاحيات والإنجازات وسجل العمليات]
    end

    Guest --> UC1 & UC2 & UC3 & UC4 & UC11
    Player --> UC5 & UC6 & UC7 & UC8 & UC9 & UC10
    Player -.يرث.-> Guest
    Mod --> UC12
    Mod -.يرث.-> Player
    Admin --> UC13
    Admin -.يرث.-> Mod
```

## 2. Class Diagram — أهم الأصناف

```mermaid
classDiagram
    class User {
      +int id
      +str username
      +str email
      +str password_hash
      +str role
      +bool is_banned
      +bool is_online
      +set_password(p)
      +check_password(p) bool
      +has_role(role) bool
      +rating_for(category) int
    }
    class Game {
      +str public_id
      +str mode
      +bool rated
      +str time_control
      +int white_time_ms
      +int black_time_ms
      +str status
      +str result
      +str termination
      +int move_count
      +int version
      +color_of(user_id) str
      +is_player(user_id) bool
    }
    class GameMove { +int ply +str uci +str san +str fen_after }
    class PlayerRating { +str category +int rating +int peak_rating +int games }
    class GameService {
      +create_online_game()
      +make_move(game_id, user_id, uci, ply)
      +resign() +offer_draw() +claim_draw()
      +check_timeout() +abandon()
      +finish_game(game, outcome)
    }
    class ChessClock { +press(white, elapsed, plies) +remaining() +flagged() }
    class MinimaxEngine { +search(board) SearchResult +minimax() +quiescence() +order_moves() }
    class StockfishEngine { +best_move(board, level) +analyse(board) }
    class RatingService { +apply_game_result(game) }

    User "1" --> "*" PlayerRating
    Game "1" *-- "*" GameMove
    User "2" <-- "*" Game : white / black
    GameService ..> Game
    GameService ..> ChessClock
    GameService ..> RatingService
    RatingService ..> PlayerRating
    AIService ..> MinimaxEngine
    AIService ..> StockfishEngine
```

## 3. Sequence Diagram — تنفيذ حركة أونلاين

```mermaid
sequenceDiagram
    participant A as متصفح اللاعب A
    participant S as Flask-SocketIO
    participant G as GameService
    participant DB as قاعدة البيانات
    participant B as متصفح اللاعب B
    A->>S: make_move {game_id, uci:"e2e4", ply:0}
    S->>S: هل المستخدم مسجّل؟ (Flask-Login)
    S->>G: make_move(game_id, user_id, uci, ply)
    G->>DB: قراءة المباراة (populate_existing)
    G->>G: لاعب في المباراة؟ دوره؟ ply صحيح؟
    G->>G: حساب الوقت بتوقيت الخادم (ChessClock)
    G->>G: التحقق بالقواعد (python-chess)
    G->>DB: حفظ الحركة + الوقت (Optimistic Locking)
    G-->>S: النتيجة
    S-->>A: move_accepted
    S-->>A: board_updated + clock_updated
    S-->>B: board_updated + clock_updated
```

## 4. Activity Diagram — دورة حياة المباراة

```mermaid
flowchart TD
    Start((بداية)) --> Mode{نمط اللعب؟}
    Mode -->|ضد الحاسوب| AI[اختيار اللون والمستوى والمحرك]
    Mode -->|محلي| Local[اختيار نظام الوقت]
    Mode -->|أونلاين| Login{مسجّل دخول؟}
    Login -->|لا| Auth[تسجيل الدخول] --> Login
    Login -->|نعم| How{كيف؟}
    How --> MM[بحث تلقائي] & Room[غرفة خاصة] & Ch[تحدّي]
    MM & Room & Ch --> Created[إنشاء المباراة في قاعدة البيانات]
    AI & Local & Created --> Play[دور اللاعب: اختيار حركة]
    Play --> Valid{حركة قانونية؟}
    Valid -->|لا| Play
    Valid -->|نعم| Apply[تطبيق الحركة + المؤقت]
    Apply --> Over{انتهت؟ كش مات / تعادل / وقت / استسلام}
    Over -->|لا| Play
    Over -->|نعم| Result[حفظ النتيجة + التصنيف مرة واحدة]
    Result --> Analyse[تحليل / مباراة جديدة] --> End((نهاية))
```

## 5. ERD — مخطط قاعدة البيانات

```mermaid
erDiagram
    users ||--|| user_profiles : has
    users ||--|| user_settings : has
    users ||--o{ player_ratings : has
    users ||--o{ rating_history : has
    users ||--o{ friendships : requests
    users ||--o{ blocked_users : blocks
    users ||--o{ notifications : receives
    users ||--o{ reports : "reports / is reported"
    users ||--o{ audit_logs : performs
    users ||--o{ user_achievements : unlocks
    achievements ||--o{ user_achievements : awarded
    users ||--o{ games : "plays white / black"
    games ||--o{ game_moves : contains
    games ||--o{ messages : chat
    games ||--o{ rating_history : causes
    game_rooms ||--o| games : starts
    users ||--o{ game_rooms : hosts
    users ||--o{ game_invites : "sends / receives"
    users ||--o| matchmaking_queue : waits
    reports }o--o| messages : about
```

## 6. Component Diagram — مكوّنات النظام

```mermaid
flowchart TB
    subgraph Client[الواجهة الأمامية]
      UI[Jinja2 Templates + CSS Themes]
      Board[board.js — الرقعة التفاعلية]
      Core[chess-core.js — قواعد JS]
      Sock[Socket.IO client]
      SW[service-worker.js — PWA]
    end
    subgraph Server[Flask Application]
      Routes[Blueprints: main, auth, play, dashboard, admin]
      API[REST API /api/v1]
      Events[Socket.IO events]
      Services[Service Layer]
      Engine[chess_engine: validator, rules, minimax, stockfish]
      Repo[Repositories]
      Models[SQLAlchemy Models]
    end
    DB[(SQLite / PostgreSQL)]
    SF[[Stockfish UCI process]]
    Redis[(Redis — اختياري للتوسع)]
    UI --> Routes
    Board --> API
    Sock <--> Events
    Routes & API & Events --> Services
    Services --> Engine & Repo & Models
    Models --> DB
    Engine --> SF
    Events -.message queue.-> Redis
```

## 7. Deployment Diagram — النشر

```mermaid
flowchart LR
    Browser[متصفح / PWA] -- HTTPS + WSS --> Nginx
    Desktop[تطبيق Windows - الوضع الأونلاين] -- HTTPS + WSS --> Nginx
    subgraph VPS[Ubuntu Server]
      Nginx[Nginx + Let's Encrypt] --> Gunicorn[Gunicorn gthread - 1 worker]
      Gunicorn --> Flask[Chess Arena]
      Flask --> PG[(PostgreSQL)]
      Flask --> RD[(Redis)]
      Flask --> SFv[[Stockfish]]
    end
    subgraph PC[جهاز الطالب - الوضع المحلي]
      PyW[pywebview window] --> LocalFlask[Flask على 127.0.0.1] --> SQLite[(SQLite في %APPDATA%)]
    end
```

## 8. Matchmaking Flow — البحث التلقائي عن منافس

```mermaid
flowchart TD
    A[اللاعب يرسل find_match] --> B{لديه مباراة نشطة؟}
    B -->|نعم| X[error: already_in_game]
    B -->|لا| C[حذف أي طلب سابق له من الطابور]
    C --> D[البحث في الطابور: نفس نظام الوقت ونفس النوع]
    D --> E{منافس تصنيفه ضمن النافذة؟<br/>150 + 50 لكل 10 ثوانٍ انتظار}
    E -->|نعم ولا يوجد حظر| F[حذف المنافس من الطابور + إنشاء Game]
    F --> G[match_found للطرفين ← فتح صفحة المباراة]
    E -->|لا| H[إضافة اللاعب إلى matchmaking_queue]
    H --> I[matchmaking_waiting]
    I --> J[كل 3 ثوانٍ: مهمة خلفية تعيد المحاولة بنافذة أوسع]
    J --> E
```

## 9. Chess Move Validation Flow — التحقق من الحركة

```mermaid
flowchart TD
    M[UCI مثل e7e8q] --> R1{الصيغة صحيحة؟<br/>regex}
    R1 -->|لا| E1[invalid_format]
    R1 -->|نعم| R2{توجد قطعة في مربع البداية؟}
    R2 -->|لا| E2[no_piece]
    R2 -->|نعم| R3{القطعة لصاحب الدور؟}
    R3 -->|لا| E3[not_your_piece]
    R3 -->|نعم| R4{بيدق يصل للصف الأخير دون ترقية؟}
    R4 -->|نعم| E4[promotion_required]
    R4 -->|لا| R5{ضمن board.legal_moves؟}
    R5 -->|لا والملك تحت الكش| E5[must_escape_check]
    R5 -->|لا| E6[illegal_move]
    R5 -->|نعم| OK[تطبيق الحركة → فحص نهاية المباراة]
```
