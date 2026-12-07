import {useEffect, useRef, type ReactNode} from 'react'
import {ChevronLeft, ChevronRight, UserRound, X} from 'lucide-react'
import {at, formatDate, money, type Booking, type Master, type Service} from './api'

export function Pic({file, alt, className = ''}: {file: string; alt: string; className?: string}) {
  return <img className={className} src={'/assets/' + file} alt={alt} onError={event => {
    if (!event.currentTarget.src.endsWith('/salon-interior.webp')) event.currentTarget.src = '/assets/salon-interior.webp'
  }} />
}
export function CTA({children, onClick, disabled, type = 'button'}: {
  children: ReactNode; onClick?: () => void; disabled?: boolean; type?: 'button' | 'submit'
}) {
  return <button className="cta" type={type} onClick={onClick} disabled={disabled}>{children}</button>
}
export function Top({title, back, action}: {title: string; back?: () => void; action?: ReactNode}) {
  return <header className="top">
    {back && <button className="icon-button" aria-label="Назад" onClick={back}><ChevronLeft className="icon"/></button>}
    <h2>{title}</h2><div className="spacer"/>{action}
  </header>
}
export function Row({icon, children, onClick}: {icon: ReactNode; children: ReactNode; onClick: () => void}) {
  return <button type="button" className="item" onClick={onClick}>{icon}<span>{children}</span><ChevronRight className="icon chev"/></button>
}
export function Notice({children, retry}: {children: ReactNode; retry?: () => void}) {
  return <div className="notice" role="status">{children}{retry && <button className="link" onClick={retry}>Повторить</button>}</div>
}
export function MasterAvatar({name, photo}: {name: string; photo?: string}) {
  return <div className="avatar">{photo ? <img src={photo} alt="" referrerPolicy="no-referrer"
    onError={event => {event.currentTarget.hidden = true}}/> : null}
    <UserRound className="icon" aria-label={name}/></div>
}
export function MasterCard({master, selected, choose}: {master: Master; selected: boolean; choose: () => void}) {
  return <button type="button" className={'choice master-card' + (selected ? ' chosen' : '')} onClick={choose}
    aria-pressed={selected}><MasterAvatar name={master.name}/><span><strong>{master.name}</strong>
      <small>{master.specialty} · опыт {master.experience} лет</small></span><ChevronRight className="icon"/></button>
}
export function ServiceCard({service, open}: {service: Service; open: () => void}) {
  return <button type="button" className="service" onClick={open}>
    <Pic file={service.image} alt={service.name}/><h3>{service.name}</h3>
    <div className="meta"><span className="muted">{service.from_price ? 'от ' : ''}{service.minutes} минут</span>
      <span className="price">{service.from_price ? 'от ' : ''}{money(service.price)}</span></div>
  </button>
}
export function Visit({booking, open, move, cancel}: {booking: Booking; open: () => void; move?: () => void; cancel?: () => void}) {
  return <div className="visit">
    <button className="visit-info" onClick={open}><div className="muted">{formatDate(booking.start)} · {at(booking.start)}</div>
      <h3>{booking.service}</h3><div className="muted">Мастер {booking.master}</div></button>
    {(move || cancel) && <><hr/><div className="actions">
      {move && <button onClick={move}>Перенести</button>}{cancel && <button onClick={cancel}>Отменить</button>}
    </div></>}
  </div>
}
export function Modal({title, close, children, className = ''}: {title: string; close: () => void; children: ReactNode; className?: string}) {
  const element = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = element.current
    dialog?.showModal()
    return () => {dialog?.close()}
  }, [])
  return <dialog ref={element} className={className} aria-label={title} onCancel={event => {event.preventDefault(); close()}}>
    <div className="top"><h2>{title}</h2><div className="spacer"/><button className="icon-button" onClick={close} aria-label="Закрыть"><X className="icon"/></button></div>
    {children}
  </dialog>
}
