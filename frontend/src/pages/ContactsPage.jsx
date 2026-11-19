import { Link } from 'react-router-dom'
import PageHeader from '../components/PageHeader'

const CHANNELS = [
  {
    label: 'Telegram-канал',
    value: '@pulsenews',
    href: 'https://t.me/pulsenews',
    external: true,
    description: 'Оперативные новости, анонсы обновлений и статус парсеров.',
    action: 'Открыть канал',
  },
  {
    label: 'Служба поддержки',
    value: 'support@pulsenews.local',
    href: 'mailto:support@pulsenews.local',
    description: 'Вопросы по работе аккаунта, доступам и сохранённым материалам.',
    action: 'Написать в поддержку',
  },
  {
    label: 'Для СМИ и партнёров',
    value: 'press@pulsenews.local',
    href: 'mailto:press@pulsenews.local',
    description: 'Запросы интервью, комментариев, интеграций и партнёрских проектов.',
    action: 'Написать в редакцию',
  },
  {
    label: 'Обратная связь',
    value: 'feedback@pulsenews.local',
    href: 'mailto:feedback@pulsenews.local',
    description: 'Ошибки интерфейса, идеи и предложения по развитию сервиса.',
    action: 'Отправить отзыв',
  },
]

export default function ContactsPage() {
  return (
    <div className="container-page py-10">
      <PageHeader
        eyebrow="sys://contacts"
        title="Контакты"
        description="Выберите подходящий канал связи — редакция и поддержка отвечают в рабочие дни."
      />

      <div className="mt-8 grid gap-4 sm:grid-cols-2">
        {CHANNELS.map((channel) => (
          <section key={channel.label} className="card p-5">
            <p className="tech-acid">// {channel.label}</p>
            <h2 className="mt-2 font-display text-xl font-bold uppercase tracking-tight text-ink">
              {channel.label}
            </h2>
            <p className="mt-2 font-mono text-xs leading-6 text-fog">{channel.description}</p>

            {channel.external ? (
              <a
                href={channel.href}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={`${channel.label}: ${channel.action} (откроется в новой вкладке)`}
                className="link-brut mt-4 inline-flex items-center gap-1 text-xs"
              >
                {channel.action}
                <span aria-hidden="true" className="text-[9px] text-acid/60">↗</span>
              </a>
            ) : (
              <a href={channel.href} className="link-brut mt-4 inline-block text-xs">
                {channel.action}
              </a>
            )}

            <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.18em] text-dim">
              {channel.value}
            </p>
          </section>
        ))}
      </div>

      <div className="card mt-6 flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center">
        <p className="font-mono text-xs leading-6 text-fog">
          <span aria-hidden="true" className="mr-1 text-acid">&gt;&gt;</span>
          Для вопросов о персональных данных используйте{' '}
          <a href="mailto:privacy@pulsenews.local" className="link-brut">privacy@pulsenews.local</a>.
        </p>
        <Link to="/privacy" className="btn-secondary btn-sm">Политика конфиденциальности</Link>
      </div>

      <div className="mt-8">
        <Link to="/" className="btn-secondary btn-sm">Вернуться в ленту</Link>
      </div>
    </div>
  )
}
