import asyncio
import logging
import os
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from catalog import SERVICES, MASTERS, SALON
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

@dp.message(CommandStart())
@dp.message(Command("menu"))
async def start(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(f"Добро пожаловать в {SALON} ✨\n\nВаш персональный онлайн-администратор поможет выбрать услугу, мастера и удобное время.\n\nЭто демонстрационный салон: записи учебные, оплата не требуется.",reply_markup=menu())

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
        for label,items in SERVICES.values():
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
        await show(q,SERVICES[k][0]+"\nВыберите услугу:", [[(f"{n} · {price} ₽",f"svc:{k}:{i}")] for i,(n,price,mins) in enumerate(SERVICES[k][1])]+[[("Назад","book")]])
    elif p[0]=="svc" and len(p)==3 and p[1] in SERVICES and p[2].isdigit() and int(p[2])<len(SERVICES[p[1]][1]):
        k=p[1]; n,price,mins=SERVICES[k][1][int(p[2])]
        await state.update_data(service=n,price=price,mins=mins,category=k,old=0)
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
            if start>now() and end<=datetime.combine(day,time(20)) and db.available(data["master"],start.isoformat(),end.isoformat(),data.get("old",0)):
                rows.append((start.strftime("%H:%M"),"slot:"+start.isoformat(timespec="minutes")))
        await show(q,"Выберите время (МСК при стандартной настройке):" if rows else "Нет свободного времени. Выберите другую дату.",[rows[i:i+3] for i in range(0,len(rows),3)]+[[("Другая дата","dates")]])
    elif action.startswith("slot:") and data.get("master"):
        try:
            start=datetime.fromisoformat(action[5:])
        except ValueError:
            return
        end=start+timedelta(minutes=data["mins"])
        if start<=now() or not now().date()<=start.date()<=now().date()+timedelta(days=6) or start.time()<time(10) or end.date()!=start.date() or end.time()>time(20) or not db.available(data["master"],start.isoformat(),end.isoformat(),data.get("old",0)):
            await show(q,"Время недоступно.",[[("Выбрать другое","dates")]])
            return
        await state.update_data(start=start.isoformat(),end=end.isoformat())
        await show(q,f"Проверьте запись ✨\n\n{data['service']}\nМастер: {data['master']}\n{start:%d.%m.%Y в %H:%M}\nСтоимость: {data['price']} ₽\n\nДемонстрационная запись, без оплаты.",[[("✅ Подтвердить","confirm")],[("Изменить время","dates")]])
    elif action=="confirm" and all(k in data for k in ("service","master","start","end","price")):
        if datetime.fromisoformat(data["start"])<=now():
            await show(q,"Время уже прошло.",[[("Другая дата","dates")]])
            return
        ident=db.book(q.from_user.id,data["service"],data["master"],data["start"],data["end"],data["price"],data.get("old",0))
        if not ident:
            await show(q,"Время уже занято или запись изменена.",[[("Выбрать время","dates")]])
            return
        await state.clear()
        await show(q,f"✅ Запись №{ident} подтверждена!\n{data['service']}\n{data['master']}\n{datetime.fromisoformat(data['start']):%d.%m.%Y %H:%M}\n\nЭто учебная запись.",[[("Мои записи","mine")]])
        admin=os.getenv("ADMIN_CHAT_ID")
        if admin:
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
            db.cancel(q.from_user.id,ident)
            await show(q,"Запись отменена.",[[("Мои записи","mine")]])
        else:
            await state.clear()
            await state.update_data(service=r["service"],master=r["master"],price=r["price"],mins=int((datetime.fromisoformat(r["end"])-datetime.fromisoformat(r["start"])).total_seconds()/60),old=ident)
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
    bot=Bot(token)
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot)

if __name__=="__main__":
    asyncio.run(main())
