import {useCallback, useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Bell, CalendarDays, House, Image, LayoutGrid, Maximize, Moon, Sun, UserRound} from 'lucide-react'
import {Admin} from './Admin'
import {BookingDetails, BookingFlow} from './BookingFlow'
import {api, ApiError, configureDemo, statuses, telegram, type Booking, type Catalog, type Profile, type Service} from './api'
import {Account, Detail, Home, PortfolioGrid, Services, Support} from './screens'
import {CTA, MasterAvatar, Modal, Notice, Row, ServiceCard, Top, Visit} from './ui'
import './style.css'

const tabs = [
  ['home', 'Главная', House], ['services', 'Услуги', LayoutGrid], ['booking', 'Запись', CalendarDays],
  ['portfolio', 'Портфолио', Image], ['profile', 'Профиль', UserRound],
] as const
type Tab = typeof tabs[number][0]
type Page = {name: Tab | 'detail' | 'history' | 'favorites' | 'offers' | 'support' | 'admin' | 'loyalty' | 'masters' | 'visit'
  service?: Service; booking?: Booking}
const activeStatuses = ['active', 'confirmed']

function initialPages(): Page[] {
  const section = new URLSearchParams(window.location.search).get('section')
  if (section === 'support') return [{name: 'profile'}, {name: 'support'}]
  const tab = tabs.find(([name]) => name === section)
  return [{name: tab?.[0] ?? 'home'}]
}

function App() {
  const [catalog, setCatalog] = useState<Catalog>()
  const [catalogError, setCatalogError] = useState('')
  const [profile, setProfile] = useState<Profile>()
  const [profileError, setProfileError] = useState('')
  const [bookings, setBookings] = useState<Booking[]>()
  const [pages, setPages] = useState<Page[]>(initialPages)
  const [group, setGroup] = useState('hair')
  const [cancel, setCancel] = useState<Booking>()
  const [cancelError, setCancelError] = useState('')
  const [cancelling, setCancelling] = useState(false)
  const cancelKey = useRef('')
  const content = useRef<HTMLElement>(null)
  const flowBack = useRef<(() => void) | undefined>(undefined)
  const galleryBack = useRef<(() => void) | undefined>(undefined)
  const latestBack = useRef<() => void>(() => undefined)
  const registerFlow = useCallback((fn?: () => void) => {flowBack.current = fn}, [])
  const registerGallery = useCallback((fn?: () => void) => {galleryBack.current = fn}, [])
  const [dark, setDark] = useState(() => localStorage.getItem('lumiere-theme') === 'dark')
  const [notificationChoice, setNotificationChoice] = useState<boolean>()
  const [fullscreen, setFullscreen] = useState(Boolean(telegram?.isFullscreen))
  const requestId = useRef(0)
  const page = pages[pages.length - 1]
  const tab = [...pages].reverse().find(item => tabs.some(([id]) => id === item.name))?.name ?? 'home'

  const loadProfile = useCallback(async () => {
    const id = ++requestId.current
    setProfileError('')
    try {
      const [person, appointments] = await Promise.all([api<Profile>('/me'), api<Booking[]>('/bookings')])
      if (requestId.current !== id) return
      setProfile(person); setBookings(appointments)
    } catch (error) {
      if (requestId.current !== id) return
      if (error instanceof ApiError && error.status === 401) {setProfile(undefined); setBookings(undefined)}
      setProfileError((error as Error).message)
    }
  }, [])

  const loadCatalog = useCallback(async () => {
    setCatalogError('')
    try {
      const value = await api<Catalog>('/catalog')
      configureDemo(value.demo)
      setCatalog(value)
    } catch (error) {setCatalogError((error as Error).message)}
  }, [])

  useEffect(() => {void loadCatalog()}, [loadCatalog])
  useEffect(() => {if (catalog) void loadProfile()}, [catalog?.demo, loadProfile])
  useEffect(() => {
    const root = document.documentElement
    function update() {
      const viewport = window.visualViewport?.height || window.innerHeight
      const telegramHeight = telegram?.viewportHeight
      root.style.setProperty('--viewport', Math.min(viewport, telegramHeight || viewport) + 'px')
      for (const edge of ['top', 'bottom', 'left', 'right'] as const) {
        const inset = (telegram?.safeAreaInset?.[edge] || 0) + (telegram?.contentSafeAreaInset?.[edge] || 0)
        root.style.setProperty('--tg-' + edge, inset + 'px')
      }
      setFullscreen(Boolean(telegram?.isFullscreen))
    }
    const events = ['viewportChanged', 'safeAreaChanged', 'contentSafeAreaChanged', 'fullscreenChanged']
    telegram?.ready()
    telegram?.expand()
    events.forEach(event => telegram?.onEvent(event, update))
    window.visualViewport?.addEventListener('resize', update)
    window.addEventListener('resize', update)
    update()
    return () => {
      events.forEach(event => telegram?.offEvent(event, update))
      window.visualViewport?.removeEventListener('resize', update)
      window.removeEventListener('resize', update)
    }
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('lumiere-theme', dark ? 'dark' : 'light')
  }, [dark])
  useEffect(() => {content.current?.scrollTo(0, 0)}, [page])

  function go(name: Tab) {
    if (name === 'services') setGroup('hair')
    if (name === 'profile') {void loadCatalog(); void loadProfile()}
    setPages([{name}])
  }
  function push(next: Page) {setPages(current => [...current, next])}
  const pop = useCallback(() => setPages(current => current.length > 1 ? current.slice(0, -1) : [{name: 'home'}]), [])
  latestBack.current = () => {
    if (cancel && !cancelling) setCancel(undefined)
    else if (cancel) return
    else if (galleryBack.current) galleryBack.current()
    else if (flowBack.current) flowBack.current()
    else pop()
  }
  useEffect(() => {
    const button = telegram?.BackButton
    if (!button) return
    const handle = () => latestBack.current()
    button.onClick(handle)
    return () => {button.offClick(handle); button.hide()}
  }, [])
  useEffect(() => {
    const button = telegram?.BackButton
    if (page.name !== 'home' || pages.length > 1 || cancel) button?.show()
    else button?.hide()
  }, [page.name, pages.length, cancel])

  function start(service?: Service, booking?: Booking) {push({name: 'booking', service, booking})}
  function findService(booking: Booking) {return catalog?.services.find(item => item.id === booking.service_id)}
  function openCancel(booking: Booking) {
    cancelKey.current = crypto.randomUUID(); setCancel(booking); setCancelError('')
  }
  async function confirmCancel() {
    if (!cancel || cancelling) return
    setCancelling(true); setCancelError('')
    try {
      const updated = await api<Booking>(`/bookings/${cancel.id}/cancel`, {method: 'POST',
        headers: {'Idempotency-Key': cancelKey.current}})
      setBookings(items => items?.map(item => item.id === updated.id ? updated : item))
      setCancel(undefined)
    } catch (failure) {setCancelError((failure as Error).message)}
    finally {setCancelling(false)}
  }
  const clock = catalog?.now || (catalog?.today + 'T00:00:00')
  const isUpcoming = (booking: Booking) => activeStatuses.includes(booking.status) && booking.start > clock
  const upcoming = bookings?.filter(isUpcoming).reverse()
  const previous = bookings?.filter(item => !isUpcoming(item))
  const openService = (service: Service) => push({name: 'detail', service})
  const openVisit = (booking: Booking) => push({name: 'visit', booking})
  const move = (booking: Booking) => {
    const service = findService(booking)
    if (service) start(service, booking)
    else openVisit(booking)
  }
  const updateBooking = (booking: Booking) =>
    setBookings(items => [booking, ...(items || []).filter(item => item.id !== booking.id)]
      .sort((a, b) => b.start.localeCompare(a.start)))

  function render() {
    if (!catalog) return catalogError ? <Notice retry={loadCatalog}>{catalogError}</Notice> :
      <><div className="logo">LUMIÈRE</div><div className="skeleton hero" aria-label="Загружаем студию"/></>
    switch (page.name) {
      case 'home':
        return <Home catalog={catalog} profile={profile} services={value => {
          setGroup(value); setPages([{name: 'services'}])
        }} book={() => start()} portfolio={() => go('portfolio')} offers={() => push({name: 'offers'})}
          contact={() => push({name: 'support'})} masterPage={() => push({name: 'masters'})}/>
      case 'services':
        return <Services catalog={catalog} group={group} selectGroup={setGroup} back={pop}
          open={openService} book={() => start()}/>
      case 'detail':
        return page.service && <Detail item={page.service} catalog={catalog} profile={profile} back={pop}
          book={() => start(page.service)} favorite={async () => {
            const id = page.service!.id
            const result = await api<{saved: boolean}>('/favorites/' + id, {method: 'PUT',
              body: JSON.stringify({saved: !profile?.favorites.includes(id)})})
            setProfile(current => current ? {...current,
              favorites: result.saved ? [...new Set([...current.favorites, id])] : current.favorites.filter(item => item !== id),
            } : current)
            void loadProfile()
          }}/>
      case 'booking':
        return <BookingFlow key={pages.length + ':' + (page.service?.id ?? '') + ':' + (page.booking?.id ?? '')}
          catalog={catalog} profile={profile} service={page.service} previous={page.booking}
          exit={pop} history={() => go('profile')} saved={updateBooking} registerBack={registerFlow}/>
      case 'portfolio':
        return <PortfolioGrid catalog={catalog} registerGalleryBack={registerGallery}/>
      case 'profile':
        return <><Account profile={profile} upcoming={upcoming} profileError={profileError}
          retry={loadProfile} open={openVisit} move={move} canMove={item => Boolean(findService(item))} cancel={openCancel} action={name => push({name})}/>
          <Row icon={dark ? <Sun className="icon"/> : <Moon className="icon"/>}
            onClick={() => setDark(!dark)}>{dark ? 'Светлая тема' : 'Тёмная тема'}</Row>
          {profile && telegram?.initData && telegram.isVersionAtLeast?.('6.9') && telegram.requestWriteAccess &&
            <Row icon={<Bell className="icon"/>} onClick={() => telegram?.requestWriteAccess?.(setNotificationChoice)}>Уведомления в Telegram</Row>}
          {notificationChoice !== undefined && <Notice>{notificationChoice ? 'Уведомления разрешены.' : 'Уведомления не разрешены.'}</Notice>}
          {!fullscreen && telegram?.isVersionAtLeast?.('8.0') && telegram.requestFullscreen &&
            <Row icon={<Maximize className="icon"/>} onClick={() => telegram?.requestFullscreen?.()}>На весь экран</Row>}
        </>
      case 'history':
        return <><Top title="История посещений" back={pop}/>
          {previous?.length ? previous.map(item => <article key={item.id}>
            <Visit booking={item} open={() => openVisit(item)}/>
            <div className="meta"><span className="muted">{statuses[item.status]}</span>{findService(item) &&
              <button className="link" onClick={() => start(findService(item))}>Повторить запись</button>}</div>
          </article>) : <Notice>История посещений пока пуста.</Notice>}</>
      case 'favorites':
      case 'offers': {
        const favorites = page.name === 'favorites'
        const ids = favorites ? profile?.favorites : profile?.offers || ['hair-care', 'toning']
        const items = (ids || []).map(id => catalog.services.find(item => item.id === id)).filter(item => item !== undefined)
        return <><Top title={favorites ? 'Избранные услуги' : 'Персональные предложения'} back={pop}/>
          {items.length ? items.map(item => <div key={item.id}><ServiceCard service={item} open={() => openService(item)}/><hr/></div>) :
            <Notice>{favorites ? 'Добавьте услуги в избранное из каталога.' : 'Сейчас нет доступных предложений.'}</Notice>}
          <CTA onClick={() => go('services')}>В каталог</CTA>
        </>
      }
      case 'support':
        return <Support back={pop} profile={profile}/>
      case 'admin':
        return profile?.admin ? <Admin today={catalog.today} now={clock} back={pop} changed={() => {void loadCatalog(); void loadProfile()}}/> :
          <Notice>Доступно администраторам студии.</Notice>
      case 'loyalty':
        return <><Top title="Программа лояльности" back={pop}/>
          <div className="visit"><h3>{profile?.tier}</h3><p>Завершённых визитов: {profile?.visits ?? 0}</p>
            <p className="muted">Уровень «Ателье» открывается после трёх завершённых визитов.</p></div>
          <CTA onClick={() => push({name: 'offers'})}>Посмотреть предложения</CTA></>
      case 'masters':
        return <><Top title="Мастера студии" back={pop}/>
          {catalog.masters.map(master => <article className="visit" key={master.id}>
            <div className="profile compact"><MasterAvatar name={master.name}/><div><h3>{master.name}</h3>
              <p>{master.specialty}</p><p className="muted">Опыт {master.experience} лет</p></div></div>
            {catalog.services.filter(item => item.master_ids.includes(master.id)).map(item =>
              <button className="link block" key={item.id} onClick={() => openService(item)}>{item.name}</button>)}
          </article>)}</>
      case 'visit': {
        const booking = bookings?.find(item => item.id === page.booking?.id) || page.booking
        if (!booking) return null
        const service = findService(booking)
        return <><BookingDetails booking={booking} back={pop}/><p className="sub">{statuses[booking.status]}</p>
          {isUpcoming(booking) ? <div className="stack">
            {service && <CTA onClick={() => start(service, booking)}>Перенести</CTA>}
            <button className="link" onClick={() => openCancel(booking)}>Отменить визит</button>
          </div> : service && <CTA onClick={() => start(service)}>Повторить запись</CTA>}</>
      }
    }
  }

  return <div className="screen">
    {catalog?.demo && <div className="demo-strip">Браузерная демонстрация</div>}
    <main className="content" ref={content}>{render()}</main>
    <nav className="nav" aria-label="Основная навигация">{tabs.map(([id, label, Icon]) =>
      <button key={id} className={'navitem' + (tab === id ? ' active' : '')} aria-current={tab === id ? 'page' : undefined}
        onClick={() => go(id)}><Icon className="icon"/>{label}</button>)}</nav>
    {cancel && <Modal title="Отменить запись?" close={() => {if (!cancelling) setCancel(undefined)}}>
      <p className="sub">{cancel.service} · №{cancel.id}</p>{cancelError && <Notice>{cancelError}</Notice>}
      <CTA disabled={cancelling} onClick={confirmCancel}>Да, отменить</CTA>
      <button className="link under" onClick={() => setCancel(undefined)} disabled={cancelling}>Оставить запись</button>
    </Modal>}
  </div>
}

createRoot(document.getElementById('root')!).render(<App/>)
