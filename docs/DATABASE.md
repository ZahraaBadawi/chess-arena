# قاعدة البيانات — Database Architecture & Data Dictionary

- **ORM:** SQLAlchemy 2 عبر Flask-SQLAlchemy. نفس الكود يعمل على SQLite (تطوير وديسكتوب) وPostgreSQL (إنتاج) — يكفي تغيير `DATABASE_URL`.
- **Migrations:** Flask-Migrate (Alembic) في مجلد `migrations/`.
- **Seed Data:** `flask --app run.py seed` (للتطوير فقط، بكلمات مرور عشوائية) و `ensure_defaults()` للإنجازات.
- **18 جدولاً** — المخطط ERD في [DIAGRAMS.md](DIAGRAMS.md#5-erd--مخطط-قاعدة-البيانات).
- كل التواريخ بتوقيت UTC.

## قاموس البيانات (Data Dictionary)

### users — الحسابات
| العمود | النوع | قيود | الوصف |
|---|---|---|---|
| id | Integer | PK | المعرّف |
| username | String(24) | UNIQUE, INDEX, NOT NULL | اسم المستخدم (A-Z, 0-9, _) |
| email | String(120) | UNIQUE, INDEX, NOT NULL | البريد |
| password_hash | String(255) | NOT NULL | تجزئة scrypt (Werkzeug) — لا تُخزن كلمة المرور نفسها |
| role | String(16) | INDEX, default `player` | player / moderator / admin (الزائر = غير مسجّل) |
| is_banned, ban_reason | Boolean, String | | إيقاف الحساب |
| is_online | Boolean | INDEX | حالة الاتصال (يحدّثها Socket.IO) |
| token_version | Integer | | يتغير عند تغيير كلمة المرور/الإيقاف لإبطال رموز API |
| created_at, last_seen | DateTime | | |

### user_profiles — الملف الشخصي (1:1)
`user_id` (FK UNIQUE) · `display_name` · `bio` · `country` · `avatar_filename` (اسم عشوائي، الصورة مُعاد ترميزها) · `updated_at`

### user_settings — التفضيلات (1:1)
`user_id` (FK UNIQUE) · `language` (ar/en) · `theme` (luxury/wooden/emerald/neon) · `piece_set` (classic/modern) · `color_mode` (dark/light) · `sound_enabled` · `show_coordinates` · `show_legal_moves` · `auto_flip_local` · `reduced_motion`

### friendships — الصداقة
`requester_id`, `addressee_id` (FK, INDEX) · `status` (pending/accepted) · `created_at`, `responded_at` · **UNIQUE(requester_id, addressee_id)**

### blocked_users — الحظر
`blocker_id`, `blocked_id` (FK) · **UNIQUE(blocker_id, blocked_id)**

### games — المباريات
| العمود | الوصف |
|---|---|
| public_id (UNIQUE) | معرّف عشوائي يظهر في الروابط (لا نكشف الأرقام المتسلسلة) |
| mode | online / computer / local |
| white_id, black_id | FK → users (فارغ للحاسوب) |
| rated | مصنّفة أم ودية (غير المحدودة لا تكون مصنّفة) |
| time_control, initial_seconds, increment_seconds | نظام الوقت |
| white_time_ms, black_time_ms, last_move_at | **حالة المؤقت التي يعتمد عليها الخادم** |
| status | waiting / active / finished / aborted |
| result, termination | `1-0`, `0-1`, `1/2-1/2`, `*` + سبب الانتهاء |
| initial_fen, fen, move_count, pgn | الوضعية والتسجيل |
| draw_offer_by_id, rematch_offer_by_id, rematch_game_id | العروض |
| rating_applied | **علم يمنع احتساب التصنيف مرتين** |
| white/black_rating_before / _change | تغيّر التصنيف |
| ai_engine, ai_level, room_id | |
| version | **Optimistic Locking** (`version_id_col`) يمنع التعديل المتزامن |

### game_moves — الحركات
`game_id` (FK) · `ply` · `uci` · `san` · `fen_after` · `white_time_ms` · `black_time_ms` · **UNIQUE(game_id, ply)** ← لا يمكن تسجيل حركتين لنفس الدور.

### game_rooms — الغرف الخاصة
`code` (UNIQUE, 6 أحرف بلا حروف ملتبسة) · `host_id` · `guest_id` · `time_control` · `rated` · `host_color` · `status` (open/playing/closed) · `game_id` · `expires_at`

### game_invites — التحديات
`from_id`, `to_id` · `time_control` · `rated` · `color` · `status` (pending/accepted/declined/expired/cancelled) · `game_id`

### matchmaking_queue — طابور البحث
`user_id` (UNIQUE) · `time_control` (INDEX) · `rated` · `rating` · `joined_at`

### player_ratings — التصنيفات
`user_id`, `category` (bullet/blitz/rapid/classical) · `rating` (INDEX) · `peak_rating` · `games`, `wins`, `losses`, `draws` · **UNIQUE(user_id, category)**

### rating_history — تاريخ التصنيف
`user_id` · `category` · `game_id` · `old_rating` · `new_rating` · `created_at`

### messages — المحادثة
`game_id` · `sender_id` · `body` (منقّى) · `is_flagged` · `created_at`

### notifications — الإشعارات
`user_id` · `kind` · `payload` (JSON بالمعاملات، تُترجم عند العرض) · `link` · `is_read` · `created_at`

### achievements / user_achievements — الإنجازات
`code` (UNIQUE) · `name_ar/en` · `description_ar/en` · `icon` · `condition_type` (games_played, wins, rating, ai_win, friends) · `threshold` · `is_active` — و `user_achievements` بقيد **UNIQUE(user_id, achievement_id)**.

### reports — البلاغات
`reporter_id` · `reported_id` · `reason` (cheating/abuse/spam/other) · `details` · `game_id` · `message_id` · `status` (open/resolved/dismissed) · `handled_by_id` · `resolution_note` · `resolved_at`

### audit_logs — سجل العمليات الإدارية
`actor_id` · `action` · `target_type` · `target_id` · `details` · `ip_address` · `created_at`

## التحويل إلى PostgreSQL

```bash
DATABASE_URL=postgresql://chess:PASSWORD@localhost:5432/chess_arena
pip install -r requirements-prod.txt      # psycopg2-binary
flask --app wsgi.py db upgrade            # أو init-db
```
لا يحتاج أي تعديل في الكود: كل الاستعلامات مكتوبة بـ SQLAlchemy.
