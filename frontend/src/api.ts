export type Service = {
  id: string; name: string; category: string; price: number; minutes: number
  image: string; description: string; master_ids: string[]; from_price: boolean; active: boolean
}
export type Master = {
  id: string; name: string; specialty: string; experience: number; active: boolean
  start_hour: number; end_hour: number; weekdays: number[]
}
export type Photo = {image: string; name: string; category: string}
export type Catalog = {
  groups: Record<string, string>; services: Service[]; masters: Master[]; gallery: Photo[]
  today: string; now: string; horizon: number; timezone: string; demo: boolean
}
export type Profile = {
  id: number; name: string; photo: string; admin: boolean; favorites: string[]
  offers: string[]; visits: number; tier: string
}
export type Booking = {
  id: number; uid: number; service: string; master: string; start: string; end: string
  price: number; status: string; service_id: string | null; master_id: string | null
}
export type AdminData = {
  bookings: Booking[]; masters: Master[]; services: Service[]
  utilization: Record<string, {booked: number; capacity: number}>
  support: {id: number; uid: number; message: string; created_at: string}[]
}
type Insets = {top: number; bottom: number; left: number; right: number}
type Telegram = {
  initData: string; colorScheme?: string; viewportHeight?: number; isFullscreen?: boolean
  safeAreaInset?: Insets; contentSafeAreaInset?: Insets
  ready(): void; expand(): void; requestFullscreen?(): void; isVersionAtLeast?(version: string): boolean
  requestWriteAccess?(callback: (allowed: boolean) => void): void
  onEvent(event: string, handler: () => void): void; offEvent(event: string, handler: () => void): void
  BackButton: {show(): void; hide(): void; onClick(fn: () => void): void; offClick(fn: () => void): void}
  HapticFeedback?: {selectionChanged(): void; notificationOccurred(type: string): void}
}
export const telegram = (window as Window & {Telegram?: {WebApp: Telegram}}).Telegram?.WebApp
let browserDemo = false
export function configureDemo(value: boolean) { browserDemo = value }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (telegram?.initData) headers.set('X-Telegram-Init-Data', telegram.initData)
  if (browserDemo) headers.set('X-Lumiere-Demo', '1')
  if (options.body) headers.set('Content-Type', 'application/json')
  let response: Response
  try { response = await fetch('/api' + path, {...options, headers}) }
  catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'Нет связи с сервером. Проверьте подключение.')
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(response.status, typeof data?.detail === 'string' ? data.detail : 'Не удалось выполнить действие.')
  }
  return response.json()
}
export const money = (amount: number) => new Intl.NumberFormat('ru-RU').format(amount) + ' ₽'
export const at = (value: string) => value.slice(11, 16)
export function formatDate(value: string) {
  return new Intl.DateTimeFormat('ru', {day: 'numeric', month: 'long', timeZone: 'UTC'})
    .format(new Date(value.slice(0, 10) + 'T12:00:00Z'))
}
export const statuses: Record<string, string> = {
  active: 'Запланирован', confirmed: 'Подтверждён', cancelled: 'Отменён', completed: 'Завершён', no_show: 'Пропущен',
}
export function localDate(value: string, shift: number) {
  const date = new Date(value + 'T12:00:00Z')
  date.setUTCDate(date.getUTCDate() + shift)
  return date.toISOString().slice(0, 10)
}
