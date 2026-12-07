import {expect, test, type Page} from '@playwright/test'
import {mkdir} from 'node:fs/promises'
import path from 'node:path'

const screenshots = process.env.LUMIERE_SCREENSHOTS || 'test-results/screens'
const tab = (page: Page, name: string) => page.getByRole('navigation').getByRole('button', {name, exact: true})
const tomorrow = (today: string) => {
  const date = new Date(today + 'T12:00Z')
  date.setUTCDate(date.getUTCDate() + 1)
  return date.toISOString().slice(0, 10)
}
const selectDate = (page: Page, day: string) => page.getByRole('button', {
  name: new Intl.DateTimeFormat('ru', {day: 'numeric', month: 'long', timeZone: 'UTC'})
    .format(new Date(day + 'T12:00Z')), exact: true,
})

test.beforeEach(async ({page}) => {
  await page.route('https://telegram.org/js/telegram-web-app.js', route => route.abort())
})

test('catalog, booking, profile, rescheduling, favorites, cancellation, support and admin', async ({page, request}) => {
  const catalog = await (await request.get('/api/catalog')).json()
  const day = tomorrow(catalog.today)
  await page.goto('/')
  await expect(page.getByRole('heading', {name: 'Красота начинается с вас'})).toBeVisible()
  await tab(page, 'Услуги').click()
  await page.getByRole('button', {name: 'Поиск услуг'}).click()
  await page.getByRole('textbox', {name: 'Название услуги'}).fill('женская стрижка')
  await page.getByRole('button', {name: /Женская стрижка/}).click()
  await page.getByRole('button', {name: 'В избранное'}).click()
  await expect(page.getByRole('button', {name: 'Убрать из избранного'})).toBeVisible()
  await page.getByRole('button', {name: 'Записаться', exact: true}).click()
  await page.getByRole('button', {name: /Анна/}).click()
  await page.getByRole('button', {name: 'Продолжить'}).click()
  await selectDate(page, day).click()
  await page.getByRole('button', {name: '10:00', exact: true}).click()
  await page.getByRole('button', {name: 'Продолжить'}).click()
  await page.getByRole('button', {name: 'Назад'}).click()
  await expect(page.getByRole('button', {name: '10:00', exact: true})).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', {name: 'Продолжить'}).click()
  await page.getByRole('button', {name: 'Подтвердить запись'}).click()
  await expect(page.getByRole('heading', {name: 'Вы записаны'})).toBeVisible()
  await expect(page.getByText(/^Демонстрационная запись №\d+$/)).toBeVisible()
  await page.screenshot({path: path.join(screenshots, '06-success.png')})
  await page.getByRole('button', {name: 'Мои записи'}).click()
  await expect(page.getByRole('heading', {name: 'Предстоящий визит'})).toBeVisible()
  await page.getByRole('button', {name: 'Перенести', exact: true}).click()
  await page.getByRole('button', {name: 'Продолжить'}).click()
  await selectDate(page, day).click()
  await page.getByRole('button', {name: '11:00', exact: true}).click()
  await page.getByRole('button', {name: 'Продолжить'}).click()
  await page.getByRole('button', {name: 'Подтвердить перенос'}).click()
  await expect(page.getByRole('heading', {name: 'Запись перенесена'})).toBeVisible()
  await page.getByRole('button', {name: 'Мои записи'}).click()
  await expect(page.getByText(/· 11:00/)).toBeVisible()
  await page.getByRole('button', {name: 'Отменить', exact: true}).click()
  await page.getByRole('button', {name: 'Да, отменить'}).click()
  await expect(page.getByText('У вас пока нет предстоящих визитов.')).toBeVisible()
  await page.getByRole('button', {name: 'История посещений'}).click()
  await expect(page.getByText('Отменён', {exact: true})).toBeVisible()
  await page.getByRole('button', {name: 'Повторить запись'}).click()
  await expect(page.getByRole('heading', {name: 'Выберите мастера'})).toBeVisible()
  await expect(page.getByText('Женская стрижка', {exact: true})).toBeVisible()
  await tab(page, 'Профиль').click()
  await page.getByRole('button', {name: 'Персональные предложения'}).click()
  await expect(page.getByRole('button', {name: /Женская стрижка/})).toBeVisible()
  await tab(page, 'Профиль').click()
  await page.getByRole('button', {name: 'Избранные услуги'}).click()
  await expect(page.getByRole('button', {name: /Женская стрижка/})).toBeVisible()
  await tab(page, 'Профиль').click()
  await page.getByRole('button', {name: 'Связаться с салоном'}).click()
  await page.getByLabel('Сообщение').fill('Демо-вопрос о записи')
  await page.getByRole('button', {name: 'Отправить'}).click()
  await expect(page.getByText(/Обращение №\d+ сохранено/)).toBeVisible()
  await tab(page, 'Профиль').click()
  await page.getByRole('button', {name: 'Управление студией'}).click()
  await page.getByLabel('Дата', {exact: true}).fill(day)
  await page.getByRole('combobox', {name: 'Статус', exact: true}).selectOption('cancelled')
  await expect(page.getByRole('button', {name: /11:00.*Женская стрижка/})).toBeVisible()
  await page.getByRole('button', {name: 'Обращения', exact: true}).click()
  await expect(page.getByText('Демо-вопрос о записи')).toBeVisible()
})

test('viewport, local imagery, gallery navigation, keyboard and dark theme', async ({page}) => {
  await page.goto('/')
  for (const width of [320, 360, 390, 430, 480]) {
    await page.setViewportSize({width, height: 844})
    await tab(page, 'Услуги').click()
    await expect(page.getByRole('heading', {name: 'Услуги и цены'})).toBeVisible()
    expect(await page.locator('main').evaluate(el => el.scrollWidth <= el.clientWidth)).toBeTruthy()
    await expect(page.getByRole('navigation')).toBeInViewport()
  }
  await page.setViewportSize({width: 390, height: 844})
  await page.getByRole('button', {name: 'Поиск услуг'}).click()
  await expect(page.getByRole('textbox', {name: 'Название услуги'})).toBeFocused()
  await page.setViewportSize({width: 390, height: 520})
  await expect(page.getByRole('navigation')).toBeInViewport()
  await page.setViewportSize({width: 390, height: 844})
  await tab(page, 'Портфолио').click()
  await expect(page.getByRole('heading', {name: 'Портфолио'})).toBeVisible()
  await expect.poll(() => page.locator('main img').evaluateAll(imgs =>
    imgs.length === 6 && imgs.every(img => img instanceof HTMLImageElement && img.complete && img.naturalWidth > 0))).toBeTruthy()
  await page.screenshot({path: path.join(screenshots, '05-portfolio.png')})
  await page.getByRole('button', {name: /Мягкие слои/}).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', {name: 'Следующее фото'}).click()
  await expect(page.getByRole('dialog')).toHaveAccessibleName('Светлая текстура')
  await page.keyboard.press('Escape')
  await page.getByRole('button', {name: 'Блонд', exact: true}).click()
  await expect(page.locator('main .tiles button')).toHaveCount(1)
  await tab(page, 'Профиль').click()
  await page.getByRole('button', {name: 'Тёмная тема'}).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.screenshot({path: path.join(screenshots, '07-dark.png')})
})

test('reference captures with fixed design data in the browser fixture', async ({page, request}) => {
  await mkdir(screenshots, {recursive: true})
  const catalog = await (await request.get('/api/catalog')).json()
  await page.route('**/api/catalog', route => route.fulfill({json: {...catalog, demo: false, today: '2026-12-07',
    now: '2026-12-07T08:00:00', horizon: 14}}))
  await page.route('**/api/me', route => route.fulfill({json: {name: 'Елена', photo: '', favorites: [], offers: [],
    visits: 0, tier: 'Гость', admin: false}}))
  await page.route('**/api/bookings', route => route.fulfill({json: [{id: 1, status: 'active', service_id: 'women-cut',
    service: 'Женская стрижка', master: 'Анна', master_id: 'hair-1', start: '2026-12-10T13:00:00',
    end: '2026-12-10T14:00:00', price: 3500}]}))
  await page.route('**/api/slots?*', route => {
    const date = new URL(route.request().url()).searchParams.get('day')
    return route.fulfill({json: ['10:00', '11:30', '13:00', '15:00', '16:30', '18:00'].map(time => date + 'T' + time)})
  })
  await page.goto('/')
  await expect(page.getByRole('heading', {name: 'Красота начинается с вас'})).toBeVisible()
  await page.locator('img.hero').evaluate((img: HTMLImageElement) => img.decode())
  await page.screenshot({path: path.join(screenshots, '01-home.png')})
  await tab(page, 'Услуги').click()
  await page.locator('.service img').first().evaluate((img: HTMLImageElement) => img.decode())
  await page.screenshot({path: path.join(screenshots, '02-services.png')})
  await page.getByRole('button', {name: /Женская стрижка/}).click()
  await page.getByRole('button', {name: 'Записаться', exact: true}).click()
  await page.getByRole('button', {name: 'Продолжить'}).click()
  await selectDate(page, '2026-12-10').click()
  await page.getByRole('button', {name: '13:00', exact: true}).click()
  await page.screenshot({path: path.join(screenshots, '03-booking.png')})
  await tab(page, 'Профиль').click()
  await expect(page.getByText('Женская стрижка', {exact: true})).toBeVisible()
  await page.screenshot({path: path.join(screenshots, '04-profile.png')})
})

test('Telegram bridge layout and back action, plus catalog retry', async ({page}) => {
  await page.unroute('https://telegram.org/js/telegram-web-app.js')
  await page.route('https://telegram.org/js/telegram-web-app.js', route => route.fulfill({
    contentType: 'application/javascript',
    body: `
      window.bridge = {ready: false, expanded: false, shown: false};
      window.Telegram = {WebApp: {
        initData: '', viewportHeight: 830,
        safeAreaInset: {top: 12, bottom: 10, left: 0, right: 0},
        contentSafeAreaInset: {top: 4, bottom: 2, left: 0, right: 0},
        ready() {bridge.ready = true}, expand() {bridge.expanded = true},
        onEvent() {}, offEvent() {}, isVersionAtLeast() {return false},
        BackButton: {
          show() {bridge.shown = true}, hide() {bridge.shown = false},
          onClick(fn) {bridge.back = fn}, offClick() {delete bridge.back}
        }
      }};
    `,
  }))
  await page.route('**/api/catalog', route => route.fulfill({
    status: 503, json: {detail: 'Каталог временно недоступен'},
  }), {times: 1})
  await page.goto('/')
  await expect(page.getByText('Каталог временно недоступен')).toBeVisible()
  await page.getByRole('button', {name: 'Повторить'}).click()
  await expect(page.getByRole('heading', {name: 'Красота начинается с вас'})).toBeVisible()
  await expect(page.locator('main')).toHaveCSS('padding-top', '32px')
  await expect(page.getByRole('navigation')).toHaveCSS('padding-bottom', '22px')
  await tab(page, 'Услуги').click()
  await expect(page.getByRole('heading', {name: 'Услуги и цены'})).toBeVisible()
  await page.evaluate(() => {
    const bridge = (window as Window & {bridge?: {ready: boolean; expanded: boolean; shown: boolean; back: () => void}}).bridge
    if (!bridge?.ready || !bridge.expanded || !bridge.shown) throw new Error('Telegram bridge was not initialized')
    bridge.back()
  })
  await expect(page.getByRole('heading', {name: 'Красота начинается с вас'})).toBeVisible()
})

test('bot launch URLs open their intended sections', async ({page}) => {
  const destinations = {
    home: 'Красота начинается с вас',
    booking: 'Выберите услугу',
    services: 'Услуги и цены',
    portfolio: 'Портфолио',
    profile: 'Личный кабинет',
    support: 'Связаться с салоном',
  }
  for (const [section, heading] of Object.entries(destinations)) {
    await page.goto('/?section=' + section)
    await expect(page.getByRole('heading', {name: heading, exact: true})).toBeVisible()
  }
  await expect(page.getByLabel('Сообщение')).toBeVisible()
  await page.getByRole('button', {name: 'Назад', exact: true}).click()
  await expect(page.getByRole('heading', {name: 'Личный кабинет'})).toBeVisible()
  await page.goto('/?section=unknown')
  await expect(page.getByRole('heading', {name: destinations.home})).toBeVisible()
})
