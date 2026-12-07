import {useEffect, useState, type FormEvent} from 'react'
import {api, at, money, statuses, type AdminData, type Booking, type Master, type Service} from './api'
import {CTA, Notice, Top} from './ui'

export function Admin({today, now, back, changed}: {today: string; now: string; back: () => void; changed: () => void}) {
  const [day, setDay] = useState(today)
  const [master, setMaster] = useState('')
  const [status, setStatus] = useState('')
  const [data, setData] = useState<AdminData>()
  const [selected, setSelected] = useState<Booking>()
  const [panel, setPanel] = useState<'calendar' | 'services' | 'masters' | 'support'>('calendar')
  const [version, setVersion] = useState(0)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [pending, setPending] = useState(false)
  const [serviceId, setServiceId] = useState('')
  const [masterId, setMasterId] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({day})
    if (master) params.set('master_id', master)
    if (status) params.set('status', status)
    setData(undefined)
    setError('')
    api<AdminData>('/admin?' + params, {signal: controller.signal}).then(setData)
      .catch(failure => {if (!controller.signal.aborted) setError(failure.message)})
    return () => controller.abort()
  }, [day, master, status, version])

  async function save(path: string, method: string, body: object) {
    setPending(true); setError(''); setSuccess('')
    try {
      await api('/admin/' + path, {method, body: JSON.stringify(body)})
      setSuccess('Изменения сохранены')
      setSelected(undefined)
      setVersion(value => value + 1)
      changed()
    } catch (failure) {setError((failure as Error).message)}
    finally {setPending(false)}
  }
  const service = data?.services.find(item => item.id === serviceId) ?? data?.services[0]
  const person = data?.masters.find(item => item.id === masterId) ?? data?.masters[0]
  return <><Top title="Управление студией" back={back}/>
    <div className="chips scroll-chips">{([
      ['calendar', 'Календарь'], ['services', 'Услуги'], ['masters', 'Мастера'], ['support', 'Обращения'],
    ] as const).map(([id, label]) => <button key={id} className={'chip' + (panel === id ? ' selected' : '')}
      onClick={() => {setPanel(id); setSelected(undefined); setSuccess('')}}>{label}</button>)}</div>
    {error && <Notice retry={!data ? () => setVersion(version + 1) : undefined}>{error}</Notice>}
    {success && <Notice>{success}</Notice>}
    {panel === 'calendar' && <>
      <div className="filters">
        <label>Дата<input type="date" value={day} onChange={event => {
          if (event.target.value) {setDay(event.target.value); setSelected(undefined)}
        }}/></label>
        <label>Мастер<select aria-label="Мастер" value={master} onChange={event => {setMaster(event.target.value); setSelected(undefined)}}>
          <option value="">Все</option>{data?.masters.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select></label>
        <label>Статус<select aria-label="Статус" value={status} onChange={event => {setStatus(event.target.value); setSelected(undefined)}}>
          <option value="">Все</option>{Object.entries(statuses).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select></label>
      </div>
      {selected && <div className="visit admin-detail">
        <h3>Запись №{selected.id} · {selected.service}</h3>
        <p>Клиент {selected.uid} · {selected.master}</p><p>{at(selected.start)}–{at(selected.end)} · {money(selected.price)}</p>
        <p>{statuses[selected.status]}</p>
        {['active', 'confirmed'].includes(selected.status) && <div className="actions wrap">
          {selected.status === 'active' && <button disabled={pending} onClick={() => save('bookings/' + selected.id, 'PATCH', {status: 'confirmed'})}>Подтвердить</button>}
          {selected.start <= now && <><button disabled={pending} onClick={() => save('bookings/' + selected.id, 'PATCH', {status: 'completed'})}>Завершить</button>
            <button disabled={pending} onClick={() => save('bookings/' + selected.id, 'PATCH', {status: 'no_show'})}>Неявка</button></>}
          <button disabled={pending} onClick={() => save('bookings/' + selected.id, 'PATCH', {status: 'cancelled'})}>Отменить визит</button>
        </div>}
      </div>}
      {data && <><details className="utilization"><summary>Загрузка мастеров</summary>
        {data.masters.filter(item => !master || master === item.id).map(item => {
          const {booked, capacity} = data.utilization[item.id]
          return <div key={item.id} className="meta"><span>{item.name}</span>
            {capacity > 0 && <meter aria-label={`Загрузка · ${item.name}`} min={0} max={capacity} value={Math.min(booked, capacity)}/>}
            <span className="muted">{capacity > 0 ? `${booked} / ${capacity} мин` : booked ? `${booked} мин · вне графика` : 'Выходной'}</span>
          </div>
        })}
      </details><p className="muted">Записей за день: {data.bookings.length}</p>
        <div className="day-agenda">{data.bookings.map(item => <button className="choice" key={item.id} onClick={() => setSelected(item)}>
          <strong>{at(item.start)}</strong><span>{item.service}<small>{item.master} · {statuses[item.status]}</small></span>
        </button>)}</div>{!data.bookings.length && <Notice>На эту дату записей нет.</Notice>}</>}
    </>}
    {panel === 'services' && service && <>
      <label>Услуга<select value={service.id} onChange={event => setServiceId(event.target.value)}>
        {data?.services.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <ServiceForm key={service.id} service={service} pending={pending} save={body => save('services/' + service.id, 'PUT', body)}/>
    </>}
    {panel === 'masters' && person && <>
      <label>Мастер<select value={person.id} onChange={event => setMasterId(event.target.value)}>
        {data?.masters.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <MasterForm key={person.id} master={person} pending={pending} save={body => save('masters/' + person.id, 'PUT', body)}/>
    </>}
    {panel === 'support' && data && (data.support.length ? data.support.map(item => <article className="visit" key={item.id}>
      <strong>Обращение №{item.id}</strong><p className="muted">Telegram ID {item.uid}</p><p className="message">{item.message}</p>
    </article>) : <Notice>Обращений пока нет.</Notice>)}
    {!data && !error && <div className="skeleton slot-skeleton" aria-label="Загружаем данные"/>}
  </>
}

function ServiceForm({service, save, pending}: {service: Service; save: (data: object) => void; pending: boolean}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    save({price: Number(values.get('price')), minutes: Number(values.get('minutes')), active: values.has('active')})
  }
  return <form className="stack" onSubmit={submit}>
    <label>Цена, ₽<input name="price" type="number" min="1" max="1000000" required defaultValue={service.price}/></label>
    <label>Длительность, мин<input name="minutes" type="number" min="15" max="480" required defaultValue={service.minutes}/></label>
    <label className="check"><input name="active" type="checkbox" defaultChecked={service.active}/>Доступна для записи</label>
    <CTA disabled={pending} type="submit">Сохранить услугу</CTA>
  </form>
}

function MasterForm({master, save, pending}: {master: Master; save: (data: object) => void; pending: boolean}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    save({name: values.get('name'), specialty: values.get('specialty'), experience: Number(values.get('experience')),
      start_hour: Number(values.get('start')), end_hour: Number(values.get('end')),
      active: values.has('active'), weekdays: values.getAll('weekdays').map(Number)})
  }
  return <form className="stack" onSubmit={submit}>
    <label>Имя<input name="name" required maxLength={60} defaultValue={master.name}/></label>
    <label>Специализация<input name="specialty" required maxLength={80} defaultValue={master.specialty}/></label>
    <label>Опыт, лет<input name="experience" type="number" min="0" max="80" required defaultValue={master.experience}/></label>
    <div className="filters"><label>С какого часа<input name="start" type="number" min="0" max="23" required defaultValue={master.start_hour}/></label>
      <label>До какого часа<input name="end" type="number" min="1" max="24" required defaultValue={master.end_hour}/></label></div>
    <fieldset><legend>Рабочие дни</legend><div className="week-controls">{['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map((day, index) =>
      <label key={day} className="check"><input name="weekdays" value={index} type="checkbox" defaultChecked={master.weekdays.includes(index)}/>{day}</label>)}</div></fieldset>
    <label className="check"><input name="active" type="checkbox" defaultChecked={master.active}/>Принимает записи</label>
    <CTA disabled={pending} type="submit">Сохранить мастера</CTA>
  </form>
}
