import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'

const DOC_LINKS = [
  { href: '/privacy', label: 'Политика конфиденциальности' },
  { href: '/data-policy', label: 'Правила обработки данных' },
  { href: '/legal', label: 'Правовая информация' },
  { href: '/terms', label: 'Пользовательское соглашение' },
]

const DOCUMENTS = {
  privacy: {
    id: 'PN-PRIVACY-01',
    href: '/privacy',
    eyebrow: 'legal://privacy',
    title: 'Политика конфиденциальности',
    description: 'Как PulseNews собирает, использует и защищает данные читателей.',
    updated: '12 ноября 2026',
    sections: [
      {
        id: 'data-collected',
        title: '1. Какие данные мы собираем',
        paragraphs: [
          'Мы обрабатываем только те данные, которые необходимы для работы сервиса: адрес электронной почты, роль аккаунта, настройки интересов, историю чтения и сохранённые материалы.',
        ],
        list: [
          'Данные аккаунта: email, роль, дата регистрации.',
          'Пользовательские настройки: выбранные теги, категории, скрытые источники.',
          'Технические данные: журналы запросов, тип браузера, время обращения к API.',
        ],
      },
      {
        id: 'data-purpose',
        title: '2. Зачем нужны данные',
        paragraphs: [
          'Данные используются для авторизации, персонализации ленты, сохранения закладок и истории чтения, а также для обеспечения стабильности и безопасности сервиса.',
          'Мы не продаём персональные данные третьим лицам и не используем их для навязчивой рекламы.',
        ],
      },
      {
        id: 'data-sharing',
        title: '3. Передача третьим лицам',
        paragraphs: [
          'Данные могут передаваться только поставщикам инфраструктуры, которые обеспечивают работу сервиса, и только в объёме, необходимом для оказания услуг. Такие поставщики обязаны соблюдать конфиденциальность.',
          'Раскрытие данных возможно по законному требованию уполномоченных органов.',
        ],
      },
      {
        id: 'data-storage',
        title: '4. Хранение и защита',
        paragraphs: [
          'Пароли хранятся в виде криптографических хэшей и не доступны сотрудникам сервиса. Доступ к административным данным ограничен ролью администратора.',
          'Мы храним данные не дольше, чем это необходимо для целей обработки, либо до удаления аккаунта пользователем.',
        ],
      },
      {
        id: 'data-rights',
        title: '5. Права пользователя',
        paragraphs: [
          'Вы можете запросить доступ к своим данным, исправить их, удалить аккаунт или отозвать согласие на обработку. Для этого напишите на privacy@pulsenews.local.',
        ],
      },
      {
        id: 'data-contacts',
        title: '6. Контакты',
        paragraphs: [
          'По вопросам конфиденциальности: privacy@pulsenews.local. Полная версия документа также хранится в репозитории проекта по пути info/Политика_конфиденциальности.md.',
        ],
      },
    ],
    note: 'Документ носит демонстрационный характер и описывает правила обработки данных в учебном проекте PulseNews.',
  },
  data: {
    id: 'PN-DATA-01',
    href: '/data-policy',
    eyebrow: 'legal://data_policy',
    title: 'Правила обработки данных',
    description: 'Порядок обработки, хранения и защиты данных в PulseNews.',
    updated: '12 ноября 2026',
    sections: [
      {
        id: 'processing-basis',
        title: '1. Основания обработки',
        paragraphs: [
          'Обработка выполняется на основании согласия пользователя, которое он даёт при регистрации, а также для исполнения функций сервиса, запрошенных пользователем.',
        ],
      },
      {
        id: 'processing-scope',
        title: '2. Объём и сроки',
        paragraphs: [
          'Мы обрабатываем минимально необходимый набор данных. Срок хранения ограничен периодом существования аккаунта и требованиями законодательства.',
        ],
        list: [
          'Аккаунт и настройки — до удаления аккаунта.',
          'Закладки и история чтения — до удаления пользователем или аккаунта.',
          'Технические журналы — не более 90 дней.',
        ],
      },
      {
        id: 'cookies',
        title: '3. Cookies и локальное хранилище',
        paragraphs: [
          'Сервис хранит access-токен только в памяти страницы, refresh-токен — в защищённой HttpOnly cookie. В localStorage сохраняются только выбранный аватар и пользовательские настройки. Эти данные не передаются рекламным сетям.',
        ],
      },
      {
        id: 'security',
        title: '4. Меры защиты',
        paragraphs: [
          'Мы применяем хэширование паролей, ограничение доступа по ролям, проверку входных данных и журналирование административных действий.',
        ],
      },
    ],
    note: 'Если вы обнаружили уязвимость, сообщите на support@pulsenews.local — мы постараемся ответить в течение рабочего дня.',
  },
  legal: {
    id: 'PN-LEGAL-02',
    href: '/legal',
    eyebrow: 'legal://info',
    title: 'Правовая информация',
    description: 'Сведения об операторе сервиса, интеллектуальной собственности и внешних ссылках.',
    updated: '12 ноября 2026',
    sections: [
      {
        id: 'operator',
        title: '1. Оператор сервиса',
        paragraphs: [
          'PulseNews — учебный проект команды разработки. Сервис предоставляется «как есть» для демонстрации работы агрегатора новостей.',
        ],
      },
      {
        id: 'intellectual-property',
        title: '2. Интеллектуальная собственность',
        paragraphs: [
          'Все материалы принадлежат их законным правообладателям. При использовании фрагментов новостей указывается первоисточник и прямая ссылка на публикацию.',
        ],
      },
      {
        id: 'external-links',
        title: '3. Внешние ссылки',
        paragraphs: [
          'Сервис может содержать ссылки на сторонние сайты. Мы не несём ответственности за их содержание и политику конфиденциальности.',
        ],
      },
      {
        id: 'changes',
        title: '4. Изменения документов',
        paragraphs: [
          'Мы можем обновлять правовые документы. Актуальная версия всегда доступна на этой странице с указанием даты обновления.',
        ],
      },
      {
        id: 'refund',
        title: '5. Оплата Premium и возврат',
        paragraphs: [
          'Стоимость и состав тарифа Premium указаны на странице /premium до подтверждения оплаты. Подписка активируется сразу после успешного платежа и действует выбранный период.',
          'Демонстрационные условия возврата: в течение 14 дней после оплаты, если расширенными функциями не воспользовались. Для запроса напишите на support@pulsenews.local с email аккаунта и датой платежа. При подключении реального платёжного сервиса возврат выполняется на ту же карту в срок до 10 рабочих дней.',
          'В учебном проекте реальные деньги не списываются, автопродление отсутствует, чеки и письма не отправляются. Номер карты и CVC не сохраняются и не передаются на сервер. Демо-подписка сохраняется в этом браузере отдельно для каждого аккаунта и не меняет серверную роль.',
        ],
      },
    ],
    note: 'По правовым вопросам: legal@pulsenews.local.',
  },
  terms: {
    id: 'PN-TERMS-01',
    href: '/terms',
    eyebrow: 'legal://terms',
    title: 'Пользовательское соглашение',
    description: 'Условия использования сервиса PulseNews.',
    updated: '12 ноября 2026',
    sections: [
      {
        id: 'acceptance',
        title: '1. Принятие условий',
        paragraphs: [
          'Используя PulseNews, вы соглашаетесь с настоящим соглашением и политикой конфиденциальности. Если вы не согласны с условиями, пожалуйста, не используйте сервис.',
        ],
      },
      {
        id: 'accounts',
        title: '2. Аккаунт пользователя',
        paragraphs: [
          'Вы отвечаете за сохранность пароля и достоверность данных, указанных при регистрации. Запрещено передавать аккаунт третьим лицам.',
        ],
      },
      {
        id: 'acceptable-use',
        title: '3. Допустимое использование',
        paragraphs: ['Запрещено использовать сервис для нарушения закона, рассылки спама и попыток несанкционированного доступа к данным.'],
        list: [
          'Не создавайте автоматические запросы, нарушающие работу API.',
          'Не пытайтесь обойти ограничения ролей и квот.',
          'Не публикуйте оскорбительный или незаконный контент.',
        ],
      },
      {
        id: 'subscription',
        title: '4. Тарифы и подписка',
        paragraphs: [
          'Тарифы и демонстрационный шаг оформления доступны на странице /premium: Free — бесплатно, Monthly — 250 ₽ за месяц, Annual — 2 400 ₽ одним платежом за год. Годовой тариф экономит 600 ₽ относительно 12 месячных оплат.',
          'Реальный платёжный шлюз пока не подключён. Используйте только тестовые платёжные данные. Демо-оформление не активирует серверные Premium-права. Условия демонстрационной оферты и возврата опубликованы в разделе «Оплата Premium и возврат» правовой информации.',
        ],
      },
      {
        id: 'liability',
        title: '5. Ответственность',
        paragraphs: [
          'Сервис предоставляется без гарантий бесперебойной работы. Мы не несём ответственности за решения, принятые на основе опубликованных материалов.',
        ],
      },
      {
        id: 'terms-changes',
        title: '6. Изменение соглашения',
        paragraphs: [
          'Мы можем изменять условия соглашения. Продолжение использования сервиса после публикации изменений означает согласие с новой редакцией.',
        ],
      },
    ],
    note: 'Вопросы по соглашению: legal@pulsenews.local.',
  },
}

export default function LegalPage({ type = 'privacy' }) {
  const doc = DOCUMENTS[type] || DOCUMENTS.privacy

  return (
    <div className="container-page py-10">
      <PageHeader
        eyebrow={doc.eyebrow}
        title={doc.title}
        description={doc.description}
      />

      <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2 font-mono text-[10px] uppercase tracking-[0.2em] text-dim">
        <span>обновлено: {doc.updated}</span>
        <span aria-hidden="true">///</span>
        <span>doc_id: {doc.id}</span>
      </div>

      <div className="mt-8 grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="space-y-5">
          {doc.sections.map((section) => (
            <section key={section.id} id={section.id} className="card scroll-mt-28 p-6">
              <h2 className="font-display text-xl font-bold uppercase tracking-tight text-ink">
                {section.title}
              </h2>
              <div className="mt-3 space-y-3 font-mono text-xs leading-6 text-slate-600">
                {section.paragraphs.map((paragraph) => (
                  <p key={paragraph}>{paragraph}</p>
                ))}
                {section.list && (
                  <ul className="space-y-2 border-l border-line2 pl-4">
                    {section.list.map((item) => (
                      <li key={item}>
                        <span aria-hidden="true" className="mr-1.5 text-acid/70">&gt;&gt;</span>
                        {item}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          ))}

          {doc.note && (
            <p className="border border-dashed border-line2 bg-panel p-4 font-mono text-[11px] leading-5 text-dim">
              {doc.note}
            </p>
          )}
        </div>

        <aside className="space-y-4">
          <nav aria-label="Правовые документы" className="card p-5">
            <p className="tech-acid">// документы</p>
            <div className="mt-3 flex flex-col gap-2 font-mono text-xs">
              {DOC_LINKS.map((item) => {
                const isCurrent = item.href === doc.href
                return (
                  <Link
                    key={item.href}
                    to={item.href}
                    className={`link-brut ${isCurrent ? 'text-acid decoration-acid' : ''}`}
                    aria-current={isCurrent ? 'page' : undefined}
                  >
                    <span aria-hidden="true" className="mr-1 text-acid/70">&gt;&gt;</span>
                    {item.label}
                  </Link>
                )
              })}
            </div>
          </nav>

          <div className="card p-5">
            <p className="tech-acid">// контакты</p>
            <a href="mailto:privacy@pulsenews.local" className="link-brut mt-3 inline-block text-xs">
              privacy@pulsenews.local
            </a>
            <p className="mt-3 font-mono text-[11px] leading-5 text-fog">
              По вопросам обработки данных и правовых документов.
            </p>
          </div>

          <div className="card p-5">
            <p className="tech-acid">// навигация</p>
            <div className="mt-3 flex flex-col gap-2 font-mono text-xs">
              <Link to="/about" className="link-brut">О сервисе</Link>
              <Link to="/contacts" className="link-brut">Контакты</Link>
            </div>
          </div>
        </aside>
      </div>

      <div className="mt-8 flex flex-wrap gap-3">
        <Link to="/" className="btn-secondary btn-sm">Вернуться в ленту</Link>
        <Link to="/contacts" className="btn-primary btn-sm">Связаться с нами</Link>
      </div>
    </div>
  )
}
