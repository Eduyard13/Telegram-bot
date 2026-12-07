import {useEffect, useState, type FormEvent} from 'react'
import {ChevronLeft, ChevronRight, Clock3, Gift, Heart, History, MessageCircle, Search, Settings, Sparkles, X} from 'lucide-react'
import {api, at, formatDate, localDate, money, type Booking, type Catalog, type Profile, type Service} from './api'
import {CTA, MasterAvatar, Modal, Notice, Pic, Row, ServiceCard, Top, Visit} from './ui'

const HAIR = ['haircut', 'color', 'tone', 'balayage', 'styling']
const portfolioGroups = {all: 'Все работы', haircut: 'Стрижки', blond: 'Блонд', balayage: 'Сложное окрашивание',
  tone: 'Тонирование', styling: 'Укладки', other: 'Другие'}

export function Home({catalog, profile, services, book, portfolio, offers, contact, masterPage}: {
  catalog: Catalog; profile?: Profile; services: (group: string) => void; book: () => void
  portfolio: () => void; offers: () => void; contact: () => void; masterPage: () => void
}) {
  const [first, setFirst] = useState<string>()
  const [failed, setFailed] = useState(false)
  const [retry, setRetry] = useState(0)
  const initial = catalog.services[0]?.id
  useEffect(() => {
    if (!initial) return
    const controller = new AbortController()
    async function find() {
      setFailed(false)
      for (let offset = 0; offset < Math.min(catalog.horizon, 7); offset++) {
        const day = localDate(catalog.today, offset)
        const times = await api<string[]>(`/slots?service_id=${initial}&day=${day}`, {signal: controller.signal})
        if (times.length) {setFirst(times[0]); return}
      }
    }
    find().catch(() => {if (!controller.signal.aborted) setFailed(true)})
    return () => controller.abort()
  }, [initial, catalog.today, catalog.horizon, retry])
  return <><div className="home-lead">
    <div className="logo">LUMIÈRE</div>
    <Pic className="hero" file="hero-brunette.webp" alt="Брюнетка с мягкой объёмной укладкой"/>
    <h1>Красота начинается с вас</h1>
    <p className="sub">Ваше пространство красоты и заботы</p>
    <CTA onClick={book}>Записаться онлайн</CTA>
    <h3 className="section">Наши услуги</h3>
    <div className="tiles">
      <button onClick={() => services('haircut')}><Pic file="haircut-brunette.webp" alt="Стрижка слоями"/><p>Стрижки</p></button>
      <button onClick={() => services('color')}><Pic file="balayage-blonde.webp" alt="Мягкий переход к блонду"/><p>Окрашивание</p></button>
    </div>
  </div>
  <div className="home-more">
    {profile && <p className="sub">Здравствуйте, {profile.name}!</p>}
    <h3 className="section">Ближайшее время</h3>
    {failed ? <Notice retry={() => setRetry(retry + 1)}>Не удалось загрузить свободное время.</Notice> :
      <Row icon={<Clock3 className="icon"/>} onClick={book}>{first ? `${formatDate(first)} · ${at(first)}` : 'Посмотреть расписание'}</Row>}
    <Row icon={<Sparkles className="icon"/>} onClick={masterPage}>Мастера студии</Row>
    <Row icon={<Heart className="icon"/>} onClick={portfolio}>Наши работы</Row>
    <Row icon={<Gift className="icon"/>} onClick={offers}>Предложения</Row>
    <h3 className="section">О студии</h3>
    <Pic file="salon-interior.webp" alt="Интерьер студии LUMIÈRE"/>
    <p className="sub">Подбираем образ индивидуально. Время визита и стоимость видны при записи.</p>
    <Row icon={<MessageCircle className="icon"/>} onClick={contact}>Связаться с салоном</Row>
  </div></>
}

export function Services({catalog, group, selectGroup, back, open, book}: {
  catalog: Catalog; group: string; selectGroup: (group: string) => void; back: () => void
  open: (item: Service) => void; book: () => void
}) {
  const [search, setSearch] = useState(false)
  const [query, setQuery] = useState('')
  const filters = [['hair', 'Волосы'], ['care', 'Уход'], ['all', 'Все услуги'], ...Object.entries(catalog.groups).filter(([id]) => id !== 'care')]
  const items = catalog.services.filter(item => (group === 'all' || group === item.category ||
    (group === 'hair' && HAIR.includes(item.category))) &&
    (!query.trim() || [item.name, item.description, catalog.groups[item.category]].some(text =>
      text.toLowerCase().includes(query.trim().toLowerCase()))))
  return <><Top title="Услуги и цены" back={back} action={<button className="icon-button"
    aria-label={search ? 'Закрыть поиск' : 'Поиск услуг'} onClick={() => {setSearch(!search); setQuery('')}}>
    {search ? <X className="icon"/> : <Search className="icon"/>}</button>}/>
    {search && <input className="search" autoFocus aria-label="Название услуги" placeholder="Найти услугу"
      value={query} onChange={event => setQuery(event.target.value)}/>}
    <div className="chips scroll-chips service-filters" aria-label="Категории услуг">
      {[filters.slice(0, 3), filters.slice(3)].map((part, index) => <div className="chip-group" key={index}>
        {part.map(([id, label]) => <button className={'chip' + (group === id ? ' selected' : '')} key={id}
          aria-pressed={group === id} onClick={() => selectGroup(id)}>{label}</button>)}
      </div>)}</div>
    {items.length ? <>{items.slice(0, 2).map((item, index) => <div key={item.id}>
      {index > 0 && <hr/>}<ServiceCard service={item} open={() => open(item)}/>
    </div>)}<CTA onClick={book}>Выбрать услугу</CTA>
    {items.length > 2 && <div className="more-services">{items.slice(2).map(item =>
      <div key={item.id}><hr/><ServiceCard service={item} open={() => open(item)}/></div>)}</div>}</>
      : <Notice>По вашему запросу ничего не найдено.</Notice>}
  </>
}

export function Detail({item, catalog, profile, back, book, favorite}: {item: Service; catalog: Catalog; profile?: Profile
  back: () => void; book: () => void; favorite: () => Promise<void>}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const saved = profile?.favorites.includes(item.id)
  return <><Top title={item.name} back={back} action={profile && <button className="icon-button"
    aria-label={saved ? 'Убрать из избранного' : 'В избранное'} aria-pressed={saved} disabled={busy}
    onClick={async () => {setBusy(true); setError(''); try {await favorite()} catch (failure) {setError((failure as Error).message)} finally {setBusy(false)}}}>
    <Heart className={'icon' + (saved ? ' filled' : '')}/></button>}/>
    <Pic className="detail-pic" file={item.image} alt={item.name}/>
    <p className="sub">{item.description}</p><div className="meta"><span>{item.minutes} минут</span>
      <strong>{money(item.price)}</strong></div>
    {item.from_price && <p className="muted sub">Фиксированная цена демонстрационной записи.</p>}
    <CTA onClick={book}>Записаться</CTA>
    <h3 className="section">Мастера</h3>
    {catalog.masters.filter(master => item.master_ids.includes(master.id)).map(master => <div className="choice" key={master.id}>
      <MasterAvatar name={master.name}/><span><strong>{master.name}</strong><small>{master.specialty} · опыт {master.experience} лет</small></span>
    </div>)}
    {error && <Notice>{error}</Notice>}
  </>
}

export function PortfolioGrid({catalog, registerGalleryBack}: {catalog: Catalog; registerGalleryBack: (fn?: () => void) => void}) {
  const [group, setGroup] = useState('all')
  const [view, setView] = useState<number>()
  const visible = catalog.gallery.filter(item => group === 'all' || item.category === group)
  const photo = view === undefined ? undefined : visible[view]
  useEffect(() => {
    if (view === undefined) return
    registerGalleryBack(() => setView(undefined))
    return () => registerGalleryBack()
  }, [view, registerGalleryBack])
  function shift(amount: number) {
    setView(current => current === undefined ? current : (current + amount + visible.length) % visible.length)
  }
  return <><Top title="Портфолио"/>
    <p className="sub">Демонстрационная галерея образов LUMIÈRE.</p>
    <div className="chips scroll-chips">{Object.entries(portfolioGroups).map(([id, label]) =>
      <button key={id} className={'chip' + (id === group ? ' selected' : '')} aria-pressed={id === group}
        onClick={() => setGroup(id)}>{label}</button>)}</div>
    <div className="tiles">{visible.map((item, index) => <button key={item.image} onClick={() => setView(index)}>
      <Pic file={item.image} alt={item.name}/><p>{item.name}</p></button>)}</div>
    {photo && <Modal title={photo.name} close={() => setView(undefined)} className="photo-dialog">
      <div onKeyDown={event => {if (event.key === 'ArrowLeft') shift(-1); if (event.key === 'ArrowRight') shift(1)}}
        onTouchStart={event => {event.currentTarget.dataset.x = String(event.touches[0].clientX)}}
        onTouchEnd={event => {
          const distance = event.changedTouches[0].clientX - Number(event.currentTarget.dataset.x)
          if (Math.abs(distance) > 40) shift(distance > 0 ? -1 : 1)
        }}><Pic file={photo.image} alt={photo.name}/>
        <div className="photo-controls">
          <button className="icon-button" disabled={visible.length < 2} onClick={() => shift(-1)} aria-label="Предыдущее фото"><ChevronLeft/></button>
          <span>{(view ?? 0) + 1} / {visible.length}</span>
          <button className="icon-button" disabled={visible.length < 2} onClick={() => shift(1)} aria-label="Следующее фото"><ChevronRight/></button>
        </div>
      </div></Modal>}
  </>
}

export function Account({profile, upcoming, profileError, retry, open, move, canMove, cancel, action}: {
  profile?: Profile; upcoming?: Booking[]; profileError?: string; retry: () => void
  open: (booking: Booking) => void; move: (booking: Booking) => void; canMove: (booking: Booking) => boolean; cancel: (booking: Booking) => void
  action: (name: 'history' | 'favorites' | 'offers' | 'support' | 'admin' | 'loyalty') => void
}) {
  return <><Top title="Личный кабинет"/>
    {profileError && <Notice retry={retry}>{profileError}</Notice>}
    {!profile && !profileError && <div className="skeleton slot-skeleton" aria-label="Загружаем профиль"/>}
    {profile && <><div className="profile-reference"><div className="profile"><MasterAvatar name={profile.name} photo={profile.photo}/>
      <div><h3>{profile.name}</h3><div className="muted">Ваш профиль</div></div></div>
    <h3>{(upcoming?.length || 0) > 1 ? 'Предстоящие визиты' : 'Предстоящий визит'}</h3>
    {upcoming?.length ? upcoming.map(booking => <Visit key={booking.id} booking={booking}
      open={() => open(booking)} move={canMove(booking) ? () => move(booking) : undefined} cancel={() => cancel(booking)}/>) :
      upcoming ? <Notice>У вас пока нет предстоящих визитов.</Notice> : <div className="skeleton slot-skeleton" aria-label="Загружаем записи"/>}
    <Row icon={<History className="icon"/>} onClick={() => action('history')}>История посещений</Row>
    <Row icon={<Heart className="icon"/>} onClick={() => action('favorites')}>Избранные услуги</Row>
    <Row icon={<Gift className="icon"/>} onClick={() => action('offers')}>Персональные предложения</Row>
    <Row icon={<MessageCircle className="icon"/>} onClick={() => action('support')}>Связаться с салоном</Row></div>
    <div className="account-more">
      <Row icon={<Sparkles className="icon"/>} onClick={() => action('loyalty')}>Программа лояльности</Row>
      {profile.admin && <Row icon={<Settings className="icon"/>} onClick={() => action('admin')}>Управление студией</Row>}
    </div></>}
  </>
}

export function Support({back, profile}: {back: () => void; profile?: Profile}) {
  const [message, setMessage] = useState('')
  const [sent, setSent] = useState<number>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      const result = await api<{id: number}>('/support', {method: 'POST', body: JSON.stringify({message})})
      setSent(result.id)
    } catch (failure) {setError((failure as Error).message)}
    finally {setBusy(false)}
  }
  return <><Top title="Связаться с салоном" back={back}/>
    <Pic className="detail-pic" file="salon-interior.webp" alt="Интерьер LUMIÈRE"/>
    {sent ? <Notice>Обращение №{sent} сохранено.</Notice> : profile ?
      <form className="stack" onSubmit={submit}><label>Сообщение<textarea rows={4} required minLength={3}
        maxLength={1000} value={message} onChange={event => setMessage(event.target.value)}/></label>
        {error && <Notice>{error}</Notice>}<CTA type="submit" disabled={busy}>Отправить</CTA></form> :
      <Notice>Откройте приложение через Telegram, чтобы написать в салон.</Notice>}
  </>
}
