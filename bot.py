import asyncio
import logging
import os
from datetime import datetime, timedelta, time
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram.fsm.context import FSMContext
from aiogram.utils.deep_linking import create_start_link
from catalog import SERVICES, MASTERS, SALON
from backend import classic
from backend.catalog import LEGACY_SERVICES
from backend.settings import Settings
from backend.store import migrate
import database as db

load_dotenv()
dp = Dispatcher()
TZ = ZoneInfo(os.getenv("SALON_TIMEZONE", "Europe/Moscow"))

def now():
    return datetime.now(TZ).replace(tzinfo=None)

def kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=c) for t,c in row] for row in rows])

def menu():
    return kb([[("📅 Записаться онлайн","book")],[("💎 Услуги и цены","prices"),("👩 Наши мастера","masters")],[("🎁 Акции","offers"),("📷 Наши работы","works")],[("📍 Контакты","contacts"),("💬 Администратор","admin")],[("🗓 Мои записи","mine")]])

HOME = [("🏠 Главное меню","home")]

async def show(q, text, rows):
    await q.message.edit_text(text, reply_markup=kb(rows+[HOME]))

def mini_app_url():
    return os.getenv("APP_URL", "").strip()

def options(category):
    if mini_app_url():
        return classic.offerings()[category]
    return [(None, item) for item in SERVICES[category][1]]

def slot_available(data, start, end):
    return (
        (not mini_app_url() or classic.slot_available(data["master"], start, end, data.get("service_id")))
        and db.available(data["master"], start.isoformat(), end.isoformat(), data.get("old", 0))
    )

CLIENT_COMMANDS = {
    "start": ("home", f"Добро пожаловать в {SALON}! Выберите услугу и запишитесь в приложении.", "Открыть LUMIÈRE"),
    "book": ("booking", "Выберите услугу, мастера и удобное время.", "Записаться онлайн"),
    "services": ("services", "Посмотрите услуги салона и цены.", "Услуги и цены"),
    "portfolio": ("portfolio", "Посмотрите работы мастеров LUMIÈRE.", "Открыть портфолио"),
    "profile": ("profile", "В личном кабинете можно посмотреть, перенести или отменить предстоящие записи.", "Личный кабинет"),
    "help": ("support", "Запишитесь через /book, а для управления визитами откройте /profile. Если нужна помощь, напишите в салон.", "Связаться с салоном"),
}


def section_url(url: str, section: str) -> str:
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "section"]
    query.append(("section", section))
    return parts._replace(query=urlencode(query)).geturl()


@dp.message(Command("menu"))
async def legacy_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(f"Добро пожаловать в {SALON} ✨\n\nВаш персональный онлайн-администратор поможет выбрать услугу, мастера и удобное время.\n\nЭто демонстрационный салон: записи учебные, оплата не требуется.",reply_markup=menu())


@dp.message(CommandStart())
@dp.message(Command(*(name for name in CLIENT_COMMANDS if name != "start")))
async def start(m: Message, state: FSMContext, command: CommandObject, bot: Bot):
    url = mini_app_url()
    if not url:
        if command.command == "start":
            await legacy_menu(m, state)
        else:
            await m.answer("Приложение пока недоступно. Откройте /menu, чтобы воспользоваться меню бота.")
        return

    name = command.command
    if name == "start":
        if command.args in CLIENT_COMMANDS:
            name = command.args
        if m.chat.type == "private":
            await state.clear()
    section, text, label = CLIENT_COMMANDS[name]
    if m.chat.type == "private":
        button = InlineKeyboardButton(text=label, web_app=WebAppInfo(url=section_url(url, section)))
    else:
        text += " Откройте раздел в личном чате с ботом."
        button = InlineKeyboardButton(text=label, url=await create_start_link(bot, name))
    await m.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]))


@dp.callback_query()
async def handle(q: CallbackQuery, state: FSMContext, bot: Bot):
    await q.answer()
    action = q.data or ""
    p = action.split(":")
    data = await state.get_data()
    if action == "home":
        await state.clear()
        await q.message.edit_text(f"{SALON} | Ваш онлайн-администратор\nВыберите раздел.",reply_markup=menu())
    elif action == "book":
        await state.clear()
        await show(q,"Выберите направление красоты:", [[(v[0],"cat:"+k)] for k,v in SERVICES.items()])
    elif action == "prices":
        text = "💎 Услуги и цены\n"
        for category, (label, _) in SERVICES.items():
            items = [item for _, item in options(category)]
            text += "\n"+label+"\n"+"\n".join(f"{n} — {price:,} ₽ · {mins} мин".replace(",", " ") for n,price,mins in items)+"\n"
        await show(q,text,[[("📅 Записаться","book")]])
    elif action == "masters":
        await show(q,"👩 Команда салона\n\n"+"\n\n".join(SERVICES[k][0]+"\n"+"\n".join(v) for k,v in MASTERS.items()),[[("Выбрать услугу","book")]])
    elif action == "offers":
        await show(q,"🎁 Демонстрационные предложения\n\nКомплексный уход и сезонные предложения. Уточните условия у администратора.",[[("Записаться","book")]])
    elif action == "works":
        await show(q,"📷 Портфолио мастеров\n\nДемонстрационный раздел. Фотографии реального салона добавляются при настройке проекта.",[])
    elif action in ("contacts","admin"):
        await show(q,"💬 Связь с администратором\n\nДемонстрационный салон. Реальные контакты не указаны. Для знакомства с системой воспользуйтесь онлайн-записью.",[[("Записаться","book")]])
    elif p[0] == "cat" and len(p)==2 and p[1] in SERVICES:
        k=p[1]
        await show(q,SERVICES[k][0]+"\nВыберите услугу:", [[(f"{n} · {price} ₽",f"svc:{k}:{ident or i}")] for i,(ident,(n,price,mins)) in enumerate(options(k))]+[[("Назад","book")]])
    elif p[0]=="svc" and len(p)==3 and p[1] in SERVICES:
        k = p[1]
        item = None
        for index, (ident, option) in enumerate(options(k)):
            original_index = int(ident.rsplit("-", 1)[-1]) - 1 if ident else index
            if p[2] == ident or p[2] == str(original_index):
                item = ident, option
                break
        if item is None:
            await show(q, "Услуга недоступна.", [[("К услугам", "book")]])
            return
        ident, (n,price,mins) = item
        await state.update_data(service=n,service_id=ident,price=price,mins=mins,category=k,old=0)
        await show(q,f"{n}\n{price} ₽ · {mins} мин\n\nВыберите мастера:", [[(m,f"master:{k}:{i}")] for i,m in enumerate(MASTERS[k])]+[[("Назад","cat:"+k)]])
    elif p[0]=="master" and len(p)==3 and data.get("category")==p[1] and p[2].isdigit() and int(p[2])<len(MASTERS[p[1]]):
        await state.update_data(master=MASTERS[p[1]][int(p[2])])
        await dates(q)
    elif action=="dates" and data.get("master"):
        await dates(q)
    elif p[0]=="day" and len(p)==2 and data.get("master"):
        try:
            day=datetime.fromisoformat(p[1]).date()
        except ValueError:
            return
        if not now().date()<=day<=now().date()+timedelta(days=6):
            await dates(q)
            return
        rows=[]
        for i in range(20):
            start=datetime.combine(day,time(10))+timedelta(minutes=30*i)
            end=start+timedelta(minutes=data["mins"])
            if start>now() and end<=datetime.combine(day,time(20)) and slot_available(data, start, end):
                rows.append((start.strftime("%H:%M"),"slot:"+start.isoformat(timespec="minutes")))
        await show(q,"Выберите время (МСК при стандартной настройке):" if rows else "Нет свободного времени. Выберите другую дату.",[rows[i:i+3] for i in range(0,len(rows),3)]+[[("Другая дата","dates")]])
    elif action.startswith("slot:") and data.get("master"):
        try:
            start=datetime.fromisoformat(action[5:])
        except ValueError:
            return
        end=start+timedelta(minutes=data["mins"])
        if start<=now() or not now().date()<=start.date()<=now().date()+timedelta(days=6) or start.time()<time(10) or end.date()!=start.date() or end.time()>time(20) or not slot_available(data, start, end):
            await show(q,"Время недоступно.",[[("Выбрать другое","dates")]])
            return
        await state.update_data(start=start.isoformat(),end=end.isoformat())
        await show(q,f"Проверьте запись ✨\n\n{data['service']}\nМастер: {data['master']}\n{start:%d.%m.%Y в %H:%M}\nСтоимость: {data['price']} ₽\n\nДемонстрационная запись, без оплаты.",[[("✅ Подтвердить","confirm")],[("Изменить время","dates")]])
    elif action=="confirm" and all(k in data for k in ("service","master","start","end","price")):
        if datetime.fromisoformat(data["start"])<=now():
            await show(q,"Время уже прошло.",[[("Другая дата","dates")]])
            return
        linked = bool(mini_app_url())
        old = data.get("old", 0)
        service_id = data.get("service_id")
        def validate(con):
            return classic.permits(con, data["master"], datetime.fromisoformat(data["start"]),
                                   datetime.fromisoformat(data["end"]), service_id, None if old else data["price"])
        def notify(con, ident, previous):
            classic.notify(con, ident, previous, service_id)
        ident = db.book(q.from_user.id, data["service"], data["master"], data["start"], data["end"],
                        data["price"], old, validate=validate if linked else None, notify=notify if linked else None)
        if not ident:
            await show(q,"Время уже занято или запись изменена.",[[("Выбрать время","dates")]])
            return
        await state.clear()
        await show(q,f"✅ Запись №{ident} подтверждена!\n{data['service']}\n{data['master']}\n{datetime.fromisoformat(data['start']):%d.%m.%Y %H:%M}\n\nЭто учебная запись.",[[("Мои записи","mine")]])
        admin=os.getenv("ADMIN_CHAT_ID")
        if admin and not linked:
            try:
                await bot.send_message(int(admin),f"Демо-запись №{ident}\n{data['service']}\n{data['master']}\n{data['start']}")
            except Exception:
                logging.warning("Admin notification failed")
    elif action=="mine":
        await state.clear()
        active=[r for r in db.bookings(q.from_user.id) if datetime.fromisoformat(r["start"])>now()]
        rows=[]
        text="🗓 Ваши записи\n"
        for r in active:
            text+=f"\n№{r['id']} · {r['service']}\n{r['master']} · {datetime.fromisoformat(r['start']):%d.%m %H:%M}\n"
            rows.append([("Перенести №"+str(r["id"]),"move:"+str(r["id"])),("Отменить №"+str(r["id"]),"cancel:"+str(r["id"]))])
        if not active:
            text+="\nПредстоящих записей нет."
        await show(q,text,rows+[[("Новая запись","book")]])
    elif p[0] in ("move","cancel","yescancel") and len(p)==2 and p[1].isdigit():
        ident=int(p[1])
        r=next((x for x in db.bookings(q.from_user.id) if x["id"]==ident and datetime.fromisoformat(x["start"])>now()),None)
        if not r:
            await show(q,"Запись не найдена.",[[("Мои записи","mine")]])
        elif p[0]=="cancel":
            await show(q,f"Отменить запись №{ident}?",[[("Да, отменить",f"yescancel:{ident}"),("Нет","mine")]])
        elif p[0]=="yescancel":
            changed = db.cancel(q.from_user.id, ident, notify=classic.notify if mini_app_url() else None)
            await show(q,"Запись отменена." if changed else "Запись уже изменена.",[[("Мои записи","mine")]])
        else:
            await state.clear()
            minutes = int((datetime.fromisoformat(r["end"]) - datetime.fromisoformat(r["start"])).total_seconds()/60)
            service_id = r.get("service_id") or LEGACY_SERVICES.get((r["service"], r["price"], minutes))
            await state.update_data(service=r["service"], service_id=service_id, master=r["master"],
                                    price=r["price"], mins=minutes, old=ident)
            await dates(q)
    else:
        await show(q,"Начните заново из главного меню.",[])

async def dates(q):
    rows=[]
    for i in range(7):
        d=now().date()+timedelta(days=i)
        rows.append((d.strftime("%d.%m"),"day:"+d.isoformat()))
    await show(q,"Выберите удобную дату:",[rows[i:i+3] for i in range(0,len(rows),3)])

async def main():
    token=os.getenv("BOT_TOKEN")
    if not token:
        raise SystemExit("Set BOT_TOKEN in .env")
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    if settings.app_url:
        migrate(settings.database)
    # The cloud HTTP proxy is supplied through environment variables.
    from functools import partial
    from aiohttp import ClientSession
    from aiogram.client.session import aiohttp as transport
    transport.ClientSession = partial(ClientSession, trust_env=True)
    async with Bot(token).context() as bot:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, close_bot_session=False)

if __name__=="__main__":
    asyncio.run(main())
