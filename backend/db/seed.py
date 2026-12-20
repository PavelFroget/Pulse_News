"""Deterministic seed data: 120+ news, catalogues and clusters.

Development/test accounts are seeded separately by ``seed_dev_accounts`` (invoked
explicitly from ``scripts/seed_dev.py``) and are never created automatically in production.
"""
import json
import os
import random
import re
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.security import hash_password, verify_password
from backend.db.models import (
    Plan,
    Subscription,
    Bookmark,
    Category,
    Language,
    News,
    Region,
    Role,
    SavedFilter,
    Source,
    Tag,
    User,
    UserConsent,
    UserPreference,
    ViewHistory,
)
from backend.ml_models.service import analyze

RNG = random.Random(42)

ROLES = [
    ("guest", "Неавторизованный пользователь: базовая лента и просмотр"),
    ("user", "Зарегистрированный пользователь: рекомендации, закладки, история"),
    ("premium", "Платная подписка: расширенные фильтры, экспорт, ИИ-квота 50/день"),
    ("admin", "Администратор: управление источниками, пользователями, модерация"),
]

REGIONS = [
    ("Россия", "ru", "Российская Федерация"),
    ("Москва", "msk", "Москва и Московская область"),
    ("Санкт-Петербург", "spb", "Санкт-Петербург и Ленинградская область"),
    ("Европа", "eu", "Страны Европейского союза и Великобритания"),
    ("США", "us", "Соединённые Штаты Америки"),
    ("Китай", "cn", "Китайская Народная Республика"),
    ("Азия", "asia", "Япония, Корея, Индия и Юго-Восточная Азия"),
    ("Ближний Восток", "me", "Ближний Восток и Северная Африка"),
    ("СНГ", "cis", "Страны Содружества Независимых Государств"),
    ("Мир", "world", "Международная повестка"),
]

LANGUAGES = [("Русский", "ru"), ("Английский", "en"), ("Китайский", "zh")]

CATEGORIES = [
    ("Технологии", "technology"),
    ("Экономика", "economy"),
    ("Наука", "science"),
    ("Политика", "politics"),
    ("Спорт", "sport"),
    ("Культура", "culture"),
    ("Общество", "society"),
]

TAGS = [
    ("ИИ", "ai"), ("Нейросети", "neural-networks"), ("Стартапы", "startups"),
    ("Кибербезопасность", "cybersecurity"), ("Гаджеты", "gadgets"), ("Космос", "space"),
    ("Финансы", "finance"), ("Рынки", "markets"), ("Инвестиции", "investments"),
    ("Энергетика", "energy"), ("Промышленность", "industry"), ("Медицина", "medicine"),
    ("Климат", "climate"), ("Выборы", "elections"), ("Международные отношения", "international"),
    ("Футбол", "football"), ("Хоккей", "hockey"), ("Олимпиада", "olympics"),
    ("Кино", "cinema"), ("Музыка", "music"), ("Литература", "literature"),
    ("Образование", "education"), ("Транспорт", "transport"), ("Города", "cities"),
]

SOURCES = [
    # Российские СМИ
    ("web", "https://www.rbc.ru", "РБК", 30, 0.92, "Россия"),
    ("web", "https://tass.ru", "ТАСС", 20, 0.95, "Россия"),
    ("web", "https://www.kommersant.ru", "Коммерсантъ", 40, 0.93, "Россия"),
    ("web", "https://www.vedomosti.ru", "Ведомости", 40, 0.91, "Россия"),
    ("web", "https://lenta.ru", "Lenta.ru", 30, 0.88, "Россия"),
    ("web", "https://habr.com/ru/", "Хабр", 45, 0.86, "Россия"),
    ("web", "https://nkj.ru", "Наука и жизнь", 90, 0.84, "Россия"),
    ("web", "https://3dnews.ru", "3DNews", 45, 0.85, "Россия"),
    ("web", "https://www.sport-express.ru", "Спорт-Экспресс", 30, 0.88, "Россия"),
    ("web", "https://63.ru", "63.RU (Самара)", 30, 0.82, "Россия"),
    # Американские и международные СМИ (US & World)
    ("web", "https://www.theverge.com", "The Verge", 30, 0.91, "США"),
    ("web", "https://techcrunch.com", "TechCrunch", 30, 0.90, "США"),
    ("web", "https://edition.cnn.com", "CNN", 20, 0.92, "США"),
    ("web", "https://www.wired.com", "Wired", 45, 0.89, "США"),
    # Telegram-каналы (toggleable)
    ("telegram", "https://t.me/kod_ru", "Код Дурова", 15, 0.78, "Россия"),
    ("telegram", "https://t.me/telegram", "Telegram News", 60, 0.85, "Мир"),
]

NEWS_TITLES = {
    "Технологии": [
        "Российские разработчики представили открытую платформу для обучения нейросетей",
        "Нейросеть научилась распознавать дефекты деталей на производстве с точностью 98%",
        "В России запустили первый коммерческий дата-центр с жидкостным охлаждением",
        "Хакеры атаковали сервисы доставки через уязвимость в популярной библиотеке",
        "Новый российский смартфон получил отечественную операционную систему",
        "Исследователи показали прототип квантового процессора на 50 кубитов",
        "Крупный банк перевёл внутренние сервисы на собственное облако",
        "Стартап из Казани привлёк 300 млн рублей на платформу компьютерного зрения",
        "В школах Москвы начали тестировать ИИ-помощника для учителей",
        "Разработчики представили открытый голосовой ассистент с поддержкой 12 языков",
        "Утечка данных затронула клиентов нескольких онлайн-магазинов",
        "Российские инженеры создали робота для обслуживания энергетических сетей",
        "Новая версия отечественной СУБД ускорила аналитические запросы втрое",
        "На рынке облачных услуг вырос спрос на гибридные инфраструктуры",
        "В Санкт-Петербурге открылась лаборатория кибербезопасности",
        "ИИ-сервис для расшифровки медицинских снимков прошёл клинические испытания",
        "Производители электроники предупредили о росте цен на компоненты",
        "Открытая библиотека для работы с большими языковыми моделями вышла в релиз",
    ],
    "Экономика": [
        "ЦБ сохранил ключевую ставку и указал на замедление инфляции",
        "Российский рынок акций вырос на фоне роста цен на нефть",
        "Крупная торговая сеть отчиталась о росте выручки на 18%",
        "Правительство расширило программу поддержки малого бизнеса",
        "Экспорт зерна в этом сезоне достиг рекордного уровня",
        "Банки начали снижать ставки по ипотеке вслед за регулятором",
        "Инвесторы направили рекордный объём средств в фонды облигаций",
        "В России вырос спрос на электромобили на 40%",
        "Крупный производитель удобрений объявил о модернизации заводов",
        "Аналитики улучшили прогноз по росту ВВП на текущий год",
        "Международные компании расширяют присутствие на российском рынке",
        "Стоимость аренды офисов в Москве достигла максимума за пять лет",
        "Налоговые поступления в бюджет выросли на 12%",
        "Рынок лизинга оборудования показал двузначный рост",
        "В стране запустили новый механизм поддержки экспортёров",
        "Потребительская активность восстановилась до уровней 2021 года",
        "Крупный маркетплейс увеличил инвестиции в логистику",
        "Цены на бензин стабилизировались после роста в начале месяца",
    ],
    "Наука": [
        "Учёные обнаружили новый вид микроорганизмов в арктических льдах",
        "Телескоп зафиксировал редкое явление вблизи чёрной дыры",
        "Российские исследователи создали материал для гибких солнечных панелей",
        "Марсоход нашёл следы древних водных потоков",
        "Клинические испытания новой вакцины вышли на финальную стадию",
        "Физики впервые измерили квантовую запутанность на больших расстояниях",
        "Археологи раскрыли тайну древнего поселения на Урале",
        "Учёные выяснили, как сон влияет на долговременную память",
        "В Антарктиде зафиксировали рекордное таяние ледников",
        "Новая методика анализа крови позволяет выявить болезнь на ранней стадии",
        "Исследователи научились получать водород из морской воды",
        "Открытие в области сверхпроводимости может ускорить создание томографов",
        "Экспедиция исследовала глубоководные экосистемы Тихого океана",
        "Учёные предупредили о росте числа экстремальных погодных явлений",
        "Российский спутник передал первые снимки высокого разрешения",
        "Биологи расшифровали геном редкого растения",
        "В лаборатории создали искусственную кожу для пересадки",
        "Астрономы обнаружили планету в зоне обитаемости",
    ],
    "Политика": [
        "Президент провёл совещание по вопросам экономической безопасности",
        "Парламент принял закон о поддержке технологических компаний",
        "Министры иностранных дел обсудили подготовку к саммиту",
        "Правительство утвердило новый пакет инфраструктурных проектов",
        "Госдума рассмотрит законопроект о регулировании ИИ",
        "Россия и Китай расширили сотрудничество в энергетике",
        "Делегации стран СНГ договорились о совместных проектах",
        "Новые санкции затронули поставки промышленного оборудования",
        "В Москве прошли переговоры по урегулированию регионального конфликта",
        "Кабинет министров обновил прогноз социально-экономического развития",
        "Парламентская комиссия представила отчёт о цифровой безопасности",
        "Главы регионов обсудили развитие транспортных коридоров",
        "Международная конференция по климату завершилась принятием декларации",
        "Правительство выделило средства на модернизацию первичного звена медицины",
        "Совет безопасности обсудил защиту критической инфраструктуры",
        "Россия предложила новый формат сотрудничества в Арктике",
        "В стране стартовала реформа системы государственных услуг",
        "Представители бизнеса и власти обсудили меры поддержки инвестиций",
    ],
    "Спорт": [
        "Сборная России победила в товарищеском матче со счётом 3:1",
        "Клуб РПЛ объявил о переходе известного полузащитника",
        "Российские теннисисты вышли в четвертьфинал турнира серии ATP",
        "На чемпионате мира по плаванию установлен новый рекорд",
        "Хоккейная команда выиграла серию и вышла в финал Кубка",
        "Олимпийский комитет представил состав на зимние игры",
        "В Москве прошёл международный марафон с участием 30 тысяч бегунов",
        "Российская гимнастка завоевала золото на этапе Кубка мира",
        "Футбольный клуб представил нового главного тренера",
        "Баскетболисты одержали пятую победу подряд",
        "Легкоатлеты установили два национальных рекорда",
        "В Санкт-Петербурге открылся новый спортивный комплекс",
        "Сборная по волейболу обеспечила себе место в плей-офф",
        "Боксёр защитил титул чемпиона в тяжёлом весе",
        "Тренерский штаб объявил состав на заключительный этап сезона",
        "Юниорская сборная выиграла международный турнир",
        "Стадион в Казани примет финал национального кубка",
        "Спортивные федерации обсудили программу развития детского спорта",
    ],
    "Культура": [
        "На российские экраны выходит фильм — победитель международного фестиваля",
        "В Третьяковской галерее открылась выставка современного искусства",
        "Большой театр представил премьеру балета",
        "Российская группа выпустила новый альбом и анонсировала тур",
        "В Москве стартовал международный книжный фестиваль",
        "Режиссёр представил документальный фильм об Арктике",
        "Музей современного искусства запустил онлайн-коллекцию",
        "На ВДНХ открылась интерактивная выставка о космосе",
        "Писатель получил престижную литературную премию",
        "В Санкт-Петербурге прошёл фестиваль уличного искусства",
        "Театр кукол представил новую постановку для детей",
        "Киностудия объявила о запуске исторического сериала",
        "В регионах стартовала программа «Пушкинская карта» для школьников",
        "Оркестр выступил с концертом под открытым небом",
        "Художники представили проект о городской среде",
        "В Эрмитаже открылась выставка редких рукописей",
        "Национальный музей получил в дар коллекцию фотографий",
        "Фестиваль театральных искусств собрал коллективы из десяти стран",
    ],
    "Общество": [
        "В Москве открыли новый участок Большой кольцевой линии метро",
        "Городские службы перешли на усиленный режим из-за снегопада",
        "В школах страны начался новый учебный год",
        "Волонтёры собрали более тонны гуманитарной помощи",
        "В регионах запустили программу ремонта дворовых территорий",
        "Медики напомнили о важности вакцинации перед сезоном гриппа",
        "В Санкт-Петербурге отреставрировали историческое здание",
        "На трассе открыли новый надземный переход",
        "Городские власти анонсировали программу озеленения",
        "В стране выросло число заявок на социальную ипотеку",
        "Спасатели провели учения по ликвидации последствий паводка",
        "В Москве запустили новый маршрут наземного транспорта",
        "Общественные организации обсудили доступность городской среды",
        "В регионах появились центры поддержки семей",
        "Синоптики предупредили о резком похолодании",
        "Городские парки продлили работу в выходные",
        "В России стартовала перепись объектов культурного наследия",
        "Школьники представили проекты по развитию своих городов",
    ],
}

INTROS = {
    "Технологии": "Отраслевые эксперты отмечают, что рынок переходит от экспериментальных внедрений к промышленной эксплуатации решений.",
    "Экономика": "Участники рынка связывают динамику с изменением денежно-кредитной политики и восстановлением потребительского спроса.",
    "Наука": "Результаты исследования прошли первичную проверку и будут представлены на профильной международной конференции.",
    "Политика": "Инициатива затрагивает интересы бизнеса, регионов и международных партнёров, поэтому обсуждение продолжится в профильных комитетах.",
    "Спорт": "Матч собрал полные трибуны, а тренерский штаб отметил высокую готовность команды к решающим играм сезона.",
    "Культура": "Организаторы рассчитывают, что проект привлечёт как постоянную аудиторию, так и новую молодёжную публику.",
    "Общество": "Городские службы и общественные организации координируют работу, чтобы изменения были заметны жителям уже в этом сезоне.",
}

OUTROS = {
    "Технологии": "В ближайшие месяцы команда планирует расширить функциональность и открыть доступ для внешних разработчиков.",
    "Экономика": "Аналитики рекомендуют учитывать волатильность внешних рынков и внимательно следить за сигналами регулятора.",
    "Наука": "Авторы подчёркивают необходимость независимой проверки и продолжения наблюдений на большей выборке.",
    "Политика": "Окончательные параметры решения будут закреплены после согласования с регионами и экспертным сообществом.",
    "Спорт": "Следующий матч команда проведёт через неделю, билеты уже поступили в продажу.",
    "Культура": "Выставка и сопутствующая образовательная программа продлятся до конца сезона.",
    "Общество": "Жители могут оставить обратную связь через городской портал и горячую линию.",
}

SOURCE_BY_CATEGORY = {
    "Технологии": ["Хабр", "РБК", "Код Дурова"],
    "Экономика": ["РБК", "Ведомости", "Коммерсантъ"],
    "Наука": ["Наука и жизнь", "ТАСС"],
    "Политика": ["ТАСС", "Коммерсантъ", "РБК"],
    "Спорт": ["Спорт-Экспресс", "ТАСС"],
    "Культура": ["РБК", "ТАСС"],
    "Общество": ["РБК", "ТАСС", "Ведомости"],
}

CITY_BY_CATEGORY = {
    "Технологии": ["Москве", "Санкт-Петербурге", "Казани", "Новосибирске"],
    "Экономика": ["Москве", "Санкт-Петербурге", "Екатеринбурге"],
    "Наука": ["Москве", "Новосибирске", "Владивостоке"],
    "Политика": ["Москве", "Санкт-Петербурге"],
    "Спорт": ["Москве", "Санкт-Петербурге", "Казани"],
    "Культура": ["Москве", "Санкт-Петербурге", "Нижнем Новгороде"],
    "Общество": ["Москве", "Санкт-Петербурге", "Самаре", "Краснодаре"],
}


def _build_content(title: str, category: str) -> str:
    city = RNG.choice(CITY_BY_CATEGORY[category])
    number = RNG.choice([12, 18, 24, 37, 40, 56, 78, 120, 300, 450])
    second = (
        f"Как сообщили в {city}, проект реализуется в несколько этапов. "
        f"На первом этапе планируется привлечь около {number} специалистов и запустить пилотные площадки. "
        f"Объём инвестиций оценивается в несколько миллиардов рублей, часть средств может быть предоставлена в рамках государственной программы."
    )
    third = (
        "По словам представителей отрасли, ключевое значение имеет не только сам запуск, но и последующая эксплуатация: "
        "от качества поддержки и обучения персонала зависит, насколько быстро решение выйдет на проектную мощность. "
        "Опрошенные эксперты не исключают, что часть заявленных показателей будет скорректирована по итогам первого года."
    )
    return f"{INTROS[category]}\n\n{second}\n\n{third} {OUTROS[category]}"


def _seed_catalog(db: Session) -> dict:
    for name, description in ROLES:
        if not db.query(Role).filter(Role.name == name).first():
            db.add(Role(name=name, description=description))

    for name, code, description in REGIONS:
        if not db.query(Region).filter(Region.code == code).first():
            db.add(Region(name=name, code=code, description=description))

    for name, code in LANGUAGES:
        if not db.query(Language).filter(Language.code == code).first():
            db.add(Language(name=name, code=code))

    for name, slug in CATEGORIES:
        if not db.query(Category).filter(Category.slug == slug).first():
            db.add(Category(name=name, slug=slug))

    for name, slug in TAGS:
        if not db.query(Tag).filter(Tag.slug == slug).first():
            db.add(Tag(name=name, slug=slug, is_system=True))

    # Sources are seeded only into a brand-new catalogue. Re-adding missing rows
    # on every startup resurrected sources that an admin had deliberately deleted.
    if db.query(Source.id).first() is None:
        for index, (source_type, url, name, frequency, quality, geo) in enumerate(SOURCES):
            db.add(
                Source(
                    type=source_type,
                    url=url,
                    name=name,
                    parse_frequency=frequency,
                    status="active",
                    last_parsed_at=datetime.utcnow() - timedelta(minutes=7 + index * 4),
                    legal_consent_flag=True,
                    editorial_policy_url=f"{url.rstrip('/')}/about",
                    geo_scope=geo,
                    source_quality_score=quality,
                    telegram_channel_id=url.rsplit("/", 1)[-1] if source_type == "telegram" else None,
                    access_method="scraper",
                )
            )
    db.flush()

    return {
        "roles": {role.name: role.id for role in db.query(Role).all()},
        "regions": {region.name: region.id for region in db.query(Region).all()},
        "languages": {language.code: language.id for language in db.query(Language).all()},
        "categories": {category.name: category.id for category in db.query(Category).all()},
        "tags": {tag.name: tag.id for tag in db.query(Tag).all()},
        "sources": {source.name: source.id for source in db.query(Source).all()},
    }


DEV_ACCOUNTS = (
    {
        "name": "user",
        "email": "user@pulsenews.local",
        "role": "user",
        "password_env": "SEED_USER_PASSWORD",
        "default_password": "PnUser!7Kx9mQ2v",
    },
    {
        "name": "premium",
        "email": "premium@pulsenews.local",
        "role": "premium",
        "password_env": "SEED_PREMIUM_PASSWORD",
        "default_password": "PnPremium!4Rt8wZ3n",
    },
    {
        "name": "admin",
        "email": "admin@pulsenews.local",
        "role": "admin",
        "password_env": "SEED_ADMIN_PASSWORD",
        "default_password": "PnAdmin!6Hs2yL9c",
    },
)


def dev_account_password(account: dict) -> str:
    """Returns the password from env or the documented strong dev default."""
    configured = (os.getenv(account["password_env"]) or "").strip()
    return configured or account["default_password"]


def _ensure_roles(db: Session) -> dict:
    roles = {role.name: role for role in db.query(Role).all()}
    for name, description in ROLES:
        if name not in roles:
            role = Role(name=name, description=description)
            db.add(role)
            db.flush()
            roles[name] = role
    return {name: role.id for name, role in roles.items()}


def seed_dev_accounts(db: Session) -> dict:
    """Idempotently creates or reconciles the three development/test accounts.

    Intended only for local development and tests. Production seeding is blocked in
    ``scripts/seed_dev.py`` when ``ENV=production``.
    """
    seed_plans(db)
    role_ids = _ensure_roles(db)
    created = []
    existing = []
    for account in DEV_ACCOUNTS:
        email = account["email"].lower()
        password = dev_account_password(account)
        user = db.query(User).filter(User.email == email).first()
        if user:
            existing.append(email)
            # Restore documented dev credentials/access if an older seed or a
            # manual edit left the account out of sync with the current seed.
            if not verify_password(password, user.password_hash):
                user.password_hash = hash_password(password)
            user.role_id = role_ids[account["role"]]
            user.status = "active"
            continue
        user = User(
            email=email,
            password_hash=hash_password(password),
            role_id=role_ids[account["role"]],
            status="active",
        )
        db.add(user)
        db.flush()
        db.add(
            UserPreference(
                user_id=user.id,
                muted_sources="[]",
                favorite_tags="[]",
                favorite_categories="[]",
                sensitive_categories_opt_in=False,
                ai_usage_count=0,
            )
        )
        db.add(
            UserConsent(
                user_id=user.id,
                terms_version="2026-01",
                personal_data_consent=True,
                marketing_consent=False,
            )
        )
        created.append(email)
    premium = db.query(User).filter(User.email == "premium@pulsenews.local").first()
    if premium:
        now = datetime.utcnow()
        subscription = (
            db.query(Subscription)
            .filter(Subscription.user_id == premium.id)
            .order_by(Subscription.created_at.desc())
            .first()
        )
        if subscription is None:
            db.add(
                Subscription(
                    id="dev-premium",
                    user_id=premium.id,
                    owner_slot=premium.id,
                    plan_id="monthly",
                    started_at=now,
                    expires_at=now + timedelta(days=3650),
                    auto_renew=True,
                )
            )
        elif not subscription.expires_at or subscription.expires_at <= now:
            subscription.plan_id = "monthly"
            subscription.started_at = subscription.started_at or now
            subscription.expires_at = now + timedelta(days=3650)
            subscription.auto_renew = True
            subscription.owner_slot = premium.id
    db.commit()
    # When news already exists (e.g. accounts seeded after startup), give the seeded
    # user/premium accounts the same starter bookmarks and history as first-run seeding.
    _seed_dev_activity(db)
    return {
        "created": created,
        "existing": existing,
        "users": db.query(User).count(),
    }


def _seed_dev_activity(db: Session, refs: dict | None = None) -> None:
    """Idempotently adds starter bookmarks, reading history and a saved filter."""
    user = db.query(User).filter(User.email == "user@pulsenews.local").first()
    premium = db.query(User).filter(User.email == "premium@pulsenews.local").first()
    if not (user or premium):
        return
    news_items = db.query(News).order_by(News.id).limit(15).all()
    if not news_items:
        return

    for offset, news in enumerate(news_items[:8]):
        if user and not db.query(Bookmark).filter(Bookmark.user_id == user.id, Bookmark.news_id == news.id).first():
            db.add(Bookmark(user_id=user.id, news_id=news.id))
        if premium and offset < 4 and not db.query(Bookmark).filter(Bookmark.user_id == premium.id, Bookmark.news_id == news.id).first():
            db.add(Bookmark(user_id=premium.id, news_id=news.id))

    now = datetime.utcnow()
    for offset, news in enumerate(news_items[:15]):
        if user and not db.query(ViewHistory).filter(ViewHistory.user_id == user.id, ViewHistory.news_id == news.id).first():
            db.add(ViewHistory(user_id=user.id, news_id=news.id, viewed_at=now - timedelta(hours=offset + 1)))

    if user and not db.query(SavedFilter).filter(SavedFilter.user_id == user.id, SavedFilter.name == "Технологии и ИИ").first():
        category_id = (refs or {}).get("categories", {}).get("Технологии")
        tag_id = (refs or {}).get("tags", {}).get("ИИ")
        if category_id is None:
            category = db.query(Category).filter(Category.name == "Технологии").first()
            category_id = category.id if category else None
        if tag_id is None:
            tag = db.query(Tag).filter(Tag.name == "ИИ").first()
            tag_id = tag.id if tag else None
        if category_id and tag_id:
            db.add(
                SavedFilter(
                    user_id=user.id,
                    name="Технологии и ИИ",
                    filter_payload=json.dumps(
                        {"category_id": category_id, "tag_ids": [tag_id]},
                        ensure_ascii=False,
                    ),
                )
            )
    db.commit()


def _seed_news(db: Session, refs: dict) -> None:
    if db.query(News).count() >= 100:
        return

    now = datetime.utcnow()
    items = []
    index = 0
    for category, titles in NEWS_TITLES.items():
        for title in titles:
            if index >= 120:
                break
            source_name = RNG.choice(SOURCE_BY_CATEGORY[category])
            content = _build_content(title, category)
            analysis = analyze(title, content)
            region_name = analysis["region"] if analysis["region"] in refs["regions"] else "Мир"

            tag_names = []
            for tag_name in analysis["tags"]:
                if tag_name in refs["tags"] and tag_name not in tag_names:
                    tag_names.append(tag_name)
            tag_names = tag_names[:5]

            published = now - timedelta(
                days=(index * 5) % 13,
                hours=(index * 7) % 23,
                minutes=(index * 13) % 59,
            )
            news = News(
                source_id=refs["sources"][source_name],
                category_id=refs["categories"][category],
                region_id=refs["regions"][region_name],
                title=title,
                content=content,
                snippet=content[:260].rsplit(" ", 1)[0] + "...",
                original_url=f"https://pulsenews.example/news/{index + 1}",
                content_hash=f"seed-{index:04d}-" + re.sub(r"\W+", "", title.lower())[:40],
                published_at=published,
                language_code="ru",
                is_explicit=False,
                clickbait_score=analysis["clickbait_score"],
                views_count=120 + (index * 137) % 6800,
                quality_score=0.8,
            )
            news.tags = [db.query(Tag).filter(Tag.name == name).first() for name in tag_names]
            db.add(news)
            items.append(news)
            index += 1
        if index >= 120:
            break

    db.flush()

    # Clusters: every 12th item gets one duplicate from another source.
    for position in range(10, min(len(items) - 1, 110), 12):
        canonical = items[position]
        duplicate = items[position + 1]
        canonical.cluster_id = 1000 + position
        duplicate.cluster_id = 1000 + position
        duplicate.canonical_news_id = canonical.id
        duplicate.title = canonical.title + " — подробности"
        duplicate.snippet = "Материал дополняет картину события и приводит комментарии участников."
    db.flush()

    db.commit()
    _seed_dev_activity(db, refs)


def seed_plans(db: Session):
    from sqlalchemy.exc import IntegrityError

    for code, name, price, period in (("monthly", "Monthly", 25000, "month"),
                                      ("annual", "Annual", 240000, "year")):
        if not db.get(Plan, code):
            try:
                with db.begin_nested():
                    db.add(Plan(id=code, name=name, price=price, currency="RUB", period=period,
                                features=["Без рекламы", "50 ИИ-саммари в день"]))
            except IntegrityError:
                if not db.get(Plan, code):
                    raise


def seed_database(db: Session) -> dict:
    seed_plans(db)
    # Seed catalogues/demo news only into a fresh database. Existing installs may
    # have deleted sources or news on purpose; startup seeding must not restore them.
    # dev/seed_dev.py creates accounts/roles/plans before app startup, so users are
    # not a fresh-DB signal; catalogue content is.
    already_initialized = any(
        db.query(model.id).first() is not None
        for model in (Source, News, Category, Tag, Region)
    )
    if not already_initialized:
        refs = _seed_catalog(db)
        _seed_news(db, refs)
    db.commit()
    return {
        "roles": db.query(Role).count(),
        "users": db.query(User).count(),
        "categories": db.query(Category).count(),
        "tags": db.query(Tag).count(),
        "regions": db.query(Region).count(),
        "sources": db.query(Source).count(),
        "news": db.query(News).count(),
    }
