import {useEffect, useRef, useState} from 'react'
import {CalendarDays, Check, ChevronLeft, ChevronRight, Clock3} from 'lucide-react'
import {api, ApiError, at, formatDate, localDate, money, telegram, type Booking, type Catalog, type Profile, type Service} from './api'
import {CTA, MasterCard, Notice, ServiceCard, Top} from './ui'

type Props = {
  catalog: Catalog; profile?: Profile; service?: Service; previous?: Booking
  exit: () => void; saved: (booking: Booking) => void; history: () => void
  registerBack: (callback?: () => void) => void
}
const headings = ['Выберите услугу', 'Выберите мастера', 'Выберите время', 'Подтвердите запись']
const monday = (iso: string) => localDate(iso, -((new Date(iso + 'T12:00Z').getUTCDay() + 6) % 7))
const activeDays = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

export function BookingFlow({catalog, profile, service: initial, previous, exit, saved, history, registerBack}: Props) {
  const [step, setStep] = useState(initial ? 2 : 1)
  const [service, setService] = useState(initial)
  const [master, setMaster] = useState(previous?.master_id || '')
  const [day, selectDay] = useState(catalog.today)
  const [page, setPage] = useState(0)
  const [slotPage, setSlotPage] = useState(0)
  const [time, setTime] = useState('')
  const [times, setTimes] = useState<string[]>()
  const [slotsError, setSlotsError] = useState('')
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [pending, setPending] = useState(false)
  const [result, setResult] = useState<Booking>()
  const key = useRef<{key: string; payload: string} | undefined>(undefined)
  const lock = useRef(false)
  const top = useRef<HTMLDivElement>(null)
  const maxDay = localDate(catalog.today, catalog.horizon - 1)
  const firstDay = monday(catalog.today)
  const pageStart = localDate(firstDay, 14 * page)
  const monthDay = day >= pageStart && day <= localDate(pageStart, 13) ? day : pageStart
  const month = new Intl.DateTimeFormat('ru', {month: 'long', year: 'numeric', timeZone: 'UTC'})
    .format(new Date(monthDay + 'T12:00Z')).replace(/\s*г\.$/, '')
  const price = previous?.price ?? service?.price
  const minutes = previous ? (Date.parse(previous.end + 'Z') - Date.parse(previous.start + 'Z')) / 60000 : service?.minutes

  useEffect(() => {
    registerBack(() => {
      if (lock.current) return
      setError('')
      if (result || step === 1 || (step === 2 && initial)) exit()
      else setStep(step - 1)
    })
    return () => registerBack()
  }, [step, result, initial, exit, registerBack])

  useEffect(() => {
    top.current?.parentElement?.scrollTo(0, 0)
  }, [step, result])

  useEffect(() => {
    if (step !== 3 || !service) return
    const controller = new AbortController()
    const query = new URLSearchParams({service_id: service.id, day})
    if (master) query.set('master_id', master)
    if (previous) query.set('booking_id', String(previous.id))
    setTimes(undefined)
    setSlotsError('')
    api<string[]>('/slots?' + query, {signal: controller.signal}).then(values => {
      setTimes(values)
      setTime(value => values.includes(value) ? value : '')
      setSlotPage(value => Math.min(value, Math.max(0, Math.ceil(values.length / 6) - 1)))
    }).catch(err => {if (!controller.signal.aborted) setSlotsError(err.message)})
    return () => controller.abort()
  }, [day, master, previous, refresh, service, step])

  function selected(action: () => void) {
    setError('')
    action()
    telegram?.HapticFeedback?.selectionChanged()
  }

  async function submit() {
    if (!profile || !service || !time || lock.current) return
    const payload = JSON.stringify({service_id: service.id, master_id: master || null, start: time})
    if (key.current?.payload !== payload) key.current = {key: crypto.randomUUID(), payload}
    lock.current = true
    setPending(true)
    setError('')
    try {
      const booking = await api<Booking>(previous ? `/bookings/${previous.id}/reschedule` : '/bookings', {
        method: 'POST', headers: {'Idempotency-Key': key.current.key}, body: payload,
      })
      setResult(booking)
      saved(booking)
      telegram?.HapticFeedback?.notificationOccurred('success')
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Не удалось сохранить запись.')
      if (failure instanceof ApiError && failure.status === 409) {
        setStep(3)
        setTime('')
        setRefresh(value => value + 1)
      }
    } finally {lock.current = false; setPending(false)}
  }

  if (result) return <div ref={top} className="success">
    <div className="avatar"><Check/></div>
    <h2>{previous ? 'Запись перенесена' : 'Вы записаны'}</h2>
    <p className="sub">Демонстрационная запись №{result.id}</p>
    <div className="visit"><h3>{result.service}</h3><p>{formatDate(result.start)} · {at(result.start)}</p>
      <p>Мастер {result.master}</p><p>{money(result.price)}</p></div>
    <CTA onClick={history}>Мои записи</CTA>
  </div>

  return <div ref={top} className="booking-flow">
    <div className="flow-caption">
      <span className="muted">Шаг {step} из 4</span>
      {step !== 3 && <button className="link" disabled={pending} onClick={() => {
        if (step === 1 || (step === 2 && initial)) exit()
        else setStep(step - 1)
      }}>Назад</button>}
    </div>
    <div className="progress" role="progressbar" aria-label="Этап записи" aria-valuenow={step} aria-valuemax={4}>
      <span style={{width: step * 25 + '%'}}/>
    </div>
    <h2>{headings[step - 1]}</h2>
    {step === 1 && <div className="stack">{catalog.services.length ? catalog.services.map(item =>
      <ServiceCard key={item.id} service={item} open={() => selected(() => {
        setService(item); setMaster(''); setTime(''); setStep(2)
      })}/>) : <Notice>Сейчас нет доступных услуг.</Notice>}</div>}
    {step === 2 && service && <div className="stack">
      <p className="muted">{service.name}</p>
      <button className={'choice' + (!master ? ' chosen' : '')} aria-pressed={!master}
        onClick={() => selected(() => {setMaster(''); setTime('')})}><div className="avatar"><CalendarDays className="icon"/></div>
        <span><strong>Любой свободный мастер</strong><small>Подберём мастера на выбранное время</small></span></button>
      {catalog.masters.filter(item => service.master_ids.includes(item.id)).map(item =>
        <MasterCard key={item.id} master={item} selected={master === item.id}
          choose={() => selected(() => {setMaster(item.id); setTime('')})}/>)}
      <CTA onClick={() => setStep(3)}>Продолжить</CTA>
    </div>}
    {step === 3 && <><div className="month">
      <button className="icon-button" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label="Предыдущие даты"><ChevronLeft className="icon"/></button>
      <strong>{month[0].toUpperCase() + month.slice(1)}</strong>
      <button className="icon-button" disabled={localDate(pageStart, 14) > maxDay} onClick={() => setPage(page + 1)}
        aria-label="Следующие даты"><ChevronRight className="icon"/></button></div>
      <div className="calendar">{activeDays.map(label => <div className="weekday" key={label}>{label}</div>)}
        {Array.from({length: 14}, (_, index) => {
          const value = localDate(pageStart, index)
          return <button key={value} aria-label={formatDate(value)} aria-pressed={value === day}
            className={'day' + (value === day ? ' selected' : '')} disabled={value < catalog.today || value > maxDay}
            onClick={() => {if (value !== day) selected(() => {selectDay(value); setTime(''); setTimes(undefined); setSlotPage(0)})}}
          >{Number(value.slice(-2))}</button>
        })}
      </div>
      <h3 className="section">Свободные часы</h3>
      {slotsError ? <Notice retry={() => setRefresh(refresh + 1)}>{slotsError}</Notice> : !times ?
        <div className="skeleton slot-skeleton" aria-label="Загружаем время"/> : !times.length ? <Notice>На этот день свободных часов нет.</Notice> :
        <><div className="slots">{times.slice(slotPage * 6, slotPage * 6 + 6).map(value =>
          <button key={value} className={'slot' + (time === value ? ' selected' : '')} aria-pressed={value === time}
            onClick={() => selected(() => setTime(value))}>{at(value)}</button>)}</div>
          {times.length > 6 && <div className="slot-pages">
            <button className="link" disabled={!slotPage} onClick={() => setSlotPage(slotPage - 1)}>Раньше</button>
            <button className="link" disabled={(slotPage + 1) * 6 >= times.length} onClick={() => setSlotPage(slotPage + 1)}>Позже</button></div>}
          {time && !times.slice(slotPage * 6, slotPage * 6 + 6).includes(time) &&
            <p className="muted">Выбрано {at(time)}</p>}
        </>}
      <hr/><p>{service?.name}</p><p className="total">{money(price || 0)}</p>
      {error && <Notice>{error}</Notice>}
      <CTA disabled={!time || !times?.includes(time)} onClick={() => setStep(4)}>Продолжить</CTA>
      <button className="link under" onClick={() => setStep(2)}>К выбору мастера</button>
    </>}
    {step === 4 && service && <div className="stack">
      <div className="visit"><h3>{service.name}</h3>
        <p>Мастер {catalog.masters.find(item => item.id === master)?.name || 'на свободное время'}</p>
        <p>{formatDate(time)} · {at(time)}</p>
        <p className="muted"><Clock3 size={15}/> {minutes} минут · {catalog.timezone}</p>
        <hr/><p className="total">{money(price || 0)}</p>
      </div>
      <p className="muted">Демонстрационный визит. Оплата не требуется.</p>
      {!profile && <Notice>Чтобы подтвердить запись, откройте приложение через Telegram.</Notice>}
      {error && <Notice>{error}</Notice>}
      <CTA disabled={!profile || pending} onClick={submit}>{pending ? 'Сохраняем…' : previous ? 'Подтвердить перенос' : 'Подтвердить запись'}</CTA>
    </div>}
  </div>
}

export function BookingDetails({booking, back}: {booking: Booking; back: () => void}) {
  return <><Top title={`Запись №${booking.id}`} back={back}/><div className="visit">
    <h3>{booking.service}</h3><p>Мастер {booking.master}</p>
    <p>{formatDate(booking.start)} · {at(booking.start)}–{at(booking.end)}</p><p>{money(booking.price)}</p>
  </div></>
}
